"""gateway/core.py — Shared Business Logic Core for Multi-Channel Gateway Operations.

Provides a single source of truth for:
- Turn execution, concurrency locking, steering/stopping, and protocol extraction
- Canonical message persistence in SQLite (ControlPlaneDB) and lossless EventBus broadcast
- Project lifecycle, rule installation, and schedule CRUD shared by Telegram & Web UI
"""

from __future__ import annotations

import asyncio
import html as std_html
import json
import logging
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Set, Tuple

from gateway.agy_bridge import AgyBridge
from gateway.quota_fallback import QuotaFallbackManager, is_quota_exhausted_error
from gateway.config import COMPACT_TURN_REMINDER
from gateway.control_plane import ControlPlaneDB, install_project_bus_rule
from gateway.event_bus import EventBus
from gateway.ipc_router import (
    DEFAULT_GLOBAL_LIMIT_PER_HOUR,
    DEFAULT_MAX_CALLS_PER_TRACE,
    DEFAULT_MAX_HOPS,
    DEFAULT_PAIR_LIMIT_PER_WINDOW,
    DEFAULT_PAIR_WINDOW_SECONDS,
    IPCCall,
    IPCRateLimiter,
    IPCResult,
    extract_ipc_calls,
    format_incoming_envelope,
    format_return_envelope,
    generate_span_id,
    generate_trace_id,
    log_ipc_event,
    log_trace_span,
    validate_ipc_call,
)
from gateway.lan_media import resolve_gateway_network_info
from gateway.message_formatter import (
    extract_agy_action_blocks,
    extract_agy_file_blocks,
    extract_agy_voice_block,
    format_tool_summary,
)
from gateway.scheduler import ScheduledTask, TaskScheduler
from gateway.session_manager import SessionManager

logger = logging.getLogger(__name__)

_HTML_TAG_RE = re.compile(r"<[^>]+>")

VALID_TELEGRAM_SYNC_MODES = ("summary", "link_only", "full", "off")


def _normalize_sync_mode(mode: str) -> str:
    """Normalize a Telegram Web-turn sync mode string to its canonical value."""
    raw = (mode or "").strip().lower()
    if raw in ("link_only", "link-only", "link", "privacy", "private"):
        return "link_only"
    if raw == "all":
        return "full"
    if raw in ("none", "disable", "disabled", "false"):
        return "off"
    return raw


def html_to_plain(text: str) -> str:
    """Strip HTML tags and unescape entities for plain-text SSE tool summaries."""
    return std_html.unescape(_HTML_TAG_RE.sub("", text or "")).strip()


def extract_turn_protocols(
    raw_text: str,
    default_source: str = "",
    trace_id: str = "",
) -> Dict[str, Any]:
    """Extract [AGY_VOICE], [AGY_ACTIONS], [AGY_FILE], and [AGY_IPC] blocks from raw output."""
    cleaned, voice_block = extract_agy_voice_block(raw_text or "")
    cleaned, action_items = extract_agy_action_blocks(cleaned)
    cleaned, file_blocks = extract_agy_file_blocks(cleaned)
    cleaned, ipc_calls = extract_ipc_calls(
        cleaned,
        default_source=default_source,
        default_trace_id=trace_id,
        default_visited=(default_source,) if default_source else (),
    )
    return {
        "clean_text": cleaned.strip(),
        "voice_block": voice_block,
        "action_items": action_items,
        "file_blocks": file_blocks,
        "ipc_calls": ipc_calls,
    }


def compute_usage_delta(
    raw_usage: Optional[Dict[str, Any]],
    prev_usage: Optional[Dict[str, Any]],
    conversation_id: str,
) -> Dict[str, int]:
    """Convert cumulative agy CLI usage counters into per-turn deltas for the same conversation."""
    u = raw_usage or {}
    cur = {
        "input_tokens": max(0, int(u.get("input_tokens", 0) or 0)),
        "cache_read_tokens": max(0, int(u.get("cache_read_tokens", 0) or u.get("cached_tokens", 0) or 0)),
        "output_tokens": max(0, int(u.get("output_tokens", 0) or 0)),
        "thinking_tokens": max(0, int(u.get("thinking_tokens", 0) or 0)),
        "total_tokens": max(0, int(u.get("total_tokens", 0) or 0)),
    }
    if (
        isinstance(prev_usage, dict)
        and conversation_id
        and str(prev_usage.get("conversation_id") or "") == str(conversation_id)
        and cur["total_tokens"] >= int(prev_usage.get("total_tokens", 0) or 0)
    ):
        return {
            k: max(0, cur[k] - max(0, int(prev_usage.get(k, 0) or 0)))
            for k in cur
        }
    return cur


class GatewayCore:
    """Shared application service backing Telegram, Web UI, and future adapters."""

    def __init__(
        self,
        config: Any,
        session_manager: SessionManager,
        control_plane: ControlPlaneDB,
        scheduler: TaskScheduler,
        event_bus: EventBus,
        active_bridges: Optional[Dict[int, AgyBridge]] = None,
        chat_locks: Optional[Dict[int, asyncio.Lock]] = None,
        runtime_dir: Optional[Path] = None,
        turn_lock_file: Optional[Path] = None,
        restart_flag_file: Optional[Path] = None,
        default_chat_id_provider: Optional[Callable[[], Optional[int]]] = None,
        on_restart_requested: Optional[Callable[[], None]] = None,
    ) -> None:
        self.config = config
        self.session_manager = session_manager
        self.control_plane = control_plane
        self.scheduler = scheduler
        self.event_bus = event_bus
        self.active_bridges: Dict[int, AgyBridge] = active_bridges if active_bridges is not None else {}
        self._chat_locks: Dict[int, asyncio.Lock] = chat_locks if chat_locks is not None else {}
        self._project_bridges: Dict[str, AgyBridge] = {}
        self._project_locks: Dict[str, asyncio.Lock] = {}
        self._project_idle_events: Dict[str, asyncio.Event] = {}
        self._busy_projects: Set[str] = set()
        self._renamed_projects: Dict[Tuple[int, str], Tuple[str, bool]] = {}
        self._active_project_contexts: Dict[str, Dict[str, Any]] = {}
        self._ipc_jobs: Dict[str, Dict[str, Any]] = {}
        self._ipc_job_events: Dict[str, asyncio.Event] = {}
        self._ipc_job_tasks: Dict[str, asyncio.Task] = {}
        self.ipc_rate_limiter = IPCRateLimiter(
            max_calls_per_trace=int(getattr(config, "ipc_max_calls_per_trace", DEFAULT_MAX_CALLS_PER_TRACE)),
            pair_limit_per_window=int(getattr(config, "ipc_pair_limit_per_window", DEFAULT_PAIR_LIMIT_PER_WINDOW)),
            pair_window_seconds=int(getattr(config, "ipc_pair_window_seconds", DEFAULT_PAIR_WINDOW_SECONDS)),
            global_limit_per_hour=int(getattr(config, "ipc_global_limit_per_hour", DEFAULT_GLOBAL_LIMIT_PER_HOUR)),
        )
        self._runtime_dir = runtime_dir or Path("runtime")
        self._turn_lock_file = turn_lock_file or (self._runtime_dir / "turn_active.lock")
        self._restart_flag_file = restart_flag_file or (self._runtime_dir / "restart.requested")
        self.default_chat_id_provider = default_chat_id_provider
        self._on_restart_requested = on_restart_requested
        self.active_prompt_count: int = 0
        self._active_turn_tasks: Dict[int, asyncio.Task] = {}
        self._live_turns: Dict[str, Dict[str, Any]] = {}
        self._closed_turn_ids: List[str] = []
        self._seen_live_event_ids: List[str] = []
        self._quota_fetcher: Optional[Callable[[Optional[str]], Any]] = None
        fallback_file = getattr(config, "gemini_fallback_file", "") or str(self._runtime_dir / "gemini_fallback.json")
        self.quota_fallback = QuotaFallbackManager(
            state_file=fallback_file,
            initial_api_key=str(getattr(config, "gemini_api_key", "") or ""),
            initial_enabled=getattr(config, "gemini_fallback_enabled", None),
            initial_model=getattr(config, "gemini_fallback_model", None),
        )
        self._on_quota_restored: Optional[Callable[[Dict[str, Any]], Any]] = None
        self._quota_monitor_task: Optional[asyncio.Task] = None
        self._agy_version_cache: Optional[str] = None
        self.event_bus.add_listener(self._on_live_turn_event)

    async def get_agy_version(self, force_refresh: bool = False) -> str:
        """Return cached `agy --version` string (e.g. '1.5.30') or '' if unavailable."""
        if self._agy_version_cache is not None and not force_refresh:
            return self._agy_version_cache
        agy_bin = self.config.get_resolved_agy_bin()
        try:
            proc = await asyncio.create_subprocess_exec(
                agy_bin,
                "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_b, _ = await asyncio.wait_for(proc.communicate(), timeout=3.0)
            ver = stdout_b.decode("utf-8", errors="replace").strip().splitlines()[0].strip() if stdout_b else ""
            if ver:
                self._agy_version_cache = ver
                return ver
        except Exception as e:
            logger.debug("Failed to resolve agy --version: %s", e)
        return self._agy_version_cache or ""

    def set_on_quota_restored(self, callback: Optional[Callable[[Dict[str, Any]], Any]]) -> None:
        """Register async callback invoked when subscription quota recovers and auto-switches back."""
        self._on_quota_restored = callback

    async def _fetch_agy_usage_json(self) -> Optional[Dict[str, Any]]:
        """Query `agy --print /usage` in read-only mode to inspect subscription quota buckets."""
        agy_bin = self.config.get_resolved_agy_bin()
        try:
            proc = await asyncio.create_subprocess_exec(
                agy_bin,
                "--output-format",
                "stream-json",
                "--print",
                "/usage",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_b, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
            for line in stdout_b.decode("utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if isinstance(data, dict) and "command" in data:
                        return data
                except Exception:
                    continue
        except Exception as e:
            logger.warning("Quota monitor _fetch_agy_usage_json failed: %s", e)
        return None

    def start_quota_monitor(self) -> None:
        """Start background loop that switches back to AGY subscription once quota resets."""
        if self._quota_monitor_task and not self._quota_monitor_task.done():
            return
        self._quota_monitor_task = asyncio.create_task(self._quota_monitor_loop())

    async def stop_quota_monitor(self) -> None:
        """Stop background quota monitor loop cleanly."""
        if self._quota_monitor_task and not self._quota_monitor_task.done():
            self._quota_monitor_task.cancel()
            try:
                await self._quota_monitor_task
            except asyncio.CancelledError:
                pass
        self._quota_monitor_task = None

    async def _quota_monitor_loop(self) -> None:
        """Background monitor: sleeps until reset_at_ts (or 300s) when fallback is active, then checks recovery."""
        while True:
            try:
                if not self.quota_fallback.state.active_fallback:
                    await asyncio.sleep(60.0)
                    continue
                reset_ts = self.quota_fallback.state.reset_at_ts
                now = time.time()
                if reset_ts is not None and now < reset_ts:
                    sleep_sec = min(max(10.0, reset_ts - now + 10.0), 300.0)
                    await asyncio.sleep(sleep_sec)
                    continue
                res = await self.quota_fallback.check_and_sync_quota(self._fetch_agy_usage_json)
                if res.get("switched_back"):
                    logger.info("Subscription quota restored; auto-switched back from Gemini API Key fallback.")
                    self.event_bus.publish(
                        event_type="quota.restored",
                        project="global",
                        chat_id=0,
                        turn_id="",
                        source="system",
                        payload=res.get("status", {}),
                    )
                    if self._on_quota_restored is not None:
                        try:
                            maybe_coro = self._on_quota_restored(res)
                            if asyncio.iscoroutine(maybe_coro):
                                await maybe_coro
                        except Exception as cb_err:
                            logger.warning("on_quota_restored callback failed: %s", cb_err)
                await asyncio.sleep(60.0 if self.quota_fallback.state.active_fallback else 300.0)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Quota monitor loop error: %s", e)
                await asyncio.sleep(120.0)

    def set_quota_fetcher(self, fetcher: Optional[Callable[[Optional[str]], Any]]) -> None:
        """Register an optional async callback returning quota_5h/quota_5d for a model."""
        self._quota_fetcher = fetcher

    async def _on_live_turn_event(self, event: Dict[str, Any]) -> None:
        """Keep server-side live_turn snapshots updated from EventBus events."""
        self._update_live_turn_from_event(event)

    def _update_live_turn_from_event(self, event: Dict[str, Any]) -> None:
        """Update or clear in-flight turn snapshot for a project from an EventBus envelope."""
        ev_id = str(event.get("event_id") or "")
        if ev_id:
            if ev_id in self._seen_live_event_ids:
                return
            self._seen_live_event_ids.append(ev_id)
            if len(self._seen_live_event_ids) > 256:
                del self._seen_live_event_ids[:-128]

        ev_type = str(event.get("type") or "")
        proj = str(event.get("project") or "default").strip() or "default"
        turn_id = str(event.get("turn_id") or "")
        if turn_id and turn_id in self._closed_turn_ids and ev_type not in ("turn.done", "turn.error", "turn.cancelled"):
            return

        payload = event.get("payload") or {}
        now = float(event.get("timestamp") or time.time())

        if ev_type == "turn.start":
            self._live_turns[proj] = {
                "turn_id": turn_id,
                "project": proj,
                "source": str(event.get("source") or "web"),
                "phase": "🧠 Thinking...",
                "started_at": now,
                "tool_map": {},
                "tool_seq": 0,
                "tools": [],
                "text": "",
            }
        elif ev_type == "turn.tool":
            entry = self._live_turns.setdefault(
                proj,
                {
                    "turn_id": turn_id,
                    "project": proj,
                    "source": str(event.get("source") or "web"),
                    "phase": "⚙️ Running tools...",
                    "started_at": now,
                    "tool_map": {},
                    "tool_seq": 0,
                    "tools": [],
                    "text": "",
                },
            )
            entry["phase"] = "⚙️ Running tools..."
            step_idx = payload.get("step_index")
            if step_idx is not None:
                step_key = str(step_idx)
            else:
                entry["tool_seq"] = int(entry.get("tool_seq") or 0) + 1
                step_key = f"s_{entry['tool_seq']}"
            summary = str(payload.get("summary") or payload.get("tool_name") or "tool")
            tool_map = entry["tool_map"]
            tool_map[step_key] = summary
            entry["tools"] = list(tool_map.values())[-30:]
        elif ev_type == "turn.delta":
            entry = self._live_turns.setdefault(
                proj,
                {
                    "turn_id": turn_id,
                    "project": proj,
                    "source": str(event.get("source") or "web"),
                    "phase": "✍️ Streaming...",
                    "started_at": now,
                    "tool_map": {},
                    "tool_seq": 0,
                    "tools": [],
                    "text": "",
                },
            )
            entry["phase"] = "✍️ Streaming..."
            entry["text"] = (str(entry.get("text") or "") + str(payload.get("text") or ""))[-8000:]
        elif ev_type in ("turn.done", "turn.error", "turn.cancelled"):
            if turn_id and turn_id not in self._closed_turn_ids:
                self._closed_turn_ids.append(turn_id)
                if len(self._closed_turn_ids) > 256:
                    del self._closed_turn_ids[:-128]
            self._live_turns.pop(proj, None)

    def set_active_project_context(self, project: str, context: Dict[str, Any]) -> None:
        """Track the active turn's server-side IPC correlation context for a project."""
        clean_proj = (project or "").strip()
        if clean_proj:
            self._active_project_contexts[clean_proj] = dict(context)

    def get_active_project_context(self, project: str) -> Optional[Dict[str, Any]]:
        """Return the active turn's IPC context for a project, if any."""
        clean_proj = (project or "").strip()
        ctx = self._active_project_contexts.get(clean_proj)
        return dict(ctx) if ctx else None

    def clear_active_project_context(self, project: str, trace_id: Optional[str] = None) -> None:
        """Clear a project's active IPC context (only if trace_id matches when supplied)."""
        clean_proj = (project or "").strip()
        if not clean_proj:
            return
        if trace_id is not None:
            cur = self._active_project_contexts.get(clean_proj)
            if cur and cur.get("trace_id") != trace_id:
                return
        self._active_project_contexts.pop(clean_proj, None)

    def _get_project_idle_event(self, pkey: str) -> asyncio.Event:
        ev = self._project_idle_events.get(pkey)
        if ev is None:
            ev = asyncio.Event()
            ev.set()
            self._project_idle_events[pkey] = ev
        return ev

    def _resolve_ipc_chat_id(self, target_project: str, explicit_chat_id: Optional[int] = None) -> int:
        """Resolve the Telegram chat_id owning target_project for IPC session routing."""
        if explicit_chat_id:
            return int(explicit_chat_id)
        cp_proj = self.control_plane.get_project(target_project)
        if cp_proj and int(cp_proj.get("chat_id") or 0):
            return int(cp_proj["chat_id"])
        default_cid = self.resolve_default_chat_id()
        if default_cid:
            return int(default_cid)
        sessions = getattr(self.session_manager, "sessions", None)
        if isinstance(sessions, dict) and sessions:
            return int(next(iter(sessions.keys())))
        return 0

    def _prune_ipc_jobs(self, max_completed: int = 200) -> None:
        completed = [
            (jid, float(job.get("finished_at") or job.get("created_at") or 0.0))
            for jid, job in self._ipc_jobs.items()
            if job.get("status") != "running"
        ]
        if len(completed) <= max_completed:
            return
        completed.sort(key=lambda item: item[1])
        for jid, _ in completed[:-max_completed]:
            self._ipc_jobs.pop(jid, None)
            self._ipc_job_events.pop(jid, None)
            self._ipc_job_tasks.pop(jid, None)

    def _ipc_result_to_dict(self, res: IPCResult) -> Dict[str, Any]:
        return {
            "target_project": res.target_project,
            "source_project": res.source_project,
            "status": res.status,
            "response_content": res.response_content,
            "duration_seconds": round(float(res.duration_seconds), 2),
            "error_message": res.error_message,
            "tools_executed": list(res.tools_executed),
            "trace_id": res.trace_id,
            "span_id": res.span_id,
            "hop_count": res.hop_count,
            "blocked_reason": res.blocked_reason,
        }

    def _preflight_ipc_check(
        self,
        source_project: str,
        target_project: str,
        message: str,
        chat_id: Optional[int] = None,
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        visited_projects: Optional[Tuple[str, ...]] = None,
        hop_count: Optional[int] = None,
        rate_checked: bool = False,
    ) -> Tuple[Optional[Tuple[str, str]], Dict[str, Any]]:
        """Validate target registration, control status, cycle/hop guardrails, and rate limits."""
        src = (source_project or "").strip()
        tgt = (target_project or "").strip()
        ctx = self.get_active_project_context(src) or {}

        eff_trace_id = (trace_id or "").strip() or str(ctx.get("trace_id") or "") or generate_trace_id()
        eff_parent_span = parent_span_id or ctx.get("span_id") or None
        eff_chat_id = self._resolve_ipc_chat_id(tgt, explicit_chat_id=chat_id or ctx.get("chat_id") or None)

        if visited_projects is not None:
            base_visited = tuple(p for p in visited_projects if p)
        elif ctx.get("visited"):
            base_visited = tuple(p for p in ctx["visited"] if p)
        else:
            base_visited = (src,) if src else ()
        if src and src not in base_visited:
            base_visited = base_visited + (src,)

        ctx_hop = int(ctx.get("hop") or 0)
        eff_hop = max(int(hop_count) if hop_count else 1, ctx_hop + 1 if ctx_hop else 1, len(base_visited))
        max_hops = int(getattr(self.config, "ipc_max_hops", DEFAULT_MAX_HOPS))
        meta = {
            "source_project": src,
            "target_project": tgt,
            "chat_id": eff_chat_id,
            "trace_id": eff_trace_id,
            "parent_span_id": eff_parent_span,
            "visited_projects": base_visited,
            "hop_count": eff_hop,
            "caller": str(ctx.get("caller") or ""),
            "target_path": "",
            "target_perm": getattr(self.config, "default_permission_preset", "auto"),
        }

        if not tgt:
            return ("INVALID_TARGET", "Target project name cannot be empty."), meta
        if not (message or "").strip():
            return ("EMPTY_MESSAGE", "IPC message body cannot be empty."), meta

        # Direct reverse-reply guard: give a clear Request-Reply directive error
        if meta["caller"] and tgt == meta["caller"]:
            return (
                "CYCLE_DETECTED",
                (
                    f"Reverse IPC blocked: '{src}' is currently answering a direct request from '{tgt}'. "
                    f"Simply respond in plain text — your reply is automatically returned to '{tgt}'."
                ),
            ), meta

        call_obj = IPCCall(
            target_project=tgt,
            content=message,
            source_project=src,
            hop_count=eff_hop,
            trace_id=eff_trace_id,
            visited_projects=base_visited,
        )
        violation = validate_ipc_call(call_obj, max_hops=max_hops, visited_projects=base_visited)
        if violation:
            return violation, meta

        # Resolve target project path & control status
        cp_proj = self.control_plane.get_project(tgt)
        sess = self.session_manager.get_session(eff_chat_id) if eff_chat_id else None
        sess_proj = (sess.projects or {}).get(tgt) if sess else None
        if not cp_proj and not sess_proj:
            avail_names = sorted(
                set((sess.projects or {}).keys() if sess else ())
                | {p["name"] for p in self.control_plane.list_projects()}
            )
            avail = ", ".join(avail_names) or "none"
            return (
                "UNREGISTERED_PROJECT",
                f"Target project '{tgt}' is not registered. Available projects: {avail}",
            ), meta

        if cp_proj and cp_proj.get("status") in ("paused", "stopped"):
            status_str = str(cp_proj["status"])
            return (
                f"PROJECT_{status_str.upper()}",
                f"Target project '{tgt}' is currently {status_str} and cannot accept IPC requests.",
            ), meta

        target_path = (
            (sess_proj or {}).get("path")
            or (cp_proj or {}).get("path")
            or getattr(self.config, "agy_working_dir", "")
            or os.getcwd()
        )
        meta["target_path"] = target_path
        if sess is not None:
            meta["target_perm"] = sess.get_permission_preset(
                project_name=tgt,
                default=getattr(self.config, "default_permission_preset", "auto"),
            )

        if not rate_checked:
            rl_violation = self.ipc_rate_limiter.check_and_record(src, tgt, trace_id=eff_trace_id)
            if rl_violation:
                return rl_violation, meta

        return None, meta

    async def dispatch_project_message(
        self,
        source_project: str,
        target_project: str,
        message: str,
        chat_id: Optional[int] = None,
        mode: str = "session",
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        visited_projects: Optional[Tuple[str, ...]] = None,
        hop_count: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        busy_wait_seconds: Optional[float] = None,
        rate_checked: bool = False,
        on_tool: Optional[Callable[[str, List[str], float], Any]] = None,
    ) -> IPCResult:
        """Dispatch a cross-project request into target's active session (default) or ephemeral worker."""
        eff_mode = (mode or "session").strip().lower()
        if eff_mode not in ("session", "ephemeral"):
            eff_mode = "session"

        violation, meta = self._preflight_ipc_check(
            source_project=source_project,
            target_project=target_project,
            message=message,
            chat_id=chat_id,
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            visited_projects=visited_projects,
            hop_count=hop_count,
            rate_checked=rate_checked,
        )
        src = meta["source_project"]
        tgt = meta["target_project"]
        eff_trace_id = meta["trace_id"]
        eff_parent_span = meta["parent_span_id"]
        eff_hop = int(meta["hop_count"])
        eff_chat_id = int(meta["chat_id"])
        target_perm = str(meta["target_perm"])
        child_span_id = generate_span_id()
        trace_path = Path(getattr(self.config, "traces_file", "runtime/traces.jsonl"))

        if violation:
            code, err_msg = violation
            logger.warning("IPC call blocked (%s) [trace=%s]: %s", code, eff_trace_id[:8], err_msg)
            log_ipc_event(src, tgt, "BLOCKED", f"{code}: {err_msg} | hop={eff_hop}", trace_id=eff_trace_id)
            self.control_plane.record_event(
                event_type="ipc",
                source_project=src,
                target=tgt,
                level="warning",
                title=f"IPC Blocked ({code})",
                summary=err_msg[:180],
                delivered=False,
                blocked_reason=code,
                metadata={"trace_id": eff_trace_id, "hop": eff_hop, "mode": eff_mode},
            )
            log_trace_span(
                trace_id=eff_trace_id,
                span_id=child_span_id,
                parent_span_id=eff_parent_span,
                operation="ipc_call",
                status=code,
                duration_ms=0.0,
                source_project=src,
                target_project=tgt,
                hop=eff_hop,
                permission_preset=target_perm,
                error=err_msg,
                metadata={"mode": eff_mode},
                trace_file=trace_path,
            )
            return IPCResult(
                target_project=tgt,
                source_project=src,
                status="ERROR",
                response_content="",
                error_message=err_msg,
                trace_id=eff_trace_id,
                span_id=child_span_id,
                hop_count=eff_hop,
                blocked_reason=code,
            )

        target_path = meta["target_path"]
        base_visited = tuple(meta["visited_projects"])
        next_visited = base_visited + (tgt,)
        eff_timeout = float(
            timeout_seconds
            if timeout_seconds is not None
            else getattr(self.config, "ipc_timeout_seconds", getattr(self.config, "agy_timeout_seconds", 300))
        )
        eff_busy_wait = float(
            busy_wait_seconds
            if busy_wait_seconds is not None
            else getattr(self.config, "ipc_busy_wait_seconds", 120)
        )

        log_ipc_event(
            src,
            tgt,
            "DISPATCH",
            f"Mode: {eff_mode} | Task: {message[:100]} | hop={eff_hop}",
            trace_id=eff_trace_id,
        )
        self.control_plane.record_event(
            event_type="ipc",
            source_project=src,
            target=tgt,
            level="info",
            title=f"IPC Dispatch ({eff_mode}, hop={eff_hop})",
            summary=message[:180],
            delivered=True,
            metadata={"trace_id": eff_trace_id, "hop": eff_hop, "mode": eff_mode},
        )

        start_ts = time.time()
        tools_log: List[str] = []
        reply_text = ""
        is_error = False
        error_reason = ""
        blocked_code = ""

        async def _notify_tool(summary: str) -> None:
            if not on_tool:
                return
            try:
                maybe_coro = on_tool(summary, list(tools_log), time.time() - start_ts)
                if asyncio.iscoroutine(maybe_coro):
                    await maybe_coro
            except Exception:
                pass

        try:
            if eff_mode == "session":
                envelope_prompt = format_incoming_envelope(
                    source=src,
                    target=tgt,
                    body=message,
                    hop_count=eff_hop,
                    trace_id=eff_trace_id,
                    visited_projects=next_visited,
                    reply_mode="direct",
                )

                async def _consume_session_turn() -> None:
                    nonlocal reply_text, is_error, error_reason, blocked_code
                    async for ev in self.run_streaming_turn(
                        chat_id=eff_chat_id,
                        project=tgt,
                        prompt=envelope_prompt,
                        source=f"ipc:{src}",
                        switch_active=False,
                        handle_ipc=True,
                        skip_voice=True,
                        trace_id=eff_trace_id,
                        visited_projects=next_visited,
                        ipc_hop=eff_hop,
                        ipc_caller=src,
                        busy_wait_seconds=eff_busy_wait,
                        display_prompt=message,
                    ):
                        ev_type = ev.get("type")
                        if ev_type == "tool":
                            sum_txt = str(ev.get("summary") or "").strip()
                            if sum_txt:
                                if tools_log and tools_log[-1].endswith("..."):
                                    tools_log[-1] = sum_txt
                                else:
                                    tools_log.append(sum_txt)
                                await _notify_tool(sum_txt)
                        elif ev_type == "error":
                            is_error = True
                            error_reason = str(ev.get("error") or "Target session error")
                        elif ev_type == "done":
                            reply_text = str(ev.get("text") or "").strip()

                await asyncio.wait_for(_consume_session_turn(), timeout=eff_timeout)
            else:
                envelope_prompt = format_incoming_envelope(
                    source=src,
                    target=tgt,
                    body=message,
                    hop_count=eff_hop,
                    trace_id=eff_trace_id,
                    visited_projects=next_visited,
                    reply_mode="direct",
                )
                session = self.session_manager.get_session(eff_chat_id)
                eff_model = session.model or getattr(self.config, "default_model", None) or None
                eff_effort = session.effort or getattr(self.config, "default_effort", None) or None
                bridge = self.get_or_create_bridge(eff_chat_id, target_path, None, project=tgt)

                async def _consume_ephemeral() -> None:
                    nonlocal reply_text, is_error, error_reason
                    async for event in bridge.run_ephemeral_worker(
                        prompt=envelope_prompt,
                        working_dir=target_path,
                        conversation_id=None,
                        model=eff_model,
                        effort=eff_effort,
                        timeout_seconds=int(eff_timeout),
                        permission_preset=target_perm,
                    ):
                        if event.type == "init" and event.conversation_id:
                            if tgt in session.projects:
                                session.projects[tgt]["last_ipc_conversation_id"] = event.conversation_id
                                self.session_manager.save()
                            log_ipc_event(tgt, src, "INIT", f"Ephemeral conv_id={event.conversation_id}", trace_id=eff_trace_id)
                        elif event.type == "tool":
                            raw_sum = format_tool_summary(
                                tool_name=event.tool_name or "",
                                state=event.tool_state or "ACTIVE",
                                tool_info=event.tool_info or {},
                                duration_seconds=event.duration_seconds,
                            )
                            plain_sum = html_to_plain(raw_sum)
                            if plain_sum:
                                if tools_log and tools_log[-1].endswith("..."):
                                    tools_log[-1] = plain_sum
                                else:
                                    tools_log.append(plain_sum)
                                await _notify_tool(plain_sum)
                        elif event.type in ("text", "text_delta"):
                            reply_text += (event.text_delta or getattr(event, "content", "") or "")
                        elif event.type in ("result", "done"):
                            if event.response:
                                reply_text = event.response
                            if event.status and event.status.upper() in ("ERROR", "FAILED", "FAILURE"):
                                is_error = True
                                error_reason = event.response or "Worker failure"
                            break
                        elif event.type == "error":
                            is_error = True
                            error_reason = event.response or "Worker error encountered"
                            break

                await asyncio.wait_for(_consume_ephemeral(), timeout=eff_timeout)
                reply_text, _ = extract_agy_voice_block(reply_text)
                reply_text, _ = extract_agy_action_blocks(reply_text)
                reply_text, _ = extract_ipc_calls(reply_text, default_source=tgt, default_trace_id=eff_trace_id)
                reply_text = reply_text.strip()
        except asyncio.TimeoutError:
            is_error = True
            blocked_code = "IPC_TIMEOUT"
            error_reason = f"IPC request to '{tgt}' timed out after {eff_timeout:.0f}s."
        except RuntimeError as e:
            is_error = True
            msg_str = str(e)
            if msg_str.startswith("TARGET_BUSY:"):
                blocked_code = "TARGET_BUSY"
            error_reason = msg_str
        except Exception as e:
            is_error = True
            error_reason = str(e)
            logger.error("IPC dispatch error [%s -> %s]: %s", src, tgt, e, exc_info=True)

        dur = time.time() - start_ts
        log_ipc_event(
            tgt,
            src,
            "COMPLETE" if not is_error else "FAILED",
            f"Status: {'SUCCESS' if not is_error else 'ERROR'} | Mode: {eff_mode} | Duration: {dur:.2f}s | Summary: {(error_reason if is_error else reply_text)[:120]}",
            trace_id=eff_trace_id,
        )
        self.control_plane.record_event(
            event_type="ipc",
            source_project=tgt,
            target=src,
            level="error" if is_error else "info",
            title=f"IPC {'FAILED' if is_error else 'COMPLETE'} ({dur:.1f}s)",
            summary=(error_reason if is_error else reply_text)[:180],
            delivered=not is_error,
            blocked_reason=blocked_code,
            metadata={"trace_id": eff_trace_id, "hop": eff_hop, "mode": eff_mode},
        )
        log_trace_span(
            trace_id=eff_trace_id,
            span_id=child_span_id,
            parent_span_id=eff_parent_span,
            operation="ipc_call",
            status=blocked_code or ("ERROR" if is_error else "SUCCESS"),
            duration_ms=round(dur * 1000.0, 1),
            source_project=src,
            target_project=tgt,
            hop=eff_hop,
            permission_preset=target_perm,
            error=error_reason if is_error else "",
            metadata={"mode": eff_mode},
            trace_file=trace_path,
        )
        return IPCResult(
            target_project=tgt,
            source_project=src,
            status="ERROR" if is_error else "SUCCESS",
            response_content=reply_text,
            duration_seconds=dur,
            error_message=error_reason if is_error else "",
            tools_executed=tools_log,
            trace_id=eff_trace_id,
            span_id=child_span_id,
            hop_count=eff_hop,
            blocked_reason=blocked_code,
        )

    def start_ipc_job(
        self,
        source_project: str,
        target_project: str,
        message: str,
        chat_id: Optional[int] = None,
        mode: str = "session",
        trace_id: Optional[str] = None,
        parent_span_id: Optional[str] = None,
        visited_projects: Optional[Tuple[str, ...]] = None,
        hop_count: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
        busy_wait_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Validate guardrails upfront and launch an asynchronous cross-project IPC job."""
        eff_mode = (mode or "session").strip().lower()
        if eff_mode not in ("session", "ephemeral"):
            eff_mode = "session"

        violation, meta = self._preflight_ipc_check(
            source_project=source_project,
            target_project=target_project,
            message=message,
            chat_id=chat_id,
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            visited_projects=visited_projects,
            hop_count=hop_count,
            rate_checked=False,
        )
        if violation:
            code, err_msg = violation
            log_ipc_event(
                meta["source_project"],
                meta["target_project"],
                "BLOCKED",
                f"{code}: {err_msg} | hop={meta['hop_count']}",
                trace_id=meta["trace_id"],
            )
            return {
                "ok": False,
                "blocked": True,
                "code": code,
                "error": err_msg,
            }

        job_id = uuid.uuid4().hex[:10]
        now = time.time()
        job: Dict[str, Any] = {
            "job_id": job_id,
            "source_project": meta["source_project"],
            "target_project": meta["target_project"],
            "mode": eff_mode,
            "message": message.strip()[:300],
            "status": "running",
            "trace_id": meta["trace_id"],
            "hop_count": int(meta["hop_count"]),
            "created_at": now,
            "finished_at": None,
            "result": None,
            "error": "",
            "blocked_reason": "",
        }
        ev = asyncio.Event()
        self._ipc_jobs[job_id] = job
        self._ipc_job_events[job_id] = ev
        self._prune_ipc_jobs()

        async def _runner() -> None:
            try:
                res = await self.dispatch_project_message(
                    source_project=meta["source_project"],
                    target_project=meta["target_project"],
                    message=message,
                    chat_id=int(meta["chat_id"]),
                    mode=eff_mode,
                    trace_id=meta["trace_id"],
                    parent_span_id=meta["parent_span_id"],
                    visited_projects=tuple(meta["visited_projects"]),
                    hop_count=int(meta["hop_count"]),
                    timeout_seconds=timeout_seconds,
                    busy_wait_seconds=busy_wait_seconds,
                    rate_checked=True,
                )
                job["result"] = self._ipc_result_to_dict(res)
                job["status"] = "completed" if res.status == "SUCCESS" else "error"
                job["error"] = res.error_message
                job["blocked_reason"] = res.blocked_reason
            except Exception as exc:
                job["status"] = "error"
                job["error"] = str(exc)
            finally:
                job["finished_at"] = time.time()
                ev.set()
                self._prune_ipc_jobs()

        self._ipc_job_tasks[job_id] = asyncio.create_task(_runner())
        return {"ok": True, "job": dict(job)}

    def get_ipc_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Return a snapshot dict of a single IPC job by job_id."""
        job = self._ipc_jobs.get((job_id or "").strip())
        return dict(job) if job else None

    def list_ipc_jobs(self, source_project: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent IPC jobs ordered newest-first, optionally filtered by source_project."""
        items = list(self._ipc_jobs.values())
        if source_project:
            src_clean = source_project.strip()
            items = [j for j in items if j.get("source_project") == src_clean or j.get("target_project") == src_clean]
        items.sort(key=lambda j: float(j.get("created_at") or 0.0), reverse=True)
        return [dict(j) for j in items[: max(1, int(limit))]]

    async def wait_ipc_jobs(
        self,
        job_ids: List[str],
        timeout_seconds: float = 300.0,
    ) -> Dict[str, Any]:
        """Await completion of one or more async IPC jobs concurrently up to timeout_seconds."""
        clean_ids = [str(j).strip() for j in job_ids if str(j).strip()]
        if not clean_ids:
            return {"ok": False, "error": "No job IDs provided.", "all_done": False, "jobs": []}

        missing = [jid for jid in clean_ids if jid not in self._ipc_jobs]
        if missing:
            return {
                "ok": False,
                "error": f"Unknown IPC job ID(s): {', '.join(missing)}",
                "all_done": False,
                "jobs": [self.get_ipc_job(jid) for jid in clean_ids if jid in self._ipc_jobs],
            }

        pending_waiters = []
        for jid in clean_ids:
            ev = self._ipc_job_events.get(jid)
            if ev is not None and not ev.is_set():
                pending_waiters.append(asyncio.create_task(ev.wait()))

        if pending_waiters:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*pending_waiters),
                    timeout=max(0.5, float(timeout_seconds)),
                )
            except asyncio.TimeoutError:
                for t in pending_waiters:
                    if not t.done():
                        t.cancel()
                await asyncio.gather(*pending_waiters, return_exceptions=True)

        jobs = [dict(self._ipc_jobs[jid]) for jid in clean_ids]
        all_done = all(j.get("status") != "running" for j in jobs)
        return {"ok": True, "all_done": all_done, "jobs": jobs}

    def get_live_turn(self, project: str = "") -> Optional[Dict[str, Any]]:
        """Return JSON-serializable live snapshot of an in-flight turn for project."""
        proj_clean = (project or "").strip()
        entry = None
        if proj_clean:
            entry = self._live_turns.get(proj_clean)
        elif len(self._live_turns) == 1:
            entry = next(iter(self._live_turns.values()))
        if not entry:
            return None
        started = float(entry.get("started_at") or time.time())
        tools_all = list(entry.get("tools") or [])
        return {
            "turn_id": entry.get("turn_id") or "",
            "project": entry.get("project") or proj_clean,
            "source": entry.get("source") or "web",
            "phase": entry.get("phase") or "🧠 Thinking...",
            "started_at": started,
            "elapsed_seconds": round(max(0.0, time.time() - started), 1),
            "tool_count": len(tools_all),
            "tools": tools_all[-20:],
            "text": entry.get("text") or "",
        }

    def get_telegram_sync_override(self, project: Optional[str]) -> str:
        """Return explicit per-project Telegram sync override, or '' if inheriting global."""
        proj = (project or "").strip()
        if not proj:
            return ""
        raw = _normalize_sync_mode(self.control_plane.get_setting(f"telegram_sync_web_turns:{proj}", ""))
        return raw if raw in VALID_TELEGRAM_SYNC_MODES else ""

    def get_telegram_sync_mode(self, project: Optional[str] = None) -> str:
        """Return effective Web-to-Telegram sync mode (per-project override -> global setting -> config)."""
        if project:
            override = self.get_telegram_sync_override(project)
            if override:
                return override
        stored = _normalize_sync_mode(self.control_plane.get_setting("telegram_sync_web_turns", ""))
        if stored in VALID_TELEGRAM_SYNC_MODES:
            return stored
        cfg_val = _normalize_sync_mode(str(getattr(self.config, "telegram_sync_web_turns", "summary") or "summary"))
        return cfg_val if cfg_val in VALID_TELEGRAM_SYNC_MODES else "summary"

    def is_privacy_mode(self, project: Optional[str] = None) -> bool:
        """Return True when Web-to-Telegram sync is in link_only Privacy Mode."""
        return self.get_telegram_sync_mode(project=project) == "link_only"

    def set_telegram_sync_mode(
        self,
        mode: str,
        project: Optional[str] = None,
        source: str = "web",
    ) -> str:
        """Validate, persist, and broadcast a global or per-project Web-to-Telegram sync mode change."""
        proj = (project or "").strip()
        raw_mode = (mode or "").strip().lower()
        if proj and raw_mode in ("", "default", "inherit", "clear", "none"):
            self.control_plane.set_setting(f"telegram_sync_web_turns:{proj}", "")
            eff = self.get_telegram_sync_mode(project=proj)
            self.event_bus.publish(
                event_type="settings.updated",
                project=proj,
                chat_id=self.resolve_default_chat_id(),
                source=source,
                payload={
                    "project": proj,
                    "telegram_sync_override": "",
                    "telegram_sync_mode": eff,
                    "privacy_mode": eff == "link_only",
                },
            )
            return eff

        norm = _normalize_sync_mode(mode)
        if norm not in VALID_TELEGRAM_SYNC_MODES:
            raise ValueError(
                f"Invalid sync mode '{mode}'. Expected one of: {', '.join(VALID_TELEGRAM_SYNC_MODES)}"
            )
        setting_key = f"telegram_sync_web_turns:{proj}" if proj else "telegram_sync_web_turns"
        self.control_plane.set_setting(setting_key, norm)
        self.event_bus.publish(
            event_type="settings.updated",
            project=proj,
            chat_id=self.resolve_default_chat_id(),
            source=source,
            payload={
                "project": proj,
                "telegram_sync_override": norm if proj else "",
                "telegram_sync_mode": norm,
                "privacy_mode": norm == "link_only",
            },
        )
        return norm

    @staticmethod
    def _project_key(chat_id: int, project: Optional[str]) -> str:
        """Build a canonical key scoping bridges, locks, and busy flags per (chat_id, project)."""
        clean_proj = (project or "").strip() or "default"
        return f"{int(chat_id)}:{clean_proj}"

    def get_chat_lock(self, chat_id: int) -> asyncio.Lock:
        """Return per-chat asyncio lock serializing busy checks and turn admission."""
        lock = self._chat_locks.get(chat_id)
        if lock is None:
            lock = asyncio.Lock()
            self._chat_locks[chat_id] = lock
        return lock

    def get_project_lock(self, chat_id: int, project: Optional[str]) -> asyncio.Lock:
        """Return per-(chat_id, project) asyncio lock allowing different projects to run in parallel."""
        pkey = self._project_key(chat_id, project)
        lock = self._project_locks.get(pkey)
        if lock is None:
            lock = asyncio.Lock()
            self._project_locks[pkey] = lock
        return lock

    def _chat_has_busy_projects(self, chat_id: int) -> bool:
        prefix = f"{int(chat_id)}:"
        return any(k.startswith(prefix) for k in self._busy_projects)

    def is_project_busy(self, chat_id: int, project: Optional[str] = None) -> bool:
        """Return True if the target project is currently running a turn."""
        session = self.session_manager.get_session(chat_id)
        target_proj = (project or "").strip() or session.active_project or "default"
        pkey = self._project_key(chat_id, target_proj)
        if pkey in self._busy_projects:
            return True
        if target_proj in self._live_turns:
            return True
        # Preserve compatibility for tests/callers that set session_manager.set_busy directly.
        if not self._chat_has_busy_projects(chat_id) and self.session_manager.is_busy(chat_id):
            return True
        return False

    def get_running_projects(self) -> List[str]:
        """Return sorted list of project names that currently have an active in-flight turn."""
        running: Set[str] = set(self._live_turns.keys())
        for pkey in self._busy_projects:
            _, _, pname = pkey.partition(":")
            if pname:
                running.add(pname)
        return sorted(running)

    def resolve_default_chat_id(self) -> int:
        if callable(self.default_chat_id_provider):
            cid = self.default_chat_id_provider()
            if cid:
                return int(cid)
        allowed = getattr(self.config, "allowed_chat_ids", set())
        if allowed:
            return int(sorted(allowed)[0])
        return 0

    def get_or_create_bridge(
        self,
        chat_id: int,
        working_dir: Optional[str],
        followup_prompt: Optional[str],
        project: Optional[str] = None,
    ) -> AgyBridge:
        """Return existing warm AgyBridge for (chat_id, project) or construct a new one."""
        clean_proj = (project or "").strip()
        if clean_proj:
            pkey = self._project_key(chat_id, clean_proj)
            bridge = self._project_bridges.get(pkey)
            if bridge is None:
                bridge = AgyBridge(
                    agy_bin=self.config.get_resolved_agy_bin(),
                    default_working_dir=working_dir,
                    timeout_seconds=self.config.agy_timeout_seconds,
                    system_prompt=self.config.system_prompt,
                    keep_alive=True,
                    followup_system_prompt=followup_prompt,
                )
                self._project_bridges[pkey] = bridge
            else:
                bridge.followup_system_prompt = followup_prompt
            self.active_bridges[chat_id] = bridge
            return bridge

        bridge = self.active_bridges.get(chat_id)
        if bridge is None:
            bridge = AgyBridge(
                agy_bin=self.config.get_resolved_agy_bin(),
                default_working_dir=working_dir,
                timeout_seconds=self.config.agy_timeout_seconds,
                system_prompt=self.config.system_prompt,
                keep_alive=True,
                followup_system_prompt=followup_prompt,
            )
            self.active_bridges[chat_id] = bridge
        else:
            bridge.followup_system_prompt = followup_prompt
        return bridge

    def write_turn_lock(self) -> None:
        try:
            self._runtime_dir.mkdir(parents=True, exist_ok=True)
            self._turn_lock_file.write_text(str(os.getpid()), encoding="utf-8")
        except Exception:
            pass

    def clear_turn_lock_if_idle(self, active_count: Optional[int] = None) -> None:
        cnt = self.active_prompt_count if active_count is None else active_count
        if cnt <= 0:
            try:
                self._turn_lock_file.unlink(missing_ok=True)
            except Exception:
                pass

    def record_user_message(
        self,
        project: str,
        text: str,
        source: str = "web",
        chat_id: int = 0,
        conversation_id: str = "",
        turn_id: str = "",
    ) -> Dict[str, Any]:
        """Persist user prompt to SQLite messages and broadcast message.user event."""
        msg = self.control_plane.record_message(
            project=project,
            role="user",
            content=text,
            source=source,
            chat_id=chat_id,
            conversation_id=conversation_id,
            turn_id=turn_id,
        )
        self.event_bus.publish(
            event_type="message.user",
            project=project,
            chat_id=chat_id,
            turn_id=turn_id,
            source=source,
            payload={
                "message_id": msg["id"],
                "text": msg["content"],
                "timestamp": msg["created_at"],
            },
        )
        return msg

    def record_assistant_message(
        self,
        project: str,
        content: str,
        source: str = "web",
        chat_id: int = 0,
        conversation_id: str = "",
        turn_id: str = "",
        raw_content: str = "",
        reports: Optional[List[Dict[str, Any]]] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        voice: Optional[Dict[str, Any]] = None,
        tools: Optional[List[str]] = None,
        meta: Optional[Dict[str, Any]] = None,
        duration_ms: float = 0.0,
        tokens: int = 0,
        status: str = "completed",
        user_prompt: str = "",
    ) -> Dict[str, Any]:
        """Persist assistant response to SQLite messages and broadcast turn.done event."""
        msg = self.control_plane.record_message(
            project=project,
            role="assistant",
            content=content,
            source=source,
            chat_id=chat_id,
            conversation_id=conversation_id,
            turn_id=turn_id,
            raw_content=raw_content,
            reports=reports,
            actions=actions,
            voice=voice,
            tools=tools,
            meta=meta,
            duration_ms=duration_ms,
            tokens=tokens,
            status=status,
        )
        self.event_bus.publish(
            event_type="turn.done",
            project=project,
            chat_id=chat_id,
            turn_id=turn_id,
            source=source,
            payload={
                "message_id": msg["id"],
                "text": msg["content"],
                "user_prompt": user_prompt,
                "reports": reports or [],
                "actions": actions or [],
                "voice": voice or {},
                "duration_seconds": round(float(duration_ms or 0.0) / 1000.0, 2),
                "tokens": int(tokens or 0),
                "meta": meta or {},
                "conversation_id": conversation_id,
            },
        )
        return msg

    async def steer_turn(
        self,
        chat_id: int,
        instruction: str,
        project: Optional[str] = None,
        source: str = "web",
    ) -> bool:
        """Inject mid-flight steering guidance into the running bridge for (chat_id, project)."""
        clean_inst = (instruction or "").strip()
        if not clean_inst:
            return False
        session = self.session_manager.get_session(chat_id)
        proj = (project or "").strip() or session.active_project or "default"
        pkey = self._project_key(chat_id, proj)
        bridge = self._project_bridges.get(pkey) or self.active_bridges.get(chat_id)
        if not bridge or not bridge.is_running():
            return False
        ok = await bridge.steer(clean_inst)
        if ok:
            proj_meta = session.projects.get(proj) or {}
            conv_id = proj_meta.get("conversation_id") or session.conversation_id or ""
            self.control_plane.record_message(
                project=proj,
                role="user",
                content=f"[Steer] {clean_inst}",
                source=source,
                chat_id=chat_id,
                conversation_id=conv_id,
            )
            self.event_bus.publish(
                event_type="turn.steer",
                project=proj,
                chat_id=chat_id,
                source=source,
                payload={"instruction": clean_inst},
            )
        return bool(ok)

    async def stop_turn(
        self,
        chat_id: int,
        project: Optional[str] = None,
        source: str = "web",
    ) -> bool:
        """Stop the active running bridge for (chat_id, project) and clear its busy state."""
        session = self.session_manager.get_session(chat_id)
        proj = (project or "").strip() or session.active_project or "default"
        pkey = self._project_key(chat_id, proj)
        bridge = self._project_bridges.get(pkey) or self.active_bridges.get(chat_id)
        if bridge:
            await bridge.stop()
        self._busy_projects.discard(pkey)
        self.session_manager.set_busy(chat_id, self._chat_has_busy_projects(chat_id))
        self.event_bus.publish(
            event_type="turn.cancelled",
            project=proj,
            chat_id=chat_id,
            source=source,
            payload={"reason": f"Stopped from {source}"},
        )
        return True

    def set_project_status(
        self,
        name: str,
        status: str,
        source: str = "system",
    ) -> Optional[Dict[str, Any]]:
        """Update project lifecycle status, disable schedules on stop, and broadcast update."""
        updated = self.control_plane.set_project_status(name, status)
        if updated is None:
            return None
        if str(status).strip().lower() == "stopped":
            self.scheduler.set_project_tasks_enabled(name, enabled=False)
        self.event_bus.publish(
            event_type="project.updated",
            project=updated["name"],
            chat_id=int(updated.get("chat_id") or 0),
            source=source,
            payload={"status": updated["status"]},
        )
        return updated

    def set_project_role(
        self,
        name: str,
        role: str,
        source: str = "system",
    ) -> Optional[Dict[str, Any]]:
        """Update project role description and broadcast project.updated."""
        updated = self.control_plane.set_project_role(name, role)
        if updated is None:
            return None
        self.event_bus.publish(
            event_type="project.updated",
            project=updated["name"],
            chat_id=int(updated.get("chat_id") or 0),
            source=source,
            payload={"role": updated["role"]},
        )
        return updated

    def init_project_rule(
        self,
        name: str,
        fallback_cli_path: Optional[str] = None,
        source: str = "system",
    ) -> Tuple[Optional[Path], str]:
        """Install .agents/rules/agy-bus.md into a project workspace and broadcast update."""
        proj = self.control_plane.get_project(name)
        if proj is None:
            return None, f"Project '{name}' not found in Control Plane."
        ppath = Path(proj["path"])
        if not ppath.is_dir():
            return None, f"Directory missing: {ppath}"
        cli_fallback = fallback_cli_path or str((Path(__file__).resolve().parent.parent / "agy-bus").resolve())
        ptype = str(proj.get("project_type") or "project")
        rule_path = install_project_bus_rule(
            proj["name"],
            ppath,
            fallback_cli_path=cli_fallback,
            project_type=ptype,
        )
        self.control_plane.mark_rule_installed(proj["name"], True)
        self.event_bus.publish(
            event_type="project.updated",
            project=proj["name"],
            chat_id=int(proj.get("chat_id") or 0),
            source=source,
            payload={"rule_installed": True, "rule_path": str(rule_path), "project_type": ptype},
        )
        return rule_path, ""

    def set_project_type(
        self,
        name: str,
        project_type: str,
        source: str = "web",
    ) -> Optional[Dict[str, Any]]:
        """Switch a project between 'project' and 'bot' and refresh its managed rule file."""
        updated = self.control_plane.set_project_type(name, project_type)
        if updated is None:
            return None
        ppath = Path(updated["path"])
        if ppath.is_dir():
            cli_fallback = str((Path(__file__).resolve().parent.parent / "agy-bus").resolve())
            install_project_bus_rule(
                updated["name"],
                ppath,
                fallback_cli_path=cli_fallback,
                project_type=updated["project_type"],
            )
            self.control_plane.mark_rule_installed(updated["name"], True)
            updated = self.control_plane.get_project(updated["name"]) or updated
        self.event_bus.publish(
            event_type="project.updated",
            project=updated["name"],
            chat_id=int(updated.get("chat_id") or 0),
            source=source,
            payload={"project_type": updated["project_type"]},
        )
        return updated

    def sync_all_project_rules(self, source: str = "web") -> Dict[str, Any]:
        """Re-render .agents/rules/agy-bus.md for every valid project/bot from templates/."""
        cli_fallback = str((Path(__file__).resolve().parent.parent / "agy-bus").resolve())
        updated_list: List[Dict[str, str]] = []
        skipped_list: List[Dict[str, str]] = []
        for proj in self.control_plane.list_projects():
            pname = str(proj.get("name") or "")
            raw_path = str(proj.get("path") or "").strip()
            ptype = str(proj.get("project_type") or "project")
            if pname == "default":
                skipped_list.append({"name": pname, "reason": "alias"})
                continue
            if not raw_path or "<" in raw_path or ">" in raw_path:
                skipped_list.append({"name": pname, "reason": "invalid_path"})
                continue
            ppath = Path(raw_path).expanduser()
            if not ppath.is_dir():
                skipped_list.append({"name": pname, "reason": "missing_dir"})
                continue
            rule_path = install_project_bus_rule(
                pname,
                ppath,
                fallback_cli_path=cli_fallback,
                project_type=ptype,
            )
            self.control_plane.mark_rule_installed(pname, True)
            updated_list.append({"name": pname, "project_type": ptype, "rule_path": str(rule_path)})
        self.event_bus.publish(
            event_type="project.updated",
            project="",
            chat_id=self.resolve_default_chat_id(),
            source=source,
            payload={"action": "sync_rules", "updated_count": len(updated_list)},
        )
        return {"updated": updated_list, "skipped": skipped_list}

    def open_project(
        self,
        chat_id: int,
        name: str,
        source: str = "system",
    ) -> Tuple[bool, str]:
        """Switch active project for chat_id cleanly (allowed even while other projects run)."""
        session = self.session_manager.get_session(chat_id)
        if name not in session.projects:
            proj = self.control_plane.get_project(name)
            if proj is None:
                return False, f"Project '{name}' not found"
            self.session_manager.create_project(chat_id, name, proj["path"])
        else:
            self.session_manager.open_project(chat_id, name)
        self.event_bus.publish(
            event_type="project.updated",
            project=name,
            chat_id=chat_id,
            source=source,
            payload={"active_project": name},
        )
        return True, ""

    def set_model(
        self,
        chat_id: int,
        model: Optional[str],
        project: Optional[str] = None,
        source: str = "web",
    ) -> Optional[str]:
        """Set or clear model override (global when project is None, or per-project)."""
        clean = (model or "").strip()
        if clean.lower() in ("", "default", "inherit", "auto", "clear", "none"):
            clean_val: Optional[str] = None
        else:
            clean_val = clean
        clean_proj = (project or "").strip() or None
        self.session_manager.set_model(chat_id, clean_val, project_name=clean_proj)
        sess = self.session_manager.get_session(chat_id)
        self.event_bus.publish(
            event_type="session.updated",
            project=clean_proj or sess.active_project or "",
            chat_id=chat_id,
            source=source,
            payload={"model": clean_val or "default", "project": clean_proj or ""},
        )
        return clean_val

    def set_effort(
        self,
        chat_id: int,
        effort: Optional[str],
        project: Optional[str] = None,
        source: str = "web",
    ) -> Optional[str]:
        """Validate and set effort override (low | medium | high | default/inherit)."""
        clean = (effort or "").strip().lower()
        clean_proj = (project or "").strip() or None
        if clean in ("", "default", "inherit", "clear", "none"):
            self.session_manager.set_effort(chat_id, None, project_name=clean_proj)
            val: Optional[str] = None
        elif clean in ("low", "medium", "high"):
            self.session_manager.set_effort(chat_id, clean, project_name=clean_proj)
            val = clean
        else:
            raise ValueError(f"Invalid effort '{effort}'. Expected low, medium, high, or default.")
        sess = self.session_manager.get_session(chat_id)
        self.event_bus.publish(
            event_type="session.updated",
            project=clean_proj or sess.active_project or "",
            chat_id=chat_id,
            source=source,
            payload={"effort": val or "default", "project": clean_proj or ""},
        )
        return val

    def set_permission_preset(
        self,
        chat_id: int,
        preset: str,
        project: Optional[str] = None,
        source: str = "web",
    ) -> str:
        """Validate and set permission preset (auto | turbo | ask) for active or named project."""
        clean = (preset or "").strip().lower()
        if clean not in ("auto", "turbo", "ask"):
            raise ValueError(f"Invalid permission preset '{preset}'. Expected auto, turbo, or ask.")
        self.session_manager.set_permission_preset(chat_id, clean, project_name=project)
        sess = self.session_manager.get_session(chat_id)
        target_proj = project or sess.active_project or ""
        self.event_bus.publish(
            event_type="session.updated",
            project=target_proj,
            chat_id=chat_id,
            source=source,
            payload={"permission_preset": clean},
        )
        return clean

    def set_busy_mode(self, chat_id: int, mode: str, source: str = "web") -> str:
        """Validate and set busy-input policy (steer | queue)."""
        clean = (mode or "").strip().lower()
        if clean not in ("steer", "queue"):
            raise ValueError(f"Invalid busy mode '{mode}'. Expected steer or queue.")
        self.session_manager.set_busy_mode(chat_id, clean)
        sess = self.session_manager.get_session(chat_id)
        self.event_bus.publish(
            event_type="session.updated",
            project=sess.active_project or "",
            chat_id=chat_id,
            source=source,
            payload={"busy_mode": clean},
        )
        return clean

    async def reset_conversation(
        self,
        chat_id: int,
        source: str = "web",
        project: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Reset conversation_id and active stats for target (or active) project safely."""
        session = self.session_manager.get_session(chat_id)
        active_proj = (project or "").strip() or session.active_project or "default"
        if self.is_project_busy(chat_id, active_proj):
            return False, "A turn is currently running"
        pkey = self._project_key(chat_id, active_proj)
        bridge = self._project_bridges.get(pkey) or self.active_bridges.get(chat_id)
        if bridge and bridge.is_running():
            await bridge.stop()
        try:
            self.session_manager.reset_conversation(chat_id, project_name=active_proj)
        except ValueError as exc:
            return False, str(exc)
        self.event_bus.publish(
            event_type="session.updated",
            project=active_proj,
            chat_id=chat_id,
            source=source,
            payload={"reset": True},
        )
        return True, ""

    def create_project(
        self,
        chat_id: int,
        name: str,
        path: str,
        init_rule: bool = False,
        create_dir: bool = False,
        project_type: str = "project",
        source: str = "web",
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """Register a new project, optionally creating its workspace directory."""
        clean_name = (name or "").strip()
        if not clean_name:
            return None, "Project name cannot be empty"
        raw_path = (path or "").strip()
        if not raw_path:
            return None, "Project directory path cannot be empty"
        resolved = Path(raw_path).expanduser().resolve()
        if not resolved.is_dir():
            if resolved.exists():
                return None, f"Path exists and is not a directory: {resolved}"
            if create_dir:
                try:
                    resolved.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    return None, f"Failed to create directory {resolved}: {exc}"
            else:
                return None, f"Directory does not exist: {resolved}"

        try:
            self.session_manager.create_project(chat_id, clean_name, str(resolved))
        except ValueError as exc:
            return None, str(exc)

        proj = self.control_plane.register_project(
            name=clean_name,
            path=str(resolved),
            chat_id=chat_id,
            max_schedules=int(getattr(self.config, "bus_max_schedules_per_project", 5)),
            min_interval_seconds=int(getattr(self.config, "bus_min_schedule_interval", 300)),
            rate_limit_per_hour=int(getattr(self.config, "bus_rate_limit_per_hour", 20)),
            project_type=project_type,
        )
        if init_rule:
            self.init_project_rule(clean_name, source=source)
            proj = self.control_plane.get_project(clean_name) or proj

        self.event_bus.publish(
            event_type="project.updated",
            project=clean_name,
            chat_id=chat_id,
            source=source,
            payload={"action": "create", "name": clean_name},
        )
        return proj, ""

    async def delete_project(
        self,
        chat_id: int,
        name: str,
        source: str = "web",
    ) -> Tuple[bool, str]:
        """Delete a project from SessionManager and ControlPlaneDB safely."""
        clean_name = (name or "").strip()
        if not clean_name:
            return False, "Project name cannot be empty"
        if self.is_project_busy(chat_id, clean_name):
            return False, "A turn is currently running"
        sess = self.session_manager.get_session(chat_id)
        in_session = clean_name in sess.projects
        in_cp = self.control_plane.get_project(clean_name) is not None
        if not in_session and not in_cp:
            return False, f"Project '{clean_name}' not found"
        if sess.active_project == clean_name or self._project_key(chat_id, clean_name) in self._project_bridges:
            pkey = self._project_key(chat_id, clean_name)
            bridge = self._project_bridges.pop(pkey, None) or self.active_bridges.get(chat_id)
            if bridge and bridge.is_running():
                await bridge.stop()
        if in_session:
            self.session_manager.delete_project(chat_id, clean_name)
        self.scheduler.set_project_tasks_enabled(clean_name, enabled=False)
        self.control_plane.delete_project(clean_name)
        self.event_bus.publish(
            event_type="project.updated",
            project=clean_name,
            chat_id=chat_id,
            source=source,
            payload={"action": "delete", "name": clean_name},
        )
        return True, ""

    async def rename_project(
        self,
        chat_id: int,
        old_name: str,
        new_name: str,
        *,
        rename_dir: bool = False,
        new_dir_name: Optional[str] = None,
        source: str = "web",
        allow_while_busy: bool = False,
    ) -> Tuple[Optional[Dict[str, Any]], str]:
        """Rename a project/bot in ControlPlane, SessionManager, Scheduler, and optionally its folder."""
        src = (old_name or "").strip()
        dst = (new_name or "").strip()
        if not src or not dst:
            return None, "Project name cannot be empty"
        if any(sep in dst for sep in ("/", "\\")) or dst in (".", "..") or ".." in dst:
            return None, f"Invalid project name '{dst}'"

        sess = self.session_manager.get_session(chat_id)
        cp_proj = self.control_plane.get_project(src)
        in_session = src in sess.projects
        if cp_proj is None and not in_session:
            return None, f"Project '{src}' not found"

        if not allow_while_busy and self.is_project_busy(chat_id, src):
            return None, "A turn is currently running"

        if dst != src and (self.control_plane.get_project(dst) is not None or dst in sess.projects):
            return None, f"Project '{dst}' already exists"

        old_path_str = str((cp_proj or {}).get("path") or (sess.projects.get(src) or {}).get("path") or "")
        final_path_str = old_path_str

        target_folder = (new_dir_name or "").strip()
        if not target_folder and rename_dir:
            target_folder = dst

        if target_folder:
            if any(sep in target_folder for sep in ("/", "\\")) or target_folder in (".", "..") or ".." in target_folder:
                return None, f"Invalid folder name '{target_folder}'"
            if not old_path_str:
                return None, f"Project '{src}' has no workspace path to rename"
            old_path_obj = Path(old_path_str).expanduser().resolve()
            new_path_obj = old_path_obj.parent / target_folder
            if new_path_obj != old_path_obj:
                if not old_path_obj.exists():
                    return None, f"Directory does not exist: {old_path_obj}"
                if new_path_obj.exists():
                    return None, f"Target directory already exists: {new_path_obj}"
                try:
                    old_path_obj.rename(new_path_obj)
                except OSError as exc:
                    return None, f"Failed to rename directory: {exc}"
                final_path_str = str(new_path_obj)
            else:
                final_path_str = str(old_path_obj)

        dir_changed = bool(
            final_path_str
            and old_path_str
            and Path(final_path_str).expanduser().resolve() != Path(old_path_str).expanduser().resolve()
        )

        # Update all chat sessions referencing src (usually single primary chat)
        for cid in list(self.session_manager._sessions.keys()):
            s_obj = self.session_manager.get_session(cid)
            if src in s_obj.projects:
                self.session_manager.rename_project(
                    cid,
                    src,
                    dst,
                    new_path=final_path_str or None,
                    reset_conversation=dir_changed,
                )

        self.scheduler.rename_project(src, dst)
        try:
            updated_proj = self.control_plane.rename_project(src, dst, new_path=final_path_str or None)
        except ValueError as exc:
            return None, str(exc)

        if dst != src:
            old_pkey = self._project_key(chat_id, src)
            new_pkey = self._project_key(chat_id, dst)
            if old_pkey in self._busy_projects:
                self._busy_projects.discard(old_pkey)
                self._busy_projects.add(new_pkey)
            bridge = self._project_bridges.pop(old_pkey, None)
            if bridge is not None:
                if dir_changed and not self.is_project_busy(chat_id, dst):
                    await bridge.stop()
                self._project_bridges[new_pkey] = bridge
            live_turn = self._live_turns.pop(src, None)
            if live_turn is not None:
                live_turn["project"] = dst
                self._live_turns[dst] = live_turn
        elif dir_changed:
            pkey = self._project_key(chat_id, dst)
            bridge = self._project_bridges.get(pkey)
            if bridge is not None and not self.is_project_busy(chat_id, dst):
                await bridge.stop()

        if self.is_project_busy(chat_id, dst) and (dst != src or dir_changed):
            self._renamed_projects[(chat_id, src)] = (dst, dir_changed)

        if updated_proj and updated_proj.get("rule_installed"):
            try:
                self.init_project_rule(dst, source=source)
                updated_proj = self.control_plane.get_project(dst) or updated_proj
            except Exception:
                pass

        self.event_bus.publish(
            event_type="project.updated",
            project=dst,
            chat_id=chat_id,
            source=source,
            payload={
                "action": "rename",
                "old_name": src,
                "name": dst,
                "path": final_path_str,
                "session_reset": dir_changed,
            },
        )
        return updated_proj, ""

    def get_session_usage(self, chat_id: int) -> Dict[str, Any]:
        """Return active-project and cumulative session usage + effective knobs."""
        sess = self.session_manager.get_session(chat_id)
        active_proj = sess.active_project
        stats = self.session_manager.get_active_stats(chat_id)
        total_turns = 0
        total_tokens = 0
        for pdata in (sess.projects or {}).values():
            ps = pdata.get("stats") or {}
            total_turns += int(ps.get("total_turns") or 0)
            total_tokens += int(ps.get("total_tokens") or 0)
        return {
            "active_project": active_proj,
            "model": sess.model or getattr(self.config, "default_model", "") or "default",
            "effort": sess.effort or getattr(self.config, "default_effort", "") or "default",
            "permission_preset": sess.get_permission_preset(
                project_name=active_proj,
                default=getattr(self.config, "default_permission_preset", "auto"),
            ),
            "busy_mode": getattr(sess, "busy_mode", "steer"),
            "turns": int(stats.get("total_turns") or 0),
            "tokens": int(stats.get("total_tokens") or 0),
            "thinking_tokens": int(stats.get("thinking_tokens") or 0),
            "duration_seconds": round(float(stats.get("total_duration_seconds") or 0.0), 1),
            "all_projects_turns": total_turns,
            "all_projects_tokens": total_tokens,
        }

    def add_schedule(
        self,
        chat_id: int,
        project: str,
        schedule: str,
        prompt: str,
        kind: str = "cron",
        mode: str = "ephemeral",
        source: str = "system",
    ) -> ScheduledTask:
        """Create a scheduled task and broadcast schedule.updated."""
        task = self.scheduler.add_task(
            chat_id=chat_id,
            project=project,
            schedule=schedule,
            prompt=prompt,
            kind=kind,
            mode=mode,
        )
        self.event_bus.publish(
            event_type="schedule.updated",
            project=task.project,
            chat_id=chat_id,
            source=source,
            payload={"action": "add", "task": task.to_dict()},
        )
        return task

    def toggle_schedule(
        self,
        task_id: str,
        chat_id: Optional[int] = None,
        source: str = "system",
    ) -> Optional[ScheduledTask]:
        """Toggle enabled state of a scheduled task and broadcast schedule.updated."""
        task = self.scheduler.get_task(task_id, chat_id=chat_id)
        if task is None:
            return None
        updated = self.scheduler.set_enabled(task_id, enabled=not task.enabled, chat_id=chat_id)
        if updated:
            self.event_bus.publish(
                event_type="schedule.updated",
                project=updated.project,
                chat_id=updated.chat_id,
                source=source,
                payload={"action": "toggle", "task": updated.to_dict()},
            )
        return updated

    def delete_schedule(
        self,
        task_id: str,
        chat_id: Optional[int] = None,
        source: str = "system",
    ) -> bool:
        """Delete a scheduled task and broadcast schedule.updated."""
        task = self.scheduler.get_task(task_id, chat_id=chat_id)
        if task is None:
            return False
        removed = self.scheduler.remove_task(task_id, chat_id=chat_id)
        if removed:
            self.event_bus.publish(
                event_type="schedule.updated",
                project=task.project,
                chat_id=task.chat_id,
                source=source,
                payload={"action": "delete", "task_id": task_id},
            )
        return True

    async def run_streaming_turn(
        self,
        chat_id: int,
        project: str,
        prompt: str,
        source: str = "web",
        switch_active: bool = True,
        handle_ipc: bool = True,
        skip_voice: bool = False,
        trace_id: Optional[str] = None,
        visited_projects: Optional[Tuple[str, ...]] = None,
        ipc_hop: int = 0,
        ipc_caller: str = "",
        busy_wait_seconds: float = 0.0,
        display_prompt: Optional[str] = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        """Execute a shared streaming turn, persisting messages and broadcasting to EventBus."""
        session = self.session_manager.get_session(chat_id)
        target_proj = (project or "").strip() or session.active_project or "default"
        pkey = self._project_key(chat_id, target_proj)
        deadline = time.time() + max(0.0, float(busy_wait_seconds or 0.0))

        while True:
            async with self.get_project_lock(chat_id, target_proj):
                session = self.session_manager.get_session(chat_id)
                if not self.is_project_busy(chat_id, target_proj):
                    if target_proj not in session.projects:
                        cp_proj = self.control_plane.get_project(target_proj)
                        target_path = (cp_proj or {}).get("path") or self.config.agy_working_dir or os.getcwd()
                        if switch_active:
                            self.session_manager.create_project(chat_id, target_proj, target_path)
                        else:
                            session.projects[target_proj] = {
                                "path": target_path,
                                "conversation_id": None,
                                "stats": {"total_turns": 0, "total_tokens": 0, "thinking_tokens": 0, "total_duration_seconds": 0.0},
                            }
                            self.session_manager.save()
                    elif switch_active and session.active_project != target_proj:
                        self.session_manager.open_project(chat_id, target_proj)

                    session = self.session_manager.get_session(chat_id)
                    self._busy_projects.add(pkey)
                    self._get_project_idle_event(pkey).clear()
                    self.session_manager.set_busy(chat_id, True)
                    self.active_prompt_count += 1
                    self.write_turn_lock()
                    break

                if busy_wait_seconds <= 0.0:
                    raise RuntimeError(f"Project '{target_proj}' is currently busy. Use Steer or Stop first.")
                remaining = deadline - time.time()
                if remaining <= 0.0:
                    raise RuntimeError(
                        f"TARGET_BUSY: Project '{target_proj}' remained busy after {busy_wait_seconds:.0f}s."
                    )
                idle_ev = self._get_project_idle_event(pkey)

            try:
                await asyncio.wait_for(idle_ev.wait(), timeout=remaining)
            except asyncio.TimeoutError:
                raise RuntimeError(
                    f"TARGET_BUSY: Project '{target_proj}' remained busy after {busy_wait_seconds:.0f}s."
                )

        turn_trace_id = trace_id or generate_trace_id()
        turn_span_id = generate_span_id()
        current_visited = tuple(p for p in (visited_projects or ()) if p)
        if target_proj not in current_visited:
            current_visited = current_visited + (target_proj,)
        self.set_active_project_context(
            target_proj,
            {
                "trace_id": turn_trace_id,
                "span_id": turn_span_id,
                "visited": current_visited,
                "hop": int(ipc_hop or 0),
                "caller": ipc_caller,
                "chat_id": chat_id,
            },
        )
        start_ts = time.time()
        proj_meta = (session.projects or {}).get(target_proj) or {}
        proj_conv_id = proj_meta.get("conversation_id") or None
        effective_model = session.get_model(project_name=target_proj, default=self.config.default_model) or None
        effective_effort = session.get_effort(project_name=target_proj, default=self.config.default_effort) or None
        effective_perm = session.get_permission_preset(
            project_name=target_proj,
            default=getattr(self.config, "default_permission_preset", "auto"),
        )
        effective_dir = proj_meta.get("path") or self.config.agy_working_dir or None
        followup_prompt = (
            COMPACT_TURN_REMINDER
            if (self.config.system_prompt and self.config.system_prompt.strip())
            else None
        )

        visible_user_text = display_prompt if display_prompt is not None else prompt
        self.record_user_message(
            project=target_proj,
            text=visible_user_text,
            source=source,
            chat_id=chat_id,
            conversation_id=proj_conv_id or "",
            turn_id=turn_trace_id,
        )
        ev_start = self.event_bus.publish(
            event_type="turn.start",
            project=target_proj,
            chat_id=chat_id,
            turn_id=turn_trace_id,
            source=source,
            payload={"model": effective_model or "default", "effort": effective_effort or ""},
        )
        self._update_live_turn_from_event(ev_start)
        yield {"type": "start", "project": target_proj, "model": effective_model or "default"}

        bridge = self.get_or_create_bridge(chat_id, effective_dir, followup_prompt, project=target_proj)
        final_text = ""
        dur_sec = 0.0
        usage_stats: Dict[str, Any] = {}
        tools_used: List[str] = []
        permission_denials: List[str] = []
        turn_status = "SUCCESS"
        turn_error = ""
        conv_id = proj_conv_id or ""

        if (
            self.quota_fallback.state.active_fallback
            and not self.quota_fallback.state.force_api_key
        ):
            r_ts = self.quota_fallback.state.reset_at_ts
            last_chk = float(self.quota_fallback.state.last_checked_ts or 0.0)
            now_ts = time.time()
            if (r_ts is None or now_ts >= r_ts) and (now_ts - last_chk >= 30.0):
                try:
                    q_res = await asyncio.wait_for(
                        self.quota_fallback.check_and_sync_quota(self._fetch_agy_usage_json),
                        timeout=8.0,
                    )
                    if q_res.get("switched_back"):
                        logger.info("Subscription quota restored before turn; auto-switched back to AGY.")
                        self.event_bus.publish(
                            event_type="quota.restored",
                            project="global",
                            chat_id=chat_id,
                            turn_id=turn_trace_id,
                            source="system",
                            payload=q_res.get("status", {}),
                        )
                        if self._on_quota_restored is not None:
                            try:
                                maybe_coro = self._on_quota_restored(q_res)
                                if asyncio.iscoroutine(maybe_coro):
                                    await maybe_coro
                            except Exception as cb_err:
                                logger.warning("on_quota_restored callback failed: %s", cb_err)
                except Exception as chk_err:
                    logger.debug("Pre-turn quota recovery check skipped: %s", chk_err)

        provider, run_model, fallback_settings, fallback_env = self.quota_fallback.get_execution_overrides(
            effective_model
        )

        try:
            net_info = await asyncio.to_thread(
                resolve_gateway_network_info,
                self.control_plane,
                str(getattr(self.config, "web_ui_public_host", "") or ""),
                str(getattr(self.config, "web_ui_bind", "") or ""),
            )
            turn_extra_env = {
                "AGY_HOST_MODE": str(net_info.get("mode") or "lan"),
                "AGY_PUBLIC_HOST": str(net_info.get("host") or ""),
            }
            if fallback_env:
                turn_extra_env.update(fallback_env)

            for attempt in range(2):
                if attempt > 0:
                    final_text = ""
                    tools_used.clear()
                    permission_denials.clear()
                    turn_status = "SUCCESS"
                    turn_error = ""

                quota_retry_needed = False
                async for event in bridge.run_streaming(
                    prompt=prompt,
                    conversation_id=proj_conv_id,
                    working_dir=effective_dir,
                    model=run_model,
                    effort=effective_effort,
                    permission_preset=effective_perm,
                    extra_env=turn_extra_env,
                    extra_settings=fallback_settings,
                ):
                    if event.type == "init":
                        if event.conversation_id:
                            conv_id = event.conversation_id
                            self.session_manager.set_conversation_id(chat_id, conv_id, project_name=target_proj)
                        self.event_bus.publish(
                            event_type="turn.init",
                            project=target_proj,
                            chat_id=chat_id,
                            turn_id=turn_trace_id,
                            source=source,
                            payload={"conversation_id": event.conversation_id},
                        )
                        yield {"type": "init", "conversation_id": event.conversation_id}

                    elif event.type == "tool":
                        step_payload = event.payload if isinstance(event.payload, dict) else {}
                        err_detail = str(
                            step_payload.get("error")
                            or step_payload.get("message")
                            or step_payload.get("content")
                            or ""
                        ).strip()
                        if not err_detail and isinstance(event.tool_info, dict):
                            err_detail = str(
                                event.tool_info.get("error") or event.tool_info.get("message") or ""
                            ).strip()
                        low_err = err_detail.lower()
                        if "permission check failed" in low_err or "denied permission" in low_err:
                            permission_denials.append(err_detail)
                        raw_summary = format_tool_summary(
                            event.tool_name or "tool",
                            event.tool_state or "ACTIVE",
                            event.tool_info or {},
                            duration_seconds=event.duration_seconds,
                        )
                        plain_sum = html_to_plain(raw_summary)
                        if plain_sum and event.tool_state in ("DONE", "ERROR"):
                            tools_used.append(plain_sum)
                        tool_payload = {
                            "step_index": event.step_index,
                            "tool_name": event.tool_name,
                            "state": event.tool_state,
                            "duration_seconds": event.duration_seconds,
                            "summary": plain_sum,
                        }
                        ev_tool = self.event_bus.publish(
                            event_type="turn.tool",
                            project=target_proj,
                            chat_id=chat_id,
                            turn_id=turn_trace_id,
                            source=source,
                            payload=tool_payload,
                        )
                        self._update_live_turn_from_event(ev_tool)
                        yield {"type": "tool", **tool_payload}

                    elif event.type in ("checkpoint", "step_update"):
                        yield {"type": "status", "text": "Thinking..."}

                    elif event.type == "text_delta":
                        final_text += event.text_delta
                        ev_delta = self.event_bus.publish(
                            event_type="turn.delta",
                            project=target_proj,
                            chat_id=chat_id,
                            turn_id=turn_trace_id,
                            source=source,
                            payload={"text": event.text_delta},
                        )
                        self._update_live_turn_from_event(ev_delta)
                        yield {"type": "text_delta", "text": event.text_delta}

                    elif event.type == "result":
                        if event.response:
                            final_text = event.response
                        if event.conversation_id:
                            conv_id = event.conversation_id
                            self.session_manager.set_conversation_id(chat_id, conv_id, project_name=target_proj)
                        dur_sec = float(event.duration_seconds or 0.0)
                        usage_stats = event.usage or {}
                        if event.status == "ERROR":
                            err_msg = event.response or "Execution failed"
                            if (
                                attempt == 0
                                and provider == "agy"
                                and self.quota_fallback.state.enabled
                                and self.quota_fallback.has_api_key()
                                and is_quota_exhausted_error(err_msg)
                            ):
                                self.quota_fallback.activate_fallback(reason=err_msg[:200])
                                await self.quota_fallback.check_and_sync_quota(self._fetch_agy_usage_json)
                                provider, run_model, fallback_settings, fallback_env = (
                                    self.quota_fallback.get_execution_overrides(effective_model)
                                )
                                if fallback_env:
                                    turn_extra_env.update(fallback_env)
                                quota_retry_needed = True
                                yield {
                                    "type": "status",
                                    "text": "⚡ 订阅额度已耗尽，已自动切换至 Gemini API Key 模式重试...",
                                }
                                break
                            turn_status = "ERROR"
                            turn_error = err_msg
                            self.event_bus.publish(
                                event_type="turn.error",
                                project=target_proj,
                                chat_id=chat_id,
                                turn_id=turn_trace_id,
                                source=source,
                                payload={"error": turn_error},
                            )
                            yield {"type": "error", "error": turn_error}
                        break

                    elif event.type == "error":
                        err_msg = event.response or "Bridge error"
                        if (
                            attempt == 0
                            and provider == "agy"
                            and self.quota_fallback.state.enabled
                            and self.quota_fallback.has_api_key()
                            and is_quota_exhausted_error(err_msg)
                        ):
                            self.quota_fallback.activate_fallback(reason=err_msg[:200])
                            await self.quota_fallback.check_and_sync_quota(self._fetch_agy_usage_json)
                            provider, run_model, fallback_settings, fallback_env = (
                                self.quota_fallback.get_execution_overrides(effective_model)
                            )
                            if fallback_env:
                                turn_extra_env.update(fallback_env)
                            quota_retry_needed = True
                            yield {
                                "type": "status",
                                "text": "⚡ 订阅额度已耗尽，已自动切换至 Gemini API Key 模式重试...",
                            }
                            break
                        turn_status = "ERROR"
                        turn_error = err_msg
                        low_turn_err = turn_error.lower()
                        if "permission check failed" in low_turn_err or "denied permission" in low_turn_err:
                            permission_denials.append(turn_error)
                        self.event_bus.publish(
                            event_type="turn.error",
                            project=target_proj,
                            chat_id=chat_id,
                            turn_id=turn_trace_id,
                            source=source,
                            payload={"error": turn_error},
                        )
                        yield {"type": "error", "error": turn_error}
                        break

                if not quota_retry_needed:
                    break

            # Convert agy CLI's cumulative conversation usage into an exact per-turn delta
            raw_conv_total = int(usage_stats.get("total_tokens") or 0)
            raw_conv_thinking = int(usage_stats.get("thinking_tokens") or 0)
            prev_raw_usage = self.session_manager.get_last_raw_usage(chat_id, project_name=target_proj)
            turn_usage = compute_usage_delta(usage_stats, prev_raw_usage, conv_id or proj_conv_id or "")
            if raw_conv_total > 0 and (conv_id or proj_conv_id):
                self.session_manager.set_last_raw_usage(
                    chat_id,
                    conv_id or proj_conv_id or "",
                    usage_stats,
                    project_name=target_proj,
                )

            if provider == "gemini" and turn_status == "SUCCESS":
                self.quota_fallback.record_api_usage(run_model or "", turn_usage)

            parsed = extract_turn_protocols(final_text, default_source=target_proj, trace_id=turn_trace_id)
            clean_reply = parsed["clean_text"]
            actions_dicts = [{"label": a.label, "action": a.action} for a in parsed["action_items"]]
            voice_dict = (
                {}
                if skip_voice
                else (
                    {"text": parsed["voice_block"].text, "lang": parsed["voice_block"].lang}
                    if parsed["voice_block"]
                    else {}
                )
            )

            # Unified [AGY_IPC] execution across Web UI and shared turns
            ipc_calls = parsed.get("ipc_calls") or []
            if handle_ipc and ipc_calls:
                ipc_results: List[IPCResult] = []
                return_envelopes: List[str] = []
                for ic in ipc_calls:
                    yield {"type": "status", "text": f"📨 Delegating to {ic.target_project}..."}
                    ires = await self.dispatch_project_message(
                        source_project=target_proj,
                        target_project=ic.target_project,
                        message=ic.content,
                        chat_id=chat_id,
                        mode=ic.mode or "session",
                        trace_id=turn_trace_id,
                        parent_span_id=turn_span_id,
                        visited_projects=current_visited,
                        hop_count=max(int(ic.hop_count or 1), int(ipc_hop or 0) + 1),
                    )
                    ipc_results.append(ires)
                    env_body = (
                        ires.response_content
                        if ires.status == "SUCCESS"
                        else f"Error ({ires.blocked_reason or 'FAILED'}): {ires.error_message}"
                    )
                    return_envelopes.append(
                        format_return_envelope(
                            source=ires.target_project,
                            target=target_proj,
                            body=env_body,
                            status=ires.status,
                            trace_id=turn_trace_id,
                        )
                    )

                combined_return = "\n\n".join(return_envelopes).strip()
                if combined_return:
                    followup_text = ""
                    try:
                        async for f_ev in bridge.run_streaming(
                            prompt=combined_return,
                            conversation_id=conv_id or proj_conv_id,
                            working_dir=effective_dir,
                            model=run_model,
                            effort=effective_effort,
                            permission_preset=effective_perm,
                            extra_env=turn_extra_env,
                            extra_settings=fallback_settings,
                        ):
                            if f_ev.type == "tool":
                                f_sum = html_to_plain(
                                    format_tool_summary(
                                        f_ev.tool_name or "tool",
                                        f_ev.tool_state or "ACTIVE",
                                        f_ev.tool_info or {},
                                        duration_seconds=f_ev.duration_seconds,
                                    )
                                )
                                if f_sum and f_ev.tool_state in ("DONE", "ERROR"):
                                    tools_used.append(f_sum)
                                yield {
                                    "type": "tool",
                                    "step_index": f_ev.step_index,
                                    "tool_name": f_ev.tool_name,
                                    "state": f_ev.tool_state,
                                    "duration_seconds": f_ev.duration_seconds,
                                    "summary": f_sum,
                                }
                            elif f_ev.type == "text_delta":
                                followup_text += f_ev.text_delta
                                yield {"type": "text_delta", "text": f_ev.text_delta}
                            elif f_ev.type in ("result", "done"):
                                if f_ev.response:
                                    followup_text = f_ev.response
                                if getattr(f_ev, "duration_seconds", None):
                                    dur_sec += float(f_ev.duration_seconds)
                                break
                    except Exception as fe:
                        logger.warning("IPC followup turn failed for %s: %s", target_proj, fe)

                    if followup_text:
                        f_parsed = extract_turn_protocols(followup_text, default_source=target_proj, trace_id=turn_trace_id)
                        clean_reply = f_parsed["clean_text"]
                        if f_parsed["action_items"]:
                            actions_dicts = [{"label": a.label, "action": a.action} for a in f_parsed["action_items"]]
                        if not skip_voice and f_parsed["voice_block"]:
                            voice_dict = {"text": f_parsed["voice_block"].text, "lang": f_parsed["voice_block"].lang}
                    elif ipc_results:
                        fallback_blocks = []
                        for r in ipc_results:
                            if r.status == "SUCCESS" and r.response_content:
                                fallback_blocks.append(f"**📬 [{r.target_project}] Result:**\n{r.response_content}")
                            elif r.status == "ERROR":
                                fallback_blocks.append(f"**⚠️ [{r.target_project}] Failed:**\n{r.error_message}")
                        if fallback_blocks:
                            joined = "\n\n".join(fallback_blocks)
                            clean_reply = f"{clean_reply}\n\n{joined}".strip() if clean_reply else joined

            if skip_voice:
                voice_dict = {}

            renamed_mid_turn = self._renamed_projects.pop((chat_id, target_proj), None)
            if renamed_mid_turn is not None:
                new_target_proj, dir_changed_mid_turn = renamed_mid_turn
                target_proj = new_target_proj
                pkey = self._project_key(chat_id, target_proj)
                if dir_changed_mid_turn:
                    try:
                        self.session_manager.set_conversation_id(chat_id, None, project_name=target_proj)
                    except Exception:
                        pass

            turn_tokens = int(turn_usage.get("total_tokens") or 0)
            turn_thinking = int(turn_usage.get("thinking_tokens") or 0)
            self.session_manager.record_turn_stats(
                chat_id=chat_id,
                turn_tokens=turn_tokens,
                turn_thinking=turn_thinking,
                turn_duration=dur_sec,
                session_total_tokens=raw_conv_total if raw_conv_total > 0 else None,
                session_total_thinking=raw_conv_thinking if raw_conv_thinking > 0 else None,
                project_name=target_proj,
            )
            active_stats = self.session_manager.get_active_stats(chat_id, project_name=target_proj)
            reply_meta: Dict[str, Any] = {
                "model": run_model or effective_model or "default",
                "provider": provider,
                "effort": effective_effort or "default",
                "permission_preset": effective_perm,
                "tokens": turn_tokens,
                "conv_tokens": raw_conv_total if raw_conv_total > 0 else int(active_stats.get("total_tokens") or 0),
            }
            if self._quota_fetcher is not None and not skip_voice:
                try:
                    q_summary = await asyncio.wait_for(self._quota_fetcher(effective_model), timeout=4.0)
                    if isinstance(q_summary, dict):
                        if q_summary.get("quota_5h") is not None:
                            reply_meta["quota_5h"] = q_summary["quota_5h"]
                        if q_summary.get("quota_5d") is not None:
                            reply_meta["quota_5d"] = q_summary["quota_5d"]
                except Exception as qe:
                    logger.debug("Quota fetch for reply meta skipped: %s", qe)

            assistant_msg_id: Optional[int] = None
            persisted_reply = clean_reply
            if permission_denials:
                actions_dicts.append({
                    "label": "⚡ Switch to Turbo & Retry",
                    "action": f"__AGY_RETRY_TURBO__:{target_proj}",
                })
                if not persisted_reply:
                    first_err = permission_denials[0].splitlines()[0][:240]
                    persisted_reply = (
                        f"⚠️ Permission denied in `{effective_perm}` mode:\n"
                        f"> {first_err}\n\n"
                        f"Tap **⚡ Switch to Turbo & Retry** below to authorize and re-run."
                    )
            if not persisted_reply:
                if turn_error:
                    persisted_reply = f"⚠️ {turn_error}"
                elif turn_status != "CANCELLED":
                    persisted_reply = (
                        f"⚠️ Agent finished with no output (permissions: `{effective_perm}`). "
                        f"If commands were blocked, switch Permissions to `turbo` in Settings."
                    )
            if persisted_reply:
                rec = self.record_assistant_message(
                    project=target_proj,
                    content=persisted_reply,
                    source=source,
                    chat_id=chat_id,
                    conversation_id=conv_id,
                    turn_id=turn_trace_id,
                    raw_content=final_text,
                    actions=actions_dicts,
                    voice=voice_dict,
                    tools=tools_used,
                    meta=reply_meta,
                    duration_ms=dur_sec * 1000.0,
                    tokens=turn_tokens,
                    status="error" if (turn_status == "ERROR" or not clean_reply) else "completed",
                    user_prompt=prompt,
                )
                assistant_msg_id = int(rec["id"])

            yield {
                "type": "done",
                "text": persisted_reply or final_text,
                "duration_seconds": dur_sec,
                "actions": actions_dicts,
                "message_id": assistant_msg_id,
                "voice": voice_dict,
                "meta": reply_meta,
            }

        except Exception as e:
            turn_status = "ERROR"
            turn_error = str(e)
            logger.error("GatewayCore run_streaming_turn error: %s", e, exc_info=True)
            self.event_bus.publish(
                event_type="turn.error",
                project=target_proj,
                chat_id=chat_id,
                turn_id=turn_trace_id,
                source=source,
                payload={"error": turn_error},
            )
            yield {"type": "error", "error": turn_error}
        finally:
            renamed_rem = self._renamed_projects.pop((chat_id, target_proj), None)
            if renamed_rem is not None:
                target_proj, _ = renamed_rem
                pkey = self._project_key(chat_id, target_proj)
            if turn_trace_id not in self._closed_turn_ids:
                self._closed_turn_ids.append(turn_trace_id)
                if len(self._closed_turn_ids) > 256:
                    del self._closed_turn_ids[:-128]
            self._live_turns.pop(target_proj, None)
            self.clear_active_project_context(target_proj, trace_id=turn_trace_id)
            self._busy_projects.discard(pkey)
            self._get_project_idle_event(pkey).set()
            self.session_manager.set_busy(chat_id, self._chat_has_busy_projects(chat_id))
            self.active_prompt_count = max(0, self.active_prompt_count - 1)
            self.clear_turn_lock_if_idle()
            if (
                self.active_prompt_count == 0
                and self._restart_flag_file.is_file()
                and callable(self._on_restart_requested)
            ):
                try:
                    self._restart_flag_file.unlink(missing_ok=True)
                except Exception:
                    pass
                restart_cb = self._on_restart_requested

                async def _delayed_restart() -> None:
                    try:
                        await asyncio.sleep(0.35)
                        restart_cb()
                    except Exception as exc:
                        logger.error("Deferred restart callback error: %s", exc)

                asyncio.create_task(_delayed_restart())
            log_trace_span(
                trace_id=turn_trace_id,
                span_id=turn_span_id,
                operation="agent_turn",
                status=turn_status,
                duration_ms=round((time.time() - start_ts) * 1000, 1),
                source_project=target_proj,
                model=effective_model or "",
                permission_preset=effective_perm,
                tokens=int(turn_usage.get("total_tokens") or 0),
                error=turn_error[:500] if turn_error else "",
                metadata={"source": source, "conversation_id": conv_id},
                trace_file=Path(getattr(self.config, "traces_file", "runtime/traces.jsonl")),
            )

    def start_background_turn(
        self,
        chat_id: int,
        project: str,
        prompt: str,
        source: str = "web",
    ) -> Tuple[asyncio.Queue[Optional[Dict[str, Any]]], asyncio.Task]:
        """Run a streaming turn in a detached background task feeding a bounded event queue."""
        ev_queue: asyncio.Queue[Optional[Dict[str, Any]]] = asyncio.Queue(maxsize=256)

        def _enqueue(item: Optional[Dict[str, Any]]) -> None:
            if ev_queue.full():
                try:
                    ev_queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                ev_queue.put_nowait(item)
            except asyncio.QueueFull:
                pass

        async def _driver() -> None:
            try:
                async for ev in self.run_streaming_turn(
                    chat_id=chat_id,
                    project=project,
                    prompt=prompt,
                    source=source,
                ):
                    _enqueue(ev)
            except RuntimeError as e:
                _enqueue({"type": "error", "error": str(e)})
            except Exception as e:
                logger.error("Background turn error for chat %s: %s", chat_id, e, exc_info=True)
                _enqueue({"type": "error", "error": str(e)})
            finally:
                _enqueue(None)
                if self._active_turn_tasks.get(chat_id) is asyncio.current_task():
                    self._active_turn_tasks.pop(chat_id, None)

        task = asyncio.create_task(_driver())
        self._active_turn_tasks[chat_id] = task
        return ev_queue, task
