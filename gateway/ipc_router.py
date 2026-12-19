"""gateway/ipc_router.py — Decentralized Cross-Project Communication Router & Protocol Engine.

Implements the AGY_IPC protocol:
- Extracts [AGY_IPC to="..."]...[END_AGY_IPC] blocks from Agent text.
- Wraps messages in [AGY_INCOMING from="..." to="..." ...] envelope headers.
- Formats Telegram pinned expandable accordion cards (<blockquote expandable>).
- Manages cross-project task dispatching, loop prevention, and return injection.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from gateway.message_formatter import markdown_to_telegram_html

DEFAULT_MAX_HOPS = 3
DEFAULT_MAX_CALLS_PER_TRACE = 12
DEFAULT_PAIR_LIMIT_PER_WINDOW = 4
DEFAULT_PAIR_WINDOW_SECONDS = 600
DEFAULT_GLOBAL_LIMIT_PER_HOUR = 30
DEFAULT_LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 MB rotation threshold


def _rotate_file_if_needed(path: Path, max_bytes: int = DEFAULT_LOG_MAX_BYTES) -> None:
    """Rotate a log/trace file to '<name>.1' when it reaches max_bytes."""
    try:
        if path.is_file() and path.stat().st_size >= max_bytes:
            backup = path.with_name(f"{path.name}.1")
            os.replace(path, backup)
    except Exception:
        pass


def generate_trace_id() -> str:
    """Generate a short correlation trace ID for turn and cross-project IPC spans."""
    return uuid.uuid4().hex[:16]


def generate_span_id() -> str:
    """Generate a span ID for an individual agent turn or IPC call."""
    return uuid.uuid4().hex[:12]


@dataclass
class IPCCall:
    """Represents an outbound cross-project call emitted by an Agent."""

    target_project: str
    content: str
    source_project: str = ""
    hop_count: int = 1
    raw_block: str = ""
    trace_id: str = ""
    visited_projects: Tuple[str, ...] = ()
    mode: str = ""  # "" | "session" | "ephemeral"


@dataclass
class IPCResult:
    """Represents the execution outcome of an IPC call from the target project."""

    target_project: str
    source_project: str
    status: str  # "SUCCESS" or "ERROR"
    response_content: str
    duration_seconds: float = 0.0
    error_message: str = ""
    tools_executed: List[str] = field(default_factory=list)
    trace_id: str = ""
    span_id: str = ""
    hop_count: int = 1
    blocked_reason: str = ""


def extract_ipc_calls(
    text: str,
    default_source: str = "",
    default_trace_id: str = "",
    default_visited: Optional[Iterable[str]] = None,
) -> Tuple[str, List[IPCCall]]:
    """
    Extract all [AGY_IPC to="..."]...[END_AGY_IPC] blocks from text.
    Returns (cleaned_text_without_ipc_blocks, list_of_ipc_calls).
    """
    if not text or "[AGY_IPC" not in text:
        return text, []

    pattern = re.compile(
        r'\[AGY_IPC\s+([^\]]+)\]\s*(.*?)\s*\[END_AGY_IPC\]',
        re.DOTALL | re.IGNORECASE,
    )

    calls: List[IPCCall] = []
    base_visited = tuple(default_visited) if default_visited else ()

    def repl(match: re.Match) -> str:
        attrs_str = match.group(1)
        to_m = re.search(r'(?:^|\s)to=["\']?([a-zA-Z0-9_\-\.]+)["\']?', attrs_str, re.IGNORECASE)
        if not to_m:
            return match.group(0)

        target = to_m.group(1).strip()
        hop_m = re.search(r'(?:^|\s)hop=["\']?(\d+)["\']?', attrs_str, re.IGNORECASE)
        hop_count = int(hop_m.group(1)) if hop_m else 1
        trace_m = re.search(r'(?:^|\s)trace_id=["\']?([a-zA-Z0-9_\-]+)["\']?', attrs_str, re.IGNORECASE)
        trace_val = trace_m.group(1).strip() if trace_m else default_trace_id
        path_m = re.search(r'(?:^|\s)path=["\']([^"\']+)["\']', attrs_str, re.IGNORECASE)
        visited = tuple(p.strip() for p in path_m.group(1).split("->") if p.strip()) if path_m else base_visited
        mode_m = re.search(r'(?:^|\s)mode=["\']?(session|ephemeral)["\']?', attrs_str, re.IGNORECASE)
        mode_val = mode_m.group(1).lower() if mode_m else ""
        body = match.group(2).strip()

        calls.append(
            IPCCall(
                target_project=target,
                content=body,
                source_project=default_source,
                hop_count=hop_count,
                raw_block=match.group(0),
                trace_id=trace_val,
                visited_projects=visited,
                mode=mode_val,
            )
        )
        return ""

    cleaned = pattern.sub(repl, text)
    # Clean up any leftover whitespace or empty newlines
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, calls


def validate_ipc_call(
    call: IPCCall,
    max_hops: int = DEFAULT_MAX_HOPS,
    visited_projects: Optional[Iterable[str]] = None,
) -> Optional[Tuple[str, str]]:
    """
    Validate an IPC call against cycle and max-hop guardrails.
    Returns (reason_code, message) if blocked, or None if permitted.
    """
    visited_list = [p for p in (visited_projects or call.visited_projects or ()) if p]
    if call.source_project and call.source_project not in visited_list:
        visited_list.insert(0, call.source_project)

    if call.source_project and call.target_project == call.source_project:
        return (
            "CYCLE_DETECTED",
            f"Self-delegation blocked: '{call.source_project}' cannot invoke itself.",
        )

    if call.target_project in visited_list:
        chain = " -> ".join(visited_list + [call.target_project])
        return (
            "CYCLE_DETECTED",
            f"IPC cycle detected: '{call.target_project}' already visited ({chain}).",
        )

    effective_hop = max(int(call.hop_count or 1), len(visited_list))
    if effective_hop > max_hops:
        return (
            "MAX_HOPS_EXCEEDED",
            f"IPC max hop limit exceeded (hop={effective_hop} > max_hops={max_hops}).",
        )

    return None


class IPCRateLimiter:
    """Sliding-window rate limiter preventing cross-project ping-pong and runaway loops.

    Tracks three independent guardrails:
    1. Per-trace total call cap (allows fan-out across many projects for a single user prompt).
    2. Unordered project-pair limit per sliding window (stops A <-> B ping-pong while allowing A -> B, A -> C, ...).
    3. Global hourly safety fuse across the whole gateway.
    """

    def __init__(
        self,
        max_calls_per_trace: int = DEFAULT_MAX_CALLS_PER_TRACE,
        pair_limit_per_window: int = DEFAULT_PAIR_LIMIT_PER_WINDOW,
        pair_window_seconds: int = DEFAULT_PAIR_WINDOW_SECONDS,
        global_limit_per_hour: int = DEFAULT_GLOBAL_LIMIT_PER_HOUR,
    ) -> None:
        self.max_calls_per_trace = max(1, int(max_calls_per_trace))
        self.pair_limit_per_window = max(1, int(pair_limit_per_window))
        self.pair_window_seconds = max(60, int(pair_window_seconds))
        self.global_limit_per_hour = max(1, int(global_limit_per_hour))
        self._pair_events: Dict[Tuple[str, str], List[float]] = {}
        self._global_events: List[float] = []
        self._trace_events: Dict[str, List[float]] = {}

    @staticmethod
    def _pair_key(source: str, target: str) -> Tuple[str, str]:
        a, b = sorted((str(source or "").strip(), str(target or "").strip()))
        return (a, b)

    def _prune(self, now: float) -> None:
        pair_cutoff = now - self.pair_window_seconds
        hour_cutoff = now - 3600.0

        self._global_events = [ts for ts in self._global_events if ts > hour_cutoff]

        empty_pairs: List[Tuple[str, str]] = []
        for pk, events in self._pair_events.items():
            kept = [ts for ts in events if ts > pair_cutoff]
            if kept:
                self._pair_events[pk] = kept
            else:
                empty_pairs.append(pk)
        for pk in empty_pairs:
            self._pair_events.pop(pk, None)

        empty_traces: List[str] = []
        for tid, events in self._trace_events.items():
            kept = [ts for ts in events if ts > hour_cutoff]
            if kept:
                self._trace_events[tid] = kept
            else:
                empty_traces.append(tid)
        for tid in empty_traces:
            self._trace_events.pop(tid, None)

    def check_and_record(
        self,
        source: str,
        target: str,
        trace_id: str = "",
        now: Optional[float] = None,
    ) -> Optional[Tuple[str, str]]:
        """Validate limits and record this IPC event if allowed.

        Returns (reason_code, message) when blocked, or None when permitted.
        """
        ts_now = time.time() if now is None else float(now)
        self._prune(ts_now)

        tid = str(trace_id or "").strip()
        if tid:
            t_events = self._trace_events.get(tid, [])
            if len(t_events) >= self.max_calls_per_trace:
                return (
                    "TRACE_LIMIT_EXCEEDED",
                    f"IPC trace call limit exceeded ({len(t_events)}/{self.max_calls_per_trace} calls for trace {tid[:8]}).",
                )

        pk = self._pair_key(source, target)
        p_events = self._pair_events.get(pk, [])
        if len(p_events) >= self.pair_limit_per_window:
            oldest = min(p_events)
            retry_after = max(1, int((oldest + self.pair_window_seconds) - ts_now))
            return (
                "RATE_LIMITED",
                (
                    f"IPC pair rate limit reached for {pk[0]} <-> {pk[1]} "
                    f"({len(p_events)}/{self.pair_limit_per_window} per {self.pair_window_seconds}s). "
                    f"Retry after ~{retry_after}s."
                ),
            )

        if len(self._global_events) >= self.global_limit_per_hour:
            oldest = min(self._global_events)
            retry_after = max(1, int((oldest + 3600.0) - ts_now))
            return (
                "GLOBAL_RATE_LIMITED",
                (
                    f"Global IPC hourly limit reached ({len(self._global_events)}/{self.global_limit_per_hour} per hour). "
                    f"Retry after ~{retry_after}s."
                ),
            )

        self._global_events.append(ts_now)
        self._pair_events.setdefault(pk, []).append(ts_now)
        if tid:
            self._trace_events.setdefault(tid, []).append(ts_now)
        return None

    def get_status(self, now: Optional[float] = None) -> Dict[str, Any]:
        """Return a snapshot of active IPC rate-limit counters and thresholds."""
        ts_now = time.time() if now is None else float(now)
        self._prune(ts_now)
        return {
            "global_last_hour": len(self._global_events),
            "global_limit_per_hour": self.global_limit_per_hour,
            "pair_window_seconds": self.pair_window_seconds,
            "pair_limit_per_window": self.pair_limit_per_window,
            "max_calls_per_trace": self.max_calls_per_trace,
            "pairs": {f"{a}<->{b}": len(events) for (a, b), events in sorted(self._pair_events.items())},
            "active_traces": len(self._trace_events),
        }


def format_incoming_envelope(
    source: str,
    target: str,
    body: str,
    time_str: Optional[str] = None,
    hop_count: int = 1,
    trace_id: Optional[str] = None,
    visited_projects: Optional[Iterable[str]] = None,
    reply_mode: str = "legacy",
) -> str:
    """Wrap task instructions in a standardized AGY_INCOMING metadata envelope."""
    if not time_str:
        time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())

    extra_attrs = ""
    if trace_id:
        extra_attrs += f' trace_id="{trace_id}"'
    if visited_projects:
        chain = "->".join(p for p in visited_projects if p)
        if chain:
            extra_attrs += f' path="{chain}"'

    if reply_mode == "direct":
        directive = (
            f'(System Directive: This is a direct cross-project request from [{source}] into your session. '
            f'Execute the requested task in your workspace and answer directly in plain text. '
            f'Your reply will be returned automatically to [{source}] — do NOT send a reverse agy-bus ask/dispatch '
            f'or [AGY_IPC] back to [{source}], and do NOT emit [AGY_VOICE].)'
        )
    else:
        directive = (
            f'(System Directive: This is an automated cross-project collaboration request from [{source}]. '
            f'Please execute the requested task in your workspace, and reply with [AGY_IPC to="{source}"]...[END_AGY_IPC].)'
        )

    envelope = (
        f'[AGY_INCOMING from="{source}" to="{target}" time="{time_str}" hop="{hop_count}"{extra_attrs}]\n'
        f"{body.strip()}\n"
        f"[END_AGY_INCOMING]\n\n"
        f"{directive}"
    )
    return envelope


def format_return_envelope(
    source: str,
    target: str,
    body: str,
    status: str = "SUCCESS",
    trace_id: Optional[str] = None,
) -> str:
    """Format return summary to be injected back into the calling Agent."""
    trace_attr = f' trace_id="{trace_id}"' if trace_id else ""
    return (
        f'[AGY_INCOMING from="{source}" to="{target}" status="{status}"{trace_attr}]\n'
        f"{body.strip()}\n"
        f"[END_AGY_INCOMING]"
    )


def format_pinned_accordion_card(
    target_project: str,
    source_project: str,
    task_preview: str,
    tools_log: List[str],
    status_text: str,
    is_done: bool = False,
    is_error: bool = False,
    duration_seconds: float = 0.0,
    final_reply: str = "",
    trace_id: str = "",
) -> str:
    """
    Format a native Telegram expandable accordion card (<blockquote expandable>).
    Designed for pinned message in-place streaming updates.
    """
    proj_esc = html.escape(target_project, quote=False)
    src_esc = html.escape(source_project, quote=False)

    if is_error:
        icon = "🔴"
        badge = f"<i>Failed ({duration_seconds:.1f}s)</i>"
    elif is_done:
        icon = "🟢"
        badge = f"<i>Completed ({duration_seconds:.1f}s)</i>"
    else:
        icon = "🟡"
        badge = f"<i>In Progress ({duration_seconds:.1f}s)</i>"

    header = f"📌 <b>[Background Task · {proj_esc}]</b> {icon} {badge}"

    # Body lines inside expandable block
    body_lines: List[str] = []

    # Task instruction
    short_task = task_preview.strip().replace("\n", " ")
    if len(short_task) > 120:
        short_task = short_task[:117] + "..."
    body_lines.append(f"<b>Task from {src_esc}:</b> {html.escape(short_task, quote=False)}")
    if trace_id:
        body_lines.append(f"🔎 <b>Trace:</b> <code>{html.escape(trace_id[:8], quote=False)}</code>")
    body_lines.append("———")

    # Recent tool logs (last 6 steps)
    if tools_log:
        recent = tools_log[-6:]
        for t in recent:
            body_lines.append(f"• {t.strip()}")
        body_lines.append("———")

    # Status or final reply
    if is_error:
        body_lines.append(f"❌ <b>Error:</b> {html.escape(status_text, quote=False)}")
    elif is_done and final_reply:
        clean_rep = final_reply.strip()
        if len(clean_rep) > 500:
            clean_rep = clean_rep[:497] + "..."
        rendered_rep = markdown_to_telegram_html(clean_rep)
        # Telegram forbids nested <blockquote> inside <blockquote expandable>
        rendered_rep = re.sub(r"</?blockquote(?:\s+expandable)?>", "", rendered_rep).strip()
        body_lines.append(f"<b>Result:</b>\n{rendered_rep}")
    else:
        body_lines.append(f"⏱ <i>{html.escape(status_text, quote=False)}</i>")

    inner_content = "\n".join(body_lines)
    return f"{header}\n\n<blockquote expandable>\n{inner_content}\n</blockquote>"


def log_ipc_event(
    source: str,
    target: str,
    event_type: str,
    details: str,
    log_file: Optional[Path] = None,
    trace_id: str = "",
    max_bytes: int = DEFAULT_LOG_MAX_BYTES,
) -> None:
    """Append a structured trace entry to runtime/ipc.log for auditing cross-project calls."""
    if log_file is None:
        log_file = Path("runtime/ipc.log")
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        _rotate_file_if_needed(log_file, max_bytes=max_bytes)
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
        trace_prefix = f"[trace={trace_id[:8]}] " if trace_id else ""
        entry = f"[{ts}] [{event_type.upper()}] [{source} -> {target}] {trace_prefix}{details.strip()}\n"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(entry)
    except Exception:
        pass


def log_trace_span(
    trace_id: str,
    span_id: str,
    operation: str,
    status: str,
    duration_ms: float,
    parent_span_id: Optional[str] = None,
    source_project: str = "",
    target_project: str = "",
    hop: int = 0,
    tokens: int = 0,
    model: str = "",
    permission_preset: str = "",
    error: str = "",
    metadata: Optional[Dict[str, Any]] = None,
    trace_file: Optional[Path] = None,
    max_bytes: int = DEFAULT_LOG_MAX_BYTES,
) -> Dict[str, Any]:
    """Append a structured OpenTelemetry-style JSONL span record to runtime/traces.jsonl."""
    record: Dict[str, Any] = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "ts_epoch": round(time.time(), 3),
        "trace_id": trace_id,
        "span_id": span_id,
        "parent_span_id": parent_span_id,
        "operation": operation,
        "status": status,
        "duration_ms": round(float(duration_ms), 1),
        "source_project": source_project,
        "target_project": target_project,
        "hop": hop,
        "tokens": tokens,
        "model": model,
        "permission_preset": permission_preset,
    }
    if error:
        record["error"] = error
    if metadata:
        record["metadata"] = metadata

    target_file = trace_file if trace_file is not None else Path("runtime/traces.jsonl")
    try:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        _rotate_file_if_needed(target_file, max_bytes=max_bytes)
        with open(target_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return record


if __name__ == "__main__":
    import tempfile

    tid = generate_trace_id()
    _, parsed = extract_ipc_calls('[AGY_IPC to="learner" hop="1" mode="session"]Check tests[END_AGY_IPC]', default_source="admin", default_trace_id=tid)
    assert len(parsed) == 1 and parsed[0].mode == "session" and validate_ipc_call(parsed[0]) is None
    direct_env = format_incoming_envelope("admin", "learner", "Add scripts", reply_mode="direct")
    assert "do NOT send a reverse" in direct_env and "[AGY_IPC" in direct_env
    assert validate_ipc_call(IPCCall(target_project="admin", content="loop", source_project="admin"))[0] == "CYCLE_DETECTED"
    assert validate_ipc_call(IPCCall(target_project="news", content="deep", source_project="admin", hop_count=4), max_hops=3)[0] == "MAX_HOPS_EXCEEDED"
    rl = IPCRateLimiter(max_calls_per_trace=3, pair_limit_per_window=2, pair_window_seconds=600, global_limit_per_hour=5)
    assert rl.check_and_record("admin", "learner", trace_id="t1", now=1000.0) is None
    assert rl.check_and_record("learner", "admin", trace_id="t1", now=1005.0) is None
    assert rl.check_and_record("admin", "learner", trace_id="t1", now=1010.0)[0] == "RATE_LIMITED"
    assert rl.check_and_record("admin", "news", trace_id="t1", now=1012.0) is None
    assert rl.check_and_record("admin", "todox", trace_id="t1", now=1013.0)[0] == "TRACE_LIMIT_EXCEEDED"
    with tempfile.TemporaryDirectory() as tmpd:
        tf = Path(tmpd) / "traces.jsonl"
        span = log_trace_span(trace_id=tid, span_id=generate_span_id(), operation="self_test", status="SUCCESS", duration_ms=12.3, trace_file=tf)
        assert tf.is_file() and tid in tf.read_text(encoding="utf-8")
        assert span["status"] == "SUCCESS"
    print("IPC router & trace self-test passed!")

