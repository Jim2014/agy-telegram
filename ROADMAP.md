# agy-telegram Development Roadmap

This document outlines the milestones and roadmap for integrating new Google Antigravity CLI (`agy` v1.1.15) capabilities into the `agy-telegram` gateway.

---

## Roadmap Items

### 📋 Milestone 1: Enhanced Real-Time Tool Execution & Spinner Hints
- [x] **1.1 Comprehensive Tool Support**: Expand `format_tool_summary` to cover all AGY tools (`invoke_subagent`, `manage_subagents`, `send_message`, `define_subagent`, `read_url_content`, `generate_image`, `schedule`, `manage_task`, `ask_question`).
- [x] **1.2 Real-time Tool Spinner & Elapsed Time**: Display dynamic live status indicators (e.g. `⚙️ grep_search ('pattern')... (1.4s)`) during active execution and exact duration upon completion.
- [x] **1.3 Multi-Agent & Subagent Visual Hierarchy**: Surface subagent roles and delegated workflows clearly in Telegram streaming messages.
- [x] **1.4 Unit & Integration Tests**: Add complete unit tests covering all tool formatting cases and streaming status.

---

### 📋 Milestone 2: Self-Contained Built-in Prompt Architecture & Protocol
- [x] **2.1 Output Protocol Definition**: Embedded `DEFAULT_SYSTEM_PROMPT` in `gateway/config.py` containing mobile-first HTML output standards, `[AGY_FILE]`, `[AGY_ACTIONS]`, and `[AGY_VOICE]` protocols.
- [x] **2.2 Zero-Dependency Portability**: Eliminated external workspace `.gemini/rules/` filesystem dependencies; prompt rules are injected dynamically by the gateway so the system works across any directory on any machine.
- [x] **2.3 Fallback Compatibility**: Full backward compatibility when running in standalone mode or custom environments without local rule files.
- [x] **2.4 Testing & Validation**: Validate prompt generation, protocol extraction, and rule enforcement with automated tests.

---

### 📋 Milestone 3: Long-Lived Session Process Pool & Multi-Turn Stream-JSON
- [x] **3.1 Persistent Subprocess Daemon**: Keep `agy` subprocess alive across turns via `--input-format stream-json` rather than killing and respawning per message.
- [x] **3.2 Idle Timeout & Lifecycle Management**: Implement automatic idle cleanup (e.g., 5-minute timeout), graceful shutdown on `/stop`, `/reset`, or project/model switch.
- [x] **3.3 Concurrency & Steering Safety**: Maintain thread-safe stdin writing for prompt turns and mid-flight `/steer` inputs.
- [x] **3.4 Performance & Latency Benchmarks**: Measure and verify cold-start vs. warm-session latency improvements.

### 📋 Milestone 4: Quota Monitor, Skills Explorer, Artifacts & Adaptive LRU Command Menu
- [x] **4.1 Real-Time Quota & Usage Monitor (`/usage`, `/quota`)**: 0-token instant query of Google Antigravity weekly / 5-hour rate limits, reset timestamps, and AI credits with graphical progress bars.
- [x] **4.2 Agent Skills & Plugins Explorer (`/skills`, `/plugins`)**: Discover and list all loaded builtin and plugin capabilities.
- [x] **4.3 Conversation Artifacts Manager (`/artifacts`, `/scratch`)**: Browse and download reports, code diffs, and scratch scripts with 1-tap buttons.
- [x] **4.4 Adaptive LRU Command Menu & Interactive Center**: Keep `/help` pinned at top, dynamically bubble frequently used commands up, and limit mobile popup menu to top 8 items.

### 📋 Milestone 5: Telegram Interactive UI & Rich Display Evolution
- [x] **5.1 Dynamic Decision Option Buttons & `ask_question` Integration**: Automatically convert AGY `ask_question` tool options and `[AGY_ACTIONS]` suggested next steps into clickable Telegram Inline Keyboards; trigger follow-ups on tap without typing.
- [x] **5.2 Collapsible Logs & Expandable Blockquotes (`<blockquote expandable>`)**: Support Telegram Bot API 7.3+ `<blockquote expandable>` for long command outputs and progress traces to eliminate mobile screen clutter.
- [x] **5.3 Instant Message Reaction Feedback (`setMessageReaction`)**: Provide millisecond-level emoji feedback (`👀` on prompt received, `⚡` on tool execution, `✅` on success, `⚠️` on error).
- [x] **5.4 Dynamic Slash Command Dispatcher & LRU Integration**: Centralized slash command routing with persistent statistics and instant execution.
- [x] **5.5 Unit & Integration Testing**: 109 automated tests passing with complete coverage across interactive buttons, expandable blocks, reactions, and callbacks.

### 📋 Milestone 6: Rich HTML Document Exports & Advanced UI Extensions
- [x] **6.1 Mobile-First HTML Viewer & Document Delivery**: Initially prototyped an embedded local WebApp server (`:8765`), then retired it to maintain zero open listening ports in favor of direct standalone mobile-responsive HTML file delivery via Telegram (`sendDocument`, `/file -h`, `/dir`, `/export`, `[AGY_FILE]`).
- [x] **6.2 Dynamic Input Field Placeholder State Machine**: Persistent reply keyboard with dynamic `input_field_placeholder` and quick navigation shortcuts.
- [x] **6.3 Pinned Project & Session Header Banner (`pinChatMessage`)**: Maintain a persistent pinned banner at the top of the chat showing the active project workspace, current model, reasoning effort, and quick navigation shortcuts.
- [ ] **6.4 Supergroup Forum Topics Multi-Project Mapping**: Automatically bind separate projects to distinct Telegram Forum Topics/threads (`message_thread_id`) when used in group workspaces.

---

### 📋 Milestone 7: Voice Broadcast & Spoken Audio Subsystem (Edge-TTS + Fallback)
- [x] **7.1 `[AGY_VOICE]` Spoken Audio Protocol**: Added system prompt guidance and protocol parser for clean separation of spoken podcast narration from technical text/HTML formatting without length restrictions.
- [x] **7.2 Edge-TTS & Local Fallback Engine**: High-fidelity neural voice synthesis (`zh-CN-XiaoxiaoNeural` / `en-US-JennyNeural`) generating native OGG Opus audio for Telegram `sendVoice` with graceful macOS `say` + `ffmpeg` offline fallback.
- [x] **7.3 Interactive `/voice` Mode Switcher & On-Demand Playback**: Support `/voice disable`, `/voice autogen` (with `[ 🔊 Play Audio ]` button), and `/voice autoplay` modes with session persistence.
- [x] **7.4 Complete Test Coverage**: 123/123 unit and integration tests passing.


---

### 📋 Milestone 8: Project Control Plane, Local Bus (`agy-bus`), Control Board & System Digest
- [x] **8.1 SQLite Control Plane (`gateway/control_plane.py`)**: Zero-dependency `runtime/control_plane.db` (`0600`) tracking project status (`active`/`paused`/`stopped`), `isolated`/`mesh` modes, live heartbeats, run history, and event logs.
- [x] **8.2 Local Unix Domain Socket Bus & Stdlib CLI (`gateway/bus_server.py`, `gateway/bus_cli.py`, `agy-bus`)**: Zero-port `0600` Unix socket RPC server and pure-stdlib CLI (`ping`, `whoami`, `status`, `heartbeat`, `notify`, `schedule`) with self-scheduling guardrails and hourly notification rate limits.
- [x] **8.3 Self-Documenting Rule Injection (`/new --init`, `/board init`)**: Installs minimal static `.agents/rules/agy-bus.md` referencing `agy-bus --help` so projects always discover live CLI usage without doc drift.
- [x] **8.4 Mobile HTML Control Board (`/board`) & Zero-Token Digest (`/digest`)**: Standalone HTML dashboard with 1-tap copy commands and zero-token SQLite digest reports.

---

### 📋 Milestone 9: Optional Parallel Mobile Web UI & Telegram Deep Links
- [x] **9.1 Parallel `aiohttp` + SSE Web Cockpit (`gateway/web_ui.py`, `gateway/web_ui_template.py`)**: Opt-in (`WEB_UI_ENABLED=false` by default) mobile-first SPA sharing live `ControlPlaneDB`, `TaskScheduler`, `SessionManager`, `AgyBridge`, and `runtime/artifacts/` with Telegram.
- [x] **9.2 Tailscale & Token Auth Integration**: Supports `WEB_UI_BIND=tailscale`, `WEB_UI_PUBLIC_HOST=tailscale`, and persistent `0600` token / `HttpOnly` cookie authentication.
- [x] **9.3 Telegram Deep Links & `/web` Command**: Appends clickable Web UI links (`Open Control Board`, `Open Chat`, `Manage Schedules`, `View in Browser`) to Telegram notifications, digests, restart notices, and HTML exports whenever Web UI is enabled.

---

### 📋 Milestone 10: Shared Core & Adapter Decoupling (Phase A & Phase B)
- [x] **10.1 Canonical SQLite `messages` Table & Migration (`gateway/control_plane.py`)**: Unified multi-channel transcript store replacing `runtime/web_chat_history.json` with automatic one-time migration.
- [x] **10.2 Pure Realtime `EventBus` & Global `/api/events` SSE (`gateway/event_bus.py`, `gateway/web_ui.py`)**: Lossless in-process pub/sub streaming live Telegram/Scheduler/Bus events to connected Web UI clients.
- [x] **10.3 Shared `GatewayCore` Layer (`gateway/core.py`) & `TELEGRAM_SYNC_WEB_TURNS`**: Consolidated `TurnRunner`, locking, protocol extraction, and project/schedule controls across Telegram & Web UI, plus configurable Web-to-Telegram summary sync (`summary` | `full` | `off`).

---

## Status Log

| Milestone | Feature Description | Status | Completed At |
| :--- | :--- | :--- | :--- |
| **Milestone 1** | Enhanced Tool Execution & Spinner Hints | ✅ Completed | 2026-08-19 |
| **Milestone 2** | Declarative Agent Rules Integration | ✅ Completed | 2026-08-19 |
| **Milestone 3** | Long-Lived Session Process Pool | ✅ Completed | 2026-08-19 |
| **Milestone 4** | Quota, Skills, Artifacts & Adaptive LRU Menu | ✅ Completed | 2026-08-19 |
| **Milestone 5** | Interactive UI (Buttons, Expandable, Reactions) | ✅ Completed | 2026-08-19 |
| **Milestone 6** | Dynamic Placeholders, Clean HTML Delivery & Pinned Banner | ✅ Completed | 2026-08-19 |
| **Milestone 7** | Voice Broadcast & Spoken Audio Subsystem | ✅ Completed | 2026-08-20 |
| **Milestone 8** | Project Control Plane, `agy-bus` CLI, `/board` & `/digest` | ✅ Completed | 2026-12-06 |
| **Milestone 9** | Optional Parallel Mobile Web UI & Telegram Deep Links | ✅ Completed | 2026-12-08 |
| **Milestone 10** | Shared `GatewayCore`, `EventBus`, & SQLite `messages` Decoupling | ✅ Completed | 2026-12-08 |
