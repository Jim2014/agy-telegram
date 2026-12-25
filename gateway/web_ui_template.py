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
      --code-head-bg: #e2e8f0;
      --topbar-h: 52px;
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
        --code-bg: #0d1520;
        --code-head-bg: #1c2736;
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
      line-height: 1.48;
      min-height: 100dvh;
      overflow-x: clip;
    }}
    body.tab-chat {{
      height: 100dvh;
      overflow: hidden;
    }}
    body.sub-page .topbar {{
      position: fixed;
      top: 0;
      left: 0;
      right: 0;
    }}
    body.sub-page main {{
      padding-top: 62px;
    }}
    .topbar {{
      position: sticky;
      top: 0;
      z-index: 40;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 7px 10px;
    }}
    .topbar-row {{
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
    }}
    .topbar-row select {{
      padding: 6px 8px;
      font-size: 13px;
      height: 36px;
    }}
    .menu-btn {{
      position: relative;
      height: 36px;
      min-width: 36px;
      font-size: 16px;
      line-height: 1;
    }}
    .busy-dot {{
      display: none;
      position: absolute;
      top: 5px;
      right: 5px;
      width: 7px;
      height: 7px;
      border-radius: 999px;
      background: #f59e0b;
    }}
    .busy-dot.active {{ display: block; }}
    .conn-dot {{
      flex: 0 0 auto;
      width: 8px;
      height: 8px;
      border-radius: 999px;
      background: #22c55e;
      box-shadow: 0 0 0 2px rgba(34, 197, 94, 0.2);
      cursor: pointer;
    }}
    .conn-dot.offline {{
      background: #ef4444;
      box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.25);
      animation: conn-pulse 1.2s ease-in-out infinite;
    }}
    @keyframes conn-pulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    .nav-menu {{
      display: none;
      position: fixed;
      inset: 0;
      z-index: 60;
      overflow-y: auto;
      overscroll-behavior: contain;
      background: var(--bg);
      padding: 0 12px calc(16px + env(safe-area-inset-bottom));
    }}
    .nav-menu-head, .subbar {{
      display: flex;
      align-items: center;
      gap: 10px;
      min-height: 36px;
    }}
    .nav-menu-head {{
      position: sticky;
      top: 0;
      z-index: 2;
      padding: 8px 0;
      margin-bottom: 8px;
      background: var(--bg);
      border-bottom: 1px solid var(--border);
    }}
    .nav-title {{ flex: 1 1 auto; font-size: 17px; font-weight: 700; }}
    .subbar {{ display: none; }}
    body.sub-page .topbar-row {{ display: none; }}
    body.sub-page .subbar {{ display: flex; }}
    body.menu-open {{ overflow: hidden; }}
    .menu-quota {{ margin: 4px 0 10px; }}
    .menu-controls-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      padding: 8px 0;
      border-top: 1px solid var(--border);
    }}
    .menu-ctrl label {{
      display: block;
      font-size: 10.5px;
      color: var(--muted);
      margin-bottom: 2px;
      font-weight: 600;
    }}
    .menu-ctrl select {{
      padding: 5px 7px;
      font-size: 12px;
    }}
    .usage-meta {{
      font-size: 11px;
      color: var(--muted);
      padding: 4px 0 2px;
    }}
    .nav-menu.open {{ display: block; }}
    .nav-menu-list {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      margin-bottom: 8px;
    }}
    .menu-item {{
      display: flex;
      align-items: center;
      gap: 10px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      font-weight: 600;
      font-size: 14px;
      min-height: 58px;
      padding: 8px 12px;
      border-radius: 10px;
      cursor: pointer;
      text-align: left;
      white-space: nowrap;
      overflow: hidden;
    }}
    .menu-item:active {{ filter: brightness(1.15); }}
    .menu-item-wide {{ grid-column: 1 / -1; }}
    .mi-txt {{ flex: 1 1 auto; min-width: 0; display: flex; flex-direction: column; overflow: hidden; }}
    .mi-sub {{
      font-size: 11px;
      font-weight: 500;
      color: var(--muted);
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .menu-item[aria-selected="true"] .mi-sub {{ color: var(--accent-fg); opacity: 0.85; }}
    .mi-ico {{
      flex-shrink: 0;
      width: 28px;
      height: 28px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 17px;
      border-radius: 8px;
      background: var(--bg);
    }}
    .mi-lbl {{ flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; }}
    .mi-meta {{
      flex-shrink: 0;
      font-size: 11px;
      font-weight: 500;
      color: var(--muted);
    }}
    .menu-item[aria-selected="true"] {{
      border-color: var(--accent);
      background: var(--accent);
      color: var(--accent-fg);
    }}
    .menu-item[aria-selected="true"] .mi-ico {{ background: rgba(255, 255, 255, 0.22); }}
    .menu-item[aria-selected="true"] .mi-meta {{ color: var(--accent-fg); opacity: 0.85; }}
    .settings-field {{ margin-bottom: 12px; }}
    .settings-field label {{
      display: block;
      font-size: 13px;
      font-weight: 700;
      margin-bottom: 4px;
    }}
    .settings-field select {{ font-size: 15px; padding: 9px 10px; }}
    .settings-hint {{ font-size: 12px; color: var(--muted); margin-top: 3px; }}
    .quota-group-title {{
      font-size: 13px;
      font-weight: 700;
      margin: 0 0 8px;
    }}
    .quota-row {{ margin-bottom: 12px; }}
    .quota-row:last-child {{ margin-bottom: 0; }}
    .quota-head {{
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      gap: 8px;
      font-size: 13px;
      font-weight: 600;
    }}
    .quota-pct {{ font-size: 12px; color: var(--muted); font-weight: 500; flex-shrink: 0; }}
    .quota-bar {{
      height: 10px;
      border-radius: 999px;
      background: var(--muted-bg);
      overflow: hidden;
      margin: 5px 0 3px;
    }}
    .quota-fill {{ height: 100%; border-radius: 999px; background: #22c55e; }}
    .quota-fill.warn {{ background: #f59e0b; }}
    .quota-fill.crit {{ background: #ef4444; }}
    .quota-foot {{ font-size: 11px; color: var(--muted); }}
    .stat-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }}
    .stat-grid .stat {{
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
      min-width: 0;
    }}
    .stat .stat-v {{ font-size: 15px; font-weight: 700; overflow-wrap: anywhere; }}
    .stat .stat-l {{ font-size: 11px; color: var(--muted); }}
    .nav-menu-foot {{
      border-top: 1px solid var(--border);
      padding-top: 8px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }}
    .nav-session-meta {{
      flex: 1 1 100%;
      min-width: 0;
      font-size: 11px;
      color: var(--muted);
      word-break: break-word;
    }}
    .menu-backdrop {{
      display: none !important;
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.6);
      z-index: 35;
    }}
    .menu-backdrop.open {{ display: block; }}
    .status-pill {{
      font-size: 11px;
      font-weight: 600;
      padding: 3px 8px;
      border-radius: 999px;
      background: var(--ok-bg);
      color: var(--ok-fg);
      white-space: nowrap;
    }}
    .status-pill.busy {{ background: var(--warn-bg); color: var(--warn-fg); }}
    main {{
      max-width: 980px;
      margin: 0 auto;
      padding: 12px 10px 44px;
    }}
    body.tab-chat main {{
      padding: 6px 10px 0;
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    #panel-chat.active {{
      display: flex;
      flex-direction: column;
      height: calc(100dvh - var(--topbar-h, 52px));
      min-height: 0;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 8px;
      margin-bottom: 12px;
    }}
    @media (min-width: 640px) {{
      .kpi-grid {{ grid-template-columns: repeat(4, 1fr); }}
    }}
    .kpi {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 11px;
    }}
    .kpi-val {{ font-size: 20px; font-weight: 700; line-height: 1.2; }}
    .kpi-lbl {{ font-size: 11px; color: var(--muted); margin-top: 2px; }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 11px;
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
      justify-content: center;
      gap: 4px;
      white-space: nowrap;
      flex-shrink: 0;
    }}
    .btn.compact {{ padding: 5px 8px; font-size: 12px; }}
    .btn.icon-btn {{ padding: 6px 8px; }}
    .btn.primary {{ background: var(--accent); border-color: var(--accent); color: var(--accent-fg); }}
    .btn.danger {{ border-color: #ef4444; color: #ef4444; }}
    .btn.privacy-on {{ background: var(--ok-bg); border-color: var(--ok-fg); color: var(--ok-fg); }}
    .btn:disabled {{ opacity: 0.5; cursor: not-allowed; }}
    .privacy-banner {{
      display: none;
      margin: 0 0 6px;
      padding: 5px 9px;
      border-radius: 8px;
      background: var(--ok-bg);
      color: var(--ok-fg);
      font-size: 11.5px;
      font-weight: 600;
      flex-shrink: 0;
    }}
    .section-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin: 12px 0 8px;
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
    .sched-row {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      margin-bottom: 8px;
    }}
    .sched-stack {{
      display: flex;
      flex-direction: column;
      gap: 8px;
    }}
    .proj-roots-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin-bottom: 6px;
      font-size: 12px;
      color: var(--muted);
    }}
    .proj-roots-bar {{
      display: flex;
      gap: 6px;
      overflow-x: auto;
      padding-bottom: 6px;
      margin-bottom: 8px;
      -webkit-overflow-scrolling: touch;
    }}
    .root-chip {{
      display: inline-flex;
      align-items: center;
      gap: 5px;
      flex: 0 0 auto;
      padding: 5px 10px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
    }}
    .root-chip.active {{
      border-color: var(--accent);
      background: rgba(59, 130, 246, 0.16);
      color: var(--text);
      font-weight: 600;
    }}
    .root-chip-del {{
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: 13px;
      line-height: 1;
      padding: 0 2px;
      cursor: pointer;
    }}
    .seg-tabs {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4px;
      padding: 3px;
      border-radius: 10px;
      background: var(--bg);
      border: 1px solid var(--border);
      margin-bottom: 8px;
    }}
    .seg-tab {{
      border: 0;
      border-radius: 8px;
      padding: 6px 8px;
      font: inherit;
      font-size: 12px;
      font-weight: 600;
      background: transparent;
      color: var(--muted);
      cursor: pointer;
      white-space: nowrap;
    }}
    .seg-tabs-3 {{
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }}
    .ws-subtabs-sticky {{
      position: sticky;
      top: var(--topbar-h, 52px);
      z-index: 25;
      background: var(--bg);
      padding: 6px 0 8px;
      margin: -4px 0 8px;
    }}
    .crumb-link {{
      background: none;
      border: 0;
      padding: 2px 4px;
      margin: 0;
      font: inherit;
      color: var(--accent, #3b82f6);
      cursor: pointer;
      border-radius: 4px;
    }}
    .crumb-link:hover {{
      text-decoration: underline;
      background: var(--surface-2);
    }}
    .crumb-sep {{
      color: var(--muted);
      margin: 0 2px;
      user-select: none;
    }}
    .crumb-cur {{
      font-weight: 600;
      color: var(--text);
      padding: 2px 4px;
    }}
    .seg-tab.active {{
      background: var(--surface);
      color: var(--text);
      box-shadow: 0 1px 3px rgba(0,0,0,0.2);
    }}
    .proj-search-row {{
      display: flex;
      gap: 6px;
      align-items: center;
    }}
    .proj-search-row input {{
      flex: 1 1 auto;
      min-width: 0;
    }}
    .scope-toggle {{
      display: inline-flex;
      flex: 0 0 auto;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: var(--bg);
    }}
    .scope-btn {{
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: 11px;
      font-weight: 600;
      padding: 7px 8px;
      cursor: pointer;
      white-space: nowrap;
    }}
    .scope-btn.active {{
      background: var(--accent);
      color: #fff;
    }}
    .dir-crumb-bar {{
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      color: var(--muted);
    }}
    .dir-cur-path {{
      flex: 1 1 auto;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 11px;
    }}
    .dir-browser-list {{
      max-height: 44vh;
      min-height: 180px;
      overflow-y: auto;
      border: 1px solid var(--border);
      border-radius: 10px;
      background: var(--bg);
      -webkit-overflow-scrolling: touch;
    }}
    .dir-item {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      cursor: pointer;
      font-size: 13px;
    }}
    .dir-item:last-child {{ border-bottom: 0; }}
    .dir-item.selected {{
      background: rgba(59, 130, 246, 0.16);
    }}
    .dir-item-main {{
      display: flex;
      flex-direction: column;
      min-width: 0;
      flex: 1 1 auto;
    }}
    .dir-item-title {{
      display: flex;
      align-items: center;
      gap: 6px;
      min-width: 0;
    }}
    .dir-item-name {{
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-weight: 500;
    }}
    .dir-item-sub {{
      font-size: 11px;
      color: var(--muted);
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .dir-badge {{
      font-size: 10px;
      padding: 1px 5px;
      border-radius: 999px;
      border: 1px solid var(--border);
      color: var(--muted);
      flex: 0 0 auto;
    }}
    .dir-badge.registered {{
      border-color: var(--accent);
      color: var(--accent);
    }}
    .dir-enter-btn {{
      flex: 0 0 auto;
      padding: 4px 9px;
      font-size: 13px;
      border-radius: 7px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      cursor: pointer;
    }}
    .dir-empty {{
      padding: 14px;
      text-align: center;
      color: var(--muted);
      font-size: 12px;
    }}
    @media (max-width: 520px) {{
      .btn-full-mobile {{ width: 100%; }}
    }}
    #chat-project-select {{ display: none; }}
    #btn-ws-switcher {{
      flex: 1 1 auto;
      min-width: 0;
      display: inline-flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      height: 36px;
      padding: 0 10px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      color: var(--text);
      font: inherit;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }}
    #btn-ws-switcher .ws-sw-lbl {{
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
    }}
    #ws-switcher-overlay {{
      position: fixed;
      inset: 0;
      z-index: 960;
      background: var(--surface);
      display: none;
      align-items: stretch;
      justify-content: center;
      padding: 0;
    }}
    #ws-switcher-overlay.open {{ display: flex; }}
    .ws-sw-sheet {{
      width: 100%;
      height: 100dvh;
      max-height: 100dvh;
      display: flex;
      flex-direction: column;
      background: var(--surface);
      color: var(--text);
      border: 0;
      border-radius: 0;
      padding: calc(12px + env(safe-area-inset-top, 0px)) 14px calc(12px + env(safe-area-inset-bottom, 0px));
      box-shadow: none;
    }}
    .ws-sw-list {{
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
      flex: 1 1 auto;
      margin: 8px 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }}
    .ws-sw-sec-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      width: 100%;
      border: 0;
      background: transparent;
      color: var(--muted);
      font: inherit;
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.02em;
      padding: 6px 4px 4px;
      cursor: pointer;
      user-select: none;
    }}
    .ws-sw-item {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      width: 100%;
      text-align: left;
      border: 1px solid transparent;
      border-radius: 10px;
      background: var(--surface-2);
      color: var(--text);
      padding: 8px 10px;
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }}
    .ws-sw-item.active {{
      border-color: var(--accent, #3b82f6);
      background: var(--bg);
      font-weight: 600;
    }}
    .ws-sw-more {{
      border: 0;
      background: transparent;
      color: var(--accent, #3b82f6);
      font: inherit;
      font-size: 12px;
      font-weight: 600;
      padding: 5px 6px;
      text-align: left;
      cursor: pointer;
    }}
    @media (min-width: 640px) {{
      #ws-switcher-overlay {{
        align-items: center;
        background: rgba(15, 23, 42, 0.65);
        backdrop-filter: blur(2px);
        padding: 16px;
      }}
      .ws-sw-sheet {{
        max-width: 480px;
        height: auto;
        max-height: 84dvh;
        border: 1px solid var(--border);
        border-radius: 16px;
        padding: 14px 16px;
        box-shadow: 0 18px 40px rgba(0, 0, 0, 0.35);
      }}
    }}
    #chat-sync-mode {{ flex: 0 0 auto; width: auto; max-width: 132px; }}
    .chat-box {{
      flex: 1 1 auto;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 8px;
      overflow-y: auto;
      padding: 2px 2px 10px;
      margin-bottom: 0;
    }}
    .msg {{
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 9px 11px;
      background: var(--surface);
      max-width: 100%;
      word-break: break-word;
    }}
    .msg.user {{
      align-self: flex-end;
      max-width: 88%;
      background: var(--surface-2);
      border-color: var(--accent);
    }}
    .msg.assistant {{
      align-self: flex-start;
      width: 100%;
    }}
    .msg-head {{
      font-size: 11px;
      color: var(--muted);
      margin-bottom: 5px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
    }}
    .msg-body {{ font-size: 14px; line-height: 1.5; }}
    .msg-body p.md-p {{ margin: 0 0 8px; }}
    .msg-body p.md-p:last-child {{ margin-bottom: 0; }}
    .msg-body .md-h {{
      margin: 10px 0 5px;
      font-weight: 700;
      line-height: 1.3;
    }}
    .msg-body .md-h:first-child {{ margin-top: 2px; }}
    .msg-body .md-h1 {{ font-size: 17px; }}
    .msg-body .md-h2 {{ font-size: 15.5px; }}
    .msg-body .md-h3, .msg-body .md-h4 {{ font-size: 14px; color: var(--accent); }}
    .msg-body ul.md-list, .msg-body ol.md-list {{
      margin: 4px 0 8px;
      padding-left: 20px;
    }}
    .msg-body li {{ margin: 3px 0; }}
    .msg-body blockquote {{
      margin: 6px 0;
      padding: 4px 10px;
      border-left: 3px solid var(--accent);
      background: var(--surface-2);
      color: var(--muted);
      border-radius: 0 6px 6px 0;
    }}
    .msg-body hr.md-hr {{
      border: none;
      border-top: 1px solid var(--border);
      margin: 10px 0;
    }}
    .msg-body a.md-link {{
      color: var(--accent);
      text-decoration: underline;
      text-underline-offset: 2px;
      word-break: break-all;
    }}
    .file-chip {{
      display: inline-flex;
      align-items: center;
      gap: 3px;
      background: var(--code-bg);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 1px 6px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      color: var(--text);
    }}
    .code-block {{
      margin: 8px 0;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: var(--code-bg);
    }}
    .code-head {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 4px 8px;
      background: var(--code-head-bg);
      font-size: 11px;
      color: var(--muted);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .code-copy {{
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      border-radius: 5px;
      padding: 2px 7px;
      font-size: 11px;
      cursor: pointer;
    }}
    .code-block pre {{
      margin: 0;
      padding: 9px 10px;
      overflow-x: auto;
      font-size: 12px;
      line-height: 1.45;
      -webkit-overflow-scrolling: touch;
    }}
    .code-block pre code {{
      background: transparent;
      padding: 0;
      border-radius: 0;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
    }}
    .msg-body code {{
      background: var(--code-bg);
      padding: 1px 5px;
      border-radius: 4px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12.5px;
    }}
    .md-table-wrap {{
      overflow-x: auto;
      margin: 8px 0;
      border: 1px solid var(--border);
      border-radius: 8px;
      -webkit-overflow-scrolling: touch;
    }}
    .md-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12.5px;
    }}
    .md-table th, .md-table td {{
      padding: 6px 8px;
      border-bottom: 1px solid var(--border);
      border-right: 1px solid var(--border);
      text-align: left;
      white-space: nowrap;
    }}
    .md-table th:last-child, .md-table td:last-child {{ border-right: none; }}
    .md-table th {{ background: var(--surface-2); font-weight: 700; }}
    .action-chips {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-top: 8px;
      padding-top: 8px;
      border-top: 1px dashed var(--border);
    }}
    .action-chip {{
      border: 1px solid var(--accent);
      background: transparent;
      color: var(--accent);
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }}
    .tool-panel {{
      margin: 4px 0 6px;
    }}
    .tool-panel-head {{
      font-size: 11px;
      color: var(--muted);
      font-weight: 600;
      margin-bottom: 3px;
    }}
    .tool-log {{
      font-size: 12px;
      line-height: 1.35;
      color: var(--muted);
      border-left: 2px solid var(--accent);
      padding-left: 8px;
      margin: 4px 0 6px;
      max-height: 102px;
      overflow-y: auto;
      -webkit-overflow-scrolling: touch;
    }}
    .tool-log div {{
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .tool-details {{
      margin: 4px 0 6px;
      font-size: 12px;
      color: var(--muted);
    }}
    .tool-details summary {{
      cursor: pointer;
      user-select: none;
      font-weight: 600;
      padding: 2px 0;
    }}
    .chat-composer {{
      flex-shrink: 0;
      background: var(--bg);
      border-top: 1px solid var(--border);
      padding: 7px 0 calc(8px + env(safe-area-inset-bottom));
    }}
    .composer-row {{
      display: flex;
      align-items: flex-end;
      gap: 6px;
    }}
    #chat-input {{
      flex: 1 1 auto;
      min-width: 0;
      min-height: 40px;
      max-height: 120px;
      resize: none;
      padding: 8px 10px;
      line-height: 1.35;
      border-radius: 10px;
      background: var(--surface);
    }}
    .composer-btn {{
      height: 40px;
      padding: 0 12px;
      border-radius: 10px;
    }}
    .attach-btn {{
      width: 40px;
      padding: 0;
      flex-shrink: 0;
      font-size: 18px;
    }}
    .pending-attachments {{
      display: none;
      gap: 6px;
      overflow-x: auto;
      padding: 0 0 7px;
      -webkit-overflow-scrolling: touch;
    }}
    .pending-attachments.has-items {{ display: flex; }}
    .att-chip {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
      max-width: 220px;
      padding: 4px 6px 4px 4px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface-2);
      font-size: 12px;
    }}
    .att-chip.uploading {{ opacity: 0.6; }}
    .att-chip img, .att-chip .att-icon {{
      width: 28px;
      height: 28px;
      border-radius: 5px;
      object-fit: cover;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      background: var(--surface);
    }}
    .att-chip .att-name {{
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
      min-width: 0;
    }}
    .att-chip .att-x {{
      border: 0;
      background: transparent;
      color: var(--muted);
      font-size: 15px;
      cursor: pointer;
      padding: 0 3px;
    }}
    .src-badge {{
      display: inline-block;
      flex-shrink: 0;
      padding: 1px 6px;
      border-radius: 999px;
      border: 1px solid var(--border);
      font-size: 10px;
      font-weight: 600;
      color: var(--muted);
      background: var(--surface-2);
    }}
    .skill-item {{
      padding: 7px 0;
      border-top: 1px solid var(--border);
      font-size: 13px;
      overflow-wrap: anywhere;
    }}
    .skill-item:first-child {{ border-top: 0; }}
    .skill-item .skill-desc {{
      color: var(--muted);
      font-size: 12px;
      margin-top: 2px;
    }}
    .skill-group > summary {{
      cursor: pointer;
      user-select: none;
      font-weight: 700;
      font-size: 13px;
    }}
    .msg-meta-bar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 3px 5px;
      margin-top: 6px;
      padding-top: 5px;
      border-top: 1px dashed var(--border);
      font-size: 10.5px;
      color: var(--muted);
      line-height: 1.25;
    }}
    .meta-kv {{
      display: inline-flex;
      align-items: center;
      gap: 1px;
      white-space: nowrap;
    }}
    .meta-kv.meta-model {{
      display: inline-block;
      max-width: 135px;
      overflow: hidden;
      text-overflow: ellipsis;
      vertical-align: bottom;
    }}
    .meta-kv.warn {{ color: #f59e0b; font-weight: 600; }}
    .meta-kv.crit {{ color: #ef4444; font-weight: 600; }}
    .msg-attachments {{
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      margin-top: 5px;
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
    .file-row {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 8px 10px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 9px;
      margin-bottom: 6px;
    }}
    .file-main {{
      display: flex;
      align-items: center;
      gap: 7px;
      min-width: 0;
      flex: 1 1 auto;
      cursor: pointer;
    }}
    .file-name {{
      font-weight: 600;
      font-size: 13px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .file-chip {{
      cursor: pointer;
    }}
    .msg-foot {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      margin-top: 7px;
    }}
    .btn-msg-settings {{
      padding: 3px 8px;
      font-size: 12px;
      border-radius: 999px;
      opacity: 0.78;
    }}
    .btn-msg-settings:hover {{
      opacity: 1;
    }}
    #proj-settings-overlay {{
      position: fixed;
      inset: 0;
      z-index: 950;
      background: rgba(15, 23, 42, 0.65);
      backdrop-filter: blur(2px);
      display: none;
      align-items: flex-end;
      justify-content: center;
      padding: 12px;
    }}
    #proj-settings-overlay.open {{
      display: flex;
    }}
    .proj-settings-sheet {{
      width: 100%;
      max-width: 460px;
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 14px 16px 16px;
      box-shadow: 0 18px 40px rgba(0, 0, 0, 0.35);
    }}
    @media (min-width: 640px) {{
      #proj-settings-overlay {{
        align-items: center;
      }}
    }}
    .btn-voice-play {{
      padding: 3px 9px;
      font-size: 11.5px;
      border-radius: 999px;
    }}
    .voice-audio {{
      width: 100%;
      height: 34px;
      margin-top: 6px;
    }}
    #toast {{
      position: fixed;
      bottom: 64px;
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
      max-width: 90vw;
      text-align: center;
    }}
    #toast.show {{ opacity: 0.95; }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-row">
      <button type="button" class="btn icon-btn menu-btn" id="btn-menu-toggle" aria-expanded="false" aria-controls="nav-menu" title="Menu">☰<span class="busy-dot" id="menu-busy-dot"></span></button>
      <select id="chat-project-select" aria-label="Active Project"></select>
      <button type="button" id="btn-ws-switcher" aria-label="Switch workspace" aria-haspopup="dialog" aria-expanded="false">
        <span class="ws-sw-lbl" id="ws-sw-cur-label">📁 default</span>
        <span style="display:inline-flex;align-items:center;gap:4px;flex-shrink:0;">
          <span id="ws-sw-busy-dot" style="display:none;width:7px;height:7px;border-radius:999px;background:#f59e0b;"></span>
          <span class="muted" style="font-size:11px;">▾</span>
        </span>
      </button>
      <a id="btn-proj-app-link" class="btn compact" target="_blank" rel="noopener noreferrer" style="display:none;flex:0 0 auto;text-decoration:none;" title="Open project web app">🌐</a>
      <select id="chat-sync-mode" aria-label="Telegram Sync Mode">
        <option value="summary">TG: Summary</option>
        <option value="link_only">TG: Link Only</option>
        <option value="full">TG: Full</option>
        <option value="off">TG: Off</option>
      </select>
      <span id="conn-dot" class="conn-dot offline" title="Connecting..." role="status" aria-label="Connection status"></span>
    </div>
    <div class="subbar" id="subbar">
      <button type="button" class="btn icon-btn menu-btn" id="btn-subpage-back" aria-label="Back to menu" title="Back to menu">←</button>
      <span class="nav-title" id="subbar-title">Page</span>
      <button type="button" class="btn icon-btn menu-btn" id="btn-subpage-close" aria-label="Close to chat" title="Close to chat">✕</button>
    </div>
    <nav id="nav-menu" class="nav-menu" role="dialog" aria-modal="true" aria-label="Navigation Menu">
      <div class="nav-menu-head">
        <span class="nav-title">Menu</span>
        <span id="global-busy-pill" class="status-pill">Idle</span>
        <button type="button" class="btn icon-btn menu-btn" id="btn-menu-close" aria-label="Close menu" title="Close">✕</button>
      </div>
      <div class="meta muted" style="font-size:11px;font-weight:600;margin:2px 0 4px;">Current Workspace</div>
      <button type="button" class="menu-item menu-item-wide" id="btn-menu-cur-workspace" style="width:100%;margin-bottom:8px;">
        <span class="mi-ico" id="menu-cur-ws-ico">📁</span>
        <span class="mi-txt">
          <span class="mi-lbl" id="menu-cur-ws-name">Workspace</span>
          <span class="mi-sub">Settings · Files · Activity</span>
        </span>
      </button>
      <div style="display:flex;gap:8px;margin-bottom:10px;">
        <button type="button" class="btn primary" id="btn-menu-new-bot" style="flex:1 1 0;">🤖 New Bot</button>
        <button type="button" class="btn" id="btn-menu-new-project" style="flex:1 1 0;">📁 New Project</button>
      </div>
      <div class="meta muted" style="font-size:11px;font-weight:600;margin:4px 0 4px;">Global</div>
      <div class="nav-menu-list" role="tablist" aria-label="Global Sections">
        <button type="button" class="menu-item tab-btn" role="tab" id="tab-board" aria-selected="false" data-tab="board"><span class="mi-ico">🎛️</span><span class="mi-txt"><span class="mi-lbl">Board</span><span class="mi-sub">Bots &amp; projects</span></span></button>
        <button type="button" class="menu-item tab-btn" role="tab" id="tab-schedules" aria-selected="false" data-tab="schedules"><span class="mi-ico">⏰</span><span class="mi-txt"><span class="mi-lbl">Tasks</span><span class="mi-sub">Schedules &amp; digest</span></span></button>
        <button type="button" class="menu-item tab-btn" role="tab" id="tab-files" aria-selected="false" data-tab="files"><span class="mi-ico">📁</span><span class="mi-txt"><span class="mi-lbl">Files</span><span class="mi-sub">Active workspace</span></span></button>
        <button type="button" class="menu-item tab-btn" role="tab" id="tab-settings" aria-selected="false" data-tab="settings"><span class="mi-ico">⚙️</span><span class="mi-txt"><span class="mi-lbl">Settings</span><span class="mi-sub">Global defaults &amp; API</span></span></button>
        <button type="button" class="menu-item tab-btn menu-item-wide" role="tab" id="tab-usage" aria-selected="false" data-tab="usage" style="align-items:center;">
          <span class="mi-ico">📊</span>
          <span class="mi-txt" style="flex:1 1 auto;min-width:0;">
            <span class="mi-lbl">Usage &amp; Quota</span>
            <span class="mi-sub" id="menu-usage-sub">Limits, credits, tokens</span>
            <div id="menu-quota" class="menu-quota" style="margin:4px 0 0;"></div>
          </span>
        </button>
      </div>
      <details id="menu-more-details" style="margin-top:8px;">
        <summary class="muted" style="cursor:pointer;font-size:12px;padding:6px 4px;user-select:none;">More Tools</summary>
        <div class="nav-menu-list" role="tablist" aria-label="More Tools" style="margin-top:6px;">
          <button type="button" class="menu-item tab-btn" role="tab" id="tab-skills" aria-selected="false" data-tab="skills"><span class="mi-ico">🧩</span><span class="mi-txt"><span class="mi-lbl">Skills</span><span class="mi-sub">Skills &amp; artifacts</span></span></button>
          <button type="button" class="menu-item tab-btn" role="tab" id="tab-reports" aria-selected="false" data-tab="reports"><span class="mi-ico">📄</span><span class="mi-txt"><span class="mi-lbl">Reports</span><span class="mi-sub">HTML reports &amp; logs</span></span></button>
        </div>
      </details>
      <div class="nav-menu-foot">
        <span id="menu-usage-meta" class="mono nav-session-meta">0 turns</span>
        <button type="button" class="btn compact" id="btn-refresh-all">🔄 Refresh</button>
        <button type="button" class="btn compact danger" id="btn-restart-gateway" title="Restart gateway">🔄 Restart</button>
      </div>
    </nav>
  </header>
  <div id="menu-backdrop" class="menu-backdrop"></div>

  <main>
    <!-- BOARD PANEL -->
    <section id="panel-board" class="panel" role="tabpanel">
      <div class="kpi-grid" id="board-kpis"></div>
      <div class="section-head">
        <h2>Managed Projects</h2>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button type="button" class="btn compact primary" id="btn-board-new-bot">🤖 New Bot</button>
          <button type="button" class="btn compact" id="btn-board-new-project">📁 New Project</button>
          <button type="button" class="btn compact" id="btn-board-sync-rules">🧩 Sync Rules</button>
          <button type="button" class="btn compact" id="btn-board-refresh">🔄 Refresh</button>
        </div>
      </div>
      <div id="board-projects"></div>
      <details id="board-events-details" style="margin-top:12px;">
        <summary class="muted" style="cursor:pointer;font-size:12px;padding:6px 2px;user-select:none;">Recent Bus &amp; Control Events (global)</summary>
        <div id="board-events" style="margin-top:6px;"></div>
      </details>
    </section>

    <!-- FULL-SCREEN WORKSPACE PANEL (3 TABS: Settings / Files / Activity) -->
    <section id="panel-workspace" class="panel" role="tabpanel">
      <div class="ws-subtabs-sticky">
        <div class="seg-tabs seg-tabs-3" id="ws-subtabs" style="margin-bottom:0;">
          <button type="button" class="seg-tab active" data-wstab="settings">⚙️ Settings</button>
          <button type="button" class="seg-tab" data-wstab="files">📁 Files</button>
          <button type="button" class="seg-tab" data-wstab="activity">📊 Activity</button>
        </div>
      </div>

      <div id="ws-pane-settings">
        <div class="card">
          <div class="settings-hint" id="proj-settings-hint" style="margin:0 0 12px;">
            Overrides apply only to this workspace. Choose <b>Inherit global default</b> to follow Settings.
          </div>
          <div class="settings-field">
            <label for="proj-settings-model">Model</label>
            <select id="proj-settings-model"><option value="">Inherit global default</option></select>
          </div>
          <div class="settings-field">
            <label for="proj-settings-effort">Reasoning Effort</label>
            <select id="proj-settings-effort">
              <option value="">Inherit global default</option>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </div>
          <div class="settings-field">
            <label for="proj-settings-perm">Permissions</label>
            <select id="proj-settings-perm">
              <option value="auto">auto (sandboxed)</option>
              <option value="turbo">turbo (no prompts)</option>
              <option value="ask">ask (confirm tools)</option>
            </select>
          </div>
          <div class="settings-field">
            <label for="proj-settings-tg-sync">Telegram Notification</label>
            <select id="proj-settings-tg-sync">
              <option value="">Inherit global</option>
              <option value="summary">Summary</option>
              <option value="link_only">Link Only</option>
              <option value="full">Full</option>
              <option value="off">Off (private)</option>
            </select>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-top:12px;padding-top:10px;border-top:1px solid var(--border);">
            <button type="button" class="btn compact danger" id="btn-proj-settings-reset">🧹 Reset Conversation</button>
            <button type="button" class="btn compact primary" id="btn-ws-open-chat">💬 Open Chat</button>
          </div>
        </div>
        <div class="card" style="margin-top:10px;">
          <details id="proj-settings-manage" open>
            <summary class="muted" style="cursor:pointer;font-size:12px;user-select:none;">Manage workspace</summary>
            <div id="proj-settings-path" class="meta mono muted" style="margin:8px 0 6px;word-break:break-all;font-size:11px;"></div>
            <div id="proj-settings-meta" class="meta muted" style="margin:0 0 8px;font-size:11px;"></div>
            <div class="btn-row" id="proj-settings-manage-btns"></div>
          </details>
        </div>
      </div>

      <div id="ws-pane-files" style="display:none;"></div>

      <div id="ws-pane-activity" style="display:none;">
        <div class="card" id="ws-activity-summary"></div>
        <div class="section-head" style="margin-top:10px;"><h2>Scheduled Tasks</h2></div>
        <div id="ws-activity-schedules"></div>
        <div class="section-head" style="margin-top:10px;"><h2>Workspace Events</h2></div>
        <div id="ws-activity-events"></div>
      </div>
    </section>

    <!-- NEW BOT FULL-SCREEN SUB-PAGE -->
    <section id="panel-new-bot" class="panel" role="tabpanel">
      <div class="card">
        <h2 style="margin:0 0 6px;">🤖 Create Autonomous Bot</h2>
        <div class="settings-hint" style="margin:0 0 12px;">
          Give your bot a name. It will create its own workspace folder, install <code>bot.md</code> rules, gitignore <code>.bot/</code>, and immediately start onboarding to define goals, milestones, and heartbeat checks.
        </div>
        <div class="sched-stack">
          <div class="settings-field" style="margin-bottom:8px;">
            <label for="new-bot-name">Bot Name</label>
            <input id="new-bot-name" placeholder="e.g. chief-of-staff, jobx-bot" autocomplete="off" />
          </div>
          <div class="settings-field" style="margin-bottom:8px;">
            <label for="new-bot-folder">Folder Name <span class="muted" style="font-weight:400;">(defaults to Bot Name)</span></label>
            <input id="new-bot-folder" placeholder="Auto-filled from Bot Name" autocomplete="off" />
          </div>
          <div class="settings-field" style="margin-bottom:8px;">
            <label for="new-bot-goal">Initial Focus / Goal (optional)</label>
            <textarea id="new-bot-goal" rows="2" placeholder="Leave blank to let the bot ask you on first turn..."></textarea>
          </div>
          <div class="settings-hint" id="new-bot-path-preview" style="margin:0 0 4px;">Path: loading...</div>
          <div style="display:flex;gap:8px;margin-top:6px;">
            <button type="button" class="btn" id="btn-new-bot-cancel" style="flex:0 0 auto;">Cancel</button>
            <button type="button" class="btn primary" id="btn-new-bot-create" style="flex:1 1 auto;">🤖 Create &amp; Start Bot</button>
          </div>
        </div>
      </div>
    </section>

    <!-- NEW PROJECT FULL-SCREEN SUB-PAGE -->
    <section id="panel-new-project" class="panel" role="tabpanel">
      <div id="new-proj-form" class="card">
        <div class="proj-roots-head">
          <span>Workspace Roots</span>
          <button type="button" class="btn compact" id="btn-add-root-toggle">+ Add Root</button>
        </div>
        <div id="add-root-row" class="proj-search-row" style="display:none;margin-bottom:8px;">
          <input id="new-root-path-input" placeholder="Root path (e.g. ~/Projects)" />
          <button type="button" class="btn compact primary" id="btn-add-root-save">Save</button>
        </div>
        <div id="proj-roots-list" class="proj-roots-bar"></div>

        <div class="seg-tabs" id="proj-mode-tabs">
          <button type="button" class="seg-tab active" data-mode="existing">📂 Existing Folder</button>
          <button type="button" class="seg-tab" data-mode="new">✨ New Folder</button>
        </div>

        <div id="proj-existing-panel" class="sched-stack">
          <div class="proj-search-row">
            <input id="proj-dir-search" placeholder="Search folder name..." />
            <div class="scope-toggle" role="group" aria-label="Search scope">
              <button type="button" class="scope-btn active" data-scope="root" title="Search in selected root">Root</button>
              <button type="button" class="scope-btn" data-scope="global" title="Search folders across Mac">All Mac</button>
            </div>
          </div>
          <div class="dir-crumb-bar" id="proj-crumb-bar">
            <button type="button" class="btn compact" id="btn-dir-up" title="Parent directory">⬆️</button>
            <span class="dir-cur-path" id="proj-cur-path">~</span>
            <button type="button" class="btn compact" id="btn-pin-cur-root" title="Save current folder as root">📌 Pin</button>
          </div>
          <div id="proj-dir-list" class="dir-browser-list">
            <div class="dir-empty">Loading folders...</div>
          </div>
          <input id="new-proj-name" placeholder="Project name (auto-filled when selecting folder)" />
          <input id="new-proj-path" placeholder="Directory path (select above or enter manually)" />
        </div>

        <div id="proj-new-panel" class="sched-stack" style="display:none;">
          <div style="font-size:12px;color:var(--muted);">
            Creating inside: <code id="proj-new-root-preview"></code>
          </div>
          <input id="new-proj-new-name" placeholder="Project name (e.g. alpha)" autocomplete="off" />
          <input id="new-proj-folder-name" placeholder="Folder name (defaults to Project Name)" autocomplete="off" />
          <div style="font-size:11px;color:var(--muted);word-break:break-all;">
            Target path: <code id="proj-new-path-preview"></code>
          </div>
        </div>

        <div class="sched-stack" style="margin-top:10px;">
          <div style="display:flex;align-items:center;gap:8px;font-size:12px;">
            <label for="new-proj-type" style="color:var(--muted);white-space:nowrap;">Type:</label>
            <select id="new-proj-type" style="flex:1 1 auto;">
              <option value="project" selected>📁 Project Workspace (.project/)</option>
              <option value="bot">🤖 Autonomous Bot (.bot/)</option>
            </select>
          </div>
          <div style="display:flex;align-items:center;gap:8px;font-size:12px;">
            <label for="new-proj-perm" style="color:var(--muted);white-space:nowrap;">Permissions:</label>
            <select id="new-proj-perm" style="flex:1 1 auto;">
              <option value="turbo" selected>turbo (recommended for remote commands)</option>
              <option value="auto">auto</option>
              <option value="ask">ask</option>
            </select>
          </div>
          <label style="display:flex;align-items:center;gap:6px;font-size:12px;">
            <input id="new-proj-init" type="checkbox" style="width:auto;" checked />
            Install <code>agy-bus.md</code> rule automatically
          </label>
          <div style="display:flex;gap:8px;">
            <button type="button" class="btn" id="btn-new-proj-close" style="flex:0 0 auto;">Cancel</button>
            <button type="button" class="btn primary" id="btn-new-proj-create" style="flex:1 1 auto;">Add Project</button>
          </div>
        </div>
      </div>
    </section>

    <!-- CHAT PANEL -->
    <section id="panel-chat" class="panel active" role="tabpanel">
      <div id="chat-messages" class="chat-box"></div>

      <div class="chat-composer">
        <div id="pending-attachments" class="pending-attachments" aria-label="Pending attachments"></div>
        <div class="composer-row">
          <button type="button" class="btn composer-btn attach-btn" id="btn-chat-attach" title="Attach image or file" aria-label="Attach image or file">📎</button>
          <input type="file" id="chat-file-input" multiple hidden />
          <textarea id="chat-input" rows="1" placeholder="Message active project..."></textarea>
          <button type="button" class="btn primary composer-btn" id="btn-chat-send">🚀 Send</button>
          <button type="button" class="btn composer-btn" id="btn-chat-steer" style="display:none;" title="Steer running turn using text in input box">🎯 Steer</button>
          <button type="button" class="btn danger composer-btn" id="btn-chat-stop" style="display:none;" title="Stop running turn">🛑</button>
        </div>
      </div>
    </section>

    <!-- SCHEDULES PANEL -->
    <section id="panel-schedules" class="panel" role="tabpanel">
      <div class="card">
        <div class="card-head">
          <h2 style="margin:0;">📋 System Digest</h2>
          <button type="button" class="btn compact" id="btn-refresh-digest">🔄 Refresh</button>
        </div>
        <div id="digest-summary" class="meta muted">Loading digest...</div>
      </div>

      <div class="card">
        <h2 style="margin-bottom:8px;">➕ Add Scheduled Task</h2>
        <div class="sched-row">
          <select id="sched-project" aria-label="Task Project"></select>
          <select id="sched-kind" aria-label="Task Kind">
            <option value="cron">cron</option>
            <option value="heartbeat">heartbeat</option>
          </select>
        </div>
        <div class="sched-stack">
          <input id="sched-spec" placeholder="30m or 0 9 * * *" />
          <input id="sched-prompt" placeholder="Instruction prompt when task runs..." />
          <button type="button" class="btn primary btn-full-mobile" id="btn-sched-add">Create Schedule</button>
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
        <button type="button" class="btn compact" id="btn-reports-refresh">🔄 Refresh</button>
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

    <!-- FILES PANEL -->
    <section id="panel-files" class="panel" role="tabpanel">
      <div id="files-browser-wrap">
        <div class="section-head">
          <h2>📁 Workspace Files</h2>
          <div style="display:flex;gap:6px;">
            <button type="button" class="btn compact" id="btn-files-up">⬆️ Up</button>
            <button type="button" class="btn compact" id="btn-files-refresh">🔄</button>
          </div>
        </div>
        <div id="files-breadcrumb" class="card mono" style="padding:7px 10px;font-size:12px;">/</div>
        <div id="files-list"></div>
      </div>
    </section>

    <!-- SETTINGS PANEL -->
    <section id="panel-settings" class="panel" role="tabpanel">
      <div class="section-head"><h2>⚙️ Session Settings</h2><span id="settings-agy-ver" class="mono muted" style="font-size:12px;"></span></div>
      <div class="card">
        <div class="settings-field">
          <label for="menu-model-select">Model</label>
          <select id="menu-model-select"><option value="">Default</option></select>
        </div>
        <div class="settings-field">
          <label for="menu-effort-select">Reasoning effort</label>
          <select id="menu-effort-select">
            <option value="">Default</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
          </select>
        </div>
        <div class="settings-field">
          <label for="menu-perm-select">Permissions</label>
          <select id="menu-perm-select">
            <option value="auto">auto</option>
            <option value="turbo">turbo</option>
            <option value="ask">ask</option>
          </select>
          <div class="settings-hint">Applies to the active project only.</div>
        </div>
        <div class="settings-field" style="margin-bottom:0;">
          <label for="menu-busy-select">When agent is busy</label>
          <select id="menu-busy-select">
            <option value="steer">steer</option>
            <option value="queue">queue</option>
          </select>
          <div class="settings-hint">Steer injects follow-ups into the running turn; queue runs them afterwards.</div>
        </div>
      </div>
      <div class="section-head"><h2>🔊 Voice TTS</h2></div>
      <div class="card">
        <div class="settings-field">
          <label for="menu-voice-zh-select">Chinese Voice (Edge TTS)</label>
          <select id="menu-voice-zh-select"></select>
        </div>
        <div class="settings-field" style="margin-bottom:0;">
          <label for="menu-voice-en-select">English Voice (Edge TTS)</label>
          <select id="menu-voice-en-select"></select>
          <div class="settings-hint">Used for both Web UI Listen playback and Telegram voice notes.</div>
        </div>
      </div>
      <div class="section-head"><h2>🔑 Gemini API Key Fallback</h2></div>
      <div class="card">
        <div class="settings-field">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
            <input type="checkbox" id="gemini-fb-enabled" style="width:auto;" />
            <span>Enable Gemini API Key when subscription quota runs out</span>
          </label>
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;margin-top:6px;">
            <input type="checkbox" id="gemini-fb-force" style="width:auto;" />
            <span>🧪 Force use Gemini API Key (for testing, ignores quota)</span>
          </label>
          <div class="settings-hint" id="gemini-fb-status">Loading status...</div>
        </div>
        <div class="settings-field">
          <label for="gemini-fb-key">Gemini API Key</label>
          <div style="display:flex;gap:8px;">
            <input type="password" id="gemini-fb-key" placeholder="AIza... (leave blank to keep current)" autocomplete="off" />
            <button type="button" class="btn compact" id="btn-gemini-fb-save">Save Key</button>
          </div>
          <div class="settings-hint" id="gemini-fb-key-hint">Saved securely on disk (0600). Auto-switches back when subscription resets.</div>
        </div>
        <div class="settings-field" style="margin-bottom:0;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px;">
            <label for="gemini-fb-model-base" style="margin:0;">Fallback Model &amp; Reasoning Effort</label>
            <button type="button" class="btn compact" id="btn-gemini-fb-refresh-models" title="Re-read live Gemini models from agy CLI">🔄 Refresh</button>
          </div>
          <div style="display:flex;gap:8px;">
            <select id="gemini-fb-model-base" style="flex:2;"></select>
            <select id="gemini-fb-model-effort" style="flex:1;"></select>
          </div>
        </div>
        <div id="gemini-fb-actions" style="margin-top:10px;display:none;">
          <button type="button" class="btn compact" id="btn-gemini-fb-check">🔄 Check Quota &amp; Switch Back</button>
        </div>
      </div>
      <div class="section-head"><h2>🤖 Bots Directory</h2></div>
      <div class="card">
        <div class="settings-field" style="margin-bottom:0;">
          <label for="bots-root-input">Default Bots Root Directory</label>
          <div style="display:flex;gap:8px;">
            <input id="bots-root-input" placeholder="~/agy-bots" autocomplete="off" />
            <button type="button" class="btn compact" id="btn-bots-root-save">Save</button>
          </div>
          <div class="settings-hint">New bots are always created as subfolders under this directory. Projects can live anywhere.</div>
        </div>
      </div>
      <div class="section-head"><h2>🗄️ Storage &amp; Maintenance</h2></div>
      <div class="card">
        <div class="settings-hint" id="maint-usage" style="margin:0 0 10px;">Loading storage usage...</div>
        <div class="settings-field">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;">
            <input type="checkbox" id="maint-enabled" style="width:auto;" />
            <span>Auto maintenance (hourly, idle projects only)</span>
          </label>
        </div>
        <div class="settings-field">
          <label for="maint-agy-mb">agy compact threshold (MB, 0 = off)</label>
          <input type="number" id="maint-agy-mb" min="0" step="5" value="20" />
        </div>
        <div class="settings-field">
          <label for="maint-db-msgs">Max messages per project (0 = unlimited)</label>
          <input type="number" id="maint-db-msgs" min="0" step="50" value="500" />
        </div>
        <div class="settings-field">
          <label for="maint-cache-mb">Runtime cache limit (MB, 0 = off)</label>
          <input type="number" id="maint-cache-mb" min="0" step="10" value="100" />
          <div class="settings-hint">Only manages idle agy conversation compacts, oldest UI messages, and runtime/ caches. Never touches project source files.</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
          <button type="button" class="btn compact" id="btn-maint-save">Save</button>
          <button type="button" class="btn compact" id="btn-maint-preview">Preview</button>
          <button type="button" class="btn compact danger" id="btn-maint-run">Clean Now</button>
        </div>
        <div class="settings-hint" id="maint-result" style="margin-top:8px;display:none;"></div>
      </div>
      <div class="section-head"><h2>🧹 Conversation</h2></div>
      <div class="card">
        <div class="settings-hint" id="chat-reset-hint" style="margin:0 0 8px;">Start a fresh agy conversation for the active project. Message history stays available.</div>
        <button type="button" class="btn danger btn-full-mobile" id="btn-chat-reset">🆕 Reset conversation</button>
      </div>
    </section>

    <!-- USAGE & QUOTA PANEL -->
    <section id="panel-usage" class="panel" role="tabpanel">
      <div class="section-head">
        <h2>🪙 Model Quota</h2>
        <button type="button" class="btn compact" id="btn-usage-refresh">🔄</button>
      </div>
      <div id="usage-quota"><div class="card muted">Loading quota...</div></div>
      <div id="usage-credits"></div>
      <div class="section-head"><h2>📊 Active Session</h2></div>
      <div id="usage-session"></div>
      <div class="section-head"><h2>🔑 Gemini API Key Usage</h2></div>
      <div id="usage-api-fallback"></div>
    </section>

    <!-- SKILLS & ARTIFACTS PANEL -->
    <section id="panel-skills" class="panel" role="tabpanel">
      <div class="section-head">
        <h2>📦 Conversation Artifacts</h2>
        <button type="button" class="btn compact" id="btn-artifacts-refresh">🔄</button>
      </div>
      <div id="artifacts-list"></div>

      <div class="section-head">
        <h2>🧩 Available Skills</h2>
        <button type="button" class="btn compact" id="btn-skills-refresh">🔄</button>
      </div>
      <input id="skills-filter" type="search" placeholder="Filter skills..." aria-label="Filter skills" />
      <div id="skills-summary" class="meta muted" style="margin:6px 0;"></div>
      <div id="skills-list"></div>
    </section>
  </main>

  <div id="auth-overlay">
    <div class="auth-card">
      <h2 style="margin-bottom:6px;">🔐 Unlock Web Cockpit</h2>
      <p class="muted" style="margin-top:0;font-size:13px;">Enter the gateway Web UI token (or open the deep link from Telegram <code>/web</code>).</p>
      <input id="auth-token-input" type="password" placeholder="Access token" autocomplete="current-password" />
      <div id="auth-error" style="color:#ef4444;font-size:12px;margin-top:6px;display:none;"></div>
      <div class="btn-row" style="margin-top:10px;">
        <button type="button" class="btn primary btn-full-mobile" id="btn-auth-submit">Unlock</button>
      </div>
    </div>
  </div>
  <div id="ws-switcher-overlay" role="dialog" aria-modal="true" aria-label="Switch workspace">
    <div class="ws-sw-sheet">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;">
        <strong style="font-size:14px;">Switch Workspace</strong>
        <button type="button" class="btn icon-btn" id="btn-ws-sw-close" aria-label="Close">✕</button>
      </div>
      <input id="ws-sw-search" type="search" placeholder="Search bots &amp; projects..." autocomplete="off" />
      <div id="ws-sw-list" class="ws-sw-list"></div>
      <div style="display:flex;gap:6px;padding-top:8px;border-top:1px solid var(--border);">
        <button type="button" class="btn compact primary" id="btn-ws-sw-new-bot" style="flex:1 1 0;">🤖 New Bot</button>
        <button type="button" class="btn compact" id="btn-ws-sw-new-proj" style="flex:1 1 0;">📁 New Project</button>
        <button type="button" class="btn compact" id="btn-ws-sw-board" style="flex:0 0 auto;">🎛️ Board</button>
      </div>
    </div>
  </div>
  <div id="toast"></div>

  <script>
    const AUTH_REQUIRED = {auth_flag};
    const state = {{
      activeTab: "board",
      activeProject: "",
      streamingProjects: new Set(),
      data: null,
      pendingAttachments: [],
      runningProjects: new Set(),
      projectsList: [],
    }};

    function isProjectStreaming(proj = state.activeProject) {{
      const p = proj || state.activeProject || "";
      return !!(p && state.streamingProjects.has(p));
    }}

    function isAnyProjectStreaming() {{
      return state.streamingProjects.size > 0;
    }}

    function syncChatComposerControls(proj = state.activeProject) {{
      const p = proj || state.activeProject || "";
      const streamingHere = !!(p && state.streamingProjects.has(p));
      const activeTurnHere = !!(activeTurnData && activeTurnData.project === p);
      const runningHere = !!(p && state.runningProjects && state.runningProjects.has(p));
      const sendBtn = document.getElementById("btn-chat-send");
      const steerBtn = document.getElementById("btn-chat-steer");
      const stopBtn = document.getElementById("btn-chat-stop");
      const showLiveControls = streamingHere || activeTurnHere || runningHere;
      if (sendBtn) {{
        sendBtn.disabled = showLiveControls;
        sendBtn.style.display = showLiveControls ? "none" : "inline-flex";
      }}
      if (steerBtn) steerBtn.style.display = showLiveControls ? "inline-flex" : "none";
      if (stopBtn) stopBtn.style.display = showLiveControls ? "inline-flex" : "none";
      const resetBtn = document.getElementById("btn-chat-reset");
      const resetHint = document.getElementById("chat-reset-hint");
      if (resetBtn) {{
        resetBtn.textContent = p ? `🆕 Reset ${{p}}` : "🆕 Reset conversation";
      }}
      if (resetHint) {{
        resetHint.textContent = p
          ? `Start a fresh agy conversation for "${{p}}". Message history stays available.`
          : "Start a fresh agy conversation for the active project. Message history stays available.";
      }}
    }}

    function syncTopbarHeight() {{
      const tb = document.querySelector(".topbar");
      if (tb) {{
        document.documentElement.style.setProperty("--topbar-h", tb.offsetHeight + "px");
      }}
    }}

    function esc(str) {{
      return String(str ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }}

    function toast(msg) {{
      const el = document.getElementById("toast");
      el.textContent = msg;
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2600);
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

    window.copyCodeBlock = function(btn) {{
      const codeEl = btn.closest(".code-block")?.querySelector("code");
      const raw = codeEl ? codeEl.textContent || "" : "";
      if (!raw) return;
      const done = () => {{
        btn.textContent = "✅ Copied";
        setTimeout(() => {{ btn.textContent = "📋 Copy"; }}, 1400);
      }};
      if (navigator.clipboard && navigator.clipboard.writeText) {{
        navigator.clipboard.writeText(raw).then(done).catch(() => fallbackCopy(raw, done));
      }} else {{
        fallbackCopy(raw, done);
      }}
    }};

    function fallbackCopy(text, onDone) {{
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {{
        document.execCommand("copy");
        if (onDone) onDone();
      }} catch (e) {{}}
      ta.remove();
    }}

    function renderInline(line) {{
      const inlineCodes = [];
      let s = String(line ?? "").replace(/`([^`\\n]+)`/g, (_, code) => {{
        const idx = inlineCodes.length;
        inlineCodes.push("<code>" + esc(code) + "</code>");
        return "\\x00IC_" + idx + "\\x00";
      }});
      s = esc(s);
      const mdLinks = [];
      s = s.replace(/\\[([^\\]]+)\\]\\(([^)\\s]+)\\)/g, (_, label, url) => {{
        const idx = mdLinks.length;
        if (/^https?:\\/\\//i.test(url)) {{
          mdLinks.push(`<a class="md-link" href="${{url}}" target="_blank" rel="noopener noreferrer">${{label}}</a>`);
          return "\\x00ML_" + idx + "\\x00";
        }}
        if (/^file:\\/\\//i.test(url)) {{
          mdLinks.push(`<button type="button" class="file-chip" data-file-url="${{url}}" onclick="openChatFileChip(this)">📄 ${{label}}</button>`);
          return "\\x00ML_" + idx + "\\x00";
        }}
        return label;
      }});
      s = s.replace(/(https?:\\/\\/[^\\s<>"'\\x00)]+)/gi, (rawUrl) => {{
        const cleanUrl = rawUrl.replace(/[.,;:!?]+$/, "");
        const trailing = rawUrl.slice(cleanUrl.length);
        return `<a class="md-link" href="${{cleanUrl}}" target="_blank" rel="noopener noreferrer">${{cleanUrl}}</a>${{trailing}}`;
      }});
      s = s.replace(/\\x00ML_(\\d+)\\x00/g, (_, i) => mdLinks[Number(i)] || "");
      s = s.replace(/~~([^~]+)~~/g, "<del>$1</del>");
      s = s.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
      s = s.replace(/__([^_]+)__/g, "<strong>$1</strong>");
      s = s.replace(/(^|[^\\w*])\\*([^*\\n]+)\\*(?!\\w)/g, "$1<em>$2</em>");
      s = s.replace(/\\x00IC_(\\d+)\\x00/g, (_, i) => inlineCodes[Number(i)] || "");
      return s;
    }}

    function isTableSep(line) {{
      const s = String(line || "");
      return s.includes("|") && /^\\s*\\|?(?:\\s*:?-+\\s*:?\\s*\\|)*\\s*:?-+\\s*:?\\s*\\|?\\s*$/.test(s);
    }}

    function splitTableRow(line) {{
      return String(line || "")
        .trim()
        .replace(/^\\|/, "")
        .replace(/\\|$/, "")
        .split("|")
        .map((c) => renderInline(c.trim()));
    }}

    function renderMarkdown(text) {{
      const codeBlocks = [];
      let src = String(text ?? "").replace(/```([a-zA-Z0-9_.+-]*)\\r?\\n([\\s\\S]*?)```/g, (_, lang, code) => {{
        const idx = codeBlocks.length;
        const langLbl = esc(lang || "code");
        codeBlocks.push(
          `<div class="code-block"><div class="code-head"><span>${{langLbl}}</span><button type="button" class="code-copy" onclick="copyCodeBlock(this)">📋 Copy</button></div><pre><code>${{esc(code.replace(/\\n$/, ""))}}</code></pre></div>`
        );
        return "\\n\\x00CB_" + idx + "\\x00\\n";
      }});

      const lines = src.split(/\\r?\\n/);
      const out = [];
      let i = 0;
      let pBuf = [];

      const flushPara = () => {{
        if (!pBuf.length) return;
        out.push(`<p class="md-p">${{pBuf.map((l) => renderInline(l)).join("<br>")}}</p>`);
        pBuf = [];
      }};

      while (i < lines.length) {{
        const line = lines[i];
        const cbMatch = line.trim().match(/^\\x00CB_(\\d+)\\x00$/);
        if (cbMatch) {{
          flushPara();
          out.push(codeBlocks[Number(cbMatch[1])] || "");
          i++;
          continue;
        }}
        if (!line.trim()) {{
          flushPara();
          i++;
          continue;
        }}
        if (/^\\s*(?:---|___|\\*\\*\\*)\\s*$/.test(line)) {{
          flushPara();
          out.push('<hr class="md-hr" />');
          i++;
          continue;
        }}
        const hMatch = line.match(/^\\s*(#{{1,4}})\\s+(.+)$/);
        if (hMatch) {{
          flushPara();
          const lvl = hMatch[1].length;
          out.push(`<h${{lvl}} class="md-h md-h${{lvl}}">${{renderInline(hMatch[2])}}</h${{lvl}}>`);
          i++;
          continue;
        }}
        if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {{
          flushPara();
          const headers = splitTableRow(line);
          i += 2;
          const rows = [];
          while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {{
            rows.push(splitTableRow(lines[i]));
            i++;
          }}
          const thHtml = headers.map((h) => `<th>${{h}}</th>`).join("");
          const trHtml = rows.map((r) => `<tr>${{r.map((c) => `<td>${{c}}</td>`).join("")}}</tr>`).join("");
          out.push(`<div class="md-table-wrap"><table class="md-table"><thead><tr>${{thHtml}}</tr></thead><tbody>${{trHtml}}</tbody></table></div>`);
          continue;
        }}
        if (/^\\s*>\\s?/.test(line)) {{
          flushPara();
          const qLines = [];
          while (i < lines.length && /^\\s*>\\s?/.test(lines[i])) {{
            qLines.push(lines[i].replace(/^\\s*>\\s?/, ""));
            i++;
          }}
          out.push(`<blockquote>${{qLines.map((l) => renderInline(l)).join("<br>")}}</blockquote>`);
          continue;
        }}
        if (/^\\s*[-*•]\\s+/.test(line)) {{
          flushPara();
          const items = [];
          while (i < lines.length && /^\\s*[-*•]\\s+/.test(lines[i])) {{
            items.push(`<li>${{renderInline(lines[i].replace(/^\\s*[-*•]\\s+/, ""))}}</li>`);
            i++;
          }}
          out.push(`<ul class="md-list">${{items.join("")}}</ul>`);
          continue;
        }}
        if (/^\\s*\\d+\\.\\s+/.test(line)) {{
          flushPara();
          const items = [];
          while (i < lines.length && /^\\s*\\d+\\.\\s+/.test(lines[i])) {{
            items.push(`<li>${{renderInline(lines[i].replace(/^\\s*\\d+\\.\\s+/, ""))}}</li>`);
            i++;
          }}
          out.push(`<ol class="md-list">${{items.join("")}}</ol>`);
          continue;
        }}
        pBuf.push(line);
        i++;
      }}
      flushPara();
      return out.join("");
    }}

    function renderMdLite(text) {{
      return renderMarkdown(text);
    }}

    function renderActionChipsHtml(actions) {{
      if (!Array.isArray(actions) || !actions.length) return "";
      const btns = actions.map((a) => {{
        const lbl = esc(a.label || a.action || "Action");
        const act = esc(a.action || a.label || "");
        return `<button type="button" class="action-chip" data-action="${{act}}" onclick="runChatAction(this)">${{lbl}}</button>`;
      }}).join("");
      return `<div class="action-chips">${{btns}}</div>`;
    }}

    function fmtMetaTokens(n) {{
      n = Number(n || 0);
      if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\\.0$/, "") + "B";
      if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\\.0$/, "") + "M";
      if (n >= 1e3) return Math.round(n / 1e3) + "k";
      return String(Math.round(n));
    }}

    function renderReplyMetaHtml(meta) {{
      if (!meta || typeof meta !== "object") return "";
      const hasAny = meta.model || meta.effort || meta.permission_preset || meta.tokens !== undefined || meta.conv_tokens !== undefined || meta.quota_5h !== undefined || meta.quota_5d !== undefined;
      if (!hasAny) return "";
      const parts = [];
      if (meta.model) {{
        const isApi = meta.provider === "gemini";
        const modelIcon = isApi ? "🔑 API · " : "💎 ";
        const modelTitle = isApi ? `Using Gemini API Key: ${{meta.model}}` : `Subscription Model: ${{meta.model}}`;
        parts.push(`<span class="meta-kv meta-model" title="${{esc(modelTitle)}}">${{modelIcon}}${{esc(meta.model)}}</span>`);
      }}
      if (meta.effort) {{
        parts.push(`<span class="meta-kv" title="Reasoning effort">🧠${{esc(meta.effort)}}</span>`);
      }}
      if (meta.permission_preset) {{
        const pNorm = String(meta.permission_preset).toLowerCase();
        const pIcon = pNorm === "turbo" ? "⚡" : (pNorm === "ask" ? "❓" : "🛡️");
        parts.push(`<span class="meta-kv" title="Permission preset">${{pIcon}}${{esc(pNorm)}}</span>`);
      }}
      const tokVal = meta.tokens !== undefined && meta.tokens !== null ? Number(meta.tokens) : null;
      const convTok = meta.conv_tokens !== undefined && meta.conv_tokens !== null ? Number(meta.conv_tokens) : null;
      if (convTok !== null || tokVal !== null) {{
        const turnPart = tokVal !== null ? fmtMetaTokens(tokVal) : null;
        const convPart = (convTok !== null && convTok > 0) ? fmtMetaTokens(convTok) : null;
        let label = "";
        if (turnPart !== null && convPart !== null) {{
          label = `${{turnPart}} · Σ${{convPart}}`;
        }} else if (convPart !== null) {{
          label = `Σ${{convPart}}`;
        }} else {{
          label = turnPart || "0";
        }}
        const title = `Turn: ${{(tokVal || 0).toLocaleString()}} · Session Total: ${{(convTok ?? tokVal ?? 0).toLocaleString()}}`;
        parts.push(`<span class="meta-kv" title="${{esc(title)}}">🪙${{esc(label)}}</span>`);
      }}
      const qCls = (v) => (Number(v) <= 10 ? "crit" : (Number(v) <= 30 ? "warn" : ""));
      if (meta.quota_5h !== undefined && meta.quota_5h !== null) {{
        const q5h = Math.round(Number(meta.quota_5h));
        parts.push(`<span class="meta-kv ${{qCls(meta.quota_5h)}}" title="5-hour quota remaining">⏱️${{q5h}}%</span>`);
      }}
      if (meta.quota_5d !== undefined && meta.quota_5d !== null) {{
        const qWk = Math.round(Number(meta.quota_5d));
        parts.push(`<span class="meta-kv ${{qCls(meta.quota_5d)}}" title="Weekly quota remaining">📅${{qWk}}%</span>`);
      }}
      return parts.length ? `<div class="msg-meta-bar">${{parts.join("")}}</div>` : "";
    }}

    function renderVoiceFootHtml(msgId) {{
      if (!msgId) return "";
      const safeId = Number(msgId);
      if (!safeId) return "";
      return `<div class="msg-foot"><button type="button" class="btn compact btn-voice-play" onclick="toggleVoiceAudio(this, ${{safeId}})">🔊 Listen</button><button type="button" class="btn compact btn-msg-settings" title="Project / Bot session settings" aria-label="Session settings" onclick="openProjectSettingsModal()">⚙️</button></div>`;
    }}

    window.toggleVoiceAudio = function(btn, msgId) {{
      const bubble = btn.closest(".msg");
      if (!bubble || !msgId) return;
      let audio = bubble.querySelector("audio.voice-audio");
      if (!audio) {{
        audio = document.createElement("audio");
        audio.className = "voice-audio";
        audio.controls = true;
        audio.preload = "none";
        audio.src = `/api/voice/${{encodeURIComponent(msgId)}}`;
        bubble.appendChild(audio);
        audio.play().catch(() => {{}});
        btn.textContent = "🔊 Hide Audio";
        return;
      }}
      const hidden = audio.style.display === "none";
      if (hidden) {{
        audio.style.display = "block";
        audio.play().catch(() => {{}});
        btn.textContent = "🔊 Hide Audio";
      }} else {{
        audio.pause();
        audio.style.display = "none";
        btn.textContent = "🔊 Listen";
      }}
    }};

    window.runChatAction = async function(btn) {{
      const act = btn.getAttribute("data-action") || btn.textContent || "";
      if (!act) return;
      if (act.startsWith("__AGY_RETRY_TURBO__:")) {{
        const proj = act.slice("__AGY_RETRY_TURBO__:".length).trim() || state.activeProject || "default";
        try {{
          const res = await apiFetch(`/api/projects/${{encodeURIComponent(proj)}}/retry-turbo`, {{
            method: "POST",
            body: "{{}}",
          }});
          toast(`Switched ${{proj}} to turbo permissions`);
          await refreshState();
          if (res.prompt) {{
            const input = document.getElementById("chat-input");
            if (input) {{
              input.value = res.prompt;
              input.dispatchEvent(new Event("input"));
              if (!isProjectStreaming()) sendChatPrompt();
            }}
          }}
        }} catch (err) {{
          if (err.message !== "Authentication required") toast(err.message);
        }}
        return;
      }}
      const input = document.getElementById("chat-input");
      if (!input) return;
      input.value = act;
      input.dispatchEvent(new Event("input"));
      input.focus();
      toast("Copied to input — edit or press Send");
    }};

    function stripStreamingProtocolTags(text, isStreaming = true) {{
      let out = String(text || "");
      out = out.replace(/\\[AGY_VOICE[^\\]]*\\][\\s\\S]*?\\[END_AGY_VOICE\\]/gi, "");
      out = out.replace(/\\[AGY_ACTIONS\\][\\s\\S]*?\\[END_AGY_ACTIONS\\]/gi, "");
      out = out.replace(/\\[AGY_FILE\\][\\s\\S]*?\\[END_AGY_FILE\\]/gi, "\\n[📄 Report attached]\\n");
      out = out.replace(/\\[AGY_IPC[^\\]]*\\][\\s\\S]*?\\[END_AGY_IPC\\]/gi, "");
      out = out.replace(/(?:^|\\r?\\n)[ \\t]*\\[AGY_VOICE\\b[\\s\\S]*$/i, "");
      if (isStreaming) {{
        const upper = out.toUpperCase();
        for (const marker of ["[AGY_VOICE", "[AGY_ACTIONS", "[AGY_FILE", "[AGY_IPC"]) {{
          const idx = upper.indexOf(marker);
          if (idx !== -1 && (idx === 0 || out[idx - 1] !== "`")) {{
            out = out.slice(0, idx);
          }}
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

    const PAGE_TITLES = {{
      board: "🎛️ Board",
      workspace: "⚙️ Workspace",
      "new-project": "📁 New Project",
      "new-bot": "🤖 New Bot",
      files: "📁 Files",
      schedules: "⏰ Tasks",
      reports: "📄 Reports",
      skills: "🧩 Skills",
      settings: "⚙️ Settings",
      usage: "📊 Usage & Quota",
    }};

    function selectTab(tab, projOverride = "") {{
      const valid = ["board", "workspace", "new-project", "new-bot", "chat", "files", "schedules", "reports", "skills", "settings", "usage"];
      if (!valid.includes(tab)) tab = "chat";
      state.activeTab = tab;
      document.body.classList.toggle("tab-chat", tab === "chat");
      document.body.classList.toggle("sub-page", tab !== "chat");
      const subTitle = document.getElementById("subbar-title");
      if (subTitle) subTitle.textContent = PAGE_TITLES[tab] || "";
      document.querySelectorAll(".tab-btn").forEach((btn) => {{
        btn.setAttribute("aria-selected", btn.dataset.tab === tab ? "true" : "false");
      }});
      document.querySelectorAll(".panel").forEach((p) => {{
        p.classList.toggle("active", p.id === "panel-" + tab);
      }});
      syncTopbarHeight();
      if (projOverride) {{
        state.activeProject = projOverride;
        const _sel = document.getElementById("chat-project-select");
        if (_sel) _sel.value = projOverride;
        if (typeof updateWsSwitcherTrigger === "function") updateWsSwitcherTrigger();
        if (typeof updateActiveProjectAppLink === "function") updateActiveProjectAppLink();
        const _syncSel = document.getElementById("chat-sync-mode");
        if (_syncSel && state.data) {{
          const _pObj = (state.data.projects || []).find((p) => p.name === projOverride);
          const _sm = (_pObj && _pObj.telegram_sync_mode) || state.data.telegram_sync_mode || "summary";
          _syncSel.value = ["summary", "link_only", "full", "off"].includes(_sm) ? _sm : "off";
        }}
      }}
      if (tab === "chat") {{
        const curProj = state.activeProject || document.getElementById("chat-project-select").value || "";
        if (state.activeProject) {{
          document.getElementById("chat-project-select").value = state.activeProject;
        }}
        const chatBox = document.getElementById("chat-messages");
        if (isProjectStreaming(curProj) && chatBox && chatBox.dataset.project === curProj && chatBox.children.length > 0) {{
          syncChatComposerControls(curProj);
          autoScrollChat(chatBox, true);
        }} else {{
          loadChatHistory(curProj);
        }}
      }} else if (tab === "files") {{
        const wrap = document.getElementById("files-browser-wrap");
        const pf = document.getElementById("panel-files");
        if (wrap && pf && wrap.parentElement !== pf) pf.appendChild(wrap);
        loadFiles(state.filesPath || "");
      }} else if (tab === "workspace") {{
        renderWorkspacePanel(projOverride || state.activeProject || "", state.wsSubTab || "settings");
      }} else if (tab === "reports") {{
        loadReportsAndLogs();
      }} else if (tab === "skills") {{
        loadArtifacts();
        loadSkills();
      }} else if (tab === "settings") {{
        loadModelsList(false);
        loadGeminiFallbackSettings();
        loadBotsRootSettings();
        loadMaintenanceSettings();
      }} else if (tab === "usage") {{
        loadUsage();
      }} else if (tab === "new-project") {{
        loadProjectRoots(true);
      }} else if (tab === "new-bot") {{
        loadBotsRootSettings();
      }}
    }}

    function applyHashRoute() {{
      const h = (window.location.hash || "#/chat").replace(/^#\\/?/, "");
      const parts = h.split("/").filter(Boolean);
      const tab = parts[0] || "chat";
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

    let serverBootId = null;
    let sseDisconnected = false;
    function setConnStatus(online) {{
      const dot = document.getElementById("conn-dot");
      if (!dot) return;
      dot.classList.toggle("offline", !online);
      dot.title = online ? "Connected" : "Disconnected — reconnecting...";
      dot.setAttribute("aria-label", dot.title);
    }}
    function handleServerBootId(newBootId) {{
      if (!newBootId) return;
      if (serverBootId && serverBootId !== newBootId) {{
        serverBootId = newBootId;
        if (!isAnyProjectStreaming()) {{
          toast("Gateway restarted — refreshing...");
          setTimeout(() => window.location.reload(), 250);
        }}
        return true;
      }}
      serverBootId = newBootId;
      return false;
    }}

    async function refreshState() {{
      try {{
        const res = await apiFetch("/api/state");
        if (handleServerBootId(res.boot_id)) return;
        state.data = res;
        if (!state.activeProject) {{
          const projectNames = new Set((res.projects || []).map((p) => p.name));
          const runningList = (res.running_projects || []).filter((p) => projectNames.has(p));
          const serverActive = res.active_project && projectNames.has(res.active_project) ? res.active_project : "";
          const activeRunning = serverActive && runningList.includes(serverActive) ? serverActive : "";
          state.activeProject = activeRunning || runningList[0] || serverActive || (res.projects[0] ? res.projects[0].name : "");
        }}
        renderAll(res);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    function buildProjectAppUrl(port, path = "/") {{
      const p = Number(port || 0);
      if (!p || p <= 0) return "";
      const normPath = path && path.startsWith("/") ? path : ("/" + (path || ""));
      return `${{window.location.protocol}}//${{window.location.hostname}}:${{p}}${{normPath}}`;
    }}

    function updateActiveProjectAppLink() {{
      const link = document.getElementById("btn-proj-app-link");
      if (!link) return;
      const proj = (state.projectsList || []).find((x) => x.name === state.activeProject);
      const port = Number((proj && proj.service_port) || 0);
      if (!port || port <= 0) {{
        link.style.display = "none";
        link.removeAttribute("href");
        return;
      }}
      link.href = buildProjectAppUrl(port, proj.service_path || "/");
      link.textContent = proj.service_alive ? `🟢 :${{port}}` : `🌐 :${{port}}`;
      link.title = `Open ${{proj.name}} (${{proj.service_alive ? "running" : "offline"}} on :${{port}})`;
      link.style.display = "inline-flex";
    }}

    function renderChatProjectSelectOptions() {{
      const projects = state.projectsList || [];
      const chatSel = document.getElementById("chat-project-select");
      if (!chatSel) return;
      const fmtOpt = (p) => {{
        const isBot = (p.project_type || "project") === "bot";
        const typeIco = isBot ? "🤖" : "📁";
        let label = `${{typeIco}} ${{p.name}}`;
        if (state.runningProjects.has(p.name)) {{
          label = `⏳ ${{typeIco}} ${{p.name}} (running)`;
        }} else if (p.status === "paused") {{
          label = `⏸️ ${{typeIco}} ${{p.name}} (paused)`;
        }} else if (p.status === "stopped") {{
          label = `⏹️ ${{typeIco}} ${{p.name}} (stopped)`;
        }}
        return `<option value="${{esc(p.name)}}">${{esc(label)}}</option>`;
      }};
      const bots = projects.filter((p) => (p.project_type || "project") === "bot");
      const projs = projects.filter((p) => (p.project_type || "project") !== "bot");
      let chatOpts = "";
      if (bots.length) {{
        chatOpts += `<optgroup label="Bots">${{bots.map(fmtOpt).join("")}}</optgroup>`;
      }}
      if (projs.length) {{
        chatOpts += `<optgroup label="Projects">${{projs.map(fmtOpt).join("")}}</optgroup>`;
      }}
      const nextHtml = chatOpts || '<option value="default">📁 default</option>';
      if (chatSel.dataset.renderedHtml !== nextHtml) {{
        chatSel.innerHTML = nextHtml;
        chatSel.dataset.renderedHtml = nextHtml;
      }}
      if (state.activeProject && projects.some((p) => p.name === state.activeProject)) {{
        chatSel.value = state.activeProject;
      }} else if (projects[0]) {{
        state.activeProject = projects[0].name;
        chatSel.value = state.activeProject;
      }}
      updateActiveProjectAppLink();
      updateWsSwitcherTrigger();
      if (document.getElementById("ws-switcher-overlay")?.classList.contains("open")) {{
        renderWsSwitcherList();
      }}
    }}

    const WS_LRU_KEY = "agy_ws_lru_v1";
    const WS_COLLAPSE_KEY = "agy_ws_sec_collapsed_v1";
    const wsExpandedSections = {{ bot: false, project: false }};

    function _loadWsMap(key) {{
      try {{
        const raw = localStorage.getItem(key);
        const obj = raw ? JSON.parse(raw) : {{}};
        return (obj && typeof obj === "object") ? obj : {{}};
      }} catch (_e) {{ return {{}}; }}
    }}

    function _touchWsLru(name) {{
      if (!name) return;
      try {{
        const m = _loadWsMap(WS_LRU_KEY);
        m[name] = Date.now() / 1000;
        localStorage.setItem(WS_LRU_KEY, JSON.stringify(m));
      }} catch (_e) {{}}
    }}

    function _getWsLruScore(p, localMap) {{
      const srvTs = Number((p && p.last_active_at) || 0);
      const locTs = Number(localMap[p && p.name] || 0);
      return Math.max(srvTs, locTs);
    }}

    function updateWsSwitcherTrigger() {{
      const lbl = document.getElementById("ws-sw-cur-label");
      const dot = document.getElementById("ws-sw-busy-dot");
      const cur = state.activeProject || "";
      const list = state.projectsList || [];
      const pObj = list.find((p) => p.name === cur);
      const isBot = pObj && (pObj.project_type || "project") === "bot";
      const ico = isBot ? "🤖" : "📁";
      const runningHere = cur && state.runningProjects.has(cur);
      if (lbl) lbl.textContent = cur ? `${{runningHere ? "⏳ " : ""}}${{ico}} ${{cur}}` : "📁 default";
      if (dot) {{
        const otherRunning = Array.from(state.runningProjects || []).some((n) => n !== cur);
        dot.style.display = otherRunning ? "inline-block" : "none";
      }}
    }}

    function renderWsSwitcherList() {{
      const host = document.getElementById("ws-sw-list");
      if (!host) return;
      const q = (document.getElementById("ws-sw-search")?.value || "").trim().toLowerCase();
      const projects = state.projectsList || [];
      const localLru = _loadWsMap(WS_LRU_KEY);
      const collapsed = _loadWsMap(WS_COLLAPSE_KEY);
      const sortLru = (arr) => arr.slice().sort((a, b) => _getWsLruScore(b, localLru) - _getWsLruScore(a, localLru));

      const matchQ = (p) => !q || String(p.name || "").toLowerCase().includes(q) || String(p.role || "").toLowerCase().includes(q);
      const bots = sortLru(projects.filter((p) => (p.project_type || "project") === "bot" && matchQ(p)));
      const projs = sortLru(projects.filter((p) => (p.project_type || "project") !== "bot" && matchQ(p)));

      const renderSec = (secKey, title, items, ico) => {{
        if (!items.length) return "";
        const isCollapsed = !q && !!collapsed[secKey];
        const defaultLimit = secKey === "bot" ? 3 : 8;
        const isExpanded = !!q || !!wsExpandedSections[secKey];
        const visible = isCollapsed ? [] : (isExpanded ? items : items.slice(0, defaultLimit));
        const hiddenCount = items.length - visible.length;
        let html = `<button type="button" class="ws-sw-sec-head" data-sec="${{secKey}}"><span>${{ico}} ${{title}} (${{items.length}})</span><span>${{isCollapsed ? "▸" : "▾"}}</span></button>`;
        if (!isCollapsed) {{
          html += visible.map((p) => {{
            const isAct = p.name === state.activeProject;
            const isRun = state.runningProjects.has(p.name);
            const statusTag = isRun ? "⏳" : (p.status === "paused" ? "⏸️" : (p.status === "stopped" ? "⏹️" : ""));
            return `<button type="button" class="ws-sw-item ${{isAct ? "active" : ""}}" data-proj="${{esc(p.name)}}">
              <span style="display:inline-flex;align-items:center;gap:6px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
                <span>${{ico}}</span>
                <span style="overflow:hidden;text-overflow:ellipsis;">${{esc(p.name)}}</span>
                ${{statusTag ? `<span>${{statusTag}}</span>` : ""}}
              </span>
              <span class="muted" style="font-size:12px;flex-shrink:0;">${{isAct ? "✓" : ""}}</span>
            </button>`;
          }}).join("");
          if (!q && items.length > defaultLimit) {{
            html += `<button type="button" class="ws-sw-more" data-more="${{secKey}}">${{isExpanded ? "Show less" : `Show more (+${{hiddenCount}})`}}</button>`;
          }}
        }}
        return html;
      }};

      const html = renderSec("bot", "Bots", bots, "🤖") + renderSec("project", "Projects", projs, "📁");
      host.innerHTML = html || '<div class="muted" style="padding:12px;text-align:center;font-size:12px;">No matching workspaces.</div>';

      host.querySelectorAll(".ws-sw-sec-head").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const k = btn.dataset.sec;
          const m = _loadWsMap(WS_COLLAPSE_KEY);
          m[k] = !m[k];
          try {{ localStorage.setItem(WS_COLLAPSE_KEY, JSON.stringify(m)); }} catch (_e) {{}}
          renderWsSwitcherList();
        }});
      }});
      host.querySelectorAll(".ws-sw-more").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const k = btn.dataset.more;
          wsExpandedSections[k] = !wsExpandedSections[k];
          renderWsSwitcherList();
        }});
      }});
      host.querySelectorAll(".ws-sw-item").forEach((btn) => {{
        btn.addEventListener("click", () => {{
          const target = btn.dataset.proj;
          if (!target) return;
          _touchWsLru(target);
          closeWsSwitcher();
          const sel = document.getElementById("chat-project-select");
          if (sel) {{
            sel.value = target;
            sel.dispatchEvent(new Event("change"));
          }}
        }});
      }});
    }}

    function openWsSwitcher() {{
      const ov = document.getElementById("ws-switcher-overlay");
      const btn = document.getElementById("btn-ws-switcher");
      const inp = document.getElementById("ws-sw-search");
      if (!ov) return;
      if (inp) inp.value = "";
      renderWsSwitcherList();
      ov.classList.add("open");
      if (btn) btn.setAttribute("aria-expanded", "true");
    }}

    function closeWsSwitcher() {{
      const ov = document.getElementById("ws-switcher-overlay");
      const btn = document.getElementById("btn-ws-switcher");
      if (ov) ov.classList.remove("open");
      if (btn) btn.setAttribute("aria-expanded", "false");
    }}

    document.getElementById("btn-ws-switcher")?.addEventListener("click", openWsSwitcher);
    document.getElementById("btn-ws-sw-close")?.addEventListener("click", closeWsSwitcher);
    document.getElementById("ws-switcher-overlay")?.addEventListener("click", (e) => {{
      if (e.target && e.target.id === "ws-switcher-overlay") closeWsSwitcher();
    }});
    document.getElementById("ws-sw-search")?.addEventListener("input", renderWsSwitcherList);
    document.getElementById("btn-ws-sw-new-bot")?.addEventListener("click", () => {{
      closeWsSwitcher();
      setHashRoute("new-bot");
      setTimeout(() => document.getElementById("new-bot-name")?.focus(), 80);
    }});
    document.getElementById("btn-ws-sw-new-proj")?.addEventListener("click", () => {{
      closeWsSwitcher();
      setHashRoute("new-project");
    }});
    document.getElementById("btn-ws-sw-board")?.addEventListener("click", () => {{
      closeWsSwitcher();
      setHashRoute("board");
    }});

    function renderAll(res) {{
      state.runningProjects = new Set(res.running_projects || []);
      state.projectsList = res.projects || [];
      syncChatComposerControls(state.activeProject);
      const runningCount = state.runningProjects.size;
      const pill = document.getElementById("global-busy-pill");
      pill.textContent = runningCount > 0 ? `${{runningCount}} Running` : (res.busy ? "Busy" : "Idle");
      pill.classList.toggle("busy", !!(res.busy || runningCount > 0));
      const busyDot = document.getElementById("menu-busy-dot");
      if (busyDot) {{
        busyDot.classList.toggle("active", !!(res.busy || runningCount > 0));
      }}

      const gSyncMode = res.telegram_sync_mode || "summary";
      const curProjObj = (res.projects || []).find((p) => p.name === state.activeProject);
      const syncMode = (curProjObj && curProjObj.telegram_sync_mode) || gSyncMode;
      const syncSel = document.getElementById("chat-sync-mode");
      if (syncSel) {{
        syncSel.value = ["summary", "link_only", "full", "off"].includes(syncMode) ? syncMode : "off";
      }}

      const usage = res.usage || {{}};
      const curModel = usage.model && usage.model !== "default" ? usage.model : (res.model || "");
      const modelSel = document.getElementById("menu-model-select");
      if (modelSel) {{
        if (curModel && !Array.from(modelSel.options).some((o) => o.value === curModel)) {{
          const opt = document.createElement("option");
          opt.value = curModel;
          opt.textContent = curModel;
          modelSel.appendChild(opt);
        }}
        modelSel.value = curModel || "";
      }}
      const effortSel = document.getElementById("menu-effort-select");
      if (effortSel) {{
        const eff = usage.effort && usage.effort !== "default" ? usage.effort : (res.effort || "");
        effortSel.value = ["low", "medium", "high"].includes(eff) ? eff : "";
      }}
      const permSel = document.getElementById("menu-perm-select");
      if (permSel) {{
        const perm = usage.permission_preset || res.permission_preset || "auto";
        permSel.value = ["auto", "turbo", "ask"].includes(perm) ? perm : "auto";
      }}
      const busySel = document.getElementById("menu-busy-select");
      if (busySel) {{
        const bm = usage.busy_mode || res.busy_mode || "steer";
        busySel.value = bm === "queue" ? "queue" : "steer";
      }}
      const voices = res.tts_voices || {{}};
      const fillVoiceSel = (elId, list, curVal) => {{
        const sel = document.getElementById(elId);
        if (!sel || !Array.isArray(list)) return;
        if (sel.options.length !== list.length) {{
          sel.innerHTML = list.map((v) => `<option value="${{esc(v.id)}}">${{esc(v.label || v.id)}}</option>`).join("");
        }}
        if (curVal) sel.value = curVal;
      }};
      fillVoiceSel("menu-voice-zh-select", voices.zh, res.tts_voice_zh);
      fillVoiceSel("menu-voice-en-select", voices.en, res.tts_voice_en);
      const usageEl = document.getElementById("menu-usage-meta");
      if (usageEl) {{
        const turns = Number(usage.turns || 0);
        const tokens = Number(usage.tokens || 0);
        const agyVer = res.agy_version ? ` · agy v${{res.agy_version}}` : "";
        usageEl.textContent = `${{turns}} turns · ${{fmtCompactNum(tokens)}} tok${{agyVer}}`;
      }}
      const settingsVerEl = document.getElementById("settings-agy-ver");
      if (settingsVerEl) {{
        settingsVerEl.textContent = res.agy_version ? `agy v${{res.agy_version}}` : "";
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

      const renderProjCard = (p) => {{
        const isBot = (p.project_type || "project") === "bot";
        const stCls = p.status === "active" ? "ok" : (p.status === "paused" ? "warn" : "err");
        const hbCls = p.last_state === "ok" ? "ok" : (p.last_state === "warning" ? "warn" : (p.last_state === "error" ? "err" : "muted"));
        const effModel = p.effective_model || (res.model || "default");
        const effEffort = p.effective_effort || (res.effort || "default");
        const effPerm = String(p.permission_preset || "auto").toLowerCase();
        const pIcon = effPerm === "turbo" ? "⚡" : (effPerm === "ask" ? "❓" : "🛡️");
        const hasHb = Number(p.last_heartbeat_at || 0) > 0;
        const summaryParts = [`💎 ${{esc(effModel)}}`, `🧠 ${{esc(effEffort)}}`, `${{pIcon}} ${{esc(effPerm)}}`];
        if (p.role) summaryParts.push(`🏷️ ${{esc(p.role)}}`);
        return `
          <div class="card">
            <div class="card-head">
              <div>
                <span class="proj-title">${{isBot ? "🤖" : "📁"}} ${{esc(p.name)}}</span>
                ${{p.status !== "active" ? `<span class="badge ${{stCls}}">${{esc(p.status)}}</span>` : ""}}
                ${{Number(p.service_port || 0) > 0 ? `<span class="badge ${{p.service_alive ? "ok" : "muted"}}">${{p.service_alive ? "🟢" : "⚪"}} :${{Number(p.service_port)}}</span>` : ""}}
              </div>
              ${{hasHb ? `<span class="badge ${{hbCls}}">${{esc(p.last_state)}} · ${{esc(fmtAgo(p.last_heartbeat_at))}}</span>` : ""}}
            </div>
            <div class="meta muted" style="font-size:12px;">${{summaryParts.join(" · ")}}</div>
            ${{p.last_summary ? `<div class="meta" style="font-size:12px;">${{esc(p.last_summary)}}</div>` : ""}}
            <div class="btn-row">
              <button type="button" class="btn compact primary" onclick="openProjectChat('${{esc(p.name)}}')">💬 Chat</button>
              ${{Number(p.service_port || 0) > 0 ? `<a class="btn compact" href="${{esc(buildProjectAppUrl(p.service_port, p.service_path || "/"))}}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;">🌐 App</a>` : ""}}
              <button type="button" class="btn compact" onclick="openProjectSettingsModal('${{esc(p.name)}}')">⚙️ Settings</button>
            </div>
          </div>
        `;
      }};
      const botItems = projects.filter((p) => (p.project_type || "project") === "bot");
      const projItems = projects.filter((p) => (p.project_type || "project") !== "bot");
      let projHtml = "";
      if (!projects.length) {{
        projHtml = '<div class="card muted">No projects registered yet.</div>';
      }} else {{
        if (botItems.length) {{
          projHtml += '<div class="meta muted" style="margin:4px 0 6px;font-weight:600;">🤖 Autonomous Bots</div>' + botItems.map(renderProjCard).join("");
        }}
        if (projItems.length) {{
          projHtml += (botItems.length ? '<div class="meta muted" style="margin:10px 0 6px;font-weight:600;">📁 Project Workspaces</div>' : "") + projItems.map(renderProjCard).join("");
        }}
      }}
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

      const opts = projects.map((p) => `<option value="${{esc(p.name)}}">${{esc(p.name)}} (${{esc(p.status)}})</option>`).join("");
      const schedSel = document.getElementById("sched-project");
      schedSel.innerHTML = opts || '<option value="default">default</option>';
      renderChatProjectSelectOptions();

      document.getElementById("digest-summary").innerHTML = `
        <strong>Projects:</strong> ${{counts.total ?? 0}} total (${{counts.active ?? 0}} active) ·
        <strong>Runs (24h):</strong> ${{counts.runs_total ?? 0}} (✅ ${{counts.runs_success ?? 0}}, ❌ ${{counts.runs_error ?? 0}}) ·
        <strong>Alerts:</strong> ${{counts.alerts_count ?? 0}}
      `;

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
            <button type="button" class="btn compact" onclick="toggleSchedule('${{esc(t.task_id)}}')">${{t.enabled ? "⏸️ Pause" : "▶️ Resume"}}</button>
            <button type="button" class="btn compact" onclick="runSchedule('${{esc(t.task_id)}}')">▶ Run Now</button>
            <button type="button" class="btn compact danger" onclick="deleteSchedule('${{esc(t.task_id)}}')">🗑 Delete</button>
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
    window.editProjectService = async function(name, currentPort, currentDesc) {{
      const portRaw = window.prompt(`Web app port for ${{name}} (0 to clear):`, String(currentPort || ""));
      if (portRaw === null) return;
      const port = Number(portRaw.trim() || "0");
      if (!Number.isInteger(port) || port < 0 || port > 65535) {{
        toast("Port must be an integer between 0 and 65535");
        return;
      }}
      let desc = currentDesc || "";
      if (port > 0) {{
        const d = window.prompt(`Short description for ${{name}} (optional):`, desc);
        if (d !== null) desc = d;
      }}
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/service`, {{
          method: "POST",
          body: JSON.stringify({{ port, path: "/", desc }}),
        }});
        toast(port > 0 ? `Saved port :${{port}} for ${{name}}` : `Cleared port for ${{name}}`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.initProjectRule = async function(name) {{
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/init-rule`, {{ method: "POST", body: "{{}}" }});
        toast(`Installed rule for ${{name}}`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    window.toggleProjectType = async function(name, nextType) {{
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/type`, {{
          method: "POST",
          body: JSON.stringify({{ project_type: nextType }}),
        }});
        toast(`${{name}} set to ${{nextType}} (rule refreshed)`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    document.getElementById("btn-board-sync-rules")?.addEventListener("click", async () => {{
      try {{
        const res = await apiFetch("/api/projects/sync-rules", {{ method: "POST", body: "{{}}" }});
        const cnt = (res.updated || []).length;
        toast(`Synced rules to ${{cnt}} workspace(s)`);
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }});

    window.openProjectChat = async function(name) {{
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}/open`, {{ method: "POST", body: "{{}}" }});
      }} catch (err) {{ /* non-fatal if busy */ }}
      setHashRoute("chat", name);
    }};

    window.deleteProject = async function(name) {{
      if (!window.confirm(`Delete project '${{name}}' from gateway? (Files on disk remain intact)`)) return;
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(name)}}`, {{ method: "DELETE" }});
        toast(`Deleted ${{name}}`);
        if (state.activeProject === name) state.activeProject = "";
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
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
        toast("Scheduled task triggered");
      }} catch (err) {{ toast(err.message); }}
    }};

    window.deleteSchedule = async function(tid) {{
      try {{
        await apiFetch(`/api/schedules/${{encodeURIComponent(tid)}}`, {{ method: "DELETE" }});
        toast("Schedule deleted");
        await refreshState();
      }} catch (err) {{ toast(err.message); }}
    }};

    let activeTurnTimer = null;
    let activeTurnData = null;
    const activeLiveTurnRotators = new Map();
    const recentSteerKeys = new Map();

    function _appendSteerBubble(box, inst, source) {{
      if (!box) return;
      const b = document.createElement("div");
      b.className = "msg user";
      const srcLabel = source ? esc(source) : "web";
      b.innerHTML = `<div class="msg-head"><span>🎯 Steered (${{srcLabel}})</span><span>Just now</span></div><div class="msg-body">${{renderMarkdown(inst)}}</div>`;
      box.appendChild(b);
    }}

    function handleSteerRotation(proj, inst, source) {{
      const p = proj || state.activeProject || "";
      const text = (inst || "").trim();
      if (!p || !text) return;
      const key = p + "\\n" + text;
      const now = Date.now();
      const prevAt = recentSteerKeys.get(key) || 0;
      if (now - prevAt < 3000) return;
      recentSteerKeys.set(key, now);
      if (recentSteerKeys.size > 40) {{
        for (const [k, t] of recentSteerKeys.entries()) {{
          if (now - t > 10000) recentSteerKeys.delete(k);
        }}
      }}
      const rotator = activeLiveTurnRotators.get(p);
      if (rotator) {{
        rotator(text, source || "web");
        return;
      }}
      if (state.activeTab === "chat" && (!state.activeProject || p === state.activeProject)) {{
        const box = document.getElementById("chat-messages");
        if (!box) return;
        const oldBubble = document.getElementById("active-turn-bubble");
        if (oldBubble) {{
          oldBubble.removeAttribute("id");
          const oldHead = oldBubble.querySelector(".msg-head span:first-child");
          if (oldHead) oldHead.textContent = "🤖 agy (steered)";
          const oldStat = oldBubble.querySelector(".live-stat");
          if (oldStat) oldStat.textContent = "↪️ Steered — continues below";
          const oldBody = oldBubble.querySelector(".msg-body");
          if (oldBody && (!activeTurnData || !activeTurnData.text)) {{
            oldBody.innerHTML = '<span class="muted">Steered before output started — see new reply below.</span>';
          }}
        }}
        _appendSteerBubble(box, text, source || "web");
        if (activeTurnData && (!activeTurnData.project || activeTurnData.project === p)) {{
          const nextTurn = {{
            turn_id: activeTurnData.turn_id || "",
            project: p,
            source: activeTurnData.source || source || "web",
            phase: "🎯 Applying steer...",
            started_at: Date.now() / 1000,
            toolMap: {{}},
            toolSeq: 0,
            tool_count: 0,
            tools: [],
            text: "",
          }};
          activeTurnData = null;
          renderOrUpdateActiveTurn(nextTurn);
        }}
        autoScrollChat(box, true);
      }}
    }}

    function clearActiveTurnUi() {{
      if (activeTurnTimer) {{
        clearInterval(activeTurnTimer);
        activeTurnTimer = null;
      }}
      activeTurnData = null;
      const el = document.getElementById("active-turn-bubble");
      if (el) el.remove();
      syncChatComposerControls(state.activeProject);
    }}

    function renderOrUpdateActiveTurn(turnData) {{
      if (!turnData) return;
      const turnProj = turnData.project || state.activeProject || "";
      if (isProjectStreaming(turnProj) || (state.activeProject && turnProj !== state.activeProject)) return;
      const box = document.getElementById("chat-messages");
      if (!box) return;
      if (box.dataset.project && box.dataset.project !== turnProj) return;
      const emptyCard = box.querySelector(".card.muted");
      if (emptyCard) emptyCard.remove();

      const started = Number(turnData.started_at || (Date.now() / 1000));
      const toolsArr = Array.isArray(turnData.tools) ? turnData.tools : [];
      const toolCount = Number(turnData.tool_count ?? toolsArr.length);
      activeTurnData = {{
        turn_id: turnData.turn_id || "",
        project: turnData.project || state.activeProject || "",
        source: turnData.source || "web",
        phase: turnData.phase || "🧠 Thinking...",
        started_at: started,
        toolMap: turnData.toolMap || {{}},
        toolSeq: Number(turnData.toolSeq || 0),
        tool_count: toolCount,
        tools: toolsArr,
        text: turnData.text || "",
      }};

      let bubble = document.getElementById("active-turn-bubble");
      if (!bubble) {{
        bubble = document.createElement("div");
        bubble.id = "active-turn-bubble";
        bubble.className = "msg assistant";
        bubble.innerHTML = `
          <div class="msg-head">
            <span>🤖 agy (working)</span>
            <span class="live-stat"></span>
          </div>
          <div class="tool-panel" style="display:none;">
            <div class="tool-panel-head">⚙️ Tools (0)</div>
            <div class="tool-log"></div>
          </div>
          <div class="msg-body"></div>
        `;
        box.appendChild(bubble);
      }}

      const statEl = bubble.querySelector(".live-stat");
      const updateClock = () => {{
        if (!activeTurnData) return;
        const sec = Math.max(0, (Date.now() / 1000) - Number(activeTurnData.started_at || (Date.now() / 1000)));
        statEl.textContent = `${{activeTurnData.phase || "🧠 Thinking..."}} (${{sec.toFixed(1)}}s)`;
      }};
      updateClock();
      if (!activeTurnTimer) {{
        activeTurnTimer = setInterval(updateClock, 250);
      }}

      const panelEl = bubble.querySelector(".tool-panel");
      const headEl = bubble.querySelector(".tool-panel-head");
      const logEl = bubble.querySelector(".tool-log");
      if (activeTurnData.tools.length) {{
        panelEl.style.display = "block";
        headEl.textContent = `⚙️ Tools (${{activeTurnData.tool_count || activeTurnData.tools.length}})`;
        logEl.innerHTML = activeTurnData.tools.map((t) => `<div>${{esc(t)}}</div>`).join("");
        logEl.scrollTop = logEl.scrollHeight;
      }} else {{
        panelEl.style.display = "none";
      }}

      const bodyEl = bubble.querySelector(".msg-body");
      const cleaned = stripStreamingProtocolTags(activeTurnData.text);
      bodyEl.innerHTML = cleaned
        ? renderMarkdown(cleaned)
        : '<span class="muted">Working on server — reply will appear here automatically...</span>';

      document.getElementById("btn-chat-steer").style.display = "inline-flex";
      document.getElementById("btn-chat-stop").style.display = "inline-flex";
      syncChatComposerControls(activeTurnData.project || state.activeProject);
      autoScrollChat(box);
    }}

    async function loadChatHistory(projOverride = "") {{
      const proj = projOverride || state.activeProject || document.getElementById("chat-project-select").value || "default";
      try {{
        const res = await apiFetch(`/api/chat/history?project=${{encodeURIComponent(proj)}}`);
        if (state.activeProject && proj !== state.activeProject) return;
        clearActiveTurnUi();
        const box = document.getElementById("chat-messages");
        box.dataset.project = proj;
        const msgs = res.messages || [];
        const keepStick = chatScrollState.stick;
        const keepTop = box.scrollTop;
        box.innerHTML = msgs.length ? msgs.map((m) => {{
          const toolsHtml = Array.isArray(m.tools) && m.tools.length
            ? `<details class="tool-details"><summary>⚙️ ${{m.tools.length}} tool step${{m.tools.length === 1 ? "" : "s"}}</summary><div class="tool-log">${{m.tools.map((t) => `<div>${{esc(t)}}</div>`).join("")}}</div></details>`
            : "";
          const actionsHtml = m.role === "assistant" ? renderActionChipsHtml(m.actions) : "";
          const metaHtml = m.role === "assistant" ? renderReplyMetaHtml(m.meta) : "";
          const voiceHtml = m.role === "assistant" ? renderVoiceFootHtml(m.id) : "";
          const rawSrc = String(m.source || "web");
          const isIpcMsg = rawSrc.startsWith("ipc:");
          const ipcFrom = isIpcMsg ? rawSrc.slice(4) : "";
          const headLabel = isIpcMsg
            ? (m.role === "user" ? `📨 From ${{esc(ipcFrom)}} (IPC)` : `🤖 agy (reply to ${{esc(ipcFrom)}})`)
            : `${{m.role === "user" ? "🧑 You" : "🤖 agy"}} (${{esc(rawSrc)}})`;
          return `
            <div class="msg ${{m.role === "user" ? "user" : "assistant"}}">
              <div class="msg-head">
                <span>${{headLabel}}</span>
                <span>${{esc(fmtTs(m.timestamp))}}</span>
              </div>
              ${{toolsHtml}}
              <div class="msg-body">${{renderMarkdown(m.role === "assistant" ? stripStreamingProtocolTags(m.text, false) : m.text)}}</div>
              ${{actionsHtml}}
              ${{metaHtml}}
              ${{voiceHtml}}
            </div>
          `;
        }}).join("") : '<div class="card muted">No shared messages recorded for this project yet.</div>';
        if (res.live_turn) {{
          renderOrUpdateActiveTurn(res.live_turn);
        }} else if (res.busy) {{
          renderOrUpdateActiveTurn({{
            project: proj,
            phase: "⏳ Processing on server...",
            started_at: Date.now() / 1000,
            tool_count: 0,
            tools: [],
            text: "",
          }});
        }}
        syncChatComposerControls(proj);
        chatScrollState.stick = keepStick;
        if (keepStick) {{
          autoScrollChat(box);
        }} else {{
          box.scrollTop = keepTop;
        }}
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    // Follow new output only while the reader is at the bottom; never yank them away from older messages.
    const chatScrollState = {{ stick: true }};
    function isNearBottom(el) {{
      return el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    }}
    function autoScrollChat(box, force = false) {{
      if (force || chatScrollState.stick) {{
        box.scrollTop = box.scrollHeight;
        chatScrollState.stick = true;
      }}
    }}
    (function bindChatScrollTracking() {{
      const box = document.getElementById("chat-messages");
      if (!box) return;
      box.addEventListener("scroll", () => {{
        chatScrollState.stick = isNearBottom(box);
      }}, {{ passive: true }});
    }})();

    function renderPendingAttachments() {{
      const host = document.getElementById("pending-attachments");
      if (!host) return;
      host.classList.toggle("has-items", state.pendingAttachments.length > 0);
      host.innerHTML = state.pendingAttachments.map((a, i) => {{
        const thumb = a.is_image && a.preview_url
          ? `<img src="${{esc(a.preview_url)}}" alt="" />`
          : `<span class="att-icon">${{a.uploading ? "⏳" : "📄"}}</span>`;
        return `<span class="att-chip${{a.uploading ? " uploading" : ""}}" title="${{esc(a.filename)}}">`
          + thumb
          + `<span class="att-name">${{esc(a.filename)}}</span>`
          + `<button type="button" class="att-x" aria-label="Remove attachment" onclick="removePendingAttachment(${{i}})">×</button>`
          + `</span>`;
      }}).join("");
    }}

    window.removePendingAttachment = function(idx) {{
      state.pendingAttachments.splice(idx, 1);
      renderPendingAttachments();
    }};

    async function uploadComposerFiles(fileList) {{
      for (const file of Array.from(fileList || [])) {{
        const slot = {{ id: "", filename: file.name || "file", uploading: true, is_image: false, preview_url: "" }};
        state.pendingAttachments.push(slot);
        renderPendingAttachments();
        try {{
          const fd = new FormData();
          fd.append("file", file, file.name || "file");
          const resp = await fetch("/api/chat/upload", {{ method: "POST", credentials: "same-origin", body: fd }});
          if (resp.status === 401 && AUTH_REQUIRED) {{
            document.getElementById("auth-overlay").classList.add("open");
            throw new Error("Authentication required");
          }}
          const json = await resp.json().catch(() => ({{}}));
          if (!resp.ok || json.ok === false) throw new Error(json.error || ("HTTP " + resp.status));
          Object.assign(slot, json, {{ uploading: false }});
        }} catch (err) {{
          const at = state.pendingAttachments.indexOf(slot);
          if (at !== -1) state.pendingAttachments.splice(at, 1);
          if (err.message !== "Authentication required") toast("Upload failed: " + err.message);
        }}
        renderPendingAttachments();
      }}
    }}

    async function sendChatPrompt() {{
      const input = document.getElementById("chat-input");
      const prompt = input.value.trim();
      const proj = document.getElementById("chat-project-select").value || state.activeProject;
      if (state.pendingAttachments.some((a) => a.uploading)) {{
        toast("Upload in progress...");
        return;
      }}
      const sentAttachments = state.pendingAttachments.filter((a) => a.id);
      const isBusyHere = !!(proj && (isProjectStreaming(proj) || (activeTurnData && activeTurnData.project === proj) || (state.runningProjects && state.runningProjects.has(proj))));
      if (isBusyHere && prompt && !sentAttachments.length) {{
        await steerChatPrompt();
        return;
      }}
      if ((!prompt && !sentAttachments.length) || !proj || isBusyHere) {{
        if (isBusyHere && sentAttachments.length) toast("Cannot attach files mid-turn; wait for completion or stop first");
        return;
      }}
      state.pendingAttachments = [];
      renderPendingAttachments();

      clearActiveTurnUi();
      state.streamingProjects.add(proj);
      input.value = "";
      input.style.height = "auto";
      syncChatComposerControls(proj);

      const box = document.getElementById("chat-messages");
      box.dataset.project = proj;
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
        <div class="msg-body">${{prompt ? renderMarkdown(prompt) : ""}}${{sentAttachments.length ? `<div class="msg-attachments">${{sentAttachments.map((a) => `<span class="att-chip">${{a.is_image ? `<img src="${{esc(a.preview_url)}}" alt="" />` : '<span class="att-icon">📄</span>'}}<span class="att-name">${{esc(a.filename)}}</span></span>`).join("")}}</div>` : ""}}</div>
      `;
      box.appendChild(userBubble);

      // 2. Live streaming assistant bubble directly inside #chat-messages
      let liveBubble = document.createElement("div");
      liveBubble.className = "msg assistant";
      liveBubble.innerHTML = `
        <div class="msg-head">
          <span>🤖 agy (streaming)</span>
          <span class="live-stat">⏳ Contacting agy... (0.0s)</span>
        </div>
        <div class="tool-panel" style="display:none;">
          <div class="tool-panel-head">⚙️ Tools (0)</div>
          <div class="tool-log"></div>
        </div>
        <div class="msg-body"><span class="muted">Waiting for response...</span></div>
      `;
      box.appendChild(liveBubble);
      autoScrollChat(box, true);

      let sStat = liveBubble.querySelector(".live-stat");
      let sToolPanel = liveBubble.querySelector(".tool-panel");
      let sToolHead = liveBubble.querySelector(".tool-panel-head");
      let sTools = liveBubble.querySelector(".tool-log");
      let sText = liveBubble.querySelector(".msg-body");

      let startedAt = Date.now();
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
      let receivedFinal = false;

      activeLiveTurnRotators.set(proj, (steerInst, steerSrc) => {{
        if (isFinished) return;
        const elapsed = ((Date.now() - startedAt) / 1000).toFixed(1);
        const oldHead = liveBubble.querySelector(".msg-head span:first-child");
        if (oldHead) oldHead.textContent = "🤖 agy (steered)";
        sStat.textContent = `↪️ Steered (${{elapsed}}s) — continues below`;
        if (!accText) {{
          sText.innerHTML = '<span class="muted">Steered before output started — see new reply below.</span>';
        }}
        if (state.activeProject === proj && box.dataset.project === proj) {{
          _appendSteerBubble(box, steerInst, steerSrc || "web");
        }}
        const nextBubble = document.createElement("div");
        nextBubble.className = "msg assistant";
        nextBubble.innerHTML = `
          <div class="msg-head">
            <span>🤖 agy (streaming)</span>
            <span class="live-stat">🎯 Applying steer... (0.0s)</span>
          </div>
          <div class="tool-panel" style="display:none;">
            <div class="tool-panel-head">⚙️ Tools (0)</div>
            <div class="tool-log"></div>
          </div>
          <div class="msg-body"><span class="muted">Continuing with steered instruction...</span></div>
        `;
        if (state.activeProject === proj && box.dataset.project === proj) {{
          box.appendChild(nextBubble);
        }}
        liveBubble = nextBubble;
        sStat = liveBubble.querySelector(".live-stat");
        sToolPanel = liveBubble.querySelector(".tool-panel");
        sToolHead = liveBubble.querySelector(".tool-panel-head");
        sTools = liveBubble.querySelector(".tool-log");
        sText = liveBubble.querySelector(".msg-body");
        toolNodes.clear();
        accText = "";
        startedAt = Date.now();
        phaseLabel = "🎯 Applying steer...";
        if (state.activeProject === proj) {{
          autoScrollChat(box, true);
        }}
      }});
      try {{
        const resp = await fetch("/api/chat/send", {{
          method: "POST",
          credentials: "same-origin",
          headers: {{ "Content-Type": "application/json" }},
          body: JSON.stringify({{ project: proj, prompt, attachments: sentAttachments.map((a) => a.id) }}),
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
              // Keepalive
            }} else if (ev.type === "tool") {{
              phaseLabel = "⚙️ Running tools...";
              sToolPanel.style.display = "block";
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
              sToolHead.textContent = `⚙️ Tools (${{toolNodes.size}})`;
              sTools.scrollTop = sTools.scrollHeight;
            }} else if (ev.type === "text_delta") {{
              phaseLabel = "✍️ Streaming...";
              accText += ev.text || "";
              const cleaned = stripStreamingProtocolTags(accText);
              sText.innerHTML = cleaned ? renderMarkdown(cleaned) : '<span class="muted">Preparing output...</span>';
            }} else if (ev.type === "done") {{
              isFinished = true;
              receivedFinal = true;
              if (ev.text) accText = ev.text;
              const cleanedDone = stripStreamingProtocolTags(accText);
              sText.innerHTML = cleanedDone ? renderMarkdown(cleanedDone) : "";
              const actsHtml = renderActionChipsHtml(ev.actions);
              if (actsHtml) {{
                liveBubble.insertAdjacentHTML("beforeend", actsHtml);
              }}
              const metaBar = renderReplyMetaHtml(ev.meta);
              if (metaBar) {{
                liveBubble.insertAdjacentHTML("beforeend", metaBar);
              }}
              const vFoot = renderVoiceFootHtml(ev.message_id);
              if (vFoot) {{
                liveBubble.insertAdjacentHTML("beforeend", vFoot);
              }}
              sStat.textContent = "✅ Done (" + (ev.duration_seconds || 0).toFixed(1) + "s)";
            }} else if (ev.type === "error") {{
              isFinished = true;
              receivedFinal = true;
              sStat.textContent = "⚠️ Error";
              sText.innerHTML = `<span style="color:#ef4444;">${{esc(ev.error || "Unknown error")}}</span>`;
            }}
            if (state.activeProject === proj) {{
              autoScrollChat(box);
            }}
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
        activeLiveTurnRotators.delete(proj);
        state.streamingProjects.delete(proj);
        syncChatComposerControls(state.activeProject);
        if (receivedFinal) {{
          setTimeout(() => {{
            if (state.activeProject === proj) {{
              loadChatHistory(proj);
            }}
            refreshState();
          }}, 200);
        }} else if (streamStarted) {{
          // Stream closed mid-turn (mobile sleep/tailscale drop); immediately re-sync live_turn from server
          setTimeout(() => {{
            if (!isProjectStreaming(proj)) {{
              if (state.activeProject === proj) {{
                loadChatHistory(proj);
              }}
              refreshState();
            }}
          }}, 150);
        }}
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
              <a class="btn compact primary" href="${{esc(r.url)}}" target="_blank" rel="noopener noreferrer">🌐 Open Report</a>
            </div>
          </div>
        `).join("") : '<div class="card muted">No saved HTML reports in runtime/artifacts/.</div>';

        document.getElementById("logs-errors").textContent = (logRes.errors || []).join("\\n") || "(no recent errors)";
        document.getElementById("logs-traces").textContent = (logRes.traces || []).join("\\n") || "(no recent traces)";
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    state.filesPath = "";
    state.filesParent = "";

    window.openChatFileChip = function(btn) {{
      const rawUrl = btn.getAttribute("data-file-url") || "";
      const absPath = rawUrl.replace(/^file:\\/\\//i, "").split("#")[0];
      const proj = state.activeProject || "default";
      const projObj = (state.data?.projects || []).find((p) => p.name === proj);
      const projRoot = (projObj?.path || "").replace(/\\/+$/, "");
      let relPath = "";
      if (projRoot && absPath.startsWith(projRoot + "/")) {{
        relPath = absPath.slice(projRoot.length + 1);
      }} else if (absPath) {{
        const marker = "/" + proj + "/";
        const idx = absPath.indexOf(marker);
        if (idx !== -1) {{
          relPath = absPath.slice(idx + marker.length);
        }} else {{
          relPath = absPath.split("/").pop() || "";
        }}
      }}
      if (relPath) {{
        window.open(`/api/files/view?project=${{encodeURIComponent(proj)}}&path=${{encodeURIComponent(relPath)}}`, "_blank", "noopener");
      }} else {{
        setHashRoute("files");
      }}
    }};

    window.loadFiles = async function(relPath = "") {{
      const proj = document.getElementById("chat-project-select").value || state.activeProject || "default";
      try {{
        const res = await apiFetch(`/api/files?project=${{encodeURIComponent(proj)}}&path=${{encodeURIComponent(relPath)}}`);
        state.filesPath = res.path || "";
        state.filesParent = res.parent || "";
        const rootLabel = res.project || proj;
        const crumbEl = document.getElementById("files-breadcrumb");
        if (crumbEl) {{
          const segs = state.filesPath ? state.filesPath.split("/").filter(Boolean) : [];
          let crumbHtml = "";
          if (!segs.length) {{
            crumbHtml = `<span class="crumb-cur">${{esc(rootLabel)}}</span>`;
          }} else {{
            crumbHtml = `<button type="button" class="crumb-link" onclick="loadFiles('')">${{esc(rootLabel)}}</button>`;
            let acc = "";
            segs.forEach((seg, idx) => {{
              acc = acc ? `${{acc}}/${{seg}}` : seg;
              crumbHtml += '<span class="crumb-sep">/</span>';
              if (idx === segs.length - 1) {{
                crumbHtml += `<span class="crumb-cur">${{esc(seg)}}</span>`;
              }} else {{
                const safeAcc = esc(acc).replace(/'/g, "\\'");
                crumbHtml += `<button type="button" class="crumb-link" onclick="loadFiles('${{safeAcc}}')">${{esc(seg)}}</button>`;
              }}
            }});
          }}
          crumbEl.innerHTML = crumbHtml;
        }}
        const upBtn = document.getElementById("btn-files-up");
        if (upBtn) upBtn.disabled = !state.filesPath;

        const entries = res.entries || [];
        document.getElementById("files-list").innerHTML = entries.length ? entries.map((f) => {{
          const viewUrl = `/api/files/view?project=${{encodeURIComponent(res.project || proj)}}&path=${{encodeURIComponent(f.rel_path)}}`;
          const rawUrl = `/api/files/raw?project=${{encodeURIComponent(res.project || proj)}}&path=${{encodeURIComponent(f.rel_path)}}&download=1`;
          if (f.is_dir) {{
            return `
              <div class="file-row">
                <div class="file-main" onclick="loadFiles('${{esc(f.rel_path)}}')">
                  <span>${{esc(f.icon)}}</span>
                  <span class="file-name">${{esc(f.name)}}/</span>
                </div>
                <button type="button" class="btn compact" onclick="loadFiles('${{esc(f.rel_path)}}')">Open</button>
              </div>
            `;
          }}
          return `
            <div class="file-row">
              <a class="file-main" href="${{esc(viewUrl)}}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;color:inherit;">
                <span>${{esc(f.icon)}}</span>
                <span class="file-name">${{esc(f.name)}}</span>
                <span class="muted" style="font-size:11px;flex-shrink:0;">${{esc(f.size_human)}}</span>
              </a>
              <div style="display:flex;gap:4px;">
                <a class="btn compact primary" href="${{esc(viewUrl)}}" target="_blank" rel="noopener noreferrer">👁️</a>
                <a class="btn compact" href="${{esc(rawUrl)}}" download>⬇️</a>
              </div>
            </div>
          `;
        }}).join("") : '<div class="card muted">This directory is empty.</div>';
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    function fmtCompactNum(n) {{
      n = Number(n || 0);
      if (n >= 1e9) return (n / 1e9).toFixed(2) + "B";
      if (n >= 1e6) return (n / 1e6).toFixed(1) + "M";
      if (n >= 1e3) return (n / 1e3).toFixed(1) + "k";
      return String(n);
    }}

    function quotaLabel(name) {{
      return String(name || "Limit").replace(/\s*remaining\s*$/i, "");
    }}

    function renderQuotaGroups(groups, compact) {{
      return groups.map((g) => `
        <div class="card">
          <div class="quota-group-title">${{esc(g.name)}}</div>
          ${{(g.buckets || []).map((b) => {{
            const left = Math.max(0, Math.min(100, Number(b.remaining_pct)));
            const cls = left <= 10 ? "crit" : (left <= 30 ? "warn" : "");
            return `<div class="quota-row">
              <div class="quota-head"><span>${{esc(quotaLabel(b.name))}}</span><span class="quota-pct"><b>${{left}}% left</b> · ${{b.used_pct}}% used</span></div>
              <div class="quota-bar"><div class="quota-fill ${{cls}}" style="width:${{left}}%"></div></div>
              ${{b.reset ? `<div class="quota-foot">Resets ${{esc(b.reset)}}</div>` : ""}}
            </div>`;
          }}).join("")}}
        </div>`).join("");
    }}

    window.loadMenuQuota = async function() {{
      const host = document.getElementById("menu-quota");
      const sub = document.getElementById("menu-usage-sub");
      if (!host) return;
      try {{
        const res = await apiFetch("/api/usage");
        const groups = (res.quota || {{}}).groups || [];
        if (!groups.length) {{
          host.innerHTML = "";
          if (sub) sub.style.display = "";
          return;
        }}
        const g = groups[0];
        const buckets = (g && g.buckets) || [];
        const items = buckets.slice(0, 2).map((b) => {{
          const rawPct = b.remaining_pct !== undefined && b.remaining_pct !== null
            ? Number(b.remaining_pct)
            : Number(b.remaining_fraction ?? 1) * 100;
          const pct = Math.max(0, Math.min(100, Math.round(rawPct)));
          const isLow = pct <= 10;
          const isWarn = !isLow && pct <= 30;
          const cls = isLow ? "crit" : (isWarn ? "warn" : "");
          const rawName = String(b.name || "");
          const shortLbl = /5|five/i.test(rawName) ? "5h" : (/week/i.test(rawName) ? "Wk" : rawName.slice(0, 6));
          return `
            <div class="quota-row" style="display:flex;align-items:center;gap:6px;margin:2px 0;font-size:11px;">
              <span class="muted" style="min-width:20px;">${{esc(shortLbl)}}</span>
              <span class="quota-bar" style="flex:1 1 auto;height:5px;margin:0;">
                <span class="quota-fill ${{cls}}" style="display:block;height:100%;width:${{pct}}%;"></span>
              </span>
              <span class="mono" style="min-width:30px;text-align:right;">${{pct}}%</span>
            </div>`;
        }}).join("");
        host.innerHTML = items;
        if (sub) sub.style.display = items ? "none" : "";
      }} catch (err) {{ /* menu stays usable without quota */ }}
    }};

    window.loadUsage = async function(force = false) {{
      try {{
        const res = await apiFetch("/api/usage" + (force ? "?refresh=1" : ""));
        const q = res.quota || {{}};
        const groups = q.groups || [];
        document.getElementById("usage-quota").innerHTML = groups.length
          ? renderQuotaGroups(groups, false)
          : '<div class="card muted">Could not fetch quota from agy. Check CLI authentication.</div>';

        document.getElementById("usage-credits").innerHTML = q.credits !== null && q.credits !== undefined
          ? `<div class="card"><div class="stat-l muted">💳 AI credits balance</div><div class="stat-v" style="font-size:18px;font-weight:700;">${{esc(q.credits)}}</div></div>`
          : "";

        const s = res.session || {{}};
        document.getElementById("usage-session").innerHTML = `
          <div class="card">
            <div class="settings-hint" style="margin:0 0 8px;">Project: <b>${{esc(s.project || "-")}}</b></div>
            <div class="stat-grid">
              <div class="stat"><div class="stat-v">${{esc(s.turns ?? 0)}}</div><div class="stat-l">Turns</div></div>
              <div class="stat"><div class="stat-v">${{esc(s.duration || "0s")}}</div><div class="stat-l">Runtime</div></div>
              <div class="stat"><div class="stat-v">${{esc(s.tokens || "0")}}</div><div class="stat-l">Tokens</div></div>
              <div class="stat"><div class="stat-v">${{esc(s.thinking_tokens || "0")}}</div><div class="stat-l">Thinking tokens</div></div>
            </div>
            <div class="settings-hint" style="margin-top:8px;">All projects: ${{esc(s.all_turns ?? 0)}} turns · ${{esc(s.all_tokens || "0")}} tokens</div>
          </div>`;

        const gf = res.gemini_fallback || {{}};
        const gu = gf.api_usage || {{}};
        const gfMode = gf.active_fallback
          ? "🟡 ACTIVE FALLBACK"
          : (gf.enabled ? "🟢 Standby (AGY Subscription)" : "⚪ Disabled");
        const gfCost = Number(gu.estimated_cost_usd || 0).toFixed(4);
        document.getElementById("usage-api-fallback").innerHTML = `
          <div class="card">
            <div class="settings-hint" style="margin:0 0 8px;">Mode: <b>${{esc(gfMode)}}</b> · Key: <code>${{esc(gf.api_key_masked || "(not set)")}}</code> · Model: <code>${{esc(gf.fallback_model || "-")}}</code></div>
            ${{gf.active_fallback && gf.reset_at_iso ? `<div class="settings-hint" style="margin:0 0 8px;">Auto switch-back after: <code>${{esc(gf.reset_at_iso)}}</code></div>` : ""}}
            <div class="stat-grid">
              <div class="stat"><div class="stat-v">${{esc(gu.total_turns ?? 0)}}</div><div class="stat-l">API Turns</div></div>
              <div class="stat"><div class="stat-v">~$${{esc(gfCost)}}</div><div class="stat-l">Est. Spend (USD)</div></div>
              <div class="stat"><div class="stat-v">${{esc(Number(gu.total_tokens || 0).toLocaleString())}}</div><div class="stat-l">Total Tokens</div></div>
              <div class="stat"><div class="stat-v">${{esc(Number(gu.total_input_tokens || 0).toLocaleString())}} / ${{esc(Number(gu.total_output_tokens || 0).toLocaleString())}}</div><div class="stat-l">In / Out Tokens</div></div>
            </div>
            <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" class="btn compact" id="btn-usage-reset-api">🧹 Reset API Stats</button>
              ${{gf.active_fallback ? `<button type="button" class="btn compact" id="btn-usage-check-quota">🔄 Check Quota &amp; Switch Back</button>` : ""}}
            </div>
          </div>`;
        const resetApiBtn = document.getElementById("btn-usage-reset-api");
        if (resetApiBtn) {{
          resetApiBtn.onclick = async () => {{
            await apiFetch("/api/settings/gemini-fallback", {{ method: "POST", body: JSON.stringify({{ action: "reset_usage" }}) }});
            toast("API Key usage stats reset");
            await loadUsage(false);
          }};
        }}
        const checkQBtn = document.getElementById("btn-usage-check-quota");
        if (checkQBtn) {{
          checkQBtn.onclick = async () => {{
            await apiFetch("/api/settings/gemini-fallback", {{ method: "POST", body: JSON.stringify({{ action: "check_quota" }}) }});
            toast("Quota checked");
            await loadUsage(true);
            await loadGeminiFallbackSettings();
          }};
        }}
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    function fmtMtime(ts) {{
      if (!ts) return "";
      const d = new Date(ts * 1000);
      return d.toLocaleString([], {{ month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }});
    }}

    window.loadArtifacts = async function() {{
      const host = document.getElementById("artifacts-list");
      const proj = document.getElementById("chat-project-select").value || state.activeProject || "";
      try {{
        const res = await apiFetch(`/api/artifacts?project=${{encodeURIComponent(proj)}}`);
        const items = res.artifacts || [];
        host.innerHTML = items.length ? items.map((a) => `
          <div class="file-row">
            <a class="file-main" href="${{esc(a.view_url)}}" target="_blank" rel="noopener noreferrer" style="text-decoration:none;color:inherit;">
              <span>${{esc(a.icon)}}</span>
              <span class="file-name">${{esc(a.name)}}</span>
              <span class="src-badge">${{esc(a.source)}}</span>
            </a>
            <span class="muted" style="font-size:11px;flex-shrink:0;">${{esc(a.size_human)}}</span>
            <div style="display:flex;gap:4px;">
              <a class="btn compact primary" href="${{esc(a.view_url)}}" target="_blank" rel="noopener noreferrer" title="View">👁️</a>
              <a class="btn compact" href="${{esc(a.download_url)}}" download title="Download">⬇️</a>
            </div>
          </div>`).join("")
          : `<div class="card muted">${{res.has_conversation ? "No artifacts yet for this conversation." : "No active conversation yet. Send a message first, or add files to runtime/artifacts/ in the project."}}</div>`;
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    function renderSkills() {{
      const q = (document.getElementById("skills-filter").value || "").trim().toLowerCase();
      const all = state.skills || [];
      const match = (s) => !q || (s.name + " " + s.description + " " + s.plugin).toLowerCase().includes(q);
      const shown = all.filter(match);
      const row = (s) => `<div class="skill-item"><b>${{esc(s.name)}}</b><div class="skill-desc">${{esc(s.description)}}</div></div>`;
      const builtin = shown.filter((s) => !s.plugin);
      const plugins = {{}};
      shown.filter((s) => s.plugin).forEach((s) => {{ (plugins[s.plugin] = plugins[s.plugin] || []).push(s); }});

      let html = "";
      if (builtin.length) {{
        html += `<details class="card skill-group" ${{q ? "open" : ""}}><summary>Built-in (${{builtin.length}})</summary>${{builtin.map(row).join("")}}</details>`;
      }}
      Object.keys(plugins).sort().forEach((name) => {{
        html += `<details class="card skill-group" ${{q ? "open" : ""}}><summary>🔌 ${{esc(name)}} (${{plugins[name].length}})</summary>${{plugins[name].map(row).join("")}}</details>`;
      }});
      document.getElementById("skills-list").innerHTML = html || '<div class="card muted">No matching skills.</div>';
      document.getElementById("skills-summary").textContent = all.length
        ? `${{shown.length}} of ${{all.length}} skills shown`
        : "";
    }}

    window.loadSkills = async function(force = false) {{
      try {{
        const res = await apiFetch("/api/skills" + (force ? "?refresh=1" : ""));
        state.skills = res.skills || [];
        if (!state.skills.length) {{
          document.getElementById("skills-list").innerHTML = '<div class="card muted">No custom skills discovered. Standard tools remain active.</div>';
          document.getElementById("skills-summary").textContent = "";
          return;
        }}
        renderSkills();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    let modelsLoaded = false;
    let availableModelsCache = [];
    async function loadModelsList(force = false) {{
      if (modelsLoaded && !force) return;
      try {{
        const res = await apiFetch("/api/models" + (force ? "?refresh=1" : ""));
        const sel = document.getElementById("menu-model-select");
        const cur = res.current_model && res.current_model !== "default" ? res.current_model : "";
        const models = res.models || [];
        availableModelsCache = models;
        if (sel) {{
          const opts = ['<option value="">Default</option>'].concat(
            models.map((m) => `<option value="${{esc(m.id)}}">${{esc(m.label || m.id)}}</option>`)
          );
          sel.innerHTML = opts.join("");
          if (cur && !models.some((m) => m.id === cur)) {{
            const opt = document.createElement("option");
            opt.value = cur;
            opt.textContent = cur;
            sel.appendChild(opt);
          }}
          sel.value = cur;
        }}
        modelsLoaded = true;
      }} catch (err) {{ /* silent fallback */ }}
    }}

    function closeProjectSettingsModal() {{
      setHashRoute("chat", state.activeProject || "");
    }}

    function setWorkspaceSubTab(subTab) {{
      const t = (subTab === "activity" || subTab === "files") ? subTab : "settings";
      state.wsSubTab = t;
      for (const btn of document.querySelectorAll("#ws-subtabs .seg-tab")) {{
        btn.classList.toggle("active", btn.dataset.wstab === t);
      }}
      const sPane = document.getElementById("ws-pane-settings");
      const fPane = document.getElementById("ws-pane-files");
      const aPane = document.getElementById("ws-pane-activity");
      if (sPane) sPane.style.display = t === "settings" ? "block" : "none";
      if (fPane) fPane.style.display = t === "files" ? "block" : "none";
      if (aPane) aPane.style.display = t === "activity" ? "block" : "none";
      if (t === "files") {{
        const wrap = document.getElementById("files-browser-wrap");
        if (wrap && fPane && wrap.parentElement !== fPane) fPane.appendChild(wrap);
        state.filesPath = state.filesPath || "";
        loadFiles(state.filesPath);
      }}
    }}

    async function renderWorkspacePanel(projName, subTab = "settings") {{
      const proj = (projName || state.activeProject || document.getElementById("chat-project-select")?.value || "").trim();
      if (!proj) return;
      state.workspaceProject = proj;
      state.activeProject = proj;
      await loadModelsList(false);
      const list = (state.data && state.data.projects) || [];
      const pObj = list.find((p) => p.name === proj) || {{ name: proj, project_type: "project" }};
      const isBot = String(pObj.project_type || "project").toLowerCase() === "bot";
      const subTitle = document.getElementById("subbar-title");
      if (subTitle) subTitle.textContent = `${{isBot ? "🤖" : "📁"}} ${{proj}}`;
      const hintEl = document.getElementById("proj-settings-hint");
      const mSel = document.getElementById("proj-settings-model");
      const eSel = document.getElementById("proj-settings-effort");
      const pSel = document.getElementById("proj-settings-perm");
      const gModel = (state.data && state.data.model) || "default";
      const gEffort = (state.data && state.data.effort) || "default";
      if (hintEl) hintEl.innerHTML = `Overrides apply only to <b>${{esc(proj)}}</b>. Inherit follows global Settings (<code>${{esc(gModel)}}</code> · <code>${{esc(gEffort)}}</code>).`;
      if (mSel) {{
        const curOv = String(pObj.model_override || "").trim();
        const opts = [`<option value="">Inherit global (${{esc(gModel)}})</option>`].concat(
          (availableModelsCache || []).map((m) => `<option value="${{esc(m.id)}}">${{esc(m.label || m.id)}}</option>`)
        );
        mSel.innerHTML = opts.join("");
        if (curOv && !(availableModelsCache || []).some((m) => m.id === curOv)) {{
          const opt = document.createElement("option");
          opt.value = curOv;
          opt.textContent = curOv;
          mSel.appendChild(opt);
        }}
        mSel.value = curOv;
      }}
      if (eSel) {{
        const firstOpt = eSel.querySelector('option[value=""]');
        if (firstOpt) firstOpt.textContent = `Inherit global (${{gEffort}})`;
        eSel.value = String(pObj.effort_override || "").trim();
      }}
      if (pSel) {{
        pSel.value = String(pObj.permission_preset || "auto").trim().toLowerCase();
      }}
      const tgSel = document.getElementById("proj-settings-tg-sync");
      if (tgSel) {{
        const gSync = (state.data && state.data.telegram_sync_mode) || "summary";
        const firstOpt = tgSel.querySelector('option[value=""]');
        if (firstOpt) firstOpt.textContent = `Inherit global (${{gSync}})`;
        tgSel.value = String(pObj.telegram_sync_override || "").trim().toLowerCase();
      }}
      const managePathEl = document.getElementById("proj-settings-path");
      const manageMetaEl = document.getElementById("proj-settings-meta");
      const manageBtnsEl = document.getElementById("proj-settings-manage-btns");
      if (managePathEl) managePathEl.textContent = pObj.path || "";
      if (manageMetaEl) {{
        const statusTxt = pObj.status || "active";
        const ruleTxt = pObj.rule_installed ? "Rule Ready" : "No Rule";
        const portTxt = Number(pObj.service_port || 0) > 0 ? ` · Port :${{Number(pObj.service_port)}}` : "";
        manageMetaEl.textContent = `Type: ${{isBot ? "bot" : "project"}} · Status: ${{statusTxt}} · ${{ruleTxt}}${{portTxt}}`;
      }}
      if (manageBtnsEl) {{
        const nextType = isBot ? "project" : "bot";
        const nextStatus = (pObj.status || "active") === "active" ? "paused" : "active";
        const toggleLabel = (pObj.status || "active") === "active" ? "⏸️ Pause" : "▶️ Resume";
        const safeNameJs = esc(proj).replace(/'/g, "\\'");
        const safeRoleJs = esc(pObj.role || "").replace(/'/g, "\\'");
        const safeDescJs = esc(pObj.service_desc || "").replace(/'/g, "\\'");
        manageBtnsEl.innerHTML = `
          <button type="button" class="btn compact" onclick="toggleProjectType('${{safeNameJs}}', '${{nextType}}')">${{isBot ? "📁 Switch to Project" : "🤖 Switch to Bot"}}</button>
          <button type="button" class="btn compact" onclick="setProjectStatus('${{safeNameJs}}', '${{nextStatus}}')">${{toggleLabel}}</button>
          ${{(pObj.status || "active") !== "stopped" ? `<button type="button" class="btn compact danger" onclick="setProjectStatus('${{safeNameJs}}', 'stopped')">🛑 Stop</button>` : ""}}
          <button type="button" class="btn compact" onclick="editProjectRole('${{safeNameJs}}', '${{safeRoleJs}}')">🏷️ Role</button>
          <button type="button" class="btn compact" onclick="editProjectService('${{safeNameJs}}', ${{Number(pObj.service_port || 0)}}, '${{safeDescJs}}')">🔌 Port</button>
          <button type="button" class="btn compact" onclick="initProjectRule('${{safeNameJs}}')">🧩 Sync Rule</button>
          <button type="button" class="btn compact danger" onclick="deleteProject('${{safeNameJs}}').then(() => setHashRoute('board'))">🗑 Delete</button>
        `;
      }}

      // Populate Activity tab (filtered to this workspace only)
      const actSumEl = document.getElementById("ws-activity-summary");
      const actSchedEl = document.getElementById("ws-activity-schedules");
      const actEvEl = document.getElementById("ws-activity-events");
      if (actSumEl) {{
        const effM = pObj.effective_model || gModel;
        const effE = pObj.effective_effort || gEffort;
        const effP = pObj.permission_preset || "auto";
        const hbState = pObj.last_state || "idle";
        const hbAgo = Number(pObj.last_heartbeat_at || 0) > 0 ? fmtAgo(pObj.last_heartbeat_at) : "never";
        actSumEl.innerHTML = `
          <div class="stat-grid">
            <div class="stat"><div class="stat-v" style="font-size:13px;">${{esc(effM)}}</div><div class="stat-l">Model</div></div>
            <div class="stat"><div class="stat-v" style="font-size:13px;">${{esc(effE)}}</div><div class="stat-l">Effort</div></div>
            <div class="stat"><div class="stat-v" style="font-size:13px;">${{esc(effP)}}</div><div class="stat-l">Permissions</div></div>
            <div class="stat"><div class="stat-v" style="font-size:13px;">${{esc(hbState)}}</div><div class="stat-l">Heartbeat (${{esc(hbAgo)}})</div></div>
          </div>
          ${{pObj.last_summary ? `<div class="meta muted" style="margin-top:8px;">${{esc(pObj.last_summary)}}</div>` : ""}}
        `;
      }}
      if (actSchedEl) {{
        const myScheds = ((state.data && state.data.schedules) || []).filter((s) => s.project === proj);
        actSchedEl.innerHTML = myScheds.length ? myScheds.map((s) => `
          <div class="card" style="padding:8px 10px;">
            <div class="meta"><strong>${{esc(s.kind || "cron")}}</strong> · <code>${{esc(s.schedule || "")}}</code> · ${{s.enabled ? '<span class="badge ok">enabled</span>' : '<span class="badge muted">paused</span>'}}</div>
            <div class="meta muted">${{esc(s.prompt || "")}}</div>
          </div>
        `).join("") : '<div class="card muted" style="padding:8px 10px;">No scheduled tasks for this workspace.</div>';
      }}
      if (actEvEl) {{
        const myEvs = ((state.data && state.data.recent_events) || []).filter((e) => e.source_project === proj || e.target === proj);
        actEvEl.innerHTML = myEvs.length ? myEvs.slice(0, 15).map((e) => `
          <div class="card" style="padding:8px 10px;">
            <div class="meta">
              <span class="badge ${{e.delivered ? "ok" : "err"}}">${{esc(e.event_type)}}</span>
              <strong>${{esc(e.source_project)}}</strong> &rarr; ${{esc(e.target)}}
              <span class="muted" style="font-size:11px;">${{esc(fmtTs(e.timestamp))}}</span>
            </div>
            <div class="meta muted">${{esc((e.title ? e.title + ": " : "") + (e.summary || ""))}}</div>
          </div>
        `).join("") : '<div class="card muted" style="padding:8px 10px;">No events for this workspace yet.</div>';
      }}
      setWorkspaceSubTab(subTab);
    }}

    window.openProjectSettingsModal = async function(projName, subTab = "settings") {{
      const proj = (projName || state.activeProject || document.getElementById("chat-project-select")?.value || "").trim();
      if (!proj) return;
      state.workspaceReturnTab = state.activeTab === "board" ? "board" : "chat";
      state.workspaceProject = proj;
      state.activeProject = proj;
      state.wsSubTab = subTab || "settings";
      setHashRoute("workspace", proj);
    }};

    for (const btn of document.querySelectorAll("#ws-subtabs .seg-tab")) {{
      btn.addEventListener("click", () => {{
        setWorkspaceSubTab(btn.dataset.wstab);
      }});
    }}
    document.getElementById("btn-ws-open-chat")?.addEventListener("click", () => {{
      setHashRoute("chat", state.workspaceProject || state.activeProject || "");
    }});
    document.getElementById("proj-settings-model")?.addEventListener("change", (e) => {{
      const proj = state.workspaceProject || state.activeProject || "";
      const val = e.target.value || "";
      updateSessionSettings({{ project: proj, model: val }}, val ? `${{proj}} model: ${{val}}` : `${{proj}} model: inherit global`);
    }});
    document.getElementById("proj-settings-effort")?.addEventListener("change", (e) => {{
      const proj = state.workspaceProject || state.activeProject || "";
      const val = e.target.value || "";
      updateSessionSettings({{ project: proj, effort: val }}, val ? `${{proj}} effort: ${{val}}` : `${{proj}} effort: inherit global`);
    }});
    document.getElementById("proj-settings-perm")?.addEventListener("change", (e) => {{
      const proj = state.workspaceProject || state.activeProject || "";
      const val = e.target.value || "auto";
      updateSessionSettings({{ project: proj, permission_preset: val }}, `${{proj}} permissions: ${{val}}`);
    }});
    document.getElementById("btn-proj-settings-reset")?.addEventListener("click", async () => {{
      const proj = state.workspaceProject || state.activeProject || "";
      if (!proj) return;
      if (!window.confirm(`Reset conversation context for "${{proj}}"? (Chat history stays preserved in DB.)`)) return;
      try {{
        await apiFetch("/api/chat/reset", {{
          method: "POST",
          body: JSON.stringify({{ project: proj }}),
        }});
        toast(`Reset conversation for ${{proj}}`);
        await refreshState();
        setHashRoute("chat", proj);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }});

    function setMenuOpen(open) {{
      const menu = document.getElementById("nav-menu");
      const btn = document.getElementById("btn-menu-toggle");
      if (!menu || !btn) return;
      menu.classList.toggle("open", !!open);
      document.body.classList.toggle("menu-open", !!open);
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {{
        menu.scrollTop = 0;
        const curName = state.activeProject || "";
        const pObj = ((state.data && state.data.projects) || []).find((p) => p.name === curName);
        const isBot = pObj && String(pObj.project_type || "project").toLowerCase() === "bot";
        const wsNameEl = document.getElementById("menu-cur-ws-name");
        const wsIcoEl = document.getElementById("menu-cur-ws-ico");
        if (wsNameEl) wsNameEl.textContent = curName || "Workspace";
        if (wsIcoEl) wsIcoEl.textContent = isBot ? "🤖" : "📁";
        loadMenuQuota();
      }}
    }}

    document.getElementById("btn-menu-cur-workspace")?.addEventListener("click", () => {{
      setMenuOpen(false);
      openProjectSettingsModal(state.activeProject || "", "settings");
    }});

    function goBackToMenu() {{
      if (state.activeTab === "workspace" && state.workspaceReturnTab) {{
        const ret = state.workspaceReturnTab;
        setHashRoute(ret, ret === "chat" ? (state.activeProject || "") : "");
        return;
      }}
      setMenuOpen(true);
    }}

    function goBackToChat() {{
      setMenuOpen(false);
      setHashRoute("chat", state.activeProject);
    }}

    document.getElementById("btn-menu-toggle").addEventListener("click", (e) => {{
      e.stopPropagation();
      const menu = document.getElementById("nav-menu");
      setMenuOpen(!menu.classList.contains("open"));
    }});
    document.getElementById("btn-menu-close").addEventListener("click", () => setMenuOpen(false));
    document.getElementById("btn-subpage-back").addEventListener("click", goBackToMenu);
    document.getElementById("btn-subpage-close").addEventListener("click", goBackToChat);
    document.addEventListener("keydown", (e) => {{
      if (e.key !== "Escape") return;
      if (document.getElementById("nav-menu").classList.contains("open")) setMenuOpen(false);
      else if (state.activeTab !== "chat") goBackToChat();
    }});

    document.querySelectorAll(".tab-btn").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        setMenuOpen(false);
        setHashRoute(btn.dataset.tab, btn.dataset.tab === "chat" ? state.activeProject : "");
      }});
    }});
    window.addEventListener("hashchange", applyHashRoute);
    window.addEventListener("resize", syncTopbarHeight);

    document.getElementById("btn-refresh-all").addEventListener("click", () => {{
      setMenuOpen(false);
      refreshState();
      if (state.activeTab === "chat") loadChatHistory();
      if (state.activeTab === "files") loadFiles(state.filesPath || "");
      if (state.activeTab === "reports") loadReportsAndLogs();
      if (state.activeTab === "skills") {{ loadArtifacts(); loadSkills(true); }}
      if (state.activeTab === "usage") loadUsage(true);
    }});
    document.getElementById("btn-restart-gateway").addEventListener("click", async () => {{
      if (!confirm("Restart agy-telegram gateway now?")) return;
      const btn = document.getElementById("btn-restart-gateway");
      if (btn) btn.disabled = true;
      setMenuOpen(false);
      try {{
        const res = await apiFetch("/api/restart", {{ method: "POST", body: "{{}}" }});
        toast(res.message || "Restarting gateway...");
        if (!res.queued) {{
          const pollBoot = setInterval(async () => {{
            try {{
              await refreshState();
            }} catch (_) {{ /* waiting for server back up */ }}
          }}, 1200);
          setTimeout(() => clearInterval(pollBoot), 20000);
        }}
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }} finally {{
        if (btn) btn.disabled = false;
      }}
    }});
    document.getElementById("btn-usage-refresh").addEventListener("click", () => loadUsage(true));
    document.getElementById("btn-artifacts-refresh").addEventListener("click", () => loadArtifacts());
    document.getElementById("btn-skills-refresh").addEventListener("click", () => loadSkills(true));
    document.getElementById("skills-filter").addEventListener("input", renderSkills);
    document.getElementById("btn-board-refresh").addEventListener("click", refreshState);
    document.getElementById("btn-refresh-digest").addEventListener("click", refreshState);
    document.getElementById("btn-reports-refresh").addEventListener("click", loadReportsAndLogs);
    document.getElementById("btn-files-up").addEventListener("click", () => loadFiles(state.filesParent || ""));
    document.getElementById("btn-files-refresh").addEventListener("click", () => loadFiles(state.filesPath || ""));

    document.getElementById("chat-project-select").addEventListener("change", async (e) => {{
      _touchWsLru(e.target.value);
      updateWsSwitcherTrigger();
      const val = e.target.value;
      state.activeProject = val;
      state.filesPath = "";
      clearActiveTurnUi();
      updateActiveProjectAppLink();
      syncChatComposerControls(val);
      const _chatBox = document.getElementById("chat-messages");
      if (_chatBox && _chatBox.dataset.project !== val) {{
        _chatBox.innerHTML = '<div class="card muted">Loading conversation...</div>';
        _chatBox.dataset.project = val;
      }}
      try {{
        await apiFetch(`/api/projects/${{encodeURIComponent(val)}}/open`, {{ method: "POST", body: "{{}}" }});
      }} catch (err) {{ /* non-fatal */ }}
      if (state.activeTab === "chat") {{
        setHashRoute("chat", val);
        await loadChatHistory(val);
        await refreshState();
      }} else if (state.activeTab === "files") {{
        loadFiles("");
      }} else if (state.activeTab === "skills") {{
        loadArtifacts();
      }} else {{
        refreshState();
      }}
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

    let geminiFbModelGroups = [];

    function _splitFallbackModelId(modelId) {{
      const raw = String(modelId || "").trim();
      for (const eff of ["xhigh", "medium", "high", "low"]) {{
        const suf = "-" + eff;
        if (raw.toLowerCase().endsWith(suf)) {{
          return {{ base: raw.slice(0, -suf.length), effort: eff }};
        }}
      }}
      return {{ base: raw, effort: "" }};
    }}

    function _effortLabel(eff) {{
      const map = {{ low: "Low", medium: "Medium", high: "High", xhigh: "XHigh" }};
      return map[String(eff || "").toLowerCase()] || eff;
    }}

    function _syncFallbackEffortOptions(preferredEffort) {{
      const baseEl = document.getElementById("gemini-fb-model-base");
      const effEl = document.getElementById("gemini-fb-model-effort");
      if (!baseEl || !effEl) return;
      const grp = geminiFbModelGroups.find((g) => g.id === baseEl.value);
      const efforts = (grp && Array.isArray(grp.efforts) && grp.efforts.length)
        ? grp.efforts
        : ["low", "medium", "high"];
      effEl.innerHTML = efforts.map((e) => `<option value="${{esc(e)}}">${{esc(_effortLabel(e))}}</option>`).join("");
      if (preferredEffort && efforts.includes(preferredEffort)) {{
        effEl.value = preferredEffort;
      }} else if (efforts.includes("medium")) {{
        effEl.value = "medium";
      }} else {{
        effEl.value = efforts[0];
      }}
    }}

    function renderGeminiFallbackState(st, models, modelGroups) {{
      if (!st) return;
      const enEl = document.getElementById("gemini-fb-enabled");
      const forceEl = document.getElementById("gemini-fb-force");
      const keyEl = document.getElementById("gemini-fb-key");
      const baseEl = document.getElementById("gemini-fb-model-base");
      const effEl = document.getElementById("gemini-fb-model-effort");
      const statusEl = document.getElementById("gemini-fb-status");
      const actEl = document.getElementById("gemini-fb-actions");
      if (enEl) enEl.checked = !!st.enabled;
      if (forceEl) forceEl.checked = !!st.force_api_key;
      if (keyEl) keyEl.placeholder = st.has_api_key ? `Saved: ${{st.api_key_masked}} (enter new key to replace)` : "AIza...";

      if (Array.isArray(modelGroups) && modelGroups.length) {{
        geminiFbModelGroups = modelGroups;
      }} else if (Array.isArray(models) && models.length) {{
        const map = new Map();
        for (const m of models) {{
          const {{ base, effort }} = _splitFallbackModelId(m.id);
          if (!base) continue;
          if (!map.has(base)) {{
            const cleanName = String(m.name || base).replace(/\\s*\\((Low|Medium|High|XHigh|Thinking)\\)$/i, "").trim();
            map.set(base, {{ id: base, name: cleanName || base, efforts: [] }});
          }}
          const entry = map.get(base);
          if (effort && !entry.efforts.includes(effort)) entry.efforts.push(effort);
        }}
        geminiFbModelGroups = Array.from(map.values());
      }}

      if (baseEl && effEl && geminiFbModelGroups.length) {{
        const {{ base, effort }} = _splitFallbackModelId(st.fallback_model || "gemini-4-hydrogen-medium");
        baseEl.innerHTML = geminiFbModelGroups.map((g) => `<option value="${{esc(g.id)}}">${{esc(g.name)}}</option>`).join("");
        const hasBase = geminiFbModelGroups.some((g) => g.id === base);
        baseEl.value = hasBase ? base : geminiFbModelGroups[0].id;
        _syncFallbackEffortOptions(effort);
      }}
      if (statusEl) {{
        const modeTxt = (st.force_api_key && st.has_api_key)
          ? "🧪 Forced API Key Mode (Testing)"
          : (st.active_fallback
            ? `🟡 Active Fallback (since quota exhausted${{st.reset_at_iso ? ", resets " + st.reset_at_iso : ""}})`
            : (st.enabled ? "💎 Standby (AGY Subscription Active)" : "⚪ Disabled"));
        const u = st.api_usage || {{}};
        const cost = Number(u.estimated_cost_usd || 0).toFixed(4);
        statusEl.textContent = `${{modeTxt}} · API usage: ${{u.total_turns ?? 0}} turns, ~$${{cost}} USD`;
      }}
      if (actEl) actEl.style.display = st.active_fallback ? "block" : "none";
    }}

    window.loadGeminiFallbackSettings = async function(forceRefresh) {{
      try {{
        const url = forceRefresh ? "/api/settings/gemini-fallback?refresh=1" : "/api/settings/gemini-fallback";
        const res = await apiFetch(url);
        renderGeminiFallbackState(res.status, res.available_models, res.model_groups);
        if (forceRefresh) toast("Refreshed live Gemini models");
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    function renderMaintenanceState(res) {{
      const s = (res && res.settings) || {{}};
      const u = (res && res.usage) || {{}};
      const en = document.getElementById("maint-enabled");
      const agyIn = document.getElementById("maint-agy-mb");
      const dbIn = document.getElementById("maint-db-msgs");
      const caIn = document.getElementById("maint-cache-mb");
      const usageEl = document.getElementById("maint-usage");
      if (en && typeof s.enabled === "boolean") en.checked = s.enabled;
      if (agyIn && s.agy_compact_max_mb != null) agyIn.value = s.agy_compact_max_mb;
      if (dbIn && s.db_messages_max_per_project != null) dbIn.value = s.db_messages_max_per_project;
      if (caIn && s.runtime_cache_max_mb != null) caIn.value = s.runtime_cache_max_mb;
      if (usageEl) {{
        const agy = u.agy_conversations || {{}};
        const db = u.database || {{}};
        const ca = u.runtime_cache || {{}};
        usageEl.textContent = `agy idle: ${{agy.total_mb ?? 0}} MB (${{agy.count ?? 0}}) · DB: ${{db.size_mb ?? 0}} MB (${{db.total_messages ?? 0}} msgs) · Cache: ${{ca.total_mb ?? 0}} MB (${{ca.file_count ?? 0}} files)`;
      }}
      const resEl = document.getElementById("maint-result");
      if (resEl && res && res.result) {{
        const r = res.result;
        const label = r.dry_run ? "Preview" : "Cleaned";
        resEl.style.display = "block";
        resEl.textContent = `${{label}}: agy compact=${{(r.agy || {{}}).compacted ?? 0}} · DB msgs=${{(r.database || {{}}).deleted ?? 0}} · cache files=${{(r.runtime_cache || {{}}).deleted_files ?? 0}} (${{(r.runtime_cache || {{}}).freed_mb ?? 0}} MB)`;
      }}
    }}

    window.loadMaintenanceSettings = async function() {{
      try {{
        const res = await apiFetch("/api/settings/maintenance");
        renderMaintenanceState(res);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    async function submitMaintenance(action, successMsg) {{
      const payload = {{
        enabled: !!document.getElementById("maint-enabled")?.checked,
        agy_compact_max_mb: Number(document.getElementById("maint-agy-mb")?.value || 0),
        db_messages_max_per_project: Number(document.getElementById("maint-db-msgs")?.value || 0),
        runtime_cache_max_mb: Number(document.getElementById("maint-cache-mb")?.value || 0),
      }};
      if (action) payload.action = action;
      try {{
        const res = await apiFetch("/api/settings/maintenance", {{
          method: "POST",
          body: JSON.stringify(payload),
        }});
        renderMaintenanceState(res);
        if (successMsg) toast(successMsg);
      }} catch (err) {{
        toast(err.message || "Maintenance request failed");
      }}
    }}

    document.getElementById("btn-maint-save")?.addEventListener("click", () => submitMaintenance("", "Maintenance settings saved"));
    document.getElementById("btn-maint-preview")?.addEventListener("click", () => submitMaintenance("preview", "Preview ready"));
    document.getElementById("btn-maint-run")?.addEventListener("click", () => submitMaintenance("run", "Maintenance completed"));

    async function updateGeminiFallback(payload, successMsg) {{
      try {{
        const res = await apiFetch("/api/settings/gemini-fallback", {{
          method: "POST",
          body: JSON.stringify(payload),
        }});
        renderGeminiFallbackState(res.status, res.available_models, res.model_groups);
        if (successMsg) toast(successMsg);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    function _saveSelectedFallbackModel() {{
      const baseEl = document.getElementById("gemini-fb-model-base");
      const effEl = document.getElementById("gemini-fb-model-effort");
      if (!baseEl || !effEl) return;
      const base = baseEl.value;
      const eff = effEl.value;
      const combined = eff ? `${{base}}-${{eff}}` : base;
      updateGeminiFallback({{ fallback_model: combined }}, "Fallback model: " + combined);
    }}

    document.getElementById("gemini-fb-enabled").addEventListener("change", (e) => {{
      updateGeminiFallback({{ enabled: e.target.checked }}, e.target.checked ? "Gemini API fallback enabled" : "Gemini API fallback disabled");
    }});
    document.getElementById("gemini-fb-force").addEventListener("change", (e) => {{
      updateGeminiFallback({{ force_api_key: e.target.checked }}, e.target.checked ? "Force API Key: ON" : "Force API Key: OFF");
    }});
    document.getElementById("btn-gemini-fb-save").addEventListener("click", () => {{
      const keyInput = document.getElementById("gemini-fb-key");
      const val = (keyInput.value || "").trim();
      if (!val) {{
        toast("Please enter a Gemini API Key first");
        return;
      }}
      keyInput.value = "";
      updateGeminiFallback({{ api_key: val }}, "Gemini API Key saved");
    }});
    document.getElementById("gemini-fb-model-base").addEventListener("change", () => {{
      const prevEff = document.getElementById("gemini-fb-model-effort")?.value || "";
      _syncFallbackEffortOptions(prevEff);
      _saveSelectedFallbackModel();
    }});
    document.getElementById("gemini-fb-model-effort").addEventListener("change", () => {{
      _saveSelectedFallbackModel();
    }});
    document.getElementById("btn-gemini-fb-refresh-models").addEventListener("click", () => {{
      window.loadGeminiFallbackSettings(true);
    }});
    document.getElementById("btn-gemini-fb-check").addEventListener("click", () => {{
      updateGeminiFallback({{ action: "check_quota" }}, "Checked subscription quota");
    }});

    document.getElementById("chat-sync-mode").addEventListener("change", (e) => {{
      const val = e.target.value;
      const proj = state.activeProject || document.getElementById("chat-project-select")?.value || "";
      updateTelegramSyncMode({{ project: proj, mode: val }}, proj ? `${{proj}} TG sync: ${{val}}` : "Telegram sync: " + val);
    }});
    document.getElementById("proj-settings-tg-sync")?.addEventListener("change", (e) => {{
      const proj = state.workspaceProject || state.activeProject || "";
      const val = e.target.value || "";
      updateTelegramSyncMode(
        {{ project: proj, mode: val }},
        val ? `${{proj}} TG sync: ${{val}}` : `${{proj}} TG sync: inherit global`
      );
    }});

    async function updateSessionSettings(payload, msg) {{
      try {{
        await apiFetch("/api/settings/session", {{
          method: "POST",
          body: JSON.stringify(payload),
        }});
        toast(msg);
        await refreshState();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    document.getElementById("menu-model-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ model: e.target.value || "" }}, "Model: " + (e.target.value || "default"));
    }});
    document.getElementById("menu-effort-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ effort: e.target.value || "" }}, "Effort: " + (e.target.value || "default"));
    }});
    document.getElementById("menu-perm-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ permission_preset: e.target.value }}, "Permissions: " + e.target.value);
    }});
    document.getElementById("menu-busy-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ busy_mode: e.target.value }}, "Busy mode: " + e.target.value);
    }});
    document.getElementById("menu-voice-zh-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ tts_voice_zh: e.target.value }}, "ZH Voice updated");
    }});
    document.getElementById("menu-voice-en-select").addEventListener("change", (e) => {{
      updateSessionSettings({{ tts_voice_en: e.target.value }}, "EN Voice updated");
    }});

    document.getElementById("btn-chat-reset").addEventListener("click", async () => {{
      const proj = state.activeProject || document.getElementById("chat-project-select")?.value || "";
      if (proj && !confirm(`Reset conversation for "${{proj}}"?\nMessage history will stay available.`)) return;
      try {{
        await apiFetch("/api/chat/reset", {{ method: "POST", body: JSON.stringify({{ project: proj }}) }});
        setMenuOpen(false);
        toast(proj ? `Conversation reset: ${{proj}}` : "Conversation reset");
        await refreshState();
        if (state.activeTab === "chat") loadChatHistory();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }});

    const projBrowser = {{
      roots: [],
      defaultRoot: "",
      currentPath: "",
      parentPath: "",
      mode: "existing",
      scope: "root",
      selectedPath: "",
      autoFilledName: "",
      searchTimer: null,
    }};

    function rootShortLabel(p) {{
      if (!p) return "~";
      const parts = p.split("/").filter(Boolean);
      return parts.length ? parts[parts.length - 1] : p;
    }}

    function updateNewFolderPreview() {{
      const root = projBrowser.defaultRoot || projBrowser.currentPath || "";
      const folder = document.getElementById("new-proj-folder-name").value.trim();
      const cleanFolder = folder.replace(/^\\/+|\\/+$/g, "");
      const sep = root.endsWith("/") ? "" : "/";
      document.getElementById("proj-new-root-preview").textContent = root || "~";
      document.getElementById("proj-new-path-preview").textContent = cleanFolder ? `${{root}}${{sep}}${{cleanFolder}}` : `${{root}}${{sep}}<name>`;
    }}

    function renderProjectRoots() {{
      const box = document.getElementById("proj-roots-list");
      box.innerHTML = "";
      for (const r of projBrowser.roots) {{
        const chip = document.createElement("div");
        chip.className = "root-chip" + (r === projBrowser.defaultRoot ? " active" : "");
        chip.title = r;

        const label = document.createElement("span");
        label.textContent = "📁 " + rootShortLabel(r);
        label.addEventListener("click", async () => {{
          await selectProjectRoot(r);
        }});
        chip.appendChild(label);

        if (projBrowser.roots.length > 1) {{
          const del = document.createElement("button");
          del.type = "button";
          del.className = "root-chip-del";
          del.textContent = "×";
          del.title = "Remove root";
          del.addEventListener("click", async (e) => {{
            e.stopPropagation();
            await mutateProjectRoot("remove", r);
          }});
          chip.appendChild(del);
        }}
        box.appendChild(chip);
      }}
      updateNewFolderPreview();
    }}

    async function loadProjectRoots(refreshDirs = true) {{
      try {{
        const res = await apiFetch("/api/settings/project-roots");
        projBrowser.roots = res.roots || [];
        projBrowser.defaultRoot = res.default_root || projBrowser.roots[0] || "";
        if (!projBrowser.currentPath) {{
          projBrowser.currentPath = projBrowser.defaultRoot;
        }}
        renderProjectRoots();
        if (refreshDirs) await loadDirBrowser();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    async function selectProjectRoot(rootPath) {{
      try {{
        const res = await apiFetch("/api/settings/project-roots", {{
          method: "POST",
          body: JSON.stringify({{ action: "select", path: rootPath }}),
        }});
        projBrowser.roots = res.roots || [];
        projBrowser.defaultRoot = res.default_root || rootPath;
        projBrowser.currentPath = projBrowser.defaultRoot;
        renderProjectRoots();
        if (projBrowser.mode === "existing") await loadDirBrowser();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    async function mutateProjectRoot(action, rootPath) {{
      try {{
        const res = await apiFetch("/api/settings/project-roots", {{
          method: "POST",
          body: JSON.stringify({{ action, path: rootPath }}),
        }});
        projBrowser.roots = res.roots || [];
        projBrowser.defaultRoot = res.default_root || projBrowser.roots[0] || "";
        if (action === "add") projBrowser.currentPath = projBrowser.defaultRoot;
        renderProjectRoots();
        if (projBrowser.mode === "existing") await loadDirBrowser();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }}

    function renderDirBrowserList(dirs, emptyMsg) {{
      const listEl = document.getElementById("proj-dir-list");
      listEl.innerHTML = "";
      if (!dirs || !dirs.length) {{
        const empty = document.createElement("div");
        empty.className = "dir-empty";
        empty.textContent = emptyMsg || "No matching folders";
        listEl.appendChild(empty);
        return;
      }}
      for (const d of dirs) {{
        const row = document.createElement("div");
        row.className = "dir-item" + (d.path === projBrowser.selectedPath ? " selected" : "");

        const main = document.createElement("div");
        main.className = "dir-item-main";

        const title = document.createElement("div");
        title.className = "dir-item-title";
        const icon = document.createElement("span");
        icon.textContent = "📁";
        const nameSpan = document.createElement("span");
        nameSpan.className = "dir-item-name";
        nameSpan.textContent = d.name;
        title.appendChild(icon);
        title.appendChild(nameSpan);

        if (d.is_registered) {{
          const b = document.createElement("span");
          b.className = "dir-badge registered";
          b.textContent = "added";
          title.appendChild(b);
        }} else if (d.is_git) {{
          const b = document.createElement("span");
          b.className = "dir-badge";
          b.textContent = "git";
          title.appendChild(b);
        }}
        main.appendChild(title);

        if (projBrowser.scope === "global" || d.rel_path) {{
          const sub = document.createElement("div");
          sub.className = "dir-item-sub";
          sub.textContent = d.rel_path || d.parent || d.path;
          main.appendChild(sub);
        }}

        row.appendChild(main);

        const enterBtn = document.createElement("button");
        enterBtn.type = "button";
        enterBtn.className = "dir-enter-btn";
        enterBtn.textContent = "›";
        enterBtn.title = "Open folder";
        enterBtn.addEventListener("click", async (e) => {{
          e.stopPropagation();
          projBrowser.currentPath = d.path;
          if (projBrowser.scope === "global") {{
            setDirSearchScope("root", false);
          }}
          document.getElementById("proj-dir-search").value = "";
          await loadDirBrowser();
        }});
        row.appendChild(enterBtn);

        row.addEventListener("click", () => {{
          projBrowser.selectedPath = d.path;
          const nameInput = document.getElementById("new-proj-name");
          const pathInput = document.getElementById("new-proj-path");
          pathInput.value = d.path;
          if (!nameInput.value.trim() || nameInput.value.trim() === projBrowser.autoFilledName) {{
            nameInput.value = d.name;
            projBrowser.autoFilledName = d.name;
          }}
          for (const el of listEl.querySelectorAll(".dir-item")) el.classList.remove("selected");
          row.classList.add("selected");
        }});

        listEl.appendChild(row);
      }}
    }}

    async function loadDirBrowser() {{
      const q = document.getElementById("proj-dir-search").value.trim();
      const crumbBar = document.getElementById("proj-crumb-bar");
      if (projBrowser.scope === "global") {{
        crumbBar.style.display = "none";
        if (!q) {{
          renderDirBrowserList([], "Type a folder name to search across Mac...");
          return;
        }}
      }} else {{
        crumbBar.style.display = "flex";
      }}

      const params = new URLSearchParams();
      if (projBrowser.currentPath) params.set("path", projBrowser.currentPath);
      if (q) params.set("q", q);
      if (projBrowser.scope === "global") params.set("scope", "global");
      else if (q) params.set("scope", "root");

      try {{
        const res = await apiFetch(`/api/fs/dirs?${{params.toString()}}`);
        if (projBrowser.scope !== "global") {{
          projBrowser.currentPath = res.path || projBrowser.currentPath;
          projBrowser.parentPath = res.parent || "";
          document.getElementById("proj-cur-path").textContent = projBrowser.currentPath || "~";
          document.getElementById("btn-dir-up").disabled = !projBrowser.parentPath;
        }}
        renderDirBrowserList(res.dirs || [], q ? "No matching folders found" : "No subdirectories");
      }} catch (err) {{
        if (err.message !== "Authentication required") {{
          renderDirBrowserList([], err.message || "Failed to list folders");
        }}
      }}
    }}

    function setProjFormMode(mode) {{
      projBrowser.mode = mode === "new" ? "new" : "existing";
      for (const btn of document.querySelectorAll("#proj-mode-tabs .seg-tab")) {{
        btn.classList.toggle("active", btn.dataset.mode === projBrowser.mode);
      }}
      document.getElementById("proj-existing-panel").style.display = projBrowser.mode === "existing" ? "flex" : "none";
      document.getElementById("proj-new-panel").style.display = projBrowser.mode === "new" ? "flex" : "none";
      document.getElementById("btn-new-proj-create").textContent = projBrowser.mode === "new" ? "Create & Open Project" : "Add Project";
      if (projBrowser.mode === "new") updateNewFolderPreview();
    }}

    function setDirSearchScope(scope, triggerLoad = true) {{
      projBrowser.scope = scope === "global" ? "global" : "root";
      for (const btn of document.querySelectorAll(".scope-btn")) {{
        btn.classList.toggle("active", btn.dataset.scope === projBrowser.scope);
      }}
      document.getElementById("proj-dir-search").placeholder =
        projBrowser.scope === "global" ? "Search folder name across Mac..." : "Search inside current root...";
      if (triggerLoad) loadDirBrowser();
    }}

    document.getElementById("btn-board-new-bot")?.addEventListener("click", () => {{
      setHashRoute("new-bot");
      setTimeout(() => document.getElementById("new-bot-name")?.focus(), 80);
    }});
    document.getElementById("btn-board-new-project")?.addEventListener("click", () => {{
      setHashRoute("new-project");
    }});
    document.getElementById("btn-menu-new-project")?.addEventListener("click", () => {{
      setMenuOpen(false);
      setHashRoute("new-project");
    }});
    let cachedBotsRoot = "";
    window.loadBotsRootSettings = async function() {{
      try {{
        const res = await apiFetch("/api/settings/bots-root");
        cachedBotsRoot = res.bots_root || "";
        const inp = document.getElementById("bots-root-input");
        if (inp) inp.value = cachedBotsRoot;
        updateNewBotPathPreview();
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }};

    function _sanitizeFolderSlug(raw) {{
      return String(raw || "").trim().replace(/[^a-zA-Z0-9._-]+/g, "-").replace(/^-+|-+$/g, "");
    }}

    function updateNewBotPathPreview() {{
      const el = document.getElementById("new-bot-path-preview");
      if (!el) return;
      const folderEl = document.getElementById("new-bot-folder");
      const rawName = (document.getElementById("new-bot-name")?.value || "").trim();
      const rawFolder = (folderEl?.value || "").trim();
      const safe = _sanitizeFolderSlug(rawFolder || rawName) || "<bot-folder>";
      const root = (cachedBotsRoot || "~/agy-bots").replace(/\/+$/, "");
      el.textContent = `Workspace: ${{root}}/${{safe}}`;
    }}

    document.getElementById("new-bot-name")?.addEventListener("input", () => {{
      const folderEl = document.getElementById("new-bot-folder");
      if (folderEl && folderEl.dataset.touched !== "1") {{
        folderEl.value = _sanitizeFolderSlug(document.getElementById("new-bot-name")?.value || "");
      }}
      updateNewBotPathPreview();
    }});
    document.getElementById("new-bot-folder")?.addEventListener("input", (e) => {{
      const v = (e.target.value || "").trim();
      e.target.dataset.touched = v ? "1" : "0";
      updateNewBotPathPreview();
    }});
    document.getElementById("btn-bots-root-save")?.addEventListener("click", async () => {{
      const val = (document.getElementById("bots-root-input")?.value || "").trim();
      if (!val) {{
        toast("Bots root directory cannot be empty");
        return;
      }}
      try {{
        const res = await apiFetch("/api/settings/bots-root", {{
          method: "POST",
          body: JSON.stringify({{ bots_root: val }}),
        }});
        cachedBotsRoot = res.bots_root || val;
        document.getElementById("bots-root-input").value = cachedBotsRoot;
        updateNewBotPathPreview();
        toast("Bots directory saved");
      }} catch (err) {{
        toast(err.message || "Failed to save bots directory");
      }}
    }});

    document.getElementById("btn-menu-new-bot")?.addEventListener("click", () => {{
      setMenuOpen(false);
      setHashRoute("new-bot");
      setTimeout(() => document.getElementById("new-bot-name")?.focus(), 80);
    }});
    document.getElementById("btn-new-bot-cancel")?.addEventListener("click", () => {{
      setHashRoute("chat");
    }});
    document.getElementById("btn-new-bot-create")?.addEventListener("click", async () => {{
      const rawName = (document.getElementById("new-bot-name")?.value || "").trim();
      const rawFolder = (document.getElementById("new-bot-folder")?.value || "").trim();
      const initGoal = (document.getElementById("new-bot-goal")?.value || "").trim();
      if (!rawName) {{
        toast("Please enter a bot name");
        document.getElementById("new-bot-name")?.focus();
        return;
      }}
      if (rawName.includes("/") || rawName.includes("\\\\") || rawName === "." || rawName === ".." || rawName.includes("..")) {{
        toast("Bot name cannot contain slashes or '..'");
        document.getElementById("new-bot-name")?.focus();
        return;
      }}
      const safeFolder = _sanitizeFolderSlug(rawFolder || rawName) || "bot";
      let baseRoot = cachedBotsRoot;
      if (!baseRoot) {{
        try {{
          const brRes = await apiFetch("/api/settings/bots-root");
          baseRoot = String(brRes.bots_root || "").replace(/\/+$/, "");
          cachedBotsRoot = baseRoot;
        }} catch (_e) {{}}
      }}
      baseRoot = (baseRoot || "~/agy-bots").replace(/\/+$/, "");
      const botPath = `${{baseRoot}}/${{safeFolder}}`;
      try {{
        await apiFetch("/api/projects", {{
          method: "POST",
          body: JSON.stringify({{
            name: rawName,
            path: botPath,
            init_rule: true,
            create_dir: true,
            project_type: "bot",
            permission_preset: "turbo",
          }}),
        }});
        document.getElementById("new-bot-name").value = "";
        const bfEl = document.getElementById("new-bot-folder");
        if (bfEl) {{
          bfEl.value = "";
          bfEl.dataset.touched = "0";
        }}
        document.getElementById("new-bot-goal").value = "";
        updateNewBotPathPreview();
        await refreshState();
        await apiFetch(`/api/projects/${{encodeURIComponent(rawName)}}/open`, {{ method: "POST", body: "{{}}" }});
        state.activeProject = rawName;
        await refreshState();
        const projSel = document.getElementById("chat-project-select");
        if (projSel) projSel.value = rawName;
        setHashRoute("chat", rawName);
        selectTab("chat", rawName);
        const kickoff = initGoal
          ? `You are the new autonomous bot "${{rawName}}". Read your bot rules in .agents/rules/agy-bus.md. Initial focus/goal from the user: "${{initGoal}}". Draft .bot/memory.md, .bot/goals.md, and .bot/heartbeat.md, introduce yourself concisely, confirm the plan, and ask if the user wants to enable a self-waking heartbeat schedule (e.g. every 30m or daily).`
          : `You are the new autonomous bot "${{rawName}}". Read your bot rules in .agents/rules/agy-bus.md and begin First-Run Onboarding: introduce yourself briefly, and ask the user for (1) your role & focus, (2) initial goals & milestones, (3) desired wake-up cadence, and (4) any action boundaries so you can initialize .bot/memory.md, .bot/goals.md, and .bot/heartbeat.md.`;
        const input = document.getElementById("chat-input");
        if (input) input.value = kickoff;
        await sendChatPrompt();
      }} catch (err) {{
        toast(err.message || "Failed to create bot");
      }}
    }});
    document.getElementById("btn-new-proj-close").addEventListener("click", () => {{
      setHashRoute("board");
    }});
    document.getElementById("btn-add-root-toggle").addEventListener("click", () => {{
      const row = document.getElementById("add-root-row");
      row.style.display = row.style.display === "none" ? "flex" : "none";
    }});
    document.getElementById("btn-add-root-save").addEventListener("click", async () => {{
      const input = document.getElementById("new-root-path-input");
      const val = input.value.trim();
      if (!val) {{
        toast("Enter a root directory path");
        return;
      }}
      await mutateProjectRoot("add", val);
      input.value = "";
      document.getElementById("add-root-row").style.display = "none";
      toast("Workspace root added");
    }});
    document.getElementById("btn-pin-cur-root").addEventListener("click", async () => {{
      if (!projBrowser.currentPath) return;
      await mutateProjectRoot("add", projBrowser.currentPath);
      toast("Pinned current folder as root");
    }});
    document.getElementById("btn-dir-up").addEventListener("click", () => {{
      if (!projBrowser.parentPath) return;
      projBrowser.currentPath = projBrowser.parentPath;
      document.getElementById("proj-dir-search").value = "";
      loadDirBrowser();
    }});
    for (const btn of document.querySelectorAll("#proj-mode-tabs .seg-tab")) {{
      btn.addEventListener("click", () => setProjFormMode(btn.dataset.mode));
    }}
    for (const btn of document.querySelectorAll(".scope-btn")) {{
      btn.addEventListener("click", () => setDirSearchScope(btn.dataset.scope, true));
    }}
    document.getElementById("proj-dir-search").addEventListener("input", () => {{
      clearTimeout(projBrowser.searchTimer);
      projBrowser.searchTimer = setTimeout(() => loadDirBrowser(), 220);
    }});
    document.getElementById("new-proj-new-name")?.addEventListener("input", () => {{
      const folderEl = document.getElementById("new-proj-folder-name");
      if (folderEl && folderEl.dataset.touched !== "1") {{
        folderEl.value = _sanitizeFolderSlug(document.getElementById("new-proj-new-name")?.value || "");
      }}
      updateNewFolderPreview();
    }});
    document.getElementById("new-proj-folder-name").addEventListener("input", (e) => {{
      const v = (e.target.value || "").trim();
      e.target.dataset.touched = v ? "1" : "0";
      updateNewFolderPreview();
    }});

    document.getElementById("btn-new-proj-create").addEventListener("click", async () => {{
      const initRule = !!document.getElementById("new-proj-init").checked;
      let name = "";
      let path = "";
      let createDir = false;

      if (projBrowser.mode === "new") {{
        const projName = (document.getElementById("new-proj-new-name")?.value || "").trim();
        const rawFolder = document.getElementById("new-proj-folder-name").value.trim().replace(/^\\/+|\\/+$/g, "");
        const folder = rawFolder || _sanitizeFolderSlug(projName);
        const root = projBrowser.defaultRoot || projBrowser.currentPath || "";
        if (!projName && !folder) {{
          toast("Enter a project name and folder name");
          return;
        }}
        if (!root) {{
          toast("Select a workspace root first");
          return;
        }}
        if (folder.includes("/") || folder === "." || folder === "..") {{
          toast("Enter a single folder name without slashes");
          return;
        }}
        name = projName || folder;
        const sep = root.endsWith("/") ? "" : "/";
        path = `${{root}}${{sep}}${{folder}}`;
        createDir = true;
      }} else {{
        name = document.getElementById("new-proj-name").value.trim();
        path = document.getElementById("new-proj-path").value.trim();
        if (!name || !path) {{
          toast("Select a folder or enter both project name and path");
          return;
        }}
      }}

      const permPreset = (document.getElementById("new-proj-perm")?.value || "turbo").trim();
      const projType = (document.getElementById("new-proj-type")?.value || "project").trim();
      try {{
        await apiFetch("/api/projects", {{
          method: "POST",
          body: JSON.stringify({{
            name,
            path,
            init_rule: initRule,
            create_dir: createDir,
            project_type: projType,
            permission_preset: permPreset,
          }}),
        }});
        document.getElementById("new-proj-name").value = "";
        document.getElementById("new-proj-path").value = "";
        const npn = document.getElementById("new-proj-new-name");
        if (npn) npn.value = "";
        const npf = document.getElementById("new-proj-folder-name");
        if (npf) {{
          npf.value = "";
          npf.dataset.touched = "0";
        }}
        projBrowser.selectedPath = "";
        projBrowser.autoFilledName = "";
        state.activeProject = name;
        toast(`Added project ${{name}}`);
        await refreshState();
        setHashRoute("chat", name);
      }} catch (err) {{
        if (err.message !== "Authentication required") toast(err.message);
      }}
    }});

    const chatInputEl = document.getElementById("chat-input");
    chatInputEl.addEventListener("input", () => {{
      chatInputEl.style.height = "auto";
      chatInputEl.style.height = Math.min(chatInputEl.scrollHeight, 120) + "px";
    }});
    chatInputEl.addEventListener("keydown", (e) => {{
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {{
        e.preventDefault();
        sendChatPrompt();
      }}
    }});
    document.getElementById("btn-chat-send").addEventListener("click", sendChatPrompt);
    const chatFileInputEl = document.getElementById("chat-file-input");
    document.getElementById("btn-chat-attach").addEventListener("click", () => chatFileInputEl.click());
    chatFileInputEl.addEventListener("change", () => {{
      const files = Array.from(chatFileInputEl.files || []);
      chatFileInputEl.value = "";
      uploadComposerFiles(files);
    }});

    async function steerChatPrompt() {{
      const input = document.getElementById("chat-input");
      const inst = (input ? input.value : "").trim();
      const proj = document.getElementById("chat-project-select").value || state.activeProject || "";
      if (!inst) {{
        if (input) input.focus();
        toast("Type your steer instruction in the message box first");
        return;
      }}
      try {{
        await apiFetch("/api/chat/steer", {{
          method: "POST",
          body: JSON.stringify({{ instruction: inst, project: proj }}),
        }});
        if (input) {{
          input.value = "";
          input.style.height = "auto";
        }}
        handleSteerRotation(proj, inst, "web");
        toast("Steering injected");
      }} catch (err) {{
        toast(err.message || "Failed to steer running turn");
      }}
    }}

    document.getElementById("btn-chat-steer").addEventListener("click", steerChatPrompt);
    document.getElementById("btn-chat-stop").addEventListener("click", async () => {{
      try {{
        await apiFetch("/api/chat/stop", {{
          method: "POST",
          body: JSON.stringify({{ project: state.activeProject || "" }}),
        }});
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
            if (!ev) return;
            if (ev.type === "connected") {{
              setConnStatus(true);
              if (handleServerBootId(ev.boot_id)) return;
              if (sseDisconnected) {{
                sseDisconnected = false;
                refreshState();
                if (state.activeTab === "chat" && !isProjectStreaming()) {{
                  loadChatHistory();
                }}
              }}
              return;
            }}
            if (ev.type === "project.updated" || ev.type === "schedule.updated" || ev.type === "notification" || ev.type === "settings.updated" || ev.type === "session.updated") {{
              refreshState();
            }} else if (
              ev.type === "turn.start" ||
              ev.type === "turn.tool" ||
              ev.type === "turn.delta"
            ) {{
              if (ev.type === "turn.start" && ev.project) {{
                state.runningProjects.add(ev.project);
                renderChatProjectSelectOptions();
                if (ev.project === state.activeProject) syncChatComposerControls(state.activeProject);
              }}
              if (state.activeTab === "chat" && !isProjectStreaming(ev.project || state.activeProject) && (!ev.project || ev.project === state.activeProject)) {{
                const cur = activeTurnData || {{
                  turn_id: ev.turn_id || "",
                  project: ev.project || state.activeProject || "",
                  source: ev.source || "web",
                  phase: "🧠 Thinking...",
                  started_at: ev.timestamp || (Date.now() / 1000),
                  toolMap: {{}},
                  toolSeq: 0,
                  tools: [],
                  text: "",
                }};
                const p = ev.payload || {{}};
                if (ev.type === "turn.start") {{
                  cur.phase = "🧠 Thinking...";
                }} else if (ev.type === "turn.tool") {{
                  cur.phase = "⚙️ Running tools...";
                  const sk = p.step_index !== null && p.step_index !== undefined ? String(p.step_index) : ("s_" + (++cur.toolSeq));
                  cur.toolMap[sk] = p.summary || p.tool_name || "tool";
                  cur.tools = Object.values(cur.toolMap);
                  cur.tool_count = cur.tools.length;
                }} else if (ev.type === "turn.delta") {{
                  cur.phase = "✍️ Streaming...";
                  cur.text = (cur.text || "") + (p.text || "");
                }}
                renderOrUpdateActiveTurn(cur);
              }}
            }} else if (ev.type === "turn.steer") {{
              const p = ev.payload || {{}};
              handleSteerRotation(ev.project || state.activeProject, p.instruction || "", ev.source || "web");
            }} else if (
              ev.type === "turn.done" ||
              ev.type === "turn.error" ||
              ev.type === "turn.cancelled" ||
              (ev.type === "message.user" && ev.source !== "web")
            ) {{
              if (ev.type === "turn.done" || ev.type === "turn.error" || ev.type === "turn.cancelled") {{
                if (ev.project) {{
                  state.runningProjects.delete(ev.project);
                  renderChatProjectSelectOptions();
                }}
                if (!ev.project || ev.project === state.activeProject) {{
                  clearActiveTurnUi();
                }}
              }}
              if (state.activeTab === "chat" && !isProjectStreaming(ev.project || state.activeProject) && (!ev.project || ev.project === state.activeProject)) {{
                loadChatHistory();
              }}
              refreshState();
            }}
          }} catch (e) {{}}
        }};
        eventSource.onerror = () => {{
          sseDisconnected = true;
          setConnStatus(false);
          if (eventSource) {{
            eventSource.close();
            eventSource = null;
          }}
          if (!eventReconnectTimer) {{
            eventReconnectTimer = setTimeout(() => {{
              eventReconnectTimer = null;
              if (state.data) connectEventStream();
            }}, 2000);
          }}
        }};
      }} catch (e) {{}}
    }}
    document.getElementById("conn-dot")?.addEventListener("click", () => {{
      if (!eventSource) connectEventStream();
      refreshState();
      if (state.activeTab === "chat" && !isProjectStreaming()) loadChatHistory();
      toast(document.getElementById("conn-dot")?.classList.contains("offline") ? "Reconnecting..." : "Connected");
    }});
    document.addEventListener("visibilitychange", () => {{
      if (!document.hidden && state.data && !eventSource) {{
        connectEventStream();
      }}
    }});

    document.addEventListener("visibilitychange", () => {{
      if (document.visibilityState === "visible" && state.data) {{
        if (!eventSource) connectEventStream();
        refreshState();
        if (state.activeTab === "chat" && !isProjectStreaming()) {{
          loadChatHistory();
        }}
      }}
    }});

    syncTopbarHeight();
    if (window.location.hash) {{
      const _parts = window.location.hash.replace(/^#\\/?/, "").split("/").filter(Boolean);
      if ((_parts[0] === "chat" || _parts[0] === "workspace") && _parts[1]) {{
        state.activeProject = decodeURIComponent(_parts[1]);
      }}
    }}
    refreshState().then(() => {{
      applyHashRoute();
      if (state.data) connectEventStream();
    }});
  </script>
</body>
</html>
"""
