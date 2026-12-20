# agy-telegram — Autonomous Bots, Project Workspaces & Mobile Cockpit for agy (Antigravity CLI)

[![Tests](https://github.com/Jim2014/agy-telegram/actions/workflows/test.yml/badge.svg)](https://github.com/Jim2014/agy-telegram/actions/workflows/test.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![Zero Open Ports](https://img.shields.io/badge/network-zero%20open%20ports-informational.svg)

Turn your local **`agy` (Antigravity CLI)** into a **dual-mode Autonomous Bot & Project Workspace ecosystem** controlled from your phone — with **zero proxy LLM overhead**. Run human-directed **Project Workspaces** (`.project/`) for focused coding, alongside proactive **Autonomous Bots** (`.bot/`: `memory.md`, `goals.md`, `heartbeat.md`) that wake themselves on schedule (`--mode session`), retain long-term context, and orchestrate your Projects over a loop-safe local IPC mesh (`agy-bus`). Access everything from **Telegram** (zero open ports, built-in notifications & backup) or the **Mobile-First Web UI** over LAN / Tailscale — complete with automatic **Gemini API Key fallback & quota auto-switch-back**.

> ✨ **New Flagship Concept:** Read the full design manifesto in [**Dual-Mode Architecture: Autonomous Bots & Project Workspaces (`docs/bots_and_projects.md`)**](docs/bots_and_projects.md).

---

## Table of Contents
- [Live Demos](#live-demos)
- [🤖 Autonomous Bots vs. 📁 Project Workspaces](#autonomous-bots-vs-project-workspaces)
- [Why agy-telegram?](#why-agy-telegram)
- [Engineering Challenges Solved](#engineering-challenges-solved)
- [System Architecture & Execution Flow](#system-architecture--execution-flow)
- [Main Features](#main-features)
- [⚠️ Limitations & Security Notice](#%EF%B8%8F-limitations--security-notice)
- [Prerequisites](#prerequisites)
- [Environment Setup](#environment-setup)
  - [Quick Start (Recommended): `./setup.sh`](#quick-start-recommended-one-command-interactive-setup-setupsh)
  - [Manual Conda / `venv` Setup](#manual-option-a-conda-environment-recommended-env-agy-telegram)
- [Runtime Isolation (`runtime/`)](#runtime-isolation-runtime)
- [Configuration Guide (`.env`)](#configuration-guide-env)
- [Starting and Managing the Service](#starting-and-managing-the-service)
- [Telegram Commands & Interactive UI](#telegram-commands--interactive-ui)
- [Architecture & Module Overview](#architecture--module-overview)
- [Testing & Verification](#testing--verification)
- [Disclaimer](#disclaimer)
- [Contributing](#contributing)
- [License](#license)

---

## Live Demos

<table>
  <tr>
    <td align="center" width="25%">
      <strong>🤖 Autonomous Bot Mode</strong><br />
      <sub><code>.bot/</code> memory &middot; Board &middot; New Bot &middot; Settings</sub><br /><br />
      <img src="docs/demo_bots.gif" alt="agy-telegram autonomous bot mode demo" width="200" />
    </td>
    <td align="center" width="25%">
      <strong>Mobile Web UI Cockpit</strong><br />
      <sub>SSE streaming &middot; steering &middot; files</sub><br /><br />
      <img src="docs/demo_webui.gif" alt="agy-telegram mobile web ui cockpit demo" width="200" />
    </td>
    <td align="center" width="25%">
      <strong>Telegram Controls &amp; Quota</strong><br />
      <sub>Adaptive <code>/</code> menu &middot; <code>/model</code> &middot; <code>/usage</code></sub><br /><br />
      <img src="docs/demo_controls.gif" alt="agy-telegram interactive controls and quota demo" width="200" />
    </td>
    <td align="center" width="25%">
      <strong>Cross-Project <code>AGY_IPC</code></strong><br />
      <sub>Dispatch &middot; pinned status &middot; tool trace</sub><br /><br />
      <img src="docs/demo_ipc.gif" alt="agy-telegram cross-project IPC and pinned background tasks demo" width="200" />
    </td>
  </tr>
</table>

---

## Autonomous Bots vs. Project Workspaces

Most agent frameworks wrap your CLI in a heavy outer LLM loop that burns extra tokens and hides state in a black box. **`agy-telegram` builds Autonomous Bots directly on top of `agy` itself** — using transparent Git-versioned rule templates (`templates/bot.md`, `templates/project.md`), auto-gitignored runtime directories (`.bot/`, `.project/`), **self-waking `--mode session` heartbeats**, and **`agy-bus`** cross-project delegation:

| | 📁 Project Workspace (`project`) | 🤖 Autonomous Bot (`bot`) |
| :--- | :--- | :--- |
| **Role** | Human-directed code repository | Proactive coordinator, maintainer, or assistant |
| **Location** | Any folder on your machine | Managed `BOTS_ROOT_DIR` (default `~/agy-bots`) |
| **State Dir** | `.project/` (auto-gitignored) | `.bot/` (`memory.md`, `goals.md`, `heartbeat.md` — auto-gitignored) |
| **First Run** | Ready to code immediately | Guided onboarding for role, goals, cadence & boundaries |
| **Autonomy** | Executes tasks when asked | Self-wakes with memory via `--mode session` & delegates via `agy-bus` |

- **Decoupled Identity & Folder Names:** Both **New Bot** and **New Project** separate registered `Name` from `Folder Name` (auto-synced by default, independently editable), and support live renaming via `agy-bus rename` (`--to`, `--rename-dir`, `--dir-name`) with automatic `agy` CLI session rotation when a directory moves.
- **Zero Extra Overhead & Razor-Thin Base Layer:** `agy-telegram` simply injects a workspace **type** (`bot` vs. `project`) at creation time, while **`agy-bus`** provides the two core runtime primitives every Bot needs — **scheduling** (`agy-bus schedule` with `--mode session`) and **direct Telegram notifications** (`agy-bus notify`) — plus cross-project delegation (`ask` / `dispatch`). Bots read and update plain Markdown files right inside their own workspace and stay quiet with `HEARTBEAT_OK` when nothing requires your attention.

```mermaid
flowchart TB
    U["You (Web UI / Telegram)"] <--> B["🤖 Autonomous Bot<br/>templates/bot.md · .bot/{memory,goals,heartbeat}.md"]
    HB["⏰ Self-Waking Scheduler<br/>(--mode session · HEARTBEAT_OK)"] -. "wakes with memory" .-> B
    B -- "agy-bus ask / dispatch" --> P1["📁 Project A (.project/)"]
    B -- "agy-bus ask / dispatch" --> P2["📁 Project B (.project/)"]
```

👉 **Dive deeper:** [Read `docs/bots_and_projects.md`](docs/bots_and_projects.md) for the complete philosophy, rule templates, and onboarding guide.

---

## Why agy-telegram?

Generic multi-agent bot wrappers and remote terminal hacks often fall short when you want to work with **Google Antigravity CLI (`agy`)** from your phone:

- **Zero Middleman LLM Overhead:** Generic agent harnesses that wrap CLI tools inside another outer LLM loop burn extra API tokens, add latency, and dilute context just to relay your prompt. `agy-telegram` connects **directly** to the official `agy` CLI (`stream-json`) on your machine — **0 extra proxy tokens**.
- **Works Directly With Your Local `agy` Setup (No OAuth Scraping):** Uses your own authenticated local `agy` binary directly—including auto-discovered `/model` options, workspace `.gemini/rules`, skills, and zero-token `/usage` quota checks—without touching or proxying OAuth credentials.
- **Designed as a Mobile Coding Cockpit (Local LAN + Remote Tailscale):** Access the **Mobile-First Web UI** seamlessly both on local Wi-Fi (LAN) and remotely from anywhere via **Tailscale** (`/web` switches between `lan` and `tailscale` hosts with one tap, and `agy-bus host` propagates the active host to sub-apps) — no public IP or port-forwarding required. Meanwhile, Telegram keeps you synced with collapsible tool progress, notifications, **mid-flight steering**, one-tap `[AGY_ACTIONS]`, and hands-free voice input + spoken summaries (`/voice`).
- **Clean Multi-Project Isolation:** Switch across local repositories (`/new`, `/open`) with independent `conversation_id` persistence, token/duration tracking, and a live pinned workspace banner (`/pin`).

---

## Engineering Challenges Solved

- **Zero-Proxy Bidirectional `stream-json` Steering & Warm Process Pool (`gateway/agy_bridge.py`):** A single-coroutine stdout reader queue with a **16 MiB line buffer** prevents asyncio `readuntil()` collisions and 64 KiB `LimitOverrunError` drops while allowing live `stdin` steering and keeping the active `agy` subprocess warm across turns—automatically restarting whenever the model, reasoning effort, permission preset, or workspace changes.
- **Follow-Up Prompt Deduplication (`gateway/agy_bridge.py`, `gateway/config.py`):** Injects the full ~6.9 KB output protocol guide only on fresh sessions, while resumed and warm-reused turns receive only a compact single-line `COMPACT_TURN_REMINDER` (~96% per-turn protocol token overhead reduction).
- **Defense-in-Depth Security & Zero Listening Ports (`gateway/session_manager.py`, `gateway/pairing.py`, `main.py`):** Defaults to `agy --mode auto` (native OS terminal sandbox), isolates `permission_preset` per project so an elevated `turbo` workspace never leaks into cross-project IPC or scheduled runs, enforces deny-by-default DM pairing with `0600` atomic stores, redacts `/bot<token>` URLs from logs, and delivers standalone mobile HTML directly via Telegram with zero open local HTTP ports.
- **Loop-Safe Session-to-Session `AGY_IPC` & `agy-bus` Mesh (`gateway/ipc_router.py`, `gateway/core.py`, `gateway/bus_server.py`, `gateway/bus_cli.py`):** Routes cross-project requests directly into each project's **existing persistent `agy` session** (unified across Web UI, Telegram, and `agy-bus` CLI) with Request-Reply semantics, parallel async fan-out (`agy-bus dispatch` + `agy-bus wait`), server-side 4-layer anti-runaway guardrails (cycle detection, `IPC_MAX_HOPS`, per-trace cap, unordered pair sliding window + global hourly fuse), busy queueing, optional `mode="ephemeral"` workers, and auto-rotated `runtime/traces.jsonl` span logging.
- **Concurrency-Safe Orchestration, Rate-Limit Backoff & Self-Restart Handshake (`gateway/bot.py`, `gateway/telegram_client.py`, `restart.sh`):** Per-chat `asyncio.Lock` eliminates double-message admission races, `getUpdates` propagates HTTP `409 Conflict` for clean polling backoff, adaptive streaming throttle (`1s -> 2.5s -> 4s`) + per-chat `429` retry-after backoff prevents rate-limit freezes, stopped turns skip stale partial delivery, `/busy` switches cleanly between immediate `steer` and FIFO `queue` draining, and `runtime/turn_active.lock` + `runtime/restart.requested` defers restarts until active final reports finish sending.
- **Zero-Dependency Cron & Quiet Heartbeat Scheduler (`gateway/scheduler.py`):** Pure-Python interval (`30m`, `6h`, `1d`) and POSIX 5-field cron matcher (`0 8 * * 1-5`) with per-task overlap protection, isolated ephemeral workers, and `HEARTBEAT_OK` alert suppression.

---

## System Architecture & Execution Flow

### Overall Gateway Architecture

```mermaid
flowchart LR
    TG["Telegram Bot API (Long-Polling + Privacy Sync)"] <--> SEC["Security Gate (Whitelist + DM Pairing + Token Auth)"]
    WEB["Mobile Web UI (LAN / Tailscale + SSE)"] <--> SEC
    SEC <--> CORE["GatewayCore + EventBus + ControlPlaneDB"]
    CORE <--> QF["QuotaFallbackManager (5h/Weekly Monitor + Auto Switch-Back)"]
    CORE --> BRIDGE["Warm AgyBridge Pool (stream-json + Compact Reminder)"]
    QF --> BRIDGE
    BRIDGE --> AGY["agy CLI (AGY Subscription or GEMINI_API_KEY)"]
    CORE --> IPC["Session-to-Session IPC (4-Layer Rate & Cycle Guards)"]
    BUS["agy-bus & ServiceRegistry (Unix Socket + Sub-App Ports)"] <--> CORE
    SCHED["TaskScheduler (Interval / Cron + HEARTBEAT_OK)"] --> WORKER["Isolated Ephemeral Workers"]
    IPC --> BRIDGE
    IPC -. "mode=ephemeral" .-> WORKER
    CORE --> OUT["Web UI / Standalone HTML & Bilingual Voice Notes"]
    CORE --> OBS["runtime/traces.jsonl & runtime/ipc.log"]
    WORKER --> OBS
```

### Mid-Flight Steering, Queue Policy & Multi-Hop IPC Sequence

```mermaid
sequenceDiagram
    participant U as Telegram User
    participant B as AgyTelegramBot
    participant P as Warm AgyBridge
    participant R as ipc_router
    participant W as Ephemeral Worker

    U->>B: Send Turn 1 prompt
    B->>B: Acquire per-chat lock & mark busy
    B->>P: Launch agy with full DEFAULT_SYSTEM_PROMPT
    P-->>B: Stream tool calls & partial deltas
    U->>B: Send follow-up message while busy
    alt Busy Policy = steer
        B->>P: Inject steering via stdin & rotate progress card
    else Busy Policy = queue
        B-->>U: Acknowledge FIFO queue position (#N)
    end
    P-->>B: Emit result (with optional AGY_IPC block)
    opt Cross-project AGY_IPC present
        B->>R: Validate cycle & server-side hop depth
        R-->>B: Allowed (trace_id & span_id attached)
        B->>W: Run isolated worker under target project preset
        W-->>B: Return result (preserve target conversation_id)
    end
    B->>B: Write root & child spans to runtime/traces.jsonl
    B-->>U: Deliver final report, standalone HTML & audio
    opt Queued messages waiting
        B->>B: Drain next queued turn sequentially
    end
```

---

## Main Features

- **Mobile-First Web UI Cockpit with LAN & Tailscale Support (`/web`, `WEB_UI_ENABLED=true`)**: Serves an interactive dark/light SPA reachable both locally on LAN and remotely over **Tailscale** (`WEB_UI_PUBLIC_HOST=tailscale` or one-tap `/web` LAN/Tailscale switcher, automatically propagating the active host to registered project web apps and media streams without exposing public ports) (`aiohttp` + SSE streaming, single-bar header with `☰` navigation drawer, concurrent multi-project turns with live dropdown status, project switcher & `create_dir` folder browser, `TG: Summary / Link Only / Full / Off` selector, capped live tool window with collapsible history, zero-gap `live_turn` reconnect recovery, full-screen menu with live quota bars, dedicated `⚙️ Settings` and `📊 Usage & Quota` pages, workspace `📁 Files` browser with syntax-highlighted viewer & download, `🧩 Skills` & sandboxed artifacts viewer, `🔌 Service Registry` header quick-open for running project web apps, compact per-reply footer (`💎 model` / `🔑 API · model`, `🧠 effort`, `🪙 tokens`, `⏱️ 5h`, `📅 5d`), on-demand `🔊 Listen` MP3 TTS playback, `📎` file upload, one-tap `Switch to Turbo & Retry` on permission denials, and native `/api/restart`) sharing live state (`ControlPlaneDB`, `TaskScheduler`, `SessionManager`, `AgyBridge`, `runtime/artifacts/`) with Telegram. Disabled by default (`WEB_UI_ENABLED=false`) for zero extra listening ports.
- **Full-Featured Telegram Gateway & Always-On Backup**: Built on Telegram Long-Polling (zero public IP or open ports required), Telegram supports the full remote development workflow on its own — live streaming, mid-flight steering, project/model/API-key control, standalone mobile HTML exports (`/file -h`, `/dir`, `[AGY_FILE]`), voice notes, and `AGY_IPC` — while also acting as a reliable notification companion and backup whenever you switch between Telegram and the Web UI.
- **Independent Web UI Privacy & Notification Sync (`TG: Summary / Link Only / Full / Off`)**: Control from the Web UI whether Web UI turns sync back to Telegram at all: choose **`Off`** to keep Web UI sessions completely private with zero Telegram echoes, **`Link Only`** (Privacy Mode) to send only a clickable Web UI link without content, **`Summary`** to receive a concise completion alert on Telegram when long background tasks finish without keeping the Web UI open, or **`Full`** to mirror complete replies — while turns initiated from Telegram remain visible in full across both Telegram and the Web UI.
- **Gemini API Key Fallback & Auto-Switch-Back (`/apikey`, `gateway/quota_fallback.py`)**: Configure a `GEMINI_API_KEY` (stored with `0600` permissions) in Web UI Settings or `/apikey`, select Gemini 4 fallback models (`Hydrogen` / `Neon` / `Carbon`), and automatically fall back via `agy --settings '{"modelProvider":"gemini"}'` when 5-hour or weekly subscription limits are exhausted — preserving the full local `agy` agent harness. A background quota monitor tracks `reset_time` from `agy /usage`, automatically switches back to AGY subscription on recovery with a Telegram alert, supports a `🧪 Force API Key` testing toggle, marks replies with `💎` (Subscription) vs `🔑 API` (API Key), and tracks API turns, tokens, and estimated USD spend in `/usage` and Web UI Usage.
- **Mid-Flight Steering, Queue Mode & Warm Process Pool**: Send follow-up text, voice notes, files, or `/steer` while `agy` is working to steer the active turn seamlessly — or switch `/busy queue` to buffer up to 10 follow-up messages for sequential execution.
- **Multi-Project & Per-Project Permission Isolation**: Manage separate workspaces (`/new`, `/open`, `/projects`, `/delete`, `/reset`), each with its own directory path, `conversation_id`, isolated `permission_preset`, token/duration stats, and pinned status banner (`/pin`).
- **Proactive Cron & Heartbeat Scheduler (`/schedule`, `/heartbeat`)**: Schedule recurring interval (`30m`, `6h`) or 5-field cron tasks and quiet workspace heartbeats (`HEARTBEAT_OK` suppression) backed by persistent `0600` job stores (`runtime/schedules.json`).
- **Project Control Plane, Local Bus (`agy-bus`) & System Digest (`/board`, `/digest`)**: Tracks all registered projects in an isolated-by-default SQLite store (`runtime/control_plane.db`), exposes a zero-port `0600` Unix domain socket (`runtime/bus.sock`) with a pure-stdlib `agy-bus` CLI (`ping`, `host`, `service`, `whoami`, `status`, `heartbeat`, `notify`, `schedule`, `ask`, `dispatch`, `wait`, `jobs`) so projects can report heartbeats, register web ports, send notifications, manage schedules, and collaborate directly across active sessions, exports a mobile HTML Control Board (`/board`), installs `.agents/rules/agy-bus.md` rules, and generates zero-token system digests (`/digest`).
- **Dynamic Model, Effort & Native Restart Controls**: Auto-discovers available models from `agy models` via `/model`, adjusts reasoning depth via `/effort` (`low` / `medium` / `high`), and cleanly restarts the gateway via `/restart` or Web UI Settings.
- **Voice Interaction (Offline STT + Bilingual TTS)**: Transcribes Telegram voice messages offline via `faster-whisper` and generates spoken audio summaries (`[AGY_VOICE]`) with on-demand playback buttons or auto-send (`/voice`).
- **One-Tap Setup & Hardened Access Control**: Interactive `./setup.sh` wizard with live token verification and automatic Chat ID detection, **deny-by-default** authorization with **DM pairing** (`gateway.pairing`), bot-token log redaction, crash watchdog (`watchdog.sh`), and macOS LaunchAgent autostart.
- **Cross-Project Session-to-Session Mesh (`agy-bus ask/dispatch/wait` & `AGY_IPC`)**: Unified in `GatewayCore` across Telegram, Web UI, and `agy-bus` CLI. Dispatches requests directly into target projects' active sessions (or optional `mode="ephemeral"` workers) with Request-Reply semantics (no ping-pong replies), parallel async fan-out, cycle detection, `IPC_MAX_HOPS`, per-trace/pair/hourly rate limits, busy queueing, pinned Telegram progress cards, Web UI `📨 From <project> (IPC)` badges, and structured logs (`runtime/ipc.log`, `runtime/traces.jsonl`).
- **Automated Test Suite**: **299 tests** across 25 test modules covering unit logic, dual-mode `bot`/`project` workspaces & `agy-bus rename`, shared `GatewayCore` & `EventBus` multi-channel sync, per-turn token delta tracking & cache-aware Gemini API billing, Gemini API Key fallback & auto-switch-back (with live `agy models` discovery), size-based storage maintenance, server-side `live_turn` state tracking & deferred restarts, SQLite Control Plane, Unix socket bus & `agy-bus` CLI, HTML Control Board & zero-token digest, Parallel Web UI & Playwright mobile E2E checks, scheduler cron/heartbeats (`--mode session|ephemeral`), Telegram API resilience, protocol extraction, onboarding setup, DM pairing, and live `agy` CLI smoke testing (see [ROADMAP.md](ROADMAP.md)).

---

## ⚠️ Limitations & Security Notice

> [!WARNING]
> **Please read carefully before deploying on a personal or production machine:**
>
> 1. **Platform Testing Scope (macOS Tested Only):**
>    `agy-telegram` has only been tested on **macOS** (Apple Silicon). It should also work on **Linux** or inside a **Virtual Machine / Container** (note: macOS-specific features like `launchd` autostart and `say` offline TTS fallback are skipped on Linux, while Edge-TTS works cross-platform), though non-macOS environments have not been formally tested.
> 2. **Tool & Shell Execution Permissions (`AGY_PERMISSION_PRESET` / `/permissions`):**
>    By default (`AGY_PERMISSION_PRESET=auto`), `agy-telegram` launches `agy` with `--mode auto` (native OS terminal sandbox on macOS/Linux; workspace edits and safe reversible commands auto-approved while high-risk unsandboxed commands are blocked). You can switch anytime via `/permissions` (or `/perm`) to **`accept-edits`**, **`plan`** (read-only analysis), or **`turbo`** (`--dangerously-skip-permissions`).
>    - **Strongly Recommended:** Keep `auto` (default) or run `agy-telegram` inside an **isolated container (Docker) or Virtual Machine (VM)** if you switch to unrestricted `turbo` mode.
>    - Always keep `ALLOW_ALL_CHATS=false` and configure `ALLOWED_CHAT_IDS` + DM pairing so unauthorized Telegram users cannot reach your bot.

---

## Disclaimer

- **Terms Compliance & Personal Single-User Use:** `agy-telegram` invokes the official, unmodified local `agy` CLI binary in headless mode and does **not** extract, scrape, or proxy Google OAuth tokens. Users are responsible for complying with Google Antigravity's Terms of Service—keep `ALLOW_ALL_CHATS=false` with `ALLOWED_CHAT_IDS` restricted strictly to **your own personal Telegram account**, and do not use this gateway for multi-user sharing, quota harvesting, or commercial redistribution.
- **Use at Your Own Risk:** This software is provided *"AS IS"*, without warranty of any kind. Because `agy-telegram` enables autonomous AI execution with local tool and shell permissions (sandboxed `--mode auto` by default, and optionally unrestricted `--dangerously-skip-permissions` in `turbo` mode), **you are solely responsible** for any commands executed, files modified or deleted, system changes, API/model quota usage, or unintended behavior resulting from running this tool. The author and contributors assume no liability for any damages or data loss.
- **No Official Affiliation:** `agy-telegram` is an independent open-source project and is not affiliated with, endorsed by, or officially connected to Google, Antigravity, or Telegram.

---

## Prerequisites

Before cloning and running `agy-telegram`, make sure you have:
- **Antigravity CLI (`agy`)** installed and authenticated on your machine (verify with `agy --version` and `agy models`).
- **Python 3.10+** (or **Miniconda / Anaconda**).
- **Telegram** account (mobile or desktop).
- *Optional:* `ffmpeg` installed if you want macOS offline TTS audio fallback (`brew install ffmpeg`).

---

## Environment Setup

First, clone the repository:

```bash
git clone https://github.com/Jim2014/agy-telegram.git
cd agy-telegram
```

### Quick Start (Recommended): One-Command Interactive Setup (`./setup.sh`)

Run the interactive onboarding wizard to create the Python environment (Conda `agy-telegram` or `venv`), verify your Telegram bot token via `getMe`, auto-detect your Telegram `chat_id` when you send `/start`, write `.env` with `0600` permissions, and validate the setup:

```bash
./setup.sh
```

*(Pass `./setup.sh --venv` to force Python `venv` instead of Conda, or `./setup.sh --check` to validate an existing config.)*

---

### Manual Option A: Conda Environment (Recommended, env: `agy-telegram`)

An `environment.yml` (Python 3.10) is provided:

```bash
# 1. Create and activate the conda environment
conda env create -f environment.yml
conda activate agy-telegram

# 2. Verify or update Python dependencies (if needed)
pip install -r requirements.txt
```

### Option B: Python `venv`

```bash
# 1. Create virtual environment
python3 -m venv venv

# 2. Install dependencies
./venv/bin/pip install -r requirements.txt
```

---

## Runtime Isolation (`runtime/`)

To keep the repository clean and prevent runtime data from entering Git history:

```text
agy-telegram/
├── runtime/              # Runtime dynamic data directory (gitignored)
│   ├── bus.sock          # Local 0600 Unix domain socket for agy-bus CLI
│   ├── control_plane.db  # SQLite Control Plane store (projects, runs, events; 0600)
│   ├── errors.log        # Dedicated WARNING/ERROR rotating logs (5 MB x 3, 0600)
│   ├── gateway.log       # Main gateway rotating logs (10 MB x 3, 0600)
│   ├── gateway.pid       # Gateway process PID file
│   ├── ipc.log           # Cross-project IPC audit log (auto-rotated)
│   ├── schedules.json    # Persistent cron & heartbeat tasks (0600)
│   ├── traces.jsonl      # Structured OpenTelemetry-style turn, IPC & scheduled spans
│   ├── watchdog.log      # Watchdog logs
│   ├── watchdog.pid      # Watchdog PID file
│   └── sessions.json     # Persistent chat, project & stats store
├── gateway/              # Core Python gateway modules
├── tests/                # Unit, integration & smoke tests
├── setup.sh              # Interactive first-time setup & Telegram onboarding wizard
├── restart.sh            # Service, watchdog & autostart control script
├── watchdog.sh           # Watchdog auto-restart supervisor script
├── environment.yml       # Conda environment specification
└── README.md
```

- The `runtime/` directory is created automatically on startup.
- Legacy root-level `sessions.json` files are migrated automatically if present.

---

## Configuration Guide (`.env`)

### Step 1: Obtain a Telegram Bot Token

1. Open Telegram and search for the official [@BotFather](https://t.me/BotFather) account.
2. Send `/newbot` and follow the prompts to choose a display name and username (e.g. `my_agy_bot`).
3. Copy the generated API token (format: `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`).

### Step 2: Find Your Telegram Chat ID (Security Whitelist)

> [!NOTE]
> `agy-telegram` enforces **deny-by-default + DM pairing** (`ALLOW_ALL_CHATS=false`, `DM_PAIRING_ENABLED=true`). If `ALLOWED_CHAT_IDS` is empty, unknown senders are denied and receive a pairing code you can approve from the terminal (`python -m gateway.pairing approve <CODE>`). Setting your own Chat ID in `ALLOWED_CHAT_IDS` also enables one-tap `[ ✅ Approve ]` / `[ ❌ Reject ]` notifications in Telegram.

1. Search for [@userinfobot](https://t.me/userinfobot) on Telegram and press **Start**.
2. Copy your numeric **Id** (for example, `123456789`).

### Step 3: Configure `.env`

Create `.env` from the template:

```bash
cp .env.example .env
```

Edit `.env` and fill in at least `BOT_TOKEN` and `ALLOWED_CHAT_IDS`:

```ini
# Required: Bot token from @BotFather
BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz

# Comma-separated Telegram Chat IDs allowed to access the bot (deny-by-default if empty).
ALLOWED_CHAT_IDS=
ALLOW_ALL_CHATS=false
DM_PAIRING_ENABLED=true

# agy CLI binary path (defaults to ~/.local/bin/agy or agy in PATH)
AGY_BIN_PATH=~/.local/bin/agy

# Default working directory (--add-dir). Leave empty to use the repository root.
AGY_WORKING_DIR=

# Default model, reasoning effort, and permission preset (auto | accept-edits | plan | turbo)
DEFAULT_MODEL=gemini-3.8-flash
DEFAULT_EFFORT=high
AGY_PERMISSION_PRESET=auto

# Cross-project session-to-session IPC guardrails & structured JSONL trace spans
IPC_MAX_HOPS=3
IPC_MAX_CALLS_PER_TRACE=12
IPC_PAIR_LIMIT_PER_10MIN=4
IPC_PAIR_WINDOW_SECONDS=600
IPC_GLOBAL_LIMIT_PER_HOUR=30
IPC_BUSY_WAIT_SECONDS=120
IPC_TIMEOUT_SECONDS=300
TRACES_FILE=runtime/traces.jsonl

# Busy-input policy (steer | queue) and proactive scheduler settings
BUSY_MODE=steer
SCHEDULER_ENABLED=true
SCHEDULES_FILE=runtime/schedules.json

# Project Control Plane & Local Unix Socket Bus
CONTROL_PLANE_DB=runtime/control_plane.db
BUS_ENABLED=true
BUS_SOCKET_PATH=runtime/bus.sock
BUS_MIN_SCHEDULE_INTERVAL=300
BUS_MAX_SCHEDULES_PER_PROJECT=5
BUS_RATE_LIMIT_PER_HOUR=20

# Streaming edit throttle interval in seconds (default: 1.0)
STREAM_THROTTLE_SECONDS=1.0

# Size-based storage maintenance (Settings -> Storage & Maintenance; set 0 to disable a rule)
AUTO_MAINTENANCE_ENABLED=true
AGY_COMPACT_MAX_MB=20
AGY_COMPACT_IDLE_SECONDS=1800
DB_MESSAGES_MAX_PER_PROJECT=500
RUNTIME_CACHE_MAX_MB=100

# Optional dedicated root directory for autonomous bots (default: ~/agy-bots)
# BOTS_ROOT_DIR=~/agy-bots

# Subprocess timeout in seconds (default: 300)
AGY_TIMEOUT_SECONDS=300

# Default HTML attachment mode (auto | explicit | off)
HTML_MODE=auto

# Optional external static file URL prefix (Telegram exports standalone HTML files by default)

# Optional Parallel Mobile Web UI (enable for LAN/Tailscale browser cockpit)
WEB_UI_ENABLED=true
WEB_UI_PORT=8765
WEB_UI_BIND=0.0.0.0              # '127.0.0.1', '0.0.0.0', or 'tailscale'
# WEB_UI_PUBLIC_HOST=tailscale     # Empty for local LAN IP, 'tailscale', or explicit host
WEB_UI_TOKEN_FILE=runtime/web_ui_token.txt
TELEGRAM_SYNC_WEB_TURNS=summary    # summary | link_only | full | off

# Optional Gemini API Key Fallback (or configure dynamically in Web UI Settings / /apikey)
# GEMINI_API_KEY=
# GEMINI_FALLBACK_ENABLED=false
# GEMINI_FALLBACK_MODEL=gemini-4-hydrogen-medium
# GEMINI_FALLBACK_FILE=runtime/gemini_fallback.json

# Logging level (INFO / DEBUG) and runtime file paths
LOG_LEVEL=INFO
LOG_FILE=runtime/gateway.log
ERROR_LOG_FILE=runtime/errors.log
SESSIONS_FILE=runtime/sessions.json
```

---

## Starting and Managing the Service

### 1. Validate Configuration

```bash
conda run -n agy-telegram python main.py --check-config
# Or via helper script:
./restart.sh --check
```

### 2. Run `agy` CLI Smoke Test

Verify that the local `agy` CLI runs properly and emits `stream-json` events:

```bash
conda run -n agy-telegram python main.py --smoke-test
```

### 3. Start & Manage the Gateway

For a first-time test in the **foreground** (so you can watch live logs directly in your terminal):

```bash
conda run -n agy-telegram python main.py
# Or with venv:
./venv/bin/python main.py
```

Or use `restart.sh` to start and manage the gateway in the **background** (and macOS LaunchAgent autostart):

```bash
# Start or restart the gateway in background
./restart.sh

# Check gateway, launchd, and watchdog status
./restart.sh status

# (macOS only) Enable boot/login autostart via LaunchAgent
./restart.sh autostart

# (macOS only) Disable macOS autostart
./restart.sh autostart-disable

# Start crash auto-recovery watchdog supervisor (Linux / macOS)
./restart.sh watch

# Stop gateway (and watchdog if running)
./restart.sh stop

# Stop only the watchdog
./restart.sh stop-watch
```

Logs are written to `runtime/gateway.log`, `runtime/errors.log` (warnings/errors only), and `runtime/watchdog.log`:

```bash
tail -f -n 50 runtime/gateway.log
tail -f -n 50 runtime/errors.log
tail -f -n 50 runtime/watchdog.log
```

### 4. First Chat in Telegram & Mobile Web UI

1. Open the bot link provided by `@BotFather` (`https://t.me/<your_bot_username>`) in Telegram and tap **Start** (or send `/help`).
2. You should see the interactive **agy-telegram Command Center** with quick-action buttons.
3. **Open the Mobile Web UI (if `WEB_UI_ENABLED=true`)**: Send `/web` in Telegram to get direct clickable **LAN** and **Tailscale** links (plus links to any registered project web apps), or open `http://<LAN-or-Tailscale-IP>:8765` in your mobile browser and unlock using the token in `runtime/web_ui_token.txt` (printed on startup).
4. Send any prompt directly in either the Web UI or Telegram (for example: `Summarize this repository`) — on first message, a `default` project is created at `AGY_WORKING_DIR`.
5. Useful first-time setup commands & controls:
   - `/new myapp /path/to/your/project` (or `+ New Project` in Web UI) — create and switch to another project workspace
   - `/model` & `/effort` (or Web UI `⚙️ Settings`) — select models and reasoning depth (`low`, `medium`, `high`)
   - `/apikey` (or Web UI `⚙️ Settings`) — configure Gemini API Key fallback and auto-switch-back
   - `/web [lan|tailscale]` — switch active host mode and get mobile links to Web UI & running sub-apps
   - `/voice` & `/html` — configure spoken voice notes and automatic HTML report attachments

---

## Telegram Commands & Interactive UI

### Adaptive Slash Menu & Interactive Controls

- **Adaptive Pure-LRU Command Menu**: All slash commands are registered in the Telegram `/` menu. `/help` stays pinned at position 0, while the most recently used commands automatically float to the top per chat.
- **Pinned Workspace Status Banner (`/pin`)**: Keeps a live pinned status banner at the top of the chat displaying active project, workspace path, model, token totals, uptime, and quick-action buttons (`[ 📊 Status ]`, `[ 📁 Projects ]`, `[ 🪙 Quota ]`, `[ 📖 Help ]`).
- **Interactive Decision & Action Buttons (`[AGY_ACTIONS]`)**: Renders one-tap inline buttons under responses when `ask_question` or `[AGY_ACTIONS]` blocks are returned.
- **Expandable Tool Progress (`<blockquote expandable>`)**: Keeps long tool logs compact on mobile while letting you expand details in place.
- **Instant Emoji Reactions**: Reacts with `👀` on receipt, `⚡` during tool execution, `✅` on completion, and `⚠️` on errors.
- **`/usage` Quota Dashboard**: Queries Google Antigravity weekly and 5-hour quota limits, reset timers, and AI credits with progress bars, plus a dedicated **Gemini API Key Fallback & Usage** section (turns, input/output/thinking tokens, and estimated USD spend).
- **`/apikey` Gemini API Key Fallback**: Configure and toggle automatic Gemini API Key fallback (`agy --settings '{"modelProvider":"gemini"}'`), select the fallback model, and let the background quota monitor automatically switch back to your AGY subscription once the 5-hour or weekly quota resets.
- **`/skills` Overview**: Lists active built-in and plugin skills in the workspace.
- **`/artifacts` Manager**: Lists generated HTML reports, diffs, and `scratch/` scripts with one-tap download buttons.
- **`/projects` Switcher**: Interactive project buttons with `[ 🔄 Refresh ]` support.
- **`/effort` Controls**: Instant `[ 🟢 Low ]`, `[ 🟡 Medium ]`, `[ 🔴 High ]` toggles.
- **`/permissions` (`/perm`) Presets**: Switch between native OS-sandboxed `Auto`, `Accept Edits`, read-only `Plan`, and unrestricted `Turbo`.
- **`/model` Selector**: Auto-discovers available models from `agy models` (with caching and `[ 🔄 Refresh ]`) for instant switching.

### Supported Commands & Inputs

| Command / Input | Description | Example |
| :--- | :--- | :--- |
| **Plain text message** | Starts a new turn when idle; **automatically steers** the active session when busy | `List files in this repository` |
| **🎙️ Voice / Audio message** | Downloaded locally and transcribed offline via `faster-whisper`; steers automatically if busy | 🎙️ Send a voice note |
| **📎 File / Photo / Video attachment** | Saved to `runtime/documents/` (documents, photos, videos, animations, video notes ≤ 20 MB) and passed with metadata to `agy`; supports mid-flight steering | 📎 Upload code, docs, images, or screen recordings |
| `/voice [mode]` | Configure TTS mode: `disable`, `autogen` (on-demand button), or `autoplay` | `/voice` or `/voice autoplay` |
| `/html [mode]` | Configure HTML attachment mode: `auto` (long replies & diffs), `explicit` (`[AGY_FILE]` only), or `off` | `/html` or `/html explicit` |
| `/pin` or `/banner` | Refresh and pin the live workspace status banner at the top of the chat | `/pin` |
| `/help` | Show interactive command center dashboard | `/help` |
| `/usage` or `/quota` | Zero-token real-time query of Antigravity quota limits, reset timers & API Key usage | `/usage` |
| `/apikey` or `/fallback` | Configure Gemini API Key fallback, enable/disable toggle, and fallback model | `/apikey` |
| `/skills` or `/plugins` | List registered agent skills and plugins | `/skills` |
| `/artifacts [index]` | Browse or download generated HTML reports and scratch artifacts | `/artifacts` or `/artifacts 1` |
| `/status` | Show active project, session stats (turns, tokens, thinking tokens, uptime, duration), and system status | `/status` |
| `/projects` | List all configured projects and switch workspaces | `/projects` |
| `/open <name>` | Switch to an existing project and restore its conversation state and stats | `/open myapp` |
| `/new [--init] <name> <path>` | Create a new project (optionally install `.agents/rules/agy-bus.md` via `--init`) and set it active | `/new --init myapp /path/to/myapp` |
| `/model <name>` | Switch active model (or `/model refresh` to reload from `agy models`) | `/model gemini-3.8-flash` |
| `/effort <level>` | Set reasoning effort (`low`, `medium`, `high`) | `/effort high` |
| `/permissions [preset]` | Switch permission preset (`auto`, `accept-edits`, `plan`, `turbo`); alias `/perm` | `/permissions auto` |
| `/dir` or `/ls [path]` | Scan workspace directory and generate an interactive HTML file tree | `/dir` or `/ls tests` |
| `/file [-h] <path>` | Send a workspace file; use `-h` to render code, Markdown, diffs, or CSVs as standalone HTML | `/file -h bot.py` |
| `/export` | Export current session state or latest output as a standalone HTML report | `/export` |
| `/steer <instruction>` | Explicitly inject steering guidance into the running `agy` turn | `/steer Use async/await` |
| `/busy [mode\|clear]` | Configure busy-input policy (`steer` vs `queue`) or clear queued prompts | `/busy queue` |
| `/schedule` or `/cron` | Create, list, pause, resume, run, or delete recurring background tasks | `/schedule add 30m \| Check tests` |
| `/heartbeat <spec> \| <prompt>` | Create a quiet workspace health check (`HEARTBEAT_OK` suppresses alert notifications) | `/heartbeat 15m \| Check disk` |
| `/board [subcommand]` | View Control Board & export HTML dashboard, pause/resume/stop projects, set roles, or install `agy-bus` rules (`init`) | `/board` or `/board pause news` |
| `/digest [hours\|schedule\|off]` | Generate a zero-token System Digest or schedule recurring system reports | `/digest` or `/digest schedule 0 9 * * *` |
| `/web [lan\|tailscale]` | Get clickable LAN & Tailscale links to the Web UI and registered project web apps | `/web` or `/web tailscale` |
| `/restart` | Gracefully restart the gateway (defers until active turns finish) | `/restart` |
| `/logs` or `/traces` | Inspect recent `runtime/errors.log` warnings/errors or `runtime/traces.jsonl` spans inline | `/logs` or `/traces 20` |
| `/stop` | Interrupt the active `agy` subprocess and clear any queued prompts | `/stop` |
| `/reset` | Clear `conversation_id` and reset turn/token counters for the active project | `/reset` |
| `/delete <name>` | Remove a project from session configuration | `/delete myapp` |

### Dynamic Multi-Template HTML Rendering (`/file -h`)

When using `/file -h <path>`, the gateway selects a renderer based on file extension and outputs `<filename>.html`:
- **Source Code** (`.py`, `.js`, `.ts`, `.html`, `.css`, `.json`, `.yaml`, `.sql`, `.sh`, `.rs`, `.go`, etc.): Line numbers, syntax highlighting, copy button, and mobile-friendly horizontal scrolling.
- **Markdown** (`.md`, `.markdown`): Styled article layout supporting headings, lists, tables, and code blocks.
- **Diff / Patch** (`.diff`, `.patch`): Unified diff viewer with green/red line highlighting and hunk markers.
- **Tabular Data** (`.csv`, `.tsv`): Responsive table view with sticky headers and row counts.
- **Plain Text / Logs / Configs** (`.txt`, `.log`, `.env*`, `.gitignore`): Monospace console view with line numbers.
- **Binary / Unsupported Files**: Automatically falls back to sending the original raw file.

### Mid-Flight Steering & System Prompt Injection

- **First-Turn Full Prompt + Compact Follow-Up Reminder**: When starting a fresh session (or after `/reset`), the gateway injects the complete output protocol guide once, then prepends only a compact single-line protocol reminder on warm/resumed turns to eliminate 7 KB per-turn token bloat. Supports overrides via `AGY_SYSTEM_PROMPT` or `AGY_SYSTEM_PROMPT_FILE` in `.env`.
- **Mid-Flight Steering**: Sending a regular message, voice note, file, or `/steer <instruction>` while `agy` is running injects guidance via `stream-json` `stdin`, freezes the previous progress message, opens a new progress reply under your steering message, and sends a single consolidated final report upon completion.
- **File-First Standalone HTML Export (`[AGY_FILE]`)**: For long or rich HTML reports, `agy` is instructed to write the `.html` document directly to disk (e.g., `runtime/artifacts/report.html`) and emit ONLY the workspace path inside `[AGY_FILE]` (while masking in-flight HTML tags during live streaming and collapsing auto-exported reports into a concise single-message summary + `.html` attachment):
  ```text
  [AGY_FILE]
  filename: diff_report.html      # Optional (default: report.html)
  title: Code Diff Report         # Optional (default: agy Response)
  ---
  runtime/artifacts/diff_report.html
  [END_AGY_FILE]
  ```

---

## Architecture & Module Overview

Each Python module is single-purpose and supports standalone CLI verification:

- `gateway/config.py` (`python -m gateway.config`): Environment loading, validation, dynamic binary resolution, and system prompt configuration.
- `gateway/setup_helper.py` (`python -m gateway.setup_helper`): Interactive onboarding wizard for `.env` generation, Telegram `getMe` verification, and automatic `chat_id` detection.
- `gateway/pairing.py` (`python -m gateway.pairing list|approve|revoke`): Deny-by-default DM pairing store (`runtime/pairing.json`) and CLI approval tool.
- `gateway/session_manager.py` (`python -m gateway.session_manager`): Multi-project session persistence (`runtime/sessions.json` with `0600` permissions), per-project permission isolation, LRU command stats, and token metrics.
- `gateway/ui_keyboards.py` (`python -m gateway.ui_keyboards`): Inline keyboard builders, dynamic `agy models` discovery, permission preset pickers, and adaptive LRU command menus.
- `gateway/transcriber.py` (`python -m gateway.transcriber`): Offline `faster-whisper` speech-to-text transcription with lazy model caching.
- `gateway/media_handlers.py` (`python -m gateway.media_handlers`): Voice/audio and document/photo/video/animation/video-note download handlers (with 20 MB Bot API size guard) and mid-flight steering routing.
- `gateway/commands.py` (`python -m gateway.commands`): Slash command handlers and inline callback query routing.
- `gateway/dir_tree.py` (`python -m gateway.dir_tree`): Recursive workspace directory scanner and interactive HTML file tree generator.
- `gateway/file_renderers.py` (`python -m gateway.file_renderers`): Multi-format standalone HTML renderers for `/file -h` and media/3D preview cards (`render_media_preview_html`).
- `gateway/lan_media.py`: Network detection (`detect_lan_ip`, `detect_tailscale_ip`, `resolve_gateway_network_info`), MIME mapping (`guess_media_mime_type`), and optional standalone helpers. The legacy `:8766` HTTP media server is no longer started by the gateway; Telegram exports standalone HTML files directly and interactive media browsing uses the Web UI (`:8765`).
- `gateway/message_formatter.py` (`python -m gateway.message_formatter`): Markdown-to-Telegram-HTML conversion, protocol block extractors (`[AGY_FILE]`, `[AGY_ACTIONS]`, `[AGY_VOICE]`), spoken summary distillation, and standalone HTML report generation.
- `gateway/agy_bridge.py` (`python -m gateway.agy_bridge "<prompt>"`): Asynchronous `agy` subprocess manager, `stream-json` bidirectional streaming, keep-alive process pooling, follow-up prompt deduplication, `--settings` injection, and steering injection.
- `gateway/quota_fallback.py` (`python -m gateway.quota_fallback`): Persistent (`0600`) Gemini API Key fallback manager (`runtime/gemini_fallback.json`), O(1) execution override routing (`agy --settings '{"modelProvider":"gemini"}'`), 5-hour/weekly quota exhaustion & reset monitoring, `Force API Key` testing toggle, and per-model token/estimated-USD spend tracking.
- `gateway/maintenance.py` (`python -m gateway.maintenance --status|--dry-run|--run`): Lightweight size-based storage maintenance (configurable in Web UI `Settings -> Storage & Maintenance` and `.env`). Compacts idle `agy` conversations `>= AGY_COMPACT_MAX_MB` (default `20 MB`, releasing idle bridges first), caps UI SQLite `messages` per project at `DB_MESSAGES_MAX_PER_PROJECT` (default `500`), and evicts oldest `runtime/{voice,documents,artifacts}` caches above `RUNTIME_CACHE_MAX_MB` (default `100 MB`).
- `gateway/ipc_router.py` (`python -m gateway.ipc_router`): Cross-project `[AGY_IPC]` message parsing (with optional `mode="session|ephemeral"`), `IPCRateLimiter` (per-trace, unordered pair sliding window, and global hourly caps), Request-Reply envelopes, cycle/max-hop guardrails, and auto-rotated `runtime/ipc.log` + `runtime/traces.jsonl` span logging.
- `gateway/scheduler.py` (`python -m gateway.scheduler --self-test`): Proactive interval/5-field cron & `HEARTBEAT_OK` task scheduler supporting `--mode ephemeral` (default isolated worker) and `--mode session` (wakes the project's active session for coordinator/bot-style self-wakeup) with overlap guards and `0600` persistence (`runtime/schedules.json`).
- `gateway/control_plane.py` (`python -m gateway.control_plane --help`): SQLite Control Plane (`runtime/control_plane.db`, `0600`) tracking project lifecycle (`active`/`paused`/`stopped`), workspace type (`project` vs `bot`), `isolated`/`mesh` modes, live heartbeats, scheduled runs, event logs, canonical shared `messages`, and template-driven `.agents/rules/agy-bus.md` rule installation (rendering `templates/project.md` or `templates/bot.md` and gitignoring `.project/` or `.bot/`).
- `templates/project.md` & `templates/bot.md`: Git-tracked static protocol templates distinguishing passive `project` workspaces (`.project/`) from autonomous `bot` workspaces (`.bot/memory.md`, `.bot/goals.md`, `.bot/heartbeat.md`), synced on demand via Web UI `🧩 Sync Rules` (`POST /api/projects/sync-rules`).
- `gateway/event_bus.py` (`python -m gateway.event_bus`): In-process async pub/sub `EventBus` broadcasting lossless real-time turn, notification, project, and schedule events with bounded subscriber backpressure.
- `gateway/core.py`: Shared `GatewayCore` business layer consolidating `TurnRunner`, detached background turn execution (`start_background_turn`), locking, bridge lifecycle, steering/stopping, protocol extraction, canonical message storage, and project/schedule controls across Telegram and Web UI.
- `gateway/bus_server.py`: Async `0600` Unix domain socket RPC server (`runtime/bus.sock`) enforcing project isolation, rate limits, and self-scheduling guardrails.
- `gateway/bus_cli.py` & `./agy-bus`: Pure-stdlib CLI (`ping`, `host`, `service`, `whoami`, `status`, `heartbeat`, `notify`, `schedule`, `ask`, `dispatch`, `wait`, `jobs`) symlinked to `~/.local/bin/agy-bus`; `ask` sends synchronous request-reply into another project's active session, `dispatch` + `wait` run parallel async fan-out jobs, `jobs` inspects status and rate-limit counters, `host` queries the gateway's active `lan`/`tailscale` mode and reachable IP, and `service` registers a project's local web port/path/description.
- `gateway/service_registry.py`: Standalone project web service port discovery (`.agy-service.json`, `restart.sh`, `.env`), live TCP port probing, and LAN/Tailscale URL builder powering the Web UI header app icon and `/web` multi-app directory.
- `gateway/board_renderer.py`: Mobile-first standalone HTML Control Board generator (with 1-tap copy commands) and zero-token System Digest formatter.
- `gateway/web_ui.py` & `gateway/web_ui_template.py`: Opt-in (`WEB_UI_ENABLED=true`) parallel `aiohttp` + SSE mobile Web Cockpit sharing `ControlPlaneDB`, `TaskScheduler`, `SessionManager`, `AgyBridge`, and `runtime/artifacts/` with Telegram — featuring detached server-side turn execution, `EventSource` auto-reconnect, `visibilitychange` foreground sync, persistent `0600` token / `HttpOnly` cookie auth, and LAN/Tailscale access.
- `gateway/fs_browser.py`: Standalone directory browser and search module (`/api/fs/dirs`, `/api/settings/project-roots`) supporting workspace root presets, root-scoped traversal, and macOS Spotlight (`mdfind`) / walk fallback directory-name search.
- `gateway/voice_tts.py` (`python -m gateway.voice_tts`): Dynamic bilingual TTS synthesis (`edge-tts` + offline fallback) and OGG Opus conversion.
- `gateway/telegram_client.py` (`python -m gateway.telegram_client`): Async Telegram Bot API client with retries, HTML fallback, multipart uploads, and polling error propagation for backoff.
- `gateway/bot.py`: Core orchestrator with per-chat locking, 409 conflict backoff, streaming progress updates, steering rotation, and exports.
- `main.py` (`python main.py`): CLI entry point supporting `--check-config` and `--smoke-test`.

### Design Documents

- [docs/cross_project_mesh_design.md](docs/cross_project_mesh_design.md): Cross-project decentralized `AGY_IPC` protocol and Telegram pinned expandable card architecture.
- [docs/multi_channel_core_architecture.md](docs/multi_channel_core_architecture.md): Three-layer decoupled core architecture (`GatewayCore`, SQLite `messages`, lossless `EventBus`, and thin Web UI / Telegram adapters).
- [ROADMAP.md](ROADMAP.md): Project milestones and feature roadmap.

---

## Testing & Verification

Run the full automated test suite (also enforced on every push and pull request via [GitHub Actions CI](.github/workflows/test.yml)):

```bash
conda run -n agy-telegram pytest -v
# Or with venv:
./venv/bin/pytest -v
```

Test coverage (**276 tests** across 25 test modules):
- `tests/test_quota_fallback.py`: Gemini API Key fallback dual-condition gating, `0600` persistence, quota exhaustion/reset auto-switch-back, `Force API Key` toggle, `💎` vs `🔑 API` reply footer icons, and per-model token/USD cost estimation.
- `tests/test_config.py`: Configuration loading, token validation, deny-by-default chat whitelist, default runtime paths, busy/scheduler/LAN media config, and system prompt overrides.
- `tests/test_pairing.py`: DM pairing code lifecycle, expiration, atomic `0600` persistence, revocation, and CLI commands.
- `tests/test_setup_helper.py`: Telegram `getMe` verification, `getUpdates` Chat ID auto-detection, `.env` rendering/permissions (`0600`), and interactive onboarding flow.
- `tests/test_session_manager.py`: Session CRUD, persistence, legacy migration, token/duration stats, and LRU command tracking.
- `tests/test_ui_keyboards.py`: Project switchers, dynamic `agy models` parsing and fallback discovery, effort and permission keyboards, and adaptive LRU menus.
- `tests/test_message_formatter.py`: HTML escaping, Markdown-to-HTML conversion, protocol extraction (`[AGY_FILE]`, `[AGY_ACTIONS]`, `[AGY_VOICE]`), spoken summary distillation, and mobile-responsive HTML exports.
- `tests/test_dir_tree.py`: Directory tree scanning and interactive HTML navigator generation.
- `tests/test_file_renderers.py`: Syntax highlighting, Markdown, diff/patch, CSV table rendering, binary fallback, and mobile media/3D preview cards.
- `tests/test_lan_media.py`: Token-scoped same-LAN HTTP server, `206 Partial Content` Range streaming, LRU eviction, restart token persistence, `?download=1` / `OPTIONS` headers, Tailscale `public_host` auto-detection & `{tailscale_ip}` placeholder, external URL building, and MIME mapping.
- `tests/test_agy_bridge.py`: Command construction, `stream-json` parsing, keep-alive process pooling, `steer()`, and project switching.
- `tests/test_telegram_client.py`: API calls, HTML fallback, multipart uploads, voice downloads, and emoji reactions.
- `tests/test_bot.py`: Slash command routing, unauthorized chat blocking, streaming pipeline, mid-flight steering rotation, voice/document handlers, TTS auto-send, and network error resilience.
- `tests/test_ipc_router.py`: `[AGY_IPC]` parsing, cycle & `max_hops` guardrails, envelope generation, pinned card formatting, and JSONL trace logging.
- `tests/test_scheduler.py`: Interval and 5-field cron parsing, `HEARTBEAT_OK` quiet suppression, `0600` persistence, overlap protection, and async dispatch.
- `tests/test_control_plane.py`: SQLite Control Plane registration, cwd matching, session sync preservation, event/run aggregation, and `.agents/rules/agy-bus.md` installation.
- `tests/test_bus_server_and_cli.py`: Local `0600` Unix socket RPC roundtrips, pure-stdlib `agy-bus` CLI execution, rate limits, cross-project schedule isolation, and minimum-interval guardrails.
- `tests/test_board_and_digest.py`: XSS-safe HTML Control Board generation, `/new --init`, `/board pause|stop|role`, and zero-token `/digest` scheduling/execution.
- `tests/test_fs_browser.py`: Directory browser/search (`list_directories`, `search_directories_in_root`, `search_directories_global` Spotlight + walk fallback, CLI entrypoint) and Web UI `/api/settings/project-roots`, `/api/fs/dirs`, and `create_dir` integration tests.
- `tests/test_service_registry.py`: Service port discovery, TCP probing, `agy-bus service` registration, Web UI `/api/projects/{name}/service`, and `/web` multi-app LAN/Tailscale link tests.
- `tests/test_web_ui.py`: Parallel Web UI cookie/token auth, REST project & schedule controls, silent session settings/usage/reset & project CRUD, workspace file browser/viewer & `.env`/traversal containment, on-demand MP3 voice caching, composer upload sanitization/size limit/auth/Telegram-document isolation \& attachment prompt building, shared SSE chat streaming, mid-turn client disconnect resilience & Telegram sync, Web-UI-only Privacy Mode (`link_only`) toggling/persistence, safe `/reports/` serving, and Telegram deep-link generation.
- `tests/test_web_ui_e2e_playwright.py`: Real headless Chrome/Chromium mobile-viewport (`390x844`) Playwright E2E test verifying auth unlock, compact single-header bar with `☰` navigation drawer, silent session controls, `📁 Files` browsing, `🔊 Listen` inline audio playback, `📎` composer upload chip staging \& send, `🧩 Skills` panel filtering \& artifact viewing, 3-mode Telegram sync selector, optimistic user bubbles, capped 5–6 line live tool streaming, mid-turn reload zero-gap recovery (`#active-turn-bubble`), collapsed historical `<details>` tools, rich Markdown DOM, reload persistence, and zero horizontal overflow or console/page errors across all views (gracefully skipped when no browser executable is present in minimal CI).
- `tests/test_core_and_event_bus.py`: Canonical SQLite `messages` CRUD & legacy migration, `EventBus` backpressure/shutdown, shared `GatewayCore` turn streaming, `live_turn` snapshot tracking & deferred-restart trigger, global `/api/events` SSE sync, and `TELEGRAM_SYNC_WEB_TURNS` policies (`summary` / `link_only` / `full` / `off`).
- `tests/test_transcriber.py`: `faster-whisper` singleton caching and async audio transcription.
- `tests/test_voice_tts.py`: Bilingual TTS synthesis and OGG Opus output.
- `tests/test_restart_script.py`: `restart.sh` `--help`, `--status` alias, and unknown-flag rejection checks.
- `tests/test_smoke_agy.py`: Live `agy` CLI smoke test.

---

## Contributing

Contributions are welcome! Feel free to open an Issue or submit a Pull Request:

1. Fork the repository and create a feature or fix branch.
2. Keep all source code, comments, docstrings, UI strings, and documentation in **English**.
3. Run the full test suite (`conda run -n agy-telegram pytest -v`) and ensure all tests pass.
4. Never commit `.env`, `runtime/`, credentials, or personal paths.

---

## License

Released under the [MIT License](LICENSE).
