# Multi-Channel Core & Adapter Decoupling Architecture

**Status:** Phase A & B Implemented (`GatewayCore`, `EventBus`, SQLite `messages`); Phase C Planned  
**Date:** 2026-12-08  
**Scope:** `agy-telegram` Core Runtime, Shared Business Layer, Telegram Adapter, Parallel Web UI Adapter, and Future Clients  

---

## 1. Executive Summary & Design Principles

### 1.1 Context & Problem Statement
`agy-telegram` originally evolved as a Telegram-first gateway (`gateway/bot.py`) coupled to Telegram's transport constraints (4096-character message splits, adaptive edit throttling, HTTP `429` retry-after backoff, inline keyboards, and `.html` file attachments). With the introduction of the SQLite Control Plane (`gateway/control_plane.py`), local `agy-bus` Unix socket IPC (`gateway/bus_server.py`), and the optional Parallel Mobile Web UI (`gateway/web_ui.py`), two structural issues emerge:

1. **Logic Duplication Risk:** Turn orchestration (`AgyBridge` invocation, lock acquisition, protocol block extraction for `[AGY_FILE]`, `[AGY_ACTIONS]`, `[AGY_VOICE]`, and `[AGY_IPC]`, conversation ID persistence, and token/duration stats) is currently duplicated between `gateway/bot.py` and `gateway/web_ui.py`.
2. **Transport Coupling & Partial Multi-Client Sync:** While `ControlPlaneDB`, `TaskScheduler`, and `SessionManager` are shared, chat transcripts were stored in a Web-only JSON file (`runtime/web_chat_history.json`) and live streaming events from Telegram turns are not pushed in real time to open Web UI tabs (nor are Web-initiated turns cleanly summarized back to Telegram).

### 1.2 Core Design Principles
1. **Write Business Logic Once:** All agent execution, protocol parsing, project lifecycle management, scheduling, and persistence live in a single shared core layer. Channel adapters never reimplement turn execution or protocol rules.
2. **Lossless Streaming Core + Platform-Specific Adapters:** The core emits a clean, lossless, platform-agnostic stream of structured events (`EventBus`). Rich clients (Web UI) consume the raw stream directly; constrained clients (Telegram) apply their own throttling, chunking, HTML masking, and UX adapters on top.
3. **True Multi-Client Synchronization:** Messages from any source (`telegram`, `web`, `scheduler`, `bus`, `ipc`) are persisted in a single canonical SQLite `messages` table and broadcast over `EventBus` so all connected clients stay synchronized like native multi-device messengers.
4. **Zero Regression & Open-Source Neutrality:** Existing Telegram behavior, tests (227+), and zero-port defaults (`WEB_UI_ENABLED=false`, `LAN_MEDIA_ENABLED=false`) remain preserved out of the box.

---

## 2. Three-Layer Architecture Overview

```mermaid
flowchart TD
    subgraph L3["Layer 3: Thin Channel Adapters (Platform UX Only)"]
        WEB["Web UI Adapter (gateway/web_ui.py)<br/>SSE /api/events, Rich Markdown, Interactive Controls"]
        TG["Telegram Adapter (gateway/bot.py)<br/>1s->4s Throttle, 429 Backoff, 4096 Split, Voice/Files, Deep Links"]
        FUTURE["Future Adapters (Desktop / CLI TUI / Slack)"]
    end

    subgraph L2["Layer 2: Shared Core & Application Service (Single Source of Truth)"]
        CORE["GatewayCore & TurnRunner (gateway/core.py)<br/>Chat Locks, AgyBridge Pool, Protocol Extractors, IPC, Trace Spans"]
        CTRL["Control & Schedule Service<br/>Project CRUD, Model/Effort/Perm, Scheduler, Digest"]
        BUS_EV["In-Memory EventBus (gateway/event_bus.py)<br/>Lossless Pub/Sub Broadcast"]
    end

    subgraph L1["Layer 1: Unified Storage & Runtime Infrastructure"]
        DB[("SQLite ControlPlaneDB (0600)<br/>projects, schedule_runs, events, messages")]
        SESS[("SessionManager (sessions.json)")]
        BRIDGE["AgyBridge (stream-json)"]
        SCHED["TaskScheduler (schedules.json)"]
        UNIX["BusServer (runtime/bus.sock, 0600)"]
        MEDIA["LanMediaServer (:8766 opt-in)"]
    end

    WEB <-->|Lossless SSE + REST| CORE
    WEB <---|Subscribe /api/events| BUS_EV
    TG <-->|Commands & Turns| CORE
    TG <---|Filtered Sync & Alerts| BUS_EV
    FUTURE <--> CORE

    CORE --> BUS_EV
    CORE --> CTRL
    CORE --> BRIDGE
    CORE --> SESS
    CORE --> DB
    CTRL --> DB
    CTRL --> SCHED
    UNIX --> DB
    UNIX --> SCHED
    UNIX -->|Notify / Schedule Events| BUS_EV
    WEB --> MEDIA
```

### Layer Responsibilities

| Layer | Modules | Responsibilities | Explicitly Excluded |
| :--- | :--- | :--- | :--- |
| **Layer 1: Storage & Runtime** | `control_plane.py`, `session_manager.py`, `agy_bridge.py`, `scheduler.py`, `bus_server.py`, `lan_media.py` | Atomic `0600` persistence, SQLite WAL queries, subprocess `stream-json` I/O, cron matching, Unix socket RPC | Telegram formatting, HTTP cookies, SSE serialization |
| **Layer 2: Shared Core** | `gateway/core.py` *(planned)*, `gateway/event_bus.py` *(planned)*, `message_formatter.py`, `ipc_router.py` | Per-chat concurrency locks, `TurnRunner` execution, `steer()` / `stop()`, protocol extraction, HTML artifact saving, trace logging, control operations, lossless `EventBus` emission | Telegram `429` backoff, `editMessageText` throttling, HTML UI templates |
| **Layer 3: Channel Adapters** | `gateway/web_ui.py`, `gateway/bot.py`, `gateway/commands.py` | **Web UI:** cookie/Bearer auth, SSE stream to browser, rich UI.<br/>**Telegram:** polling, reactions, expandable blockquotes, 4096-char split, voice TTS upload, deep links, Web-to-Telegram summary sync | Duplicating `AgyBridge` loops, duplicating protocol extraction, independent chat history files |

---

## 3. Canonical Data Model (`messages` SQLite Table)

To eliminate split-brain transcript storage (`runtime/web_chat_history.json`), `ControlPlaneDB` (`runtime/control_plane.db`, `0600` permissions) will add a canonical `messages` table shared by all channels.

```sql
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    chat_id INTEGER NOT NULL DEFAULT 0,
    conversation_id TEXT NOT NULL DEFAULT '',
    turn_id TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL,                  -- 'user' | 'assistant' | 'system'
    source TEXT NOT NULL DEFAULT 'web',  -- 'telegram' | 'web' | 'scheduler' | 'bus' | 'ipc'
    content TEXT NOT NULL DEFAULT '',    -- Clean display text (protocol tags stripped)
    raw_content TEXT NOT NULL DEFAULT '',-- Original raw text before stripping (optional/truncated)
    reports_json TEXT NOT NULL DEFAULT '[]',  -- Saved artifact paths / titles
    actions_json TEXT NOT NULL DEFAULT '[]',  -- Extracted [AGY_ACTIONS] items
    voice_json TEXT NOT NULL DEFAULT '{}',    -- Extracted [AGY_VOICE] metadata
    tools_json TEXT NOT NULL DEFAULT '[]',    -- Tool execution summaries
    duration_ms REAL NOT NULL DEFAULT 0,
    tokens INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'completed', -- 'streaming' | 'completed' | 'error' | 'cancelled'
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_project_ts
    ON messages(project, created_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_messages_turn
    ON messages(turn_id);
```

### Retention & Migration Policy
- **Bounded Pruning:** Keep the latest `N` messages per project (e.g., 500 rows per project or 10,000 total rows) so `control_plane.db` stays compact on disk.
- **Zero-Loss Migration:** On startup, if `runtime/web_chat_history.json` exists and `messages` is empty for a project, import historical turns into `messages` once and rename the legacy JSON file to `runtime/web_chat_history.json.migrated`.

---

## 4. Pure Realtime EventBus Contract (`gateway/event_bus.py`)

`EventBus` is an in-process async pub/sub hub connecting `GatewayCore`, `BusServer`, `TaskScheduler`, and active channel adapters.

### 4.1 Event Envelope Schema
```json
{
  "event_id": "ev_9f3c1a8b",
  "timestamp": 1796790527.412,
  "type": "turn.delta",
  "project": "demoapp",
  "chat_id": 123456789,
  "turn_id": "turn_4a12c8e0",
  "source": "telegram",
  "payload": {
    "text": "Updated the configuration..."
  }
}
```

### 4.2 Standard Event Types
| Event Type | Emitted When | Key Payload Fields |
| :--- | :--- | :--- |
| `message.user` | User submits a prompt from any channel | `message_id`, `text`, `is_voice` |
| `turn.start` | `TurnRunner` acquires chat lock and starts execution | `model`, `effort`, `permission_preset` |
| `turn.init` | `agy` CLI emits session `conversation_id` | `conversation_id` |
| `turn.tool` | `agy` starts/completes/fails a tool call | `tool_name`, `state`, `summary`, `duration_seconds` |
| `turn.delta` | Incremental text chunk arrives from `agy` | `text` |
| `turn.steer` | Mid-flight steering instruction injected | `instruction`, `source` |
| `turn.done` | Turn completes and artifacts/actions/voice are extracted | `text`, `reports`, `actions`, `voice`, `duration_seconds`, `tokens` |
| `turn.error` | Execution fails or times out | `error`, `duration_seconds` |
| `turn.cancelled` | Turn stopped via `/stop` or Web UI Stop button | `reason` |
| `notification` | Project emits `notify` over `agy-bus` or scheduler completes | `level`, `title`, `message`, `delivered` |
| `project.updated` | Project status, role, active switch, or rule changes | `status`, `role`, `comm_mode`, `rule_installed` |
| `schedule.updated` | Schedule added, paused, resumed, triggered, or deleted | `action`, `task` |

### 4.3 Subscriber Backpressure & Lifecycle
- Each Web UI SSE connection registers a bounded `asyncio.Queue(maxsize=256)`.
- If a slow/backgrounded mobile browser tab fills its queue, `EventBus` drops the oldest buffered delta or emits a lightweight `resync_required` hint rather than blocking `TurnRunner` or Telegram delivery.
- Periodic SSE heartbeat comments (`: keepalive\n\n` every 20s) keep mobile proxies and Tailscale connections alive cleanly.

---

## 5. Multi-Client Synchronization & Channel Modes

### 5.1 Asymmetric Sync Rules (Preventing Rate-Limit Storms)

```text
Telegram User Input ──► GatewayCore ──► EventBus ──┬──► Web UI SSE (100% lossless live stream)
                                                   └──► Telegram Adapter (throttled live edits)

Web UI User Input   ──► GatewayCore ──► EventBus ──┬──► Web UI SSE (100% lossless live stream)
                                                   └──► Telegram Adapter (configurable post-turn sync)
```

- **Telegram → Web UI (Lossless Realtime):** Every prompt, tool event, text delta, and final reply initiated from Telegram streams live to any open Web UI tab via `GET /api/events` and persists to `messages`.
- **Web UI → Telegram (Anti-Spam & Privacy Sync Policy):** Controlled by `TELEGRAM_SYNC_WEB_TURNS` (with runtime overrides persisted in SQLite `settings` via the Web-UI-only `POST /api/settings/telegram-sync` control):
  - `summary` *(default)*: Upon `turn.done` / `turn.error` where `source == "web"`, Telegram receives **one clean message** containing the user prompt preview, a concise summary of the response, and a clickable `<a href="...">` deep link to view the full rich-text turn in the Web UI. Per-second `turn.delta` drafts are never sent to Telegram.
  - `link_only` *(Privacy Mode)*: Toggleable exclusively from the Web UI; sends **only** a minimal `🔒 [Web UI · Private Reply]` clickable URL notification to Telegram so sensitive prompts and answers stay strictly over LAN/Tailscale and never touch Telegram's plaintext servers.
  - `full`: Sends the full formatted reply (split into 4096-char chunks or `.html` attachment if needed).
  - `off`: Web UI turns stay quiet in Telegram (still persisted in SQLite `messages` for unified history).

### 5.2 Telegram Operating Modes (`TELEGRAM_MODE`)
Decoupling `GatewayCore` enables an optional `TELEGRAM_MODE` setting in future releases:
- `full` *(default)*: Full interactive Telegram bot + notifications + Web UI sync.
- `notify_only`: Disables interactive prompt execution from Telegram (or restricts to notifications/approvals/links) while Web UI serves as the primary cockpit.
- `off`: Headless/Web-only mode; runs `GatewayCore` + `WebUIServer` + `BusServer` + `TaskScheduler` without requiring a `BOT_TOKEN`.

---

## 6. Phased Migration Plan (Zero Breaking Changes)

### Phase A: Unified Storage & Live Multi-End Sync
1. Add the `messages` table and query/prune helpers to `ControlPlaneDB` (`gateway/control_plane.py`), migrating `runtime/web_chat_history.json` automatically.
2. Implement `gateway/event_bus.py` (`EventBus`) and expose `GET /api/events` SSE stream in `gateway/web_ui.py`.
3. Emit `EventBus` events from `bot.py` and `web_ui.py` turns, and add `TELEGRAM_SYNC_WEB_TURNS=summary|full|off` handling in `bot.py`.

### Phase B: Extract Shared `GatewayCore` & `TurnRunner`
1. Create `gateway/core.py` encapsulating `TurnRunner` (chat locking, `AgyBridge` pool, steering/stop, protocol extraction, artifact saving, `traces.jsonl` logging, and `messages` persistence) and `ControlService` (project & schedule operations).
2. Refactor `gateway/bot.py` and `gateway/web_ui.py` to delegate all execution and control actions to `GatewayCore`, eliminating duplicated `AgyBridge` loops. Web UI `POST /api/chat/send` streams from `GatewayCore.start_background_turn(...)` over a bounded queue so mobile browser backgrounding or SSE drops never cancel an in-flight turn or interrupt Telegram sync, while the SPA auto-reconnects `/api/events` and refreshes history on `visibilitychange`.
3. Keep all 233+ existing unit and integration tests passing without regressions.

### Phase C: Rich-Text Web Cockpit & Channel Modes
1. Upgrade `gateway/web_ui_template.py` with full Markdown/code-highlighting/table rendering, inline `[AGY_ACTIONS]` clickable buttons, inline report/media previews, Model/Effort/Permission/Usage controls, file upload, and spoken `[AGY_VOICE]` playback.
2. Add `TELEGRAM_MODE=full|notify_only|off` support in `main.py` and `gateway/config.py`.

---

## 7. Security, Open-Source Neutrality & Verification

- **Zero-Port Default Preserved:** `WEB_UI_ENABLED=false` and `LAN_MEDIA_ENABLED=false` remain the default for all open-source installations.
- **Strict File Permissions:** `runtime/control_plane.db`, `runtime/web_ui_token.txt`, `runtime/sessions.json`, `runtime/schedules.json`, and `runtime/bus.sock` maintain `0600` owner-only permissions.
- **No Secret Leakage:** Auth tokens (`agy_web_token`) are stripped from browser URLs via `history.replaceState`, stored in `HttpOnly; SameSite=Lax` cookies, and verified with constant-time `hmac.compare_digest`.
- **Verification Gate:** Every migration phase must maintain 100% pass rate on `pytest` in the `agy-telegram` conda environment, pass privacy scans (`git grep` free of personal IPs/hostnames/paths), and keep `README.md` / `ROADMAP.md` synchronized.
