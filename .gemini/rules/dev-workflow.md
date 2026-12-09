# Development Workflow & Engineering Standards for agy-telegram

You MUST strictly follow this standard engineering cycle for any code modifications or task completions in this repository:

## 1. Execution Flow Lifecycle

```
[Check git status -> Ensure Clean Baseline (Commit Prior Work First)]
                   │
                   ▼
[Code Modifications / Small Atomic Feature or Fix]
                   │
                   ▼
[1. Run Targeted Unit & New-UI E2E Tests (conda env agy-telegram)]
                   │
         ┌─────────┴─────────┐
         ▼                   ▼
    [Tests Fail]       [100% Pass]
         │                   │
         ▼                   ▼
   [Fix Issues]     [2. Update README.md / ROADMAP.md]
                             │
                             ▼
                    [3. Stage & Audit Diff for Privacy / Local Info]
                             │
                             ▼
                    [4. Small Atomic Local Git Commit (English)]
                             │
                             ▼
                    [5. Safe Restart (./restart.sh --detached)]
                             │
                             ▼
                    [6. Verify Running Status & Conclude]
```

## 2. Mandatory Rules & Requirements

1. **Python Environment**:
   - Always use the conda environment `agy-telegram` (`/opt/homebrew/Caskroom/miniconda/base/envs/agy-telegram/bin/pytest` or python) when executing scripts, running tests, or installing dependencies.
   - Maintain `environment.yml` and `requirements.txt` for any new dependencies.

2. **Automated Testing & Verification (Quota-Aware)**:
   - Every python file must be modular and independently executable/testable.
   - **Unit Tests First**: Use fast unit tests (e.g., targeted `pytest` modules such as `tests/test_web_ui.py`) to guarantee core logic and regressions before committing.
   - **Targeted E2E UI Testing**: For Playwright / end-to-end UI tests (`tests/test_web_ui_e2e_playwright.py`), run **only** the specific test(s) covering the newly modified UI logic (`-k <test_name>`) rather than running the entire E2E or full test suite on every change, to save quota and time—unless running a single automated full-suite script when explicitly needed.
   - Add new unit tests (and targeted E2E assertions where UI changes) covering any newly introduced features, command handlers, or bug fixes.

3. **Documentation & Roadmap**:
   - Update `README.md` and `ROADMAP.md` whenever code, architecture, or slash commands are modified.

4. **Mandatory 100% English Standards**:
   - All code comments, docstrings, variable/function names, bot UI/menu messages, interactive buttons, flash alerts, git commit messages, and project documentation MUST be in **English** at all times (see `.gemini/rules/language-standards.md`). Never hardcode Chinese or non-English strings in UI keyboards or bot messages.

5. **Clean Baseline, Small Atomic Local Commits & Pre-Commit Privacy Audit**:
   - **Clean Baseline Before Edits**: Before starting new code changes, check `git status` and commit any finished, tested local work first so unrelated edits never pile up.
   - **Small, Atomic Local Commits**: Commit each logical change, refactor, or fix separately as its own small local commit instead of one giant catch-all commit, keeping `main` clean and ready to `git push` at any time.
   - **Mandatory Pre-Commit Privacy & Local-Info Audit**: Always inspect `git diff --cached` before EVERY `git commit` to ensure ZERO personal or machine-specific information is committed (no personal LAN/Tailscale IPs, hostnames, user home directories, real Telegram chat IDs, bot tokens, secrets, `.env`, `runtime/`, or private project names).
   - **Safe Service Restart**: After committing code changes, run `./restart.sh --detached` when restarting from inside an active turn (or `./restart.sh` from a standalone shell) so the gateway completes delivery before restarting cleanly.

6. **Mobile-First Web UI Design**:
   - The Web UI (`gateway/web_ui_template.py`) is primarily used on **mobile phones** (`360px–430px` viewport); desktop usage is secondary.
   - Always design and optimize layouts, spacing, typography, and touch interactions **mobile-first** (compact single-line bars where possible, zero horizontal overflow, touch-friendly targets, and never rely on desktop hover/tooltips for essential information).
