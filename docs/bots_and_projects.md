# Dual-Mode Architecture: Autonomous Bots & Project Workspaces

Most AI agent tools force you to choose between two extremes:

1. **A passive coding assistant** that sits silently inside a single repository until you type a prompt.
2. **A heavy, opaque "bot platform"** that wraps your tools inside a bloated outer LLM loop, burning extra tokens, hiding state in a proprietary database, and losing direct control of your real repositories.

**`agy-telegram` breaks that tradeoff.** Built directly on top of the zero-proxy Google Antigravity CLI (`agy`), it introduces **Dual-Mode Workspaces** — keeping **Project Workspaces** lean and focused while unlocking **always-on Autonomous Bots** using nothing more than transparent Markdown rules, gitignored runtime state, self-waking session heartbeats, and a loop-safe local IPC mesh (`agy-bus`).

---

## The Core Philosophy: Why Separate `Bot` and `Project`?

A single software product often spans multiple repositories, services, scheduled jobs, and operational chores. Meanwhile, humans don't work inside one giant context window — we open focused workspaces for coding, and we think separately about coordination, monitoring, and long-term goals.

`agy-telegram` mirrors that exact mental model:

| Dimension | 📁 Project Workspace (`project`) | 🤖 Autonomous Bot (`bot`) |
| :--- | :--- | :--- |
| **Role** | Human-directed code repository or product | Proactive coordinator, maintainer, or assistant |
| **Primary Focus** | Writing, testing, debugging, and shipping code | Goals, monitoring, planning, triage, and delegation |
| **Managed Directory** | Any directory on your machine (folder browser) | Dedicated managed root (`BOTS_ROOT_DIR`, default `~/agy-bots`) |
| **Rule Template** | `templates/project.md` (committed in Git) | `templates/bot.md` (committed in Git) |
| **Runtime State** | `.project/` (auto-gitignored) | `.bot/` (`memory.md`, `goals.md`, `heartbeat.md` — auto-gitignored) |
| **First-Run Experience** | Ready immediately inside your existing codebase | Guided onboarding: asks role, goals, wake-up cadence, boundaries |
| **Scheduling Style** | Usually ephemeral checks or build/digest scripts | **Self-waking `--mode session` heartbeats** that retain memory |
| **Collaboration** | Executes focused engineering tasks requested by you or a Bot | Orchestrates multiple Projects via `agy-bus ask` / `dispatch` |

> **Open-Workspace Principle:** Projects are not hard-locked to a single Bot in metadata. A Bot acts like a tech lead or project manager that can collaborate across *any* registered Project via `agy-bus`, while each Project keeps its own clean context window, permissions, and git history.

---

## The Minimal Base Layer: What `agy-telegram` Actually Provides

`agy-telegram` deliberately stays **lean and unopinionated** — it does **not** become a bloated bot framework. Instead, it gives you two ultra-simple building blocks on top of `agy`:

1. **Type Injection at Creation Time (`bot` vs. `project`):** When you create a workspace, `agy-telegram` simply injects the matching rule template (`templates/bot.md` or `templates/project.md`) and sets up its gitignored runtime directory (`.bot/` or `.project/`). Everything about how the Bot thinks and evolves lives transparently in those files.
2. **`agy-bus` Core Primitives (Zero Extra LLM Overhead):** A lightweight Unix socket CLI (`agy-bus`) exposes two foundational capabilities that any Bot (or script) can call directly:
   - **Scheduling (`agy-bus schedule`)** — Lets a Bot register and manage its own recurring wake-ups (`--mode session` to keep memory, or `ephemeral` for stateless checks).
   - **Telegram Notifications (`agy-bus notify`)** — Gives a Bot a direct push channel (`silent` / `normal` / `alert`) to notify you on Telegram when something genuinely needs your attention (while staying quiet with `HEARTBEAT_OK` when everything is fine).

On top of those two primitives, `agy-bus` also enables cross-project delegation (`ask`, `dispatch`, `wait`), live renaming (`rename`), and local service/host discovery (`service`, `host`).

---

## How a Plain `agy` Workspace Becomes an Autonomous Bot

There is **no hidden outer agent loop** and **no extra proxy LLM call**. Every Bot is powered by four lightweight, transparent primitives:

### 1. Behavior Injection via Static Rules (`templates/bot.md`)
When you create a Bot (or click **🧩 Sync Rules** on the Board), `agy-telegram` installs a rules file telling the `agy` session its role, its exact `agy-bus` command, its safety boundaries, and how to maintain its own state.

- **Static rules (`templates/bot.md`, `templates/project.md`)** live in Git and can be safely refreshed anytime with **Sync Rules** without touching your personal notes.
- **Dynamic state (`.bot/` and `.project/`)** is created once, automatically added to `.gitignore`, and **never overwritten** by the gateway.

### 2. File-Based Memory, Goals & Heartbeat SOP (`.bot/`)
Instead of trapping memory inside a black-box vector store, every Bot keeps three concise, human-readable Markdown files right inside its own workspace:

- **`.bot/memory.md`** — Durable facts, user preferences, architectural decisions, and lessons learned.
- **`.bot/goals.md`** — Active objectives, milestones, and open follow-ups.
- **`.bot/heartbeat.md`** — A wake-up checklist (SOP), *not* a noisy log. It defines what to inspect whenever the Bot wakes up; if everything looks healthy, the Bot stays quiet with `HEARTBEAT_OK`.

### 3. Self-Waking Heartbeats (`--mode session`)
Traditional cron jobs spin up a stateless script that forgets everything five seconds later. With `--mode session`, a Bot can schedule its **own recurring wake-ups directly back into its persistent `agy` session**:

```bash
agy-bus schedule add \
  --every 30m \
  --kind heartbeat \
  --mode session \
  --prompt "Read .bot/heartbeat.md and .bot/goals.md. Execute due checks; if nothing needs attention, reply HEARTBEAT_OK."
```

Each wake-up carries the Bot's full context, memory, and ongoing goals — turning a CLI session into an always-on teammate.

### 4. Cross-Project Delegation (`agy-bus`)
When a Bot needs code changed in another repository, it doesn't pollute its own context window with that repo's internals. It delegates directly into that Project's own session:

```bash
# Synchronous request-reply to a Project's active session
agy-bus ask --to learner "Summarize the latest test failures"

# Parallel fan-out across multiple Projects
agy-bus dispatch --to news "Verify start.sh and stop.sh work cleanly"
agy-bus dispatch --to admin "Check registered service ports"
agy-bus wait <job_id_1> <job_id_2>
```

Built-in 4-layer guardrails (cycle detection, `IPC_MAX_HOPS`, per-trace cap, pair/hourly rate limits) ensure Bots and Projects can collaborate autonomously without ever falling into infinite ping-pong loops.

---

## Ecosystem Flow

```mermaid
flowchart TB
    U["You (Mobile Web UI / Telegram)"] <--> B["🤖 Autonomous Bot (e.g. chief-of-staff)<br/>templates/bot.md · .bot/{memory,goals,heartbeat}.md"]
    HB["⏰ Self-Waking Scheduler<br/>(--mode session · HEARTBEAT_OK)"] -. "wakes with memory" .-> B
    B -- "agy-bus ask / dispatch" --> P1["📁 Project A (e.g. web-app)<br/>.project/ · clean repo context"]
    B -- "agy-bus ask / dispatch" --> P2["📁 Project B (e.g. data-pipeline)<br/>.project/ · clean repo context"]
    B -- "spawns helper scripts / services" --> S["🔌 Local Dashboard / API<br/>(agy-bus service + host)"]
```

---

## Decoupled Identity & Self-Renaming (`Name` vs. `Folder Name`)

When creating either a **Bot** or a **Project**, the **registered name** and **workspace folder name** are separate fields that default to staying in sync — but you (or the Bot itself) can diverge or rename them anytime via `agy-bus rename`:

```bash
# Rename identity only (keeps workspace directory and CLI context intact)
agy-bus rename --to chief-of-staff

# Rename both identity and folder on disk (auto-resets CLI conversation_id, preserves chat history)
agy-bus rename --to ops-bot --rename-dir

# Keep identity and move to a custom folder name under the same parent directory
agy-bus rename --dir-name ops-workspace
```

When a folder path changes, `agy-telegram` automatically clears the stale `agy` CLI `conversation_id` and retires the old subprocess so subsequent `run_command` calls execute cleanly in the new directory — while migrating all chat history, events, and scheduled tasks seamlessly in SQLite.

---

## Getting Started With Your First Bot

1. Open the **Mobile Web UI** (`☰` Menu or **Board**) and tap **🤖 New Bot**.
2. Enter a **Bot Name** (the **Folder Name** auto-fills under your configured `BOTS_ROOT_DIR`, e.g. `~/agy-bots/chief-of-staff`).
3. Optionally provide an **Initial Focus / Goal**, or leave it blank to let the Bot interview you.
4. Tap **Create & Start Bot** — the gateway creates the folder, installs `bot.md`, gitignores `.bot/`, opens the chat, and immediately kicks off First-Run Onboarding.

From there, your Bot can draft `.bot/memory.md`, `.bot/goals.md`, and `.bot/heartbeat.md`, schedule its own check-ins, and start coordinating your Projects over `agy-bus`.
