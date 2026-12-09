"""gateway/web_ui_template.py — Mobile-First Parallel Web UI SPA HTML Template."""

from __future__ import annotations


def render_web_ui_spa(auth_required: bool = True) -> str:
    """Return the complete standalone HTML/CSS/JS SPA for the parallel mobile Web UI."""
    auth_flag = "true" if auth_required else "false"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="color-scheme" content="light dark" />
  <link rel="icon" href="data:," />
  <title>agy-telegram Web Cockpit</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #f3f5f8;
      --surface: #ffffff;
      --surface-2: #f8fafc;
      --text: #161d26;
      --muted: #5c6878;
      --border: #dde3ec;
      --accent: #2563eb;
      --accent-fg: #ffffff;
      --ok-bg: #dcfce7;
      --ok-fg: #166534;
      --warn-bg: #fef3c7;
      --warn-fg: #92400e;
      --err-bg: #fee2e2;
      --err-fg: #991b1b;
      --muted-bg: #e5e7eb;
      --muted-fg: #374151;
      --code-bg: #eef2f7;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0c1117;
        --surface: #151c25;
        --surface-2: #1b2430;
        --text: #e6edf3;
        --muted: #9aa7b8;
        --border: #283444;
        --accent: #60a5fa;
        --accent-fg: #0b1220;
        --ok-bg: #133522;
        --ok-fg: #6ee7b7;
        --warn-bg: #3b2a10;
        --warn-fg: #fcd34d;
        --err-bg: #3f181a;
        --err-fg: #fca5a5;
        --muted-bg: #25303e;
        --muted-fg: #cbd5e1;
        --code-bg: #1f2937;
      }}
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 14px;
      line-height: 1.45;
      min-height: 100dvh;
    }}
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 30;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 10px 14px 0;
    }}
    .topbar-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .brand {{ font-weight: 700; font-size: 16px; display: flex; align-items: center; gap: 6px; }}
    .status-pill {{
      font-size: 11px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--ok-bg);
      color: var(--ok-fg);
    }}
    .status-pill.busy {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .tablist {{
      display: flex;
      gap: 4px;
      overflow-x: auto;
      scrollbar-width: none;
    }}
    .tablist::-webkit-scrollbar {{ display: none; }}
    .tab-btn {{
      flex: 1 0 auto;
      border: none;
      background: transparent;
      color: var(--muted);
      font-weight: 600;
      font-size: 13px;
      padding: 9px 12px;
      border-bottom: 2px solid transparent;
      cursor: pointer;
      white-space: nowrap;
    }}
    .tab-btn[aria-selected="true"] {{
      color: var(--accent);
      border-bottom-color: var(--accent);
    }}
    main {{
      max-width: 980px;
      margin: 0 auto;
      padding: 12px 12px 48px;
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
      gap: 8px;
      margin-bottom: 14px;
    }}
    .kpi {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 10px;
    }}
    .kpi-val {{ font-size: 20px; font-weight: 700; }}
    .kpi-lbl {{ font-size: 11px; color: var(--muted); }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
      margin-bottom: 10px;
    }}
    .card-head {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 6px;
      margin-bottom: 6px;
    }}
    .proj-title {{ font-size: 15px; font-weight: 700; }}
    .badge {{
      display: inline-block;
      font-size: 11px;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: 999px;
      vertical-align: middle;
    }}
    .badge.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
    .badge.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
    .badge.err {{ background: var(--err-bg); color: var(--err-fg); }}
    .badge.muted {{ background: var(--muted-bg); color: var(--muted-fg); }}
    .meta {{ font-size: 13px; margin: 3px 0; word-break: break-word; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
    .muted {{ color: var(--muted); }}
    .btn-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
    .btn {{
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      border-radius: 7px;
      padding: 6px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }}
    .btn.primary {{ background: var(--accent); border-color: var(--accent); color: var(--accent-fg); }}
    .btn.danger {{ border-color: #ef4444; color: #ef4444; }}
    .btn.privacy-on {{ background: var(--ok-bg); border-color: var(--ok-fg); color: var(--ok-fg); }}
    .privacy-banner {{
      display: none;
      margin-top: 8px;
      padding: 6px 10px;
      border-radius: 8px;
      background: var(--ok-bg);
      color: var(--ok-fg);
      font-size: 12px;
      font-weight: 600;
    }}
    .btn:disabled {{ opacity: 0.5; cursor: not-allowed; }}
    .section-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin: 14px 0 8px;
      gap: 8px;
    }}
    h2 {{ margin: 0; font-size: 15px; }}
    input, select, textarea {{
      width: 100%;
      background: var(--surface-2);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
      font: inherit;
    }}
    textarea {{ resize: vertical; min-height: 70px; }}
    .form-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 8px;
      margin-bottom: 8px;
    }}
    .chat-box {{
      display: flex;
      flex-direction: column;
      gap: 8px;
      margin-bottom: 12px;
      max-height: 55dvh;
      overflow-y: auto;
      padding-right: 2px;
    }}
    .msg {{
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 11px;
      background: var(--surface);
      max-width: 96%;
      word-break: break-word;
    }}
    .msg.user {{
      align-self: flex-end;
      background: var(--surface-2);
      border-color: var(--accent);
    }}
    .msg.assistant {{ align-self: flex-start; }}
    .msg-head {{
      font-size: 11px;
      color: var(--muted);
      margin-bottom: 4px;
      display: flex;
      justify-content: space-between;
      gap: 10px;
    }}
    .msg-body pre {{
      background: var(--code-bg);
      padding: 8px;
      border-radius: 6px;
      overflow-x: auto;
      font-size: 12px;
    }}
    .msg-body code {{
      background: var(--code-bg);
      padding: 1px 4px;
      border-radius: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
    }}
    .tool-log {{
      font-size: 12px;
      color: var(--muted);
      border-left: 2px solid var(--accent);
      padding-left: 8px;
      margin: 4px 0 6px;
    }}
    .log-pre {{
      background: var(--code-bg);
      padding: 10px;
      border-radius: 8px;
      overflow-x: auto;
      max-height: 280px;
      font-size: 12px;
      white-space: pre-wrap;
      word-break: break-word;
    }}
    #auth-overlay {{
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.55);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 50;
    }}
    #auth-overlay.open {{ display: flex; }}
    .auth-card {{
      width: 100%;
      max-width: 380px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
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
      font-size: 12px;
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease;
      z-index: 60;
    }}
    #toast.show {{ opacity: 0.95; }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-head">
      <div class="brand">🌐 agy-telegram <span class="muted" style="font-weight:400;font-size:12px;">Web Cockpit</span></div>
      <div style="display:flex;align-items:center;gap:6px;">
        <button type="button" class="btn" id="btn-privacy-toggle" title="Toggle Privacy Mode (Telegram receives URL only)">🔓 Summary</button>
        <span id="global-busy-pill" class="status-pill">Idle</span>
        <button type="button" class="btn" id="btn-refresh-all">🔄</button>
      </div>
    </div>
    <nav class="tablist" role="tablist" aria-label="Workspace Sections">
      <button type="button" class="tab-btn" role="tab" id="tab-board" aria-selected="true" data-tab="board">🎛️ Board</button>
      <button type="button" class="tab-btn" role="tab" id="tab-chat" aria-selected="false" data-tab="chat">💬 Chat</button>
      <button type="button" class="tab-btn" role="tab" id="tab-schedules" aria-selected="false" data-tab="schedules">⏰ Schedules</button>
      <button type="button" class="tab-btn" role="tab" id="tab-reports" aria-selected="false" data-tab="reports">📄 Reports &amp; Logs</button>
    </nav>
  </header>

  <main>
    <!-- BOARD PANEL -->
    <section id="panel-board" class="panel active" role="tabpanel">
      <div class="kpi-grid" id="board-kpis"></div>
      <div class="section-head">
        <h2>Managed Projects</h2>
        <button type="button" class="btn" id="btn-board-refresh">🔄 Refresh</button>
      </div>
      <div id="board-projects"></div>
      <div class="section-head">
        <h2>Recent Bus &amp; Control Events</h2>
      </div>
      <div id="board-events"></div>
    </section>

    <!-- CHAT PANEL -->
    <section id="panel-chat" class="panel" role="tabpanel">
      <div class="card">
        <div class="form-grid" style="margin-bottom:0;">
          <div>
            <label class="muted" style="font-size:11px;">Project</label>
            <select id="chat-project-select"></select>
          </div>
          <div>
            <label class="muted" style="font-size:11px;">Session Info</label>
            <div id="chat-session-meta" class="mono" style="padding:8px 0;">-</div>
          </div>
          <div>
            <label class="muted" style="font-size:11px;">Telegram Sync</label>
            <select id="chat-sync-mode">
              <option value="summary">Summary + Link</option>
              <option value="link_only">🔒 Privacy Mode (URL only)</option>
              <option value="full">Full Reply</option>
              <option value="off">Off (Web only)</option>
            </select>
          </div>
        </div>
        <div id="chat-privacy-banner" class="privacy-banner">🔒 Privacy Mode ON — Telegram receives URL only (no prompt or summary leaves Tailscale/LAN).</div>
      </div>
      <div id="chat-messages" class="chat-box"></div>
      <div class="card">
        <textarea id="chat-input" placeholder="Send a prompt to the active project (Ctrl/Cmd+Enter to send)..."></textarea>
        <div class="btn-row">
          <button type="button" class="btn primary" id="btn-chat-send">🚀 Send</button>
          <button type="button" class="btn" id="btn-chat-steer" style="display:none;">🎯 Steer</button>
          <button type="button" class="btn danger" id="btn-chat-stop" style="display:none;">🛑 Stop</button>
        </div>
      </div>
    </section>

    <!-- SCHEDULES PANEL -->
    <section id="panel-schedules" class="panel" role="tabpanel">
      <div class="card">
        <div class="card-head">
          <h2 style="margin:0;">📋 System Digest</h2>
          <button type="button" class="btn" id="btn-refresh-digest">🔄 Refresh Digest</button>
        </div>
        <div id="digest-summary" class="meta muted">Loading digest...</div>
      </div>

      <div class="card">
        <h2 style="margin-bottom:8px;">➕ Add Scheduled Task</h2>
        <div class="form-grid">
          <select id="sched-project"></select>
          <select id="sched-kind">
            <option value="cron">cron</option>
            <option value="heartbeat">heartbeat</option>
          </select>
          <input id="sched-spec" placeholder="30m or 0 9 * * *" />
        </div>
        <input id="sched-prompt" placeholder="Instruction prompt when task runs..." />
        <div class="btn-row">
          <button type="button" class="btn primary" id="btn-sched-add">Create Schedule</button>
        </div>
      </div>

      <div class="section-head">
        <h2>Configured Schedules</h2>
      </div>
      <div id="schedules-list"></div>
    </section>

    <!-- REPORTS & LOGS PANEL -->
    <section id="panel-reports" class="panel" role="tabpanel">
      <div class="section-head">
        <h2>📄 Saved HTML Reports</h2>
        <button type="button" class="btn" id="btn-reports-refresh">🔄 Refresh</button>
      </div>
      <div id="reports-list"></div>

      <div class="section-head">
        <h2>🚨 Recent Errors</h2>
      </div>
      <pre id="logs-errors" class="log-pre">Loading...</pre>

      <div class="section-head">
        <h2>🔎 Recent Traces</h2>
      </div>
      <pre id="logs-traces" class="log-pre">Loading...</pre>
    </section>
  </main>

  <div id="auth-overlay">
    <div class="auth-card">
      <h2 style="margin-bottom:6px;">🔐 Web UI Access Token</h2>
      <p class="muted" style="margin-top:0;">Enter your gateway access token (from Telegram <code>/web</code> or <code>runtime/web_ui_token.txt</code>).</p>
      <input id="auth-token-input" type="password" placeholder="Paste access token..." />
      <div id="auth-error" class="meta" style="color:#ef4444;display:none;"></div>
      <div class="btn-row">
        <button type="button" class="btn primary" id="btn-auth-submit">Unlock</button>
      </div>
    </div>
  </div>

  <div id="toast"></div>

  <script>
    const AUTH_REQUIRED = {auth_flag};
    const state = {{
      activeTab: "board",
      activeProject: "",
      data: null,
      isStreaming: false,
      chatBusy: false,
    }};

    // Strip ?token= from address bar immediately while preserving #/route
    (function sanitizeUrl() {{
      const u = new URL(window.location.href);
      if (u.searchParams.has("token")) {{
        u.searchParams.delete("token");
        const cleanSearch = u.searchParams.toString();
        const nextUrl = u.pathname + (cleanSearch ? "?" + cleanSearch : "") + window.location.hash;
        window.history.replaceState(null, "", nextUrl);
      }}
    }})();

    function toast(msg) {{
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2000);
    }}

    function esc(s) {{
      return String(s ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }}

    function fmtAgo(ts) {{
      if (!ts || ts <= 0) return "never";
      const d = Math.max(0, Math.floor(Date.now() / 1000 - ts));
      if (d < 60) return d + "s ago";
      if (d < 3600) return Math.floor(d / 60) + "m ago";
      if (d < 86400) return Math.floor(d / 3600) + "h ago";
      return Math.floor(d / 86400) + "d ago";
    }}

    function fmtTs(ts) {{
      if (!ts) return "-";
      return new Date(ts * 1000).toLocaleString();
    }}

    function renderMdLite(text) {{
      let safe = esc(text || "");
      safe = safe.replace(/```([a-zA-Z0-9_-]*)\\n([\\s\\S]*?)```/g, (_, lang, code) => "<pre><code>" + code + "</code></pre>");
      safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
      safe = safe.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
      safe = safe.replace(/\\n/g, "<br>");
      return safe;
    }}

    function stripStreamingProtocolTags(text) {{
      let out = String(text || "");
      out = out.replace(/\\[AGY_VOICE[^\\]]*\\][\\s\\S]*?\\[END_AGY_VOICE\\]/gi, "");
      out = out.replace(/\\[AGY_ACTIONS\\][\\s\\S]*?\\[END_AGY_ACTIONS\\]/gi, "");
      out = out.replace(/\\[AGY_FILE\\][\\s\\S]*?\\[END_AGY_FILE\\]/gi, "\\n[📄 Report attached]\\n");
      out = out.replace(/\\[AGY_IPC[^\\]]*\\][\\s\\S]*?\\[END_AGY_IPC\\]/gi, "");
      // Hide incomplete trailing protocol blocks while still streaming
      for (const marker of ["[AGY_VOICE", "[AGY_ACTIONS", "[AGY_FILE", "[AGY_IPC"]) {{
        const idx = out.indexOf(marker);
        if (idx !== -1) {{
          out = out.slice(0, idx);
        }}
      }}
      return out.trim();
    }}

    async function apiFetch(path, opts = {{}}) {{
      const resp = await fetch(path, {{
        credentials: "same-origin",
        headers: {{ "Content-Type": "application/json", ...(opts.headers || {{}}) }},
        ...opts,
      }});
      if (resp.status === 401 && AUTH_REQUIRED) {{
        document.getElementById("auth-overlay").classList.add("open");
        throw new Error("Authentication required");
      }}
      const json = await resp.json();
      if (!resp.ok || json.ok === false) {{
        throw new Error(json.error || ("HTTP " + resp.status));
      }}
      return json;
    }}

    function selectTab(tab, projOverride = "") {{
      const valid = ["board", "chat", "schedules", "reports"];
      if (!valid.includes(tab)) tab = "board";
      state.activeTab = tab;
      document.querySelectorAll(".tab-btn").forEach((btn) => {{
        btn.setAttribute("aria-selected", btn.dataset.tab === tab ? "true" : "false");
      }});
      document.querySelectorAll(".panel").forEach((p) => {{
        p.classList.toggle("active", p.id === "panel-" + tab);
      }});
      if (projOverride) {{
        state.activeProject = projOverride;
      }}
      if (tab === "chat") {{
        if (state.activeProject) {{
          document.getElementById("chat-project-select").value = state.activeProject;
        }}
        loadChatHistory();
      }} else if (tab === "reports") {{
        loadReportsAndLogs();
      }}
    }}

    function applyHashRoute() {{
      const h = (window.location.hash || "#/board").replace(/^#\\/?/, "");
      const parts = h.split("/").filter(Boolean);
      const tab = parts[0] || "board";
      const proj = parts[1] ? decodeURIComponent(parts[1]) : "";
      selectTab(tab, proj);
    }}

    function setHashRoute(tab, proj = "") {{
      const target = proj ? `#/${{tab}}/${{encodeURIComponent(proj)}}` : `#/${{tab}}`;
      if (window.location.hash !== target) {{
        window.location.hash = target;
      }} else {{
        selectTab(tab, proj);
      }}
    }}

    async function refreshState() {{
      try {{
        const res = await apiFetch("/api/state");
        state.data = res;
        if (!state.activeProject) {{
          state.activeProject = res.active_project || (res.projects[0] ? res.projects[0].name : "");
        }}
        renderAll(res);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    function renderAll(res) {{
      const pill = document.getElementById("global-busy-pill");
      pill.textContent = res.busy ? "Busy" : "Idle";
      pill.classList.toggle("busy", !!res.busy);

      const syncMode = res.telegram_sync_mode || "summary";
      const isPrivacy = !!res.privacy_mode || syncMode === "link_only";
      const privBtn = document.getElementById("btn-privacy-toggle");
      if (privBtn) {{
        const modeLabels = {{
          link_only: "🔒 Privacy",
          summary: "🔓 Summary",
          full: "📢 Full",
          off: "🔕 Off",
        }};
        privBtn.textContent = modeLabels[syncMode] || "🔓 Summary";
        privBtn.classList.toggle("privacy-on", isPrivacy);
      }}
      const syncSel = document.getElementById("chat-sync-mode");
      if (syncSel) {{
        syncSel.value = syncMode;
      }}
      const privBanner = document.getElementById("chat-privacy-banner");
      if (privBanner) {{
        privBanner.style.display = isPrivacy ? "block" : "none";
      }}

      const projects = res.projects || [];
      const schedules = res.schedules || [];
      const events = res.recent_events || [];
      const digest = res.digest || {{}};
      const counts = digest.counts || {{}};

      document.getElementById("board-kpis").innerHTML = `
        <div class="kpi"><div class="kpi-val">${{counts.total ?? projects.length}}</div><div class="kpi-lbl">Projects</div></div>
        <div class="kpi"><div class="kpi-val">${{counts.active ?? 0}}</div><div class="kpi-lbl">Active</div></div>
        <div class="kpi"><div class="kpi-val">${{counts.enabled_schedules ?? 0}}</div><div class="kpi-lbl">Schedules</div></div>
        <div class="kpi"><div class="kpi-val">${{counts.alerts_count ?? 0}}</div><div class="kpi-lbl">24h Alerts</div></div>
      `;

      const projHtml = projects.length ? projects.map((p) => {{
        const stCls = p.status === "active" ? "ok" : (p.status === "paused" ? "warn" : "err");
        const hbCls = p.last_state === "ok" ? "ok" : (p.last_state === "warning" ? "warn" : (p.last_state === "error" ? "err" : "muted"));
        const nextStatus = p.status === "active" ? "paused" : "active";
        const toggleLabel = p.status === "active" ? "⏸️ Pause" : "▶️ Resume";
        return `
          <div class="card">
            <div class="card-head">
              <div>
                <span class="proj-title">${{esc(p.name)}}</span>
                <span class="badge ${{stCls}}">${{esc(p.status)}}</span>
                <span class="badge muted">${{esc(p.comm_mode)}}</span>
                ${{p.rule_installed ? '<span class="badge ok">Rule Ready</span>' : '<span class="badge muted">No Rule</span>'}}
              </div>
              <span class="badge ${{hbCls}}">${{esc(p.last_state)}} · ${{esc(fmtAgo(p.last_heartbeat_at))}}</span>
            </div>
            <div class="meta"><strong>Role:</strong> ${{esc(p.role || "No role set")}}</div>
            <div class="meta"><strong>Latest:</strong> ${{esc(p.last_summary || "No heartbeat summary yet")}}</div>
            <div class="meta mono muted">${{esc(p.path)}}</div>
            <div class="btn-row">
              <button type="button" class="btn primary" onclick="openProjectChat('${{esc(p.name)}}')">💬 Open Chat</button>
              <button type="button" class="btn" onclick="setProjectStatus('${{esc(p.name)}}', '${{nextStatus}}')">${{toggleLabel}}</button>
              ${{p.status !== "stopped" ? `<button type="button" class="btn danger" onclick="setProjectStatus('${{esc(p.name)}}', 'stopped')">🛑 Stop</button>` : ""}}
              <button type="button" class="btn" onclick="editProjectRole('${{esc(p.name)}}', '${{esc(p.role || "")}}')">🏷️ Role</button>
              <button type="button" class="btn" onclick="initProjectRule('${{esc(p.name)}}')">🧩 Init Rule</button>
            </div>
          </div>
        `;
      }}).join("") : '<div class="card muted">No projects registered yet.</div>';
      document.getElementById("board-projects").innerHTML = projHtml;

      const evHtml = events.length ? events.slice(0, 15).map((e) => `
        <div class="card" style="padding:8px 10px;">
          <div class="meta">
            <span class="badge ${{e.delivered ? "ok" : "err"}}">${{esc(e.event_type)}}</span>
            <strong>${{esc(e.source_project)}}</strong> &rarr; ${{esc(e.target)}}
            <span class="muted" style="font-size:11px;">${{esc(fmtTs(e.timestamp))}}</span>
          </div>
          <div class="meta muted">${{esc((e.title ? e.title + ": " : "") + (e.summary || ""))}}</div>
        </div>
      `).join("") : '<div class="card muted">No events recorded yet.</div>';
      document.getElementById("board-events").innerHTML = evHtml;

      // Populate project dropdowns
      const opts = projects.map((p) => `<option value="${{esc(p.name)}}">${{esc(p.name)}} (${{esc(p.status)}})</option>`).join("");
      const chatSel = document.getElementById("chat-project-select");
      const schedSel = document.getElementById("sched-project");
      chatSel.innerHTML = opts || '<option value="default">default</option>';
      schedSel.innerHTML = opts || '<option value="default">default</option>';
      if (state.activeProject && projects.some((p) => p.name === state.activeProject)) {{
        chatSel.value = state.activeProject;
      }} else if (projects[0]) {{
        state.activeProject = projects[0].name;
        chatSel.value = state.activeProject;
      }}

      // Digest summary
      document.getElementById("digest-summary").innerHTML = `
        <strong>Projects:</strong> ${{counts.total ?? 0}} total (${{counts.active ?? 0}} active) ·
        <strong>Runs (24h):</strong> ${{counts.runs_total ?? 0}} (✅ ${{counts.runs_success ?? 0}}, ❌ ${{counts.runs_error ?? 0}}) ·
        <strong>Alerts:</strong> ${{counts.alerts_count ?? 0}}
      `;

      // Schedules list
      const schedHtml = schedules.length ? schedules.map((t) => `
        <div class="card">
          <div class="card-head">
            <div>
              <span class="mono"><strong>${{esc(t.task_id)}}</strong></span>
              <span class="badge muted">${{esc(t.project)}}</span>
              <span class="badge ${{t.enabled ? "ok" : "warn"}}">${{t.enabled ? "ENABLED" : "PAUSED"}}</span>
            </div>
            <span class="mono">${{esc(t.kind)}} · ${{esc(t.schedule)}}</span>
          </div>
          <div class="meta">${{esc(t.prompt)}}</div>
          <div class="meta muted" style="font-size:12px;">Runs: ${{t.run_count || 0}} · Last: ${{esc(t.last_status || "never")}} · Next: ${{esc(t.enabled ? fmtTs(t.next_run_at) : "paused")}}</div>
          <div class="btn-row">
            <button type="button" class="btn" onclick="toggleSchedule('${{esc(t.task_id)}}')">${{t.enabled ? "⏸️ Pause" : "▶️ Resume"}}</button>
            <button type="button" class="btn" onclick="runSchedule('${{esc(t.task_id)}}')">▶ Run Now</button>
            <button type="button" class="btn danger" onclick="deleteSchedule('${{esc(t.task_id)}}')">🗑 Delete</button>
          </div>
        </div>
      `).join("") : '<div class="card muted">No scheduled tasks configured yet.</div>';
      document.getElementById("schedules-list").innerHTML = schedHtml;
    }}

    window.setProjectStatus = async function(name, status) {{
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/status`, {{
          method: "POST",
          body: JSON.stringify({{ status }}),
        }});
        toast(`Project ${{name}} -> ${{status}}`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.editProjectRole = async function(name, current) {{
      const role = window.prompt(`Role description for ${{name}}:`, current || "");
      if (role === null) return;
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/role`, {{
          method: "POST",
          body: JSON.stringify({{ role }}),
        }});
        toast("Role updated");
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.initProjectRule = async function(name) {{
      try {{
        const res = await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/init-rule`, {{ method: "POST", body: "{{}}" }});
        toast(`Installed rule for ${{name}}`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.openProjectChat = async function(name) {{
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/open`, {{ method: "POST", body: "{{}}" }});
      }} catch (err) {{ /* non-fatal if busy */ }}
      setHashRoute("chat", name);
    }};

    window.toggleSchedule = async function(tid) {{
      try {{
        await apiFetch(`/api/schedules/${{encodeURIComponent(tid)}}/toggle`, {{ method: "POST", body: "{{}}" }});
        toast("Schedule updated");
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.runSchedule = async function(tid) {{
      try {{
        await apiFetch(`/api/schedules/${{encodeURIComponent(tid)}}/run`, {{ method: "POST", body: "{{}}" }});
        toast(`Triggered ${{tid}}`);
      }} catch (err) {{ toast(err.message); }}
    }};

    window.deleteSchedule = async function(tid) {{
      try {{
        await apiFetch(`/api/schedules/${{encodeURIComponent(tid)}}`, {{ method: "DELETE" }});
        toast(`Deleted ${{tid}}`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    async function loadChatHistory() {{
      const proj = document.getElementById("chat-project-select").value || state.activeProject;
      if (!proj) return;
      state.activeProject = proj;
      try {{
        const res = await apiFetch(`/api/chat/history?project=${{encodeURIComponent(proj)}}`);
        const conv = res.conversation_id ? res.conversation_id.slice(0, 8) + "..." : "(new)";
        document.getElementById("chat-session-meta").textContent = `${{proj}} · conv=${{conv}} · model=${{res.model || "default"}}`;
        const box = document.getElementById("chat-messages");
        const msgs = res.messages || [];
        box.innerHTML = msgs.length ? msgs.map((m) => `
          <div class="msg ${{m.role === "user" ? "user" : "assistant"}}">
            <div class="msg-head">
              <span>${{m.role === "user" ? "🧑 You" : "🤖 agy"}} (${{esc(m.source || "web")}})</span>
              <span>${{esc(fmtTs(m.timestamp))}}</span>
            </div>
            <div class="msg-body">${{renderMdLite(m.text)}}</div>
          </div>
        `).join("") : '<div class="card muted">No shared messages recorded for this project yet.</div>';
        box.scrollTop = box.scrollHeight;
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    async function sendChatPrompt() {{
      const input = document.getElementById("chat-input");
      const prompt = input.value.trim();
      const proj = document.getElementById("chat-project-select").value || state.activeProject;
      if (!prompt || !proj || state.isStreaming) return;

      state.isStreaming = true;
      input.value = "";
      document.getElementById("btn-chat-send").disabled = true;
      document.getElementById("btn-chat-steer").style.display = "inline-flex";
      document.getElementById("btn-chat-stop").style.display = "inline-flex";

      const box = document.getElementById("chat-messages");
      const emptyCard = box.querySelector(".card.muted");
      if (emptyCard) emptyCard.remove();

      // 1. Optimistic user message bubble rendered instantaneously
      const userBubble = document.createElement("div");
      userBubble.className = "msg user";
      userBubble.innerHTML = `
        <div class="msg-head">
          <span>🧑 You (web)</span>
          <span>Just now</span>
        </div>
        <div class="msg-body">${{renderMdLite(prompt)}}</div>
      `;
      box.appendChild(userBubble);

      // 2. Live streaming assistant bubble directly inside #chat-messages
      const liveBubble = document.createElement("div");
      liveBubble.className = "msg assistant";
      liveBubble.innerHTML = `
        <div class="msg-head">
          <span>🤖 agy (streaming)</span>
          <span class="live-stat">⏳ Contacting agy... (0.0s)</span>
        </div>
        <div class="tool-log" style="display:none;"></div>
        <div class="msg-body"><span class="muted">Waiting for response...</span></div>
      `;
      box.appendChild(liveBubble);
      box.scrollTop = box.scrollHeight;

      const sStat = liveBubble.querySelector(".live-stat");
      const sTools = liveBubble.querySelector(".tool-log");
      const sText = liveBubble.querySelector(".msg-body");

      const startedAt = Date.now();
      let phaseLabel = "⏳ Contacting agy...";
      let isFinished = false;
      const timerId = setInterval(() => {{
        if (!isFinished) {{
          const elapsed = ((Date.now() - startedAt) / 1000).toFixed(1);
          sStat.textContent = `${{phaseLabel}} (${{elapsed}}s)`;
        }}
      }}, 200);

      const toolNodes = new Map();
      let fallbackToolIdx = 0;
      let accText = "";
      let streamStarted = false;
      try {{
        const resp = await fetch("/api/chat/send", {{
          method: "POST",
          credentials: "same-origin",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ project: proj, prompt }}),
        }});
        if (resp.status === 401 && AUTH_REQUIRED) {{
          document.getElementById("auth-overlay").classList.add("open");
          throw new Error("Authentication required");
        }}
        if (!resp.ok) {{
          const errJson = await resp.json().catch(() => ({{}}));
          throw new Error(errJson.error || ("HTTP " + resp.status));
        }}
        streamStarted = true;

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buf = "";
        while (true) {{
          const {{ value, done }} = await reader.read();
          if (done) break;
          buf += decoder.decode(value, {{ stream: true }});
          const blocks = buf.split("\\n\\n");
          buf = blocks.pop() || "";
          for (const block of blocks) {{
            const dataLines = block.split("\\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6));
            if (!dataLines.length) continue;
            const ev = JSON.parse(dataLines.join("\\n"));
            if (ev.type === "start") {{
              phaseLabel = "🧠 Thinking...";
            }} else if (ev.type === "init") {{
              phaseLabel = "🧠 Thinking...";
            }} else if (ev.type === "status") {{
              phaseLabel = "🧠 " + (ev.text || "Thinking...");
            }} else if (ev.type === "ping") {{
              // Timer updates elapsed clock smoothly; keepalive keeps stream open
            }} else if (ev.type === "tool") {{
              phaseLabel = "⚙️ Running tools...";
              sTools.style.display = "block";
              const key = ev.step_index !== null && ev.step_index !== undefined
                ? String(ev.step_index)
                : ("t_" + (fallbackToolIdx++));
              let row = toolNodes.get(key);
              if (!row) {{
                row = document.createElement("div");
                toolNodes.set(key, row);
                sTools.appendChild(row);
              }}
              row.textContent = ev.summary || ev.tool_name || "tool";
            }} else if (ev.type === "text_delta") {{
              phaseLabel = "✍️ Streaming...";
              accText += ev.text || "";
              const cleaned = stripStreamingProtocolTags(accText);
              sText.innerHTML = cleaned ? renderMdLite(cleaned) : '<span class="muted">Preparing output...</span>';
            }} else if (ev.type === "done") {{
              isFinished = true;
              if (ev.text) accText = ev.text;
              const cleanedDone = stripStreamingProtocolTags(accText);
              sText.innerHTML = renderMdLite(cleanedDone || accText);
              sStat.textContent = "✅ Done (" + (ev.duration_seconds || 0).toFixed(1) + "s)";
            }} else if (ev.type === "error") {{
              isFinished = true;
              sStat.textContent = "⚠️ Error";
              sText.innerHTML = `<span style="color:#ef4444;">${{esc(ev.error || "Unknown error")}}</span>`;
            }}
            box.scrollTop = box.scrollHeight;
          }}
        }}
      }} catch (err) {{
        isFinished = true;
        if (streamStarted) {{
          sStat.textContent = "🔄 Reconnecting (turn still running on server)...";
        }} else {{
          sStat.textContent = "⚠️ Error";
          toast(err.message);
        }}
      }} finally {{
        isFinished = true;
        clearInterval(timerId);
        state.isStreaming = false;
        document.getElementById("btn-chat-send").disabled = false;
        document.getElementById("btn-chat-steer").style.display = "none";
        document.getElementById("btn-chat-stop").style.display = "none";
        setTimeout(() => {{
          loadChatHistory();
          refreshState();
        }}, 500);
      }}
    }}

    async function loadReportsAndLogs() {{
      try {{
        const [repRes, logRes] = await Promise.all([
          apiFetch("/api/reports"),
          apiFetch("/api/logs"),
        ]);
        const reps = repRes.reports || [];
        document.getElementById("reports-list").innerHTML = reps.length ? reps.map((r) => `
          <div class="card">
            <div class="card-head">
              <strong>${{esc(r.filename)}}</strong>
              <span class="muted" style="font-size:12px;">${{Math.round((r.size || 0) / 1024)}} KB · ${{esc(fmtTs(r.mtime))}}</span>
            </div>
            <div class="btn-row">
              <a class="btn primary" href="${{esc(r.url)}}" target="_blank" rel="noopener noreferrer">🌐 Open Report</a>
            </div>
          </div>
        `).join("") : '<div class="card muted">No saved HTML reports in runtime/artifacts/.</div>';

        document.getElementById("logs-errors").textContent = (logRes.errors || []).join("\\n") || "(no recent errors)";
        document.getElementById("logs-traces").textContent = (logRes.traces || []).join("\\n") || "(no recent traces)";
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    document.querySelectorAll(".tab-btn").forEach((btn) => {{
      btn.addEventListener("click", () => setHashRoute(btn.dataset.tab, btn.dataset.tab === "chat" ? state.activeProject : ""));
    }});
    window.addEventListener("hashchange", applyHashRoute);

    document.getElementById("btn-refresh-all").addEventListener("click", () => {{
      refreshState();
      if (state.activeTab === "chat") loadChatHistory();
      if (state.activeTab === "reports") loadReportsAndLogs();
    }});
    document.getElementById("btn-board-refresh").addEventListener("click", refreshState);
    document.getElementById("btn-refresh-digest").addEventListener("click", refreshState);
    document.getElementById("btn-reports-refresh").addEventListener("click", loadReportsAndLogs);

    document.getElementById("chat-project-select").addEventListener("change", (e) => {{
      setHashRoute("chat", e.target.value);
    }});

    async function updateTelegramSyncMode(payload, successMsg) {{
      try {{
        await apiFetch("/api/settings/telegram-sync", {{
          method: "POST",
          body: JSON.stringify(payload),
        }});
        toast(successMsg);
        await refreshState();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    document.getElementById("btn-privacy-toggle").addEventListener("click", () => {{
      const nextPrivacy = !(state.data && state.data.privacy_mode);
      updateTelegramSyncMode(
        {{ privacy_mode: nextPrivacy }},
        nextPrivacy ? "Privacy Mode ON (Telegram receives URL only)" : "Privacy Mode OFF"
      );
    }});

    document.getElementById("chat-sync-mode").addEventListener("change", (e) => {{
      const val = e.target.value;
      updateTelegramSyncMode(
        {{ mode: val }},
        "Telegram sync: " + val
      );
    }});
    document.getElementById("btn-chat-send").addEventListener("click", sendChatPrompt);
    document.getElementById("chat-input").addEventListener("keydown", (e) => {{
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {{
        e.preventDefault();
        sendChatPrompt();
      }}
    }});
    document.getElementById("btn-chat-steer").addEventListener("click", async () => {{
      const inst = window.prompt("Steer instruction for running turn:");
      if (!inst) return;
      try {{
        await apiFetch("/api/chat/steer", {{ method: "POST", body: JSON.stringify({{ instruction: inst }}) }});
        toast("Steering injected");
      }} catch (err) {{ toast(err.message); }}
    }});
    document.getElementById("btn-chat-stop").addEventListener("click", async () => {{
      try {{
        await apiFetch("/api/chat/stop", {{ method: "POST", body: "{{}}" }});
        toast("Stop requested");
      }} catch (err) {{ toast(err.message); }}
    }});

    document.getElementById("btn-sched-add").addEventListener("click", async () => {{
      const project = document.getElementById("sched-project").value;
      const kind = document.getElementById("sched-kind").value;
      const schedule = document.getElementById("sched-spec").value.trim();
      const prompt = document.getElementById("sched-prompt").value.trim();
      if (!schedule || !prompt) {{
        toast("Please enter both schedule and prompt");
        return;
      }}
      try {{
        await apiFetch("/api/schedules", {{
          method: "POST",
          body: JSON.stringify({{ project, kind, schedule, prompt }}),
        }});
        document.getElementById("sched-spec").value = "";
        document.getElementById("sched-prompt").value = "";
        toast("Schedule created");
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }});

    document.getElementById("btn-auth-submit").addEventListener("click", async () => {{
      const tok = document.getElementById("auth-token-input").value.trim();
      const errEl = document.getElementById("auth-error");
      errEl.style.display = "none";
      try {{
        await fetch("/api/auth", {{
          method: "POST",
          credentials: "same-origin",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ token: tok }}),
        }}).then(async (r) => {{
          const j = await r.json();
          if (!r.ok || !j.ok) throw new Error(j.error || "Invalid token");
        }});
        document.getElementById("auth-overlay").classList.remove("open");
        toast("Unlocked");
        await refreshState();
        applyHashRoute();
        connectEventStream();
      }} catch (err) {{
        errEl.textContent = err.message;
        errEl.style.display = "block";
      }}
    }});

    let eventSource = null;
    let eventReconnectTimer = null;
    function connectEventStream() {{
      if (eventSource || typeof EventSource === "undefined") return;
      if (eventReconnectTimer) {{
        clearTimeout(eventReconnectTimer);
        eventReconnectTimer = null;
      }}
      try {{
        eventSource = new EventSource("/api/events", {{ withCredentials: true }});
        eventSource.onmessage = (msg) => {{
          try {{
            const ev = JSON.parse(msg.data);
            if (!ev || ev.type === "connected") return;
            if (ev.type === "project.updated" || ev.type === "schedule.updated" || ev.type === "notification" || ev.type === "settings.updated") {{
              refreshState();
            }} else if (
              ev.type === "turn.done" ||
              ev.type === "turn.error" ||
              (ev.type === "message.user" && ev.source !== "web")
            ) {{
              if (state.activeTab === "chat" && !state.isStreaming && (!ev.project || ev.project === state.activeProject)) {{
                loadChatHistory();
              }}
              refreshState();
            }}
          }} catch (e) {{}}
        }};
        eventSource.onerror = () => {{
          if (eventSource) {{
            eventSource.close();
            eventSource = null;
          }}
          if (!eventReconnectTimer) {{
            eventReconnectTimer = setTimeout(() => {{
              eventReconnectTimer = null;
              if (state.data) connectEventStream();
            }}, 3000);
          }}
        }};
      }} catch (e) {{}}
    }}

    document.addEventListener("visibilitychange", () => {{
      if (document.visibilityState === "visible" && state.data) {{
        if (!eventSource) connectEventStream();
        refreshState();
        if (state.activeTab === "chat" && !state.isStreaming) {{
          loadChatHistory();
        }}
      }}
    }});

    refreshState().then(() => {{
      applyHashRoute();
      if (state.data) connectEventStream();
    }});
  </script>
</body>
</html>
"""
