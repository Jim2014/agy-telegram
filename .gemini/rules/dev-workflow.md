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
[1. Run Full Automated Test Suite (pytest in conda env agy-telegram)]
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

2. **Automated Testing & Verification**:
   - Every python file must be modular and independently executable/testable.
   - Run the complete pytest test suite before committing: all unit, integration, and resilient network tests must achieve 100% pass.
   - Add new unit tests covering any newly introduced features, command handlers, or bug fixes.

3. **Documentation & Roadmap**:
   - Update `README.md` and `ROADMAP.md` whenever code, architecture, or slash commands are modified.

4. **Mandatory 100% English Standards**:
   - All code comments, docstrings, variable/function names, bot UI/menu messages, interactive buttons, flash alerts, git commit messages, and project documentation MUST be in **English** at all times (see `.gemini/rules/language-standards.md`). Never hardcode Chinese or non-English strings in UI keyboards or bot messages.

5. **Clean Baseline, Small Atomic Local Commits & Pre-Commit Privacy Audit**:
   - **Clean Baseline Before Edits**: Before starting new code changes, check `git status` and commit any finished, tested local work first so unrelated edits never pile up.
   - **Small, Atomic Local Commits**: Commit each logical change, refactor, or fix separately as its own small local commit instead of one giant catch-all commit, keeping `main` clean and ready to `git push` at any time.
   - **Mandatory Pre-Commit Privacy & Local-Info Audit**: Always inspect `git diff --cached` before EVERY `git commit` to ensure ZERO personal or machine-specific information is committed (no personal LAN/Tailscale IPs, hostnames, user home directories, real Telegram chat IDs, bot tokens, secrets, `.env`, `runtime/`, or private project names).
   - **Safe Service Restart**: After committing code changes, run `./restart.sh --detached` when restarting from inside an active turn (or `./restart.sh` from a standalone shell) so the gateway completes delivery before restarting cleanly.
