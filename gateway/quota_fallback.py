"""Global Gemini API Key fallback manager with quota monitoring and auto-switch-back.

Manages:
1. Persistent settings (enabled toggle, masked/saved API key with 0600 permissions, fallback model).
2. Fast O(1) global state check (`should_use_api_key()`) before each agy turn.
3. Quota exhaustion detection (5-hour or weekly limits) and automatic switch-back once
   `agy /usage` reports the subscription quota has reset.
4. Per-model and total Gemini API Key token usage & estimated USD cost tracking.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

DEFAULT_FALLBACK_STATE_FILE = "runtime/gemini_fallback.json"
DEFAULT_FALLBACK_MODEL = "gemini-4-hydrogen-medium"

AVAILABLE_FALLBACK_MODELS: List[Dict[str, str]] = [
    {"id": "gemini-4-hydrogen-medium", "name": "Gemini Hydrogen (Medium)", "desc": "Balanced speed & reasoning (Default)"},
    {"id": "gemini-4-hydrogen-high", "name": "Gemini Hydrogen (High)", "desc": "Deep reasoning"},
    {"id": "gemini-4-neon-medium", "name": "Gemini Neon (Medium)", "desc": "Fast & lightweight"},
    {"id": "gemini-4-neon-high", "name": "Gemini Neon (High)", "desc": "Fast with higher reasoning"},
    {"id": "gemini-helium-medium", "name": "Gemini Helium (Medium)", "desc": "Balanced Helium reasoning"},
    {"id": "gemini-helium-high", "name": "Gemini Helium (High)", "desc": "Deep Helium reasoning"},
    {"id": "gemini-4-carbon-medium", "name": "Gemini Carbon (Medium)", "desc": "Capable general-purpose"},
    {"id": "gemini-4-carbon-high", "name": "Gemini Carbon (High)", "desc": "Heavyweight reasoning"},
]

FALLBACK_EFFORT_ORDER: Tuple[str, ...] = ("low", "medium", "high", "xhigh")

# Approximate Gemini Developer API pricing in USD per 1,000,000 tokens
# Used to compute estimated spend from observed token counts.
GEMINI_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gemini-4-neon": (0.30, 2.50),
    "gemini-helium": (0.75, 5.00),
    "gemini-4-hydrogen": (0.75, 5.00),
    "gemini-4-carbon": (1.25, 10.00),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.5-flash-lite": (0.10, 0.40),
}


def split_fallback_model_id(model_id: str) -> Tuple[str, str]:
    """Split a full fallback model ID (e.g. 'gemini-helium-high') into (base_id, effort)."""
    raw = (model_id or "").strip()
    if not raw:
        return ("", "")
    for eff in ("xhigh", "medium", "high", "low"):
        suffix = f"-{eff}"
        if raw.lower().endswith(suffix):
            return (raw[: -len(suffix)], eff)
    return (raw, "")


def group_fallback_models_from_flat(models: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Group flat fallback model entries into base models with supported reasoning efforts."""
    grouped: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for m in models or []:
        mid = str(m.get("id") or "").strip()
        if not mid:
            continue
        base_id, effort = split_fallback_model_id(mid)
        if not base_id:
            continue
        if base_id not in grouped:
            raw_name = str(m.get("name") or base_id).strip()
            clean_name = raw_name
            for tag in (" (Low)", " (Medium)", " (High)", " (XHigh)"):
                if clean_name.endswith(tag):
                    clean_name = clean_name[: -len(tag)].strip()
                    break
            grouped[base_id] = {"id": base_id, "name": clean_name or base_id, "efforts": []}
            order.append(base_id)
        if effort and effort not in grouped[base_id]["efforts"]:
            grouped[base_id]["efforts"].append(effort)
    rank = {e: idx for idx, e in enumerate(FALLBACK_EFFORT_ORDER)}
    result: List[Dict[str, Any]] = []
    for bid in order:
        entry = grouped[bid]
        entry["efforts"].sort(key=lambda e: rank.get(e, 99))
        result.append(entry)
    return result
DEFAULT_PRICING_PER_1M: Tuple[float, float] = (0.75, 5.00)

_QUOTA_ERROR_MARKERS = (
    "resource_exhausted",
    "quota",
    "rate limit",
    "ratelimit",
    "rate_limit",
    "limit reached",
    "limit exhausted",
    "five hour limit",
    "weekly limit",
    "too many requests",
    "429",
)


def mask_api_key(api_key: str) -> str:
    """Return a safely masked representation of an API key for UI display."""
    key = (api_key or "").strip()
    if not key:
        return "(not set)"
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"


def parse_iso_timestamp(ts_str: Optional[str]) -> Optional[float]:
    """Parse an ISO-8601 UTC timestamp (e.g. '2026-12-20T17:30:55Z') to unix seconds."""
    raw = (ts_str or "").strip()
    if not raw:
        return None
    try:
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def estimate_gemini_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    thinking_tokens: int = 0,
    cache_read_tokens: int = 0,
    total_tokens: int = 0,
) -> float:
    """Estimate USD cost for a Gemini API turn from token counts (accounting for cached reads)."""
    norm = (model or "").strip().lower()
    in_rate, out_rate = DEFAULT_PRICING_PER_1M
    for prefix, rates in GEMINI_PRICING_PER_1M.items():
        if norm.startswith(prefix):
            in_rate, out_rate = rates
            break
    raw_in = max(0, int(input_tokens))
    cached_in = min(max(0, int(cache_read_tokens)), raw_in)
    uncached_in = raw_in - cached_in
    raw_out = max(0, int(output_tokens))
    raw_think = max(0, int(thinking_tokens))
    # Some CLIs already include thinking_tokens inside output_tokens when total_tokens == in + out
    if total_tokens > 0 and (raw_in + raw_out) >= int(total_tokens):
        billable_out = raw_out
    else:
        billable_out = raw_out + raw_think
    in_cost = uncached_in * in_rate + cached_in * (in_rate * 0.10)
    return (in_cost + billable_out * out_rate) / 1_000_000.0


def is_quota_exhausted_error(error_text: Optional[str]) -> bool:
    """Return True if an agy error message indicates subscription quota/rate exhaustion."""
    lower = (error_text or "").strip().lower()
    if not lower:
        return False
    # Do not misclassify an invalid API key error as subscription quota exhaustion
    if "api_key_invalid" in lower or "api key not valid" in lower:
        return False
    return any(marker in lower for marker in _QUOTA_ERROR_MARKERS)


@dataclass
class GeminiApiUsageStats:
    """Accumulated token and estimated cost stats while running on Gemini API Key."""

    total_turns: int = 0
    total_input_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_output_tokens: int = 0
    total_thinking_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    by_model: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    last_used_at: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GeminiApiUsageStats":
        if not isinstance(data, dict):
            return cls()
        return cls(
            total_turns=int(data.get("total_turns", 0) or 0),
            total_input_tokens=int(data.get("total_input_tokens", 0) or 0),
            total_cache_read_tokens=int(data.get("total_cache_read_tokens", 0) or 0),
            total_output_tokens=int(data.get("total_output_tokens", 0) or 0),
            total_thinking_tokens=int(data.get("total_thinking_tokens", 0) or 0),
            total_tokens=int(data.get("total_tokens", 0) or 0),
            estimated_cost_usd=float(data.get("estimated_cost_usd", 0.0) or 0.0),
            by_model=dict(data.get("by_model", {}) or {}),
            last_used_at=data.get("last_used_at"),
        )


@dataclass
class QuotaFallbackState:
    """Global persistent state for Gemini API Key fallback & quota auto-switch-back."""

    enabled: bool = False
    force_api_key: bool = False
    api_key: str = ""
    fallback_model: str = DEFAULT_FALLBACK_MODEL
    active_fallback: bool = False
    exhausted_reason: str = ""
    exhausted_group: str = ""
    reset_at_ts: Optional[float] = None
    reset_at_iso: str = ""
    activated_at: Optional[float] = None
    last_checked_ts: Optional[float] = None
    api_usage: GeminiApiUsageStats = field(default_factory=GeminiApiUsageStats)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "enabled": self.enabled,
            "force_api_key": self.force_api_key,
            "api_key": self.api_key,
            "fallback_model": self.fallback_model,
            "active_fallback": self.active_fallback,
            "exhausted_reason": self.exhausted_reason,
            "exhausted_group": self.exhausted_group,
            "reset_at_ts": self.reset_at_ts,
            "reset_at_iso": self.reset_at_iso,
            "activated_at": self.activated_at,
            "last_checked_ts": self.last_checked_ts,
            "api_usage": self.api_usage.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QuotaFallbackState":
        if not isinstance(data, dict):
            return cls()
        return cls(
            enabled=bool(data.get("enabled", False)),
            force_api_key=bool(data.get("force_api_key", False)),
            api_key=str(data.get("api_key", "") or "").strip(),
            fallback_model=str(data.get("fallback_model", DEFAULT_FALLBACK_MODEL) or DEFAULT_FALLBACK_MODEL).strip(),
            active_fallback=bool(data.get("active_fallback", False)),
            exhausted_reason=str(data.get("exhausted_reason", "") or ""),
            exhausted_group=str(data.get("exhausted_group", "") or ""),
            reset_at_ts=data.get("reset_at_ts"),
            reset_at_iso=str(data.get("reset_at_iso", "") or ""),
            activated_at=data.get("activated_at"),
            last_checked_ts=data.get("last_checked_ts"),
            api_usage=GeminiApiUsageStats.from_dict(data.get("api_usage", {})),
        )


def extract_group_quota_status(
    usage_data: Optional[Dict[str, Any]],
    target_group_hint: str = "gemini",
) -> Dict[str, Any]:
    """Parse `agy /usage` JSON into a normalized quota summary for the target model group.

    Returns dict with:
        found: bool
        group_name: str
        exhausted: bool
        exhausted_bucket: str
        min_remaining_fraction: float
        reset_at_iso: str
        reset_at_ts: Optional[float]
    """
    result: Dict[str, Any] = {
        "found": False,
        "group_name": "",
        "exhausted": False,
        "exhausted_bucket": "",
        "min_remaining_fraction": 1.0,
        "reset_at_iso": "",
        "reset_at_ts": None,
    }
    if not isinstance(usage_data, dict):
        return result
    cmd = usage_data.get("command", {})
    data_block = cmd.get("data", {}) if isinstance(cmd, dict) else {}
    groups = data_block.get("groups", []) if isinstance(data_block, dict) else []
    if not isinstance(groups, list) or not groups:
        return result

    hint = (target_group_hint or "gemini").strip().lower()
    chosen_group = None
    for g in groups:
        g_name = str(g.get("name", "")).lower()
        if hint in g_name:
            chosen_group = g
            break
    if chosen_group is None:
        chosen_group = groups[0]

    buckets = chosen_group.get("buckets", [])
    if not isinstance(buckets, list) or not buckets:
        return result

    result["found"] = True
    result["group_name"] = str(chosen_group.get("name", "Models"))

    min_frac = 1.0
    exhausted_bucket = ""
    earliest_reset_ts: Optional[float] = None
    earliest_reset_iso = ""

    for b in buckets:
        raw_frac = b.get("remaining_fraction", 1.0)
        try:
            frac = float(raw_frac)
        except (TypeError, ValueError):
            frac = 1.0
        b_name = str(b.get("name", "Limit"))
        if frac < min_frac:
            min_frac = frac
        if frac <= 0.0:
            exhausted_bucket = f"{exhausted_bucket}, {b_name}".strip(", ") if exhausted_bucket else b_name
            r_iso = str(b.get("reset_time", "") or "")
            r_ts = parse_iso_timestamp(r_iso)
            if r_ts is not None and (earliest_reset_ts is None or r_ts > earliest_reset_ts):
                # If both 5h and weekly are 0, we must wait for the latest reset among exhausted buckets
                earliest_reset_ts = r_ts
                earliest_reset_iso = r_iso

    result["min_remaining_fraction"] = min_frac
    result["exhausted"] = min_frac <= 0.0
    result["exhausted_bucket"] = exhausted_bucket
    result["reset_at_ts"] = earliest_reset_ts
    result["reset_at_iso"] = earliest_reset_iso
    return result


class QuotaFallbackManager:
    """Thread-safe persistent manager for Gemini API Key fallback and quota monitoring."""

    def __init__(
        self,
        state_file: str = DEFAULT_FALLBACK_STATE_FILE,
        initial_api_key: str = "",
        initial_enabled: Optional[bool] = None,
        initial_model: Optional[str] = None,
    ) -> None:
        self.state_file = Path(state_file)
        self.state = self._load()
        changed = False
        if initial_api_key and not self.state.api_key:
            self.state.api_key = initial_api_key.strip()
            changed = True
        if initial_enabled is not None and not self.state_file.exists():
            self.state.enabled = bool(initial_enabled)
            changed = True
        if initial_model and not self.state_file.exists():
            self.state.fallback_model = initial_model.strip() or DEFAULT_FALLBACK_MODEL
            changed = True
        if changed:
            self.save()

    def _load(self) -> QuotaFallbackState:
        if not self.state_file.exists():
            return QuotaFallbackState()
        try:
            raw = self.state_file.read_text(encoding="utf-8")
            data = json.loads(raw)
            return QuotaFallbackState.from_dict(data)
        except Exception as e:
            logger.warning("Failed to load %s, using defaults: %s", self.state_file, e)
            return QuotaFallbackState()

    def save(self) -> None:
        """Persist state atomically with 0600 permissions to protect the API key."""
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.state_file.with_suffix(".tmp")
        payload = json.dumps(self.state.to_dict(), indent=2, ensure_ascii=False)
        tmp_path.write_text(payload, encoding="utf-8")
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        tmp_path.replace(self.state_file)
        try:
            os.chmod(self.state_file, 0o600)
        except OSError:
            pass

    def should_use_api_key(self) -> bool:
        """Fast O(1) global check: True when forced (with key) or enabled + quota exhausted."""
        if not self.state.api_key.strip():
            return False
        if self.state.force_api_key:
            return True
        return bool(self.state.enabled and self.state.active_fallback)

    def has_api_key(self) -> bool:
        return bool(self.state.api_key.strip())

    def set_enabled(self, enabled: bool) -> None:
        self.state.enabled = bool(enabled)
        if not self.state.enabled:
            self.state.active_fallback = False
        self.save()

    def set_force_api_key(self, force: bool) -> None:
        self.state.force_api_key = bool(force)
        self.save()

    def set_api_key(self, api_key: str) -> None:
        self.state.api_key = (api_key or "").strip()
        if not self.state.api_key:
            self.state.active_fallback = False
            self.state.force_api_key = False
        self.save()

    def set_fallback_model(self, model: str) -> None:
        cleaned = (model or "").strip() or DEFAULT_FALLBACK_MODEL
        self.state.fallback_model = cleaned
        self.save()

    def activate_fallback(
        self,
        reason: str = "Subscription quota exhausted",
        group: str = "Gemini Models",
        reset_at_iso: str = "",
        reset_at_ts: Optional[float] = None,
    ) -> bool:
        """Activate API key fallback if enabled and API key is configured. Returns True if activated."""
        if not (self.state.enabled and self.state.api_key.strip()):
            return False
        was_active = self.state.active_fallback
        self.state.active_fallback = True
        self.state.exhausted_reason = reason
        self.state.exhausted_group = group
        if not was_active:
            self.state.activated_at = time.time()
        if reset_at_iso:
            self.state.reset_at_iso = reset_at_iso
            parsed = parse_iso_timestamp(reset_at_iso)
            if parsed is not None:
                self.state.reset_at_ts = parsed
        if reset_at_ts is not None:
            self.state.reset_at_ts = reset_at_ts
        self.save()
        return not was_active

    def deactivate_fallback(self) -> bool:
        """Switch back to AGY subscription mode. Returns True if state changed."""
        was_active = self.state.active_fallback
        self.state.active_fallback = False
        self.state.exhausted_reason = ""
        self.state.exhausted_group = ""
        self.state.reset_at_ts = None
        self.state.reset_at_iso = ""
        self.state.activated_at = None
        self.save()
        return was_active

    def get_execution_overrides(
        self,
        requested_model: Optional[str],
    ) -> Tuple[str, Optional[str], Optional[Dict[str, Any]], Optional[Dict[str, str]]]:
        """Return (provider, effective_model, extra_settings, extra_env) for AgyBridge.

        When `should_use_api_key()` is False:
            ("agy", requested_model, None, None)
        When `should_use_api_key()` is True:
            ("gemini", fallback_model, {"modelProvider": "gemini"}, {"GEMINI_API_KEY": api_key})
        """
        if not self.should_use_api_key():
            return ("agy", requested_model, None, None)
        eff_model = self.state.fallback_model or DEFAULT_FALLBACK_MODEL
        return (
            "gemini",
            eff_model,
            {"modelProvider": "gemini"},
            {"GEMINI_API_KEY": self.state.api_key.strip()},
        )

    def record_api_usage(self, model: str, usage: Optional[Dict[str, Any]]) -> None:
        """Record token counts and estimated USD cost for a Gemini API key turn."""
        u = usage or {}
        in_tok = int(u.get("input_tokens", 0) or 0)
        cache_tok = int(u.get("cache_read_tokens", 0) or u.get("cached_tokens", 0) or 0)
        out_tok = int(u.get("output_tokens", 0) or 0)
        think_tok = int(u.get("thinking_tokens", 0) or 0)
        tot_tok = int(u.get("total_tokens", 0) or (in_tok + out_tok + think_tok))
        cost = estimate_gemini_cost_usd(
            model,
            in_tok,
            out_tok,
            think_tok,
            cache_read_tokens=cache_tok,
            total_tokens=tot_tok,
        )

        stats = self.state.api_usage
        stats.total_turns += 1
        stats.total_input_tokens += in_tok
        stats.total_cache_read_tokens += cache_tok
        stats.total_output_tokens += out_tok
        stats.total_thinking_tokens += think_tok
        stats.total_tokens += tot_tok
        stats.estimated_cost_usd += cost
        stats.last_used_at = time.time()

        m_key = (model or self.state.fallback_model or DEFAULT_FALLBACK_MODEL).strip()
        entry = stats.by_model.get(
            m_key,
            {
                "turns": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "thinking_tokens": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
            },
        )
        entry["turns"] = int(entry.get("turns", 0)) + 1
        entry["input_tokens"] = int(entry.get("input_tokens", 0)) + in_tok
        entry["output_tokens"] = int(entry.get("output_tokens", 0)) + out_tok
        entry["thinking_tokens"] = int(entry.get("thinking_tokens", 0)) + think_tok
        entry["total_tokens"] = int(entry.get("total_tokens", 0)) + tot_tok
        entry["estimated_cost_usd"] = float(entry.get("estimated_cost_usd", 0.0)) + cost
        stats.by_model[m_key] = entry
        self.save()

    def reset_api_usage(self) -> None:
        self.state.api_usage = GeminiApiUsageStats()
        self.save()

    def get_public_status(self) -> Dict[str, Any]:
        """Return safe status summary (never exposes raw API key)."""
        s = self.state
        u = s.api_usage
        return {
            "enabled": s.enabled,
            "force_api_key": s.force_api_key,
            "has_api_key": bool(s.api_key.strip()),
            "api_key_masked": mask_api_key(s.api_key),
            "fallback_model": s.fallback_model,
            "active_fallback": s.active_fallback,
            "provider": "gemini" if self.should_use_api_key() else "agy",
            "exhausted_reason": s.exhausted_reason,
            "exhausted_group": s.exhausted_group,
            "reset_at_ts": s.reset_at_ts,
            "reset_at_iso": s.reset_at_iso,
            "activated_at": s.activated_at,
            "last_checked_ts": s.last_checked_ts,
            "api_usage": {
                "total_turns": u.total_turns,
                "total_input_tokens": u.total_input_tokens,
                "total_cache_read_tokens": u.total_cache_read_tokens,
                "total_output_tokens": u.total_output_tokens,
                "total_thinking_tokens": u.total_thinking_tokens,
                "total_tokens": u.total_tokens,
                "estimated_cost_usd": round(u.estimated_cost_usd, 6),
                "by_model": u.by_model,
                "last_used_at": u.last_used_at,
            },
        }

    async def check_and_sync_quota(
        self,
        usage_fetcher: Callable[[], Awaitable[Optional[Dict[str, Any]]]],
        target_group_hint: str = "gemini",
    ) -> Dict[str, Any]:
        """Query `agy /usage`, update fallback state, and detect auto-switch-back.

        Returns dict:
            checked: bool
            switched_back: bool
            activated: bool
            status: Dict[str, Any]
        """
        usage_data = await usage_fetcher()
        self.state.last_checked_ts = time.time()
        if not usage_data:
            self.save()
            return {"checked": False, "switched_back": False, "activated": False, "status": {}}

        parsed = extract_group_quota_status(usage_data, target_group_hint=target_group_hint)
        if not parsed["found"]:
            self.save()
            return {"checked": False, "switched_back": False, "activated": False, "status": parsed}

        switched_back = False
        activated = False

        if self.state.active_fallback:
            if not parsed["exhausted"]:
                switched_back = self.deactivate_fallback()
            else:
                # Refresh reset time in case a new bucket info arrived
                if parsed["reset_at_iso"]:
                    self.state.reset_at_iso = parsed["reset_at_iso"]
                if parsed["reset_at_ts"] is not None:
                    self.state.reset_at_ts = parsed["reset_at_ts"]
                self.save()
        elif self.state.enabled and self.has_api_key() and parsed["exhausted"]:
            reason = f"{parsed['exhausted_bucket'] or 'Quota'} exhausted (0%)"
            activated = self.activate_fallback(
                reason=reason,
                group=parsed["group_name"] or "Gemini Models",
                reset_at_iso=parsed["reset_at_iso"],
                reset_at_ts=parsed["reset_at_ts"],
            )
        else:
            self.save()

        return {
            "checked": True,
            "switched_back": switched_back,
            "activated": activated,
            "status": parsed,
        }


if __name__ == "__main__":
    import tempfile

    async def _selftest() -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = os.path.join(tmpdir, "gemini_fallback.json")
            mgr = QuotaFallbackManager(state_file=state_path)
            assert not mgr.should_use_api_key()

            mgr.set_api_key("AIzaSyTestKey1234567890")
            mgr.set_enabled(True)
            assert not mgr.should_use_api_key(), "Should stay on AGY until quota is exhausted"

            mgr.activate_fallback(
                reason="Weekly Limit Remaining 0%",
                group="Gemini Models",
                reset_at_iso="2026-12-20T17:30:55Z",
            )
            assert mgr.should_use_api_key()
            prov, model, settings, env = mgr.get_execution_overrides("gemini-4-hydrogen-medium")
            assert prov == "gemini"
            assert model == DEFAULT_FALLBACK_MODEL
            assert settings == {"modelProvider": "gemini"}
            assert env == {"GEMINI_API_KEY": "AIzaSyTestKey1234567890"}

            mgr.record_api_usage("gemini-2.5-flash", {"input_tokens": 10000, "output_tokens": 2000})
            pub = mgr.get_public_status()
            assert pub["api_usage"]["total_turns"] == 1
            assert pub["api_usage"]["total_tokens"] == 12000
            assert pub["api_usage"]["estimated_cost_usd"] > 0

            async def _mock_restored_usage() -> Dict[str, Any]:
                return {
                    "command": {
                        "data": {
                            "groups": [
                                {
                                    "name": "Gemini Models",
                                    "buckets": [
                                        {"name": "Five Hour Limit Remaining", "remaining_fraction": 1.0},
                                        {"name": "Weekly Limit Remaining", "remaining_fraction": 1.0},
                                    ],
                                }
                            ]
                        }
                    }
                }

            res = await mgr.check_and_sync_quota(_mock_restored_usage)
            assert res["switched_back"] is True
            assert not mgr.should_use_api_key()
            print("quota_fallback.py self-test passed!")

    asyncio.run(_selftest())
