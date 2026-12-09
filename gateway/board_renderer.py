"""gateway/board_renderer.py — Mobile-First HTML Control Board & System Digest Renderers."""

from __future__ import annotations

import html
import time
from typing import Any, Dict, List, Optional

from gateway.message_formatter import escape_html


def _fmt_ago(ts: float, now: Optional[float] = None) -> str:
    """Format an epoch timestamp as a compact relative time string."""
    if not ts or ts <= 0:
        return "never"
    ref = time.time() if now is None else float(now)
    diff = max(0, int(ref - ts))
    if diff < 60:
        return f"{diff}s ago"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


def _fmt_ts(ts: float) -> str:
    """Format epoch timestamp in YYYY-MM-DD HH:MM."""
    if not ts or ts <= 0:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts)))


def _task_val(task: Any, key: str, default: Any = "") -> Any:
    if isinstance(task, dict):
        return task.get(key, default)
    return getattr(task, key, default)


def _badge_class(value: str) -> str:
    v = (value or "").strip().lower()
    if v in ("active", "ok", "success", "delivered"):
        return "ok"
    if v in ("paused", "warning", "running", "skipped"):
        return "warn"
    if v in ("stopped", "error", "failed", "alert", "blocked"):
        return "err"
    return "muted"


def _copy_btn(cmd: str, label: str, variant: str = "") -> str:
    escaped_cmd = html.escape(cmd, quote=True)
    escaped_label = html.escape(label)
    cls = f"copy-btn {variant}".strip()
    return (
        f'<button type="button" class="{cls}" data-cmd="{escaped_cmd}" '
        f'onclick="copyCmd(this)">{escaped_label}</button>'
    )


def render_control_board_html(
    projects: List[Dict[str, Any]],
    tasks: List[Any],
    recent_runs: List[Dict[str, Any]],
    recent_events: List[Dict[str, Any]],
    generated_at: Optional[float] = None,
) -> str:
    """Render a standalone mobile-responsive HTML Control Board with 1-tap copy commands."""
    now = time.time() if generated_at is None else float(generated_at)
    gen_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))

    total_cnt = len(projects)
    active_cnt = sum(1 for p in projects if p.get("status") == "active")
    paused_stopped_cnt = total_cnt - active_cnt
    enabled_sched_cnt = sum(1 for t in tasks if _task_val(t, "enabled", True))
    cutoff_24h = now - 86400.0
    alerts_24h = sum(
        1
        for e in recent_events
        if float(e.get("timestamp", 0)) >= cutoff_24h
        and str(e.get("level", "")).lower() in ("alert", "error", "warning")
    )

    tasks_count_by_proj: Dict[str, int] = {}
    for t in tasks:
        pname = str(_task_val(t, "project", "default"))
        tasks_count_by_proj[pname] = tasks_count_by_proj.get(pname, 0) + 1

    project_cards: List[str] = []
    project_rows: List[str] = []
    for p in projects:
        name = str(p.get("name", ""))
        status = str(p.get("status", "active"))
        comm_mode = str(p.get("comm_mode", "isolated"))
        role = str(p.get("role", "")) or "No role description set"
        last_state = str(p.get("last_state", "idle"))
        last_hb = float(p.get("last_heartbeat_at", 0) or 0)
        last_summary = str(p.get("last_summary", "")) or "No heartbeat summary yet"
        rule_installed = bool(p.get("rule_installed", False))
        sched_cnt = tasks_count_by_proj.get(name, 0)

        toggle_cmd = f"/board resume {name}" if status != "active" else f"/board pause {name}"
        toggle_label = "Resume" if status != "active" else "Pause"
        stop_cmd = f"/board stop {name}"
        open_cmd = f"/open {name}"
        init_cmd = f"/board init {name}"

        rule_badge = '<span class="badge ok">Rule Ready</span>' if rule_installed else '<span class="badge muted">No Rule</span>'
        actions_html = (
            f'<div class="btn-row">'
            f'{_copy_btn(toggle_cmd, f"Copy {toggle_label}")}'
            f'{_copy_btn(stop_cmd, "Copy Stop", "danger") if status != "stopped" else ""}'
            f'{_copy_btn(open_cmd, "Copy Open", "secondary")}'
            f'{_copy_btn(init_cmd, "Copy Init", "secondary") if not rule_installed else ""}'
            f"</div>"
        )

        project_cards.append(
            f"""
            <div class="card">
              <div class="card-head">
                <div>
                  <span class="proj-name">{html.escape(name)}</span>
                  <span class="badge {_badge_class(status)}">{html.escape(status.upper())}</span>
                  <span class="badge muted">{html.escape(comm_mode)}</span>
                  {rule_badge}
                </div>
                <span class="badge {_badge_class(last_state)}">{html.escape(last_state.upper())} · {html.escape(_fmt_ago(last_hb, now))}</span>
              </div>
              <div class="meta-line"><strong>Role:</strong> {html.escape(role)}</div>
              <div class="meta-line"><strong>Latest:</strong> {html.escape(last_summary)}</div>
              <div class="meta-line mono"><strong>Path:</strong> {html.escape(str(p.get("path", "")))} · <strong>Schedules:</strong> {sched_cnt}</div>
              {actions_html}
            </div>
            """
        )

        project_rows.append(
            f"""
            <tr>
              <td><strong>{html.escape(name)}</strong></td>
              <td><span class="badge {_badge_class(status)}">{html.escape(status)}</span></td>
              <td>{html.escape(comm_mode)}</td>
              <td><span class="badge {_badge_class(last_state)}">{html.escape(last_state)}</span><br><small>{html.escape(_fmt_ago(last_hb, now))}</small></td>
              <td>{sched_cnt}</td>
              <td>{html.escape(last_summary[:80])}</td>
              <td>{actions_html}</td>
            </tr>
            """
        )

    if not projects:
        empty_proj = '<div class="empty">No projects registered yet. Create one with <code>/new &lt;name&gt; &lt;path&gt;</code>.</div>'
        project_cards_html = empty_proj
        project_rows_html = f'<tr><td colspan="7">{empty_proj}</td></tr>'
    else:
        project_cards_html = "\n".join(project_cards)
        project_rows_html = "\n".join(project_rows)

    task_rows: List[str] = []
    for t in tasks:
        tid = str(_task_val(t, "task_id", ""))
        proj = str(_task_val(t, "project", ""))
        kind = str(_task_val(t, "kind", "cron"))
        sched = str(_task_val(t, "schedule", ""))
        prompt = str(_task_val(t, "prompt", ""))
        enabled = bool(_task_val(t, "enabled", True))
        last_status = str(_task_val(t, "last_status", "")) or "-"
        run_count = int(_task_val(t, "run_count", 0) or 0)
        next_run = float(_task_val(t, "next_run_at", 0) or 0)
        state_cls = "ok" if enabled else "warn"
        state_lbl = "ENABLED" if enabled else "PAUSED"
        t_cmd = f"/schedule {'pause' if enabled else 'resume'} {tid}"
        t_lbl = "Copy Pause" if enabled else "Copy Resume"
        d_cmd = f"/schedule del {tid}"
        task_rows.append(
            f"""
            <tr>
              <td class="mono">{html.escape(tid)}</td>
              <td>{html.escape(proj)}</td>
              <td>{html.escape(kind)}</td>
              <td class="mono">{html.escape(sched)}</td>
              <td><span class="badge {state_cls}">{state_lbl}</span></td>
              <td>{run_count} ({html.escape(last_status)})</td>
              <td>{html.escape(_fmt_ts(next_run))}</td>
              <td>{html.escape(prompt[:80])}</td>
              <td><div class="btn-row">{_copy_btn(t_cmd, t_lbl)}{_copy_btn(d_cmd, "Copy Del", "danger")}</div></td>
            </tr>
            """
        )
    task_rows_html = "\n".join(task_rows) if task_rows else '<tr><td colspan="9" class="empty">No scheduled tasks registered.</td></tr>'

    run_rows: List[str] = []
    for r in recent_runs[:25]:
        r_status = str(r.get("status", ""))
        run_rows.append(
            f"""
            <tr>
              <td>{html.escape(_fmt_ts(float(r.get("started_at", 0) or 0)))}</td>
              <td>{html.escape(str(r.get("project", "")))}</td>
              <td class="mono">{html.escape(str(r.get("task_id", "")))}</td>
              <td>{html.escape(str(r.get("kind", "")))}</td>
              <td><span class="badge {_badge_class(r_status)}">{html.escape(r_status)}</span></td>
              <td>{float(r.get("duration_ms", 0) or 0):.0f} ms</td>
              <td>{html.escape(str(r.get("summary", ""))[:100])}</td>
            </tr>
            """
        )
    run_rows_html = "\n".join(run_rows) if run_rows else '<tr><td colspan="7" class="empty">No scheduled run history yet.</td></tr>'

    event_rows: List[str] = []
    for e in recent_events[:30]:
        delivered = bool(e.get("delivered", True))
        blocked = str(e.get("blocked_reason", ""))
        deliv_badge = (
            '<span class="badge ok">delivered</span>'
            if delivered
            else f'<span class="badge err">{html.escape(blocked or "not delivered")}</span>'
        )
        lvl = str(e.get("level", "info"))
        msg_preview = f"{e.get('title', '')} {e.get('summary', '')}".strip()[:120]
        event_rows.append(
            f"""
            <tr>
              <td>{html.escape(_fmt_ts(float(e.get("timestamp", 0) or 0)))}</td>
              <td>{html.escape(str(e.get("event_type", "")))}</td>
              <td>{html.escape(str(e.get("source_project", "")))} &rarr; {html.escape(str(e.get("target", "")))}</td>
              <td><span class="badge {_badge_class(lvl)}">{html.escape(lvl)}</span></td>
              <td>{deliv_badge}</td>
              <td>{html.escape(msg_preview)}</td>
            </tr>
            """
        )
    event_rows_html = "\n".join(event_rows) if event_rows else '<tr><td colspan="6" class="empty">No bus/control events recorded yet.</td></tr>'

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>agy-telegram Control Board</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #f4f6f9;
      --card: #ffffff;
      --text: #1b2430;
      --muted: #5b6777;
      --border: #dfe5ec;
      --accent: #2563eb;
      --ok-bg: #dcfce7;
      --ok-fg: #166534;
      --warn-bg: #fef3c7;
      --warn-fg: #92400e;
      --err-bg: #fee2e2;
      --err-fg: #991b1b;
      --muted-bg: #e5e7eb;
      --muted-fg: #374151;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0f141b;
        --card: #171e28;
        --text: #e6edf3;
        --muted: #9aa7b8;
        --border: #283241;
        --accent: #60a5fa;
        --ok-bg: #143623;
        --ok-fg: #6ee7b7;
        --warn-bg: #3b2a10;
        --warn-fg: #fcd34d;
        --err-bg: #3f181a;
        --err-fg: #fca5a5;
        --muted-bg: #252e3a;
        --muted-fg: #cbd5e1;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 14px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
      font-size: 14px;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
      margin-bottom: 14px;
    }}
    h1 {{ margin: 0; font-size: 20px; }}
    h2 {{ margin: 20px 0 10px; font-size: 16px; }}
    .sub {{ color: var(--muted); font-size: 12px; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
      gap: 10px;
      margin-bottom: 16px;
    }}
    .kpi {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px 12px;
    }}
    .kpi-val {{ font-size: 22px; font-weight: 700; }}
    .kpi-lbl {{ font-size: 12px; color: var(--muted); }}
    .cards {{ display: grid; grid-template-columns: 1fr; gap: 10px; }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
    }}
    .card-head {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      margin-bottom: 8px;
    }}
    .proj-name {{ font-size: 16px; font-weight: 700; margin-right: 4px; }}
    .meta-line {{ margin: 4px 0; color: var(--text); word-break: break-word; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
    .badge {{
      display: inline-block;
      padding: 2px 7px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      vertical-align: middle;
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .badge.err {{ background: var(--err-bg); color: var(--err-fg); }}
    .badge.muted {{ background: var(--muted-bg); color: var(--muted-fg); }}
    .btn-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
    .copy-btn {{
      border: 1px solid var(--accent);
      background: transparent;
      color: var(--accent);
      border-radius: 6px;
      padding: 5px 9px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
    .copy-btn.secondary {{ border-color: var(--border); color: var(--text); }}
    .copy-btn.danger {{ border-color: #ef4444; color: #ef4444; }}
    .copy-btn.copied {{ background: var(--ok-bg); border-color: var(--ok-fg); color: var(--ok-fg); }}
    .table-scroll {{
      width: 100%;
      overflow-x: auto;
      -webkit-overflow-scrolling: touch;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    table {{ width: 100%; border-collapse: collapse; min-width: 680px; }}
    th, td {{
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      vertical-align: top;
      font-size: 13px;
    }}
    th {{ font-size: 12px; color: var(--muted); white-space: nowrap; }}
    .empty {{ padding: 14px; color: var(--muted); text-align: center; }}
    .desktop-only {{ display: none; }}
    @media (min-width: 820px) {{
      .cards.mobile-only {{ display: none; }}
      .desktop-only {{ display: block; }}
    }}
    #toast {{
      position: fixed;
      bottom: 16px;
      left: 50%;
      transform: translateX(-50%);
      background: #111827;
      color: #ffffff;
      padding: 8px 14px;
      border-radius: 999px;
      font-size: 13px;
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease;
      z-index: 999;
    }}
    #toast.show {{ opacity: 0.95; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>🎛️ agy-telegram Control Board</h1>
        <div class="sub">Generated: {html.escape(gen_str)} · Copy any command and send in Telegram</div>
      </div>
      <div class="btn-row">
        {_copy_btn("/digest", "Copy /digest", "secondary")}
        {_copy_btn("/board init all", "Copy /board init all", "secondary")}
      </div>
    </header>

    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-val">{total_cnt}</div><div class="kpi-lbl">Total Projects</div></div>
      <div class="kpi"><div class="kpi-val">{active_cnt}</div><div class="kpi-lbl">Active</div></div>
      <div class="kpi"><div class="kpi-val">{paused_stopped_cnt}</div><div class="kpi-lbl">Paused / Stopped</div></div>
      <div class="kpi"><div class="kpi-val">{enabled_sched_cnt}</div><div class="kpi-lbl">Enabled Schedules</div></div>
      <div class="kpi"><div class="kpi-val">{alerts_24h}</div><div class="kpi-lbl">24h Warnings/Alerts</div></div>
    </div>

    <h2>📁 Managed Projects</h2>
    <div class="cards mobile-only">
      {project_cards_html}
    </div>
    <div class="table-scroll desktop-only">
      <table>
        <thead>
          <tr>
            <th>Project</th><th>Status</th><th>Mode</th><th>Heartbeat</th><th>Schedules</th><th>Latest Summary</th><th>Quick Commands</th>
          </tr>
        </thead>
        <tbody>
          {project_rows_html}
        </tbody>
      </table>
    </div>

    <h2>⏰ Scheduled Tasks</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>ID</th><th>Project</th><th>Kind</th><th>Schedule</th><th>State</th><th>Runs</th><th>Next Run</th><th>Prompt</th><th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {task_rows_html}
        </tbody>
      </table>
    </div>

    <h2>📜 Recent Scheduled Runs</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Time</th><th>Project</th><th>Task</th><th>Kind</th><th>Status</th><th>Duration</th><th>Summary</th>
          </tr>
        </thead>
        <tbody>
          {run_rows_html}
        </tbody>
      </table>
    </div>

    <h2>📡 Recent Bus &amp; Control Events</h2>
    <div class="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Time</th><th>Type</th><th>Route</th><th>Level</th><th>Delivery</th><th>Details</th>
          </tr>
        </thead>
        <tbody>
          {event_rows_html}
        </tbody>
      </table>
    </div>
  </div>
  <div id="toast">Copied!</div>
  <script>
    function showToast(msg) {{
      var t = document.getElementById("toast");
      t.textContent = msg;
      t.classList.add("show");
      setTimeout(function() {{ t.classList.remove("show"); }}, 1800);
    }}
    function fallbackCopy(text) {{
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      try {{ document.execCommand("copy"); }} catch (e) {{}}
      document.body.removeChild(ta);
    }}
    function copyCmd(btn) {{
      var cmd = btn.getAttribute("data-cmd") || "";
      if (!cmd) return;
      var orig = btn.textContent;
      var done = function() {{
        btn.classList.add("copied");
        btn.textContent = "Copied!";
        showToast("Copied: " + cmd);
        setTimeout(function() {{
          btn.classList.remove("copied");
          btn.textContent = orig;
        }}, 1400);
      }};
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(cmd).then(done).catch(function() {{
          fallbackCopy(cmd);
          done();
        }});
      }} else {{
        fallbackCopy(cmd);
        done();
      }}
    }}
  </script>
</body>
</html>
"""


def format_digest_telegram_html(digest_data: Dict[str, Any]) -> str:
    """Format aggregated Control Plane digest data into a concise Telegram HTML message."""
    c = digest_data.get("counts", {})
    hrs = digest_data.get("window_hours", 24)
    hrs_label = f"{int(hrs)}h" if float(hrs).is_integer() else f"{hrs:.1f}h"
    now = float(digest_data.get("generated_at", time.time()) or time.time())

    lines: List[str] = [
        f"📋 <b>System Digest ({escape_html(hrs_label)})</b>",
        (
            f"• <b>Projects:</b> {c.get('total', 0)} total "
            f"({c.get('active', 0)} active, {c.get('paused', 0)} paused, {c.get('stopped', 0)} stopped)"
        ),
        (
            f"• <b>Schedules:</b> {c.get('enabled_schedules', 0)} enabled | "
            f"<b>Runs:</b> {c.get('runs_total', 0)} "
            f"(✅ {c.get('runs_success', 0)}, ❌ {c.get('runs_error', 0)}, ⏭️ {c.get('runs_skipped', 0)})"
        ),
        f"• <b>Alerts/Warnings:</b> {c.get('alerts_count', 0)} | <b>IPC Calls:</b> {c.get('ipc_count', 0)}",
    ]

    projects = digest_data.get("projects", [])
    if projects:
        lines.append("\n<b>Projects Status:</b>")
        for p in projects:
            status = p.get("status", "active")
            state = p.get("last_state", "idle")
            icon = "🟢" if status == "active" else ("⏸️" if status == "paused" else "🛑")
            hb_ago = _fmt_ago(float(p.get("last_heartbeat_at", 0) or 0), now)
            summary = (p.get("last_summary") or "").strip()
            summary_part = f" — {escape_html(summary[:90])}" if summary else ""
            lines.append(
                f"{icon} <b>{escape_html(str(p.get('name', '')))}</b> "
                f"[<code>{escape_html(state)}</code> · {escape_html(hb_ago)} | "
                f"⏰ {p.get('schedules_enabled', 0)}]{summary_part}"
            )

    notable = digest_data.get("notable_events", [])
    if notable:
        lines.append("\n<b>Recent Notable Events:</b>")
        for ev in notable[:8]:
            ev_ts = time.strftime("%H:%M", time.localtime(float(ev.get("timestamp", 0) or 0)))
            src = str(ev.get("source_project", ""))
            etype = str(ev.get("event_type", ""))
            txt = (ev.get("title") or ev.get("summary") or "").strip()[:80]
            lines.append(
                f"• <code>{escape_html(ev_ts)}</code> <b>{escape_html(src)}</b> "
                f"({escape_html(etype)}): {escape_html(txt)}"
            )

    lines.append("\n<i>Tip: Use /board for the interactive HTML dashboard.</i>")
    return "\n".join(lines)
