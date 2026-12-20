"""Record a synthetic mobile Web UI demo GIF highlighting Dual-Mode Bots & Projects.

Uses 100% isolated temporary data (never reads runtime/ or real user configs).
Requires: playwright + ffmpeg.

Usage:
    /opt/homebrew/Caskroom/miniconda/base/envs/agy-telegram/bin/python scripts/record_bots_demo.py
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

from playwright.async_api import async_playwright

from gateway.agy_bridge import AgyBridge, AgyEvent
from gateway.bot import AgyTelegramBot
from gateway.config import Config

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_GIF = REPO_ROOT / "docs" / "demo_bots.gif"


async def record_demo() -> Path:
    """Launch an isolated demo Web UI instance, capture mobile walkthrough, and encode GIF."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required to encode docs/demo_bots.gif")

    with tempfile.TemporaryDirectory(prefix="agy_demo_bots_") as tmp:
        tmp_path = Path(tmp)
        bots_root = tmp_path / "agy-bots"
        bots_root.mkdir(parents=True, exist_ok=True)
        chief_dir = bots_root / "chief-of-staff"
        chief_dir.mkdir()
        (chief_dir / ".bot").mkdir()
        (chief_dir / ".bot" / "memory.md").write_text("# Memory\n- Prefers concise summaries\n", encoding="utf-8")
        (chief_dir / ".bot" / "goals.md").write_text("# Goals\n- Keep web-app CI green\n", encoding="utf-8")
        (chief_dir / ".bot" / "heartbeat.md").write_text("# Heartbeat\n- Check pending PRs & health\n", encoding="utf-8")

        app_dir = tmp_path / "web-app"
        app_dir.mkdir()
        data_dir = tmp_path / "data-pipeline"
        data_dir.mkdir()

        cfg = Config(
            bot_token="123456789:DEMOdemoDEMOdemoDEMOdemoDEMOdemo",
            allowed_chat_ids={100},
            agy_working_dir=str(tmp_path),
            stream_throttle_seconds=0.05,
            sessions_file=str(tmp_path / "sessions.json"),
            pairing_file=str(tmp_path / "pairing.json"),
            traces_file=str(tmp_path / "traces.jsonl"),
            schedules_file=str(tmp_path / "schedules.json"),
            control_plane_db=str(tmp_path / "control_plane.db"),
            bus_socket_path=str(tmp_path / "bus.sock"),
            log_file=str(tmp_path / "gateway.log"),
            error_log_file=str(tmp_path / "errors.log"),
            web_ui_enabled=True,
            web_ui_bind="127.0.0.1",
            web_ui_port=0,
            web_ui_token="demo-token",
            web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
            gemini_fallback_file=str(tmp_path / "gemini_fallback.json"),
            bots_root_dir=str(bots_root),
        )
        bot = AgyTelegramBot(cfg)

        # Register synthetic Bot + Projects
        bot.core.create_project(100, "chief-of-staff", str(chief_dir), init_rule=True, project_type="bot", source="web")
        bot.core.create_project(100, "web-app", str(app_dir), init_rule=True, project_type="project", source="web")
        bot.core.create_project(100, "data-pipeline", str(data_dir), init_rule=True, project_type="project", source="web")
        bot.control_plane.record_heartbeat("chief-of-staff", state="ok", summary="All 2 projects healthy; next check in 28m")
        bot.control_plane.record_heartbeat("web-app", state="ok", summary="CI green (main)")
        bot.control_plane.record_heartbeat("data-pipeline", state="idle", summary="Nightly ETL finished")

        # Seed realistic synthetic bot chat history showing onboarding + delegation + accurate token footer
        bot.control_plane.record_message(
            project="chief-of-staff",
            role="user",
            content="Set up your .bot/ files and check web-app health every 30m.",
            source="web",
            chat_id=100,
        )
        bot.control_plane.record_message(
            project="chief-of-staff",
            role="assistant",
            content=(
                "Initialized your autonomous bot workspace:\n\n"
                "- **`.bot/memory.md`** — Concise daily digests preferred\n"
                "- **`.bot/goals.md`** — Keep `web-app` CI green & monitor ETL\n"
                "- **`.bot/heartbeat.md`** — Check PRs, CI & service ports\n\n"
                "Scheduled self-waking heartbeat (`--mode session`, every `30m`). "
                "I'll delegate repo work to `web-app` via `agy-bus ask`."
            ),
            source="web",
            chat_id=100,
            tokens=24500,
            meta={
                "model": "gemini-helium",
                "provider": "agy",
                "effort": "medium",
                "tokens": 24500,
                "conv_tokens": 142300,
                "quota_5h": 92,
                "quota_5d": 61,
            },
        )
        bot.control_plane.record_message(
            project="chief-of-staff",
            role="user",
            content="[Steer] Also check data-pipeline logs on wake-up.",
            source="web",
            chat_id=100,
        )
        bot.control_plane.record_message(
            project="chief-of-staff",
            role="assistant",
            content=(
                "Got it — updated **`.bot/heartbeat.md`** to include `data-pipeline` logs "
                "and added a quick `agy-bus ask --to data-pipeline` check. "
                "All quiet for now (`HEARTBEAT_OK`)."
            ),
            source="web",
            chat_id=100,
            tokens=18200,
            meta={
                "model": "gemini-helium",
                "provider": "agy",
                "effort": "medium",
                "tokens": 18200,
                "conv_tokens": 160500,
                "quota_5h": 91,
                "quota_5d": 61,
            },
        )

        # Schedule a synthetic self-waking heartbeat
        bot.scheduler.add_task(
            chat_id=100,
            project="chief-of-staff",
            kind="heartbeat",
            schedule="30m",
            prompt="Read .bot/heartbeat.md and .bot/goals.md. Execute due checks; reply HEARTBEAT_OK if quiet.",
            mode="session",
        )

        # Stub live fallback models discovery cleanly (no external network/CLI needed)
        import gateway.ui_keyboards as uik

        async def _fake_fb_models(agy_bin=None, force_refresh=False, timeout=6.0):
            flat = [
                {"id": "gemini-helium-medium", "name": "Gemini Helium (Medium)", "desc": "Effort: medium"},
                {"id": "gemini-helium-high", "name": "Gemini Helium (High)", "desc": "Effort: high"},
                {"id": "gemini-4-neon-medium", "name": "Gemini Neon (Medium)", "desc": "Effort: medium"},
                {"id": "gemini-4-neon-xhigh", "name": "Gemini Neon (XHigh)", "desc": "Effort: xhigh"},
                {"id": "gemini-4-hydrogen-medium", "name": "Gemini Hydrogen (Medium)", "desc": "Effort: medium"},
            ]
            groups = [
                {"id": "gemini-helium", "name": "Gemini Helium", "efforts": ["low", "medium", "high", "xhigh"]},
                {"id": "gemini-4-neon", "name": "Gemini Neon", "efforts": ["low", "medium", "high", "xhigh"]},
                {"id": "gemini-4-hydrogen", "name": "Gemini Hydrogen", "efforts": ["low", "medium", "high", "xhigh"]},
            ]
            return flat, groups

        uik.fetch_agy_gemini_fallback_models = _fake_fb_models  # type: ignore[assignment]

        # Stub AgyBridge so no real subprocess starts
        async def _fake_stream(self, prompt, **kwargs):
            yield AgyEvent(type="init", conversation_id="demo-conv-1")
            yield AgyEvent(type="result", response="HEARTBEAT_OK", duration_seconds=0.1, usage={"total_tokens": 100})

        orig_stream = AgyBridge.run_streaming
        AgyBridge.run_streaming = _fake_stream  # type: ignore[assignment]

        port = await bot.web_ui.start()
        frames_dir = tmp_path / "frames"
        frames_dir.mkdir()
        frame_idx = 0

        async def snap(page, repeats: int = 1) -> None:
            nonlocal frame_idx
            png_path = frames_dir / f"frame_{frame_idx:03d}.png"
            await page.screenshot(path=str(png_path))
            frame_idx += 1
            for _ in range(repeats - 1):
                dst = frames_dir / f"frame_{frame_idx:03d}.png"
                shutil.copyfile(png_path, dst)
                frame_idx += 1

        try:
            async with async_playwright() as pw:
                try:
                    browser = await pw.chromium.launch(channel="chrome", headless=True)
                except Exception:
                    browser = await pw.chromium.launch(headless=True)
                context = await browser.new_context(
                    viewport={"width": 390, "height": 844},
                    device_scale_factor=1.5,
                    is_mobile=True,
                    has_touch=True,
                )
                page = await context.new_page()
                base_url = f"http://127.0.0.1:{port}"

                # 1. Autonomous Bot chat view with .bot/ onboarding + steering + delta token footer
                await page.goto(f"{base_url}/?token=demo-token#/chat/chief-of-staff", wait_until="networkidle")
                await page.wait_for_timeout(600)
                await snap(page, repeats=5)

                # 2. Open full-screen Menu showing New Bot / New Project + folded More Tools
                await page.click("#btn-menu-toggle")
                await page.wait_for_selector("#nav-menu.open", state="visible", timeout=5000)
                await page.wait_for_timeout(350)
                await snap(page, repeats=4)

                # 3. Open Create Autonomous Bot screen with decoupled Bot Name & Folder Name
                await page.click("#btn-menu-new-bot")
                await page.wait_for_timeout(400)
                await page.fill("#new-bot-name", "ops-buddy")
                await page.wait_for_timeout(200)
                await snap(page, repeats=2)
                await page.fill("#new-bot-folder", "ops-buddy-ws")
                await page.fill("#new-bot-goal", "Monitor API latency and summarize daily alerts.")
                await page.wait_for_timeout(350)
                await snap(page, repeats=4)

                # 4. Go to Board showing Autonomous Bots vs Project Workspaces
                await page.goto(f"{base_url}/?token=demo-token#/board", wait_until="networkidle")
                await page.wait_for_timeout(500)
                await snap(page, repeats=5)

                # 5. Open Settings showing live Gemini Model/Effort split + Bots Directory
                await page.goto(f"{base_url}/?token=demo-token#/settings", wait_until="networkidle")
                await page.wait_for_timeout(600)
                await page.evaluate("() => { const el = document.getElementById('gemini-fb-model-base'); if (el) el.scrollIntoView({block: 'center'}); }")
                await page.wait_for_timeout(350)
                await snap(page, repeats=4)

                await browser.close()
        finally:
            AgyBridge.run_streaming = orig_stream  # type: ignore[assignment]
            await bot.web_ui.stop()

        OUT_GIF.parent.mkdir(parents=True, exist_ok=True)
        palette = tmp_path / "palette.png"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "2",
                "-i", str(frames_dir / "frame_%03d.png"),
                "-vf", "scale=360:-1:flags=lanczos,palettegen=max_colors=128",
                str(palette),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "2",
                "-i", str(frames_dir / "frame_%03d.png"),
                "-i", str(palette),
                "-lavfi", "scale=360:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3",
                "-loop", "0",
                str(OUT_GIF),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return OUT_GIF


if __name__ == "__main__":
    out = asyncio.run(record_demo())
    print(f"Generated {out} ({out.stat().st_size:,} bytes)")
