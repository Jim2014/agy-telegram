"""Real browser mobile-viewport Playwright E2E tests for the parallel Web Cockpit."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from gateway.agy_bridge import AgyBridge, AgyEvent
from gateway.bot import AgyTelegramBot
from gateway.config import Config


async def _launch_headless_browser(pw):
    """Launch headless local Chrome first, falling back to Chromium or skipping on headless CI."""
    try:
        return await pw.chromium.launch(channel="chrome", headless=True)
    except Exception:
        pass
    try:
        return await pw.chromium.launch(headless=True)
    except Exception as exc:
        pytest.skip(f"No headless Chrome/Chromium browser executable available: {exc}")


async def _open_menu(page) -> None:
    """Open the full-screen menu directly (from a sub-page via back button, or from chat)."""
    if await page.evaluate("document.body.classList.contains('sub-page')"):
        await page.click("#btn-subpage-back")
        await page.locator("#nav-menu.open").wait_for(state="visible", timeout=5000)
        return
    await page.click("#btn-menu-toggle")
    await page.locator("#nav-menu.open").wait_for(state="visible", timeout=5000)


@pytest.fixture
def e2e_bot(tmp_path: Path) -> AgyTelegramBot:
    cfg = Config(
        bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
        allowed_chat_ids={100},
        agy_working_dir=str(tmp_path),
        stream_throttle_seconds=0.01,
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
        web_ui_token="e2e-test-token",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 201})
    bot.client.edit_message_text = AsyncMock(return_value={"message_id": 201})
    bot.client.send_document = AsyncMock(return_value={"message_id": 202})
    bot.client.answer_callback_query = AsyncMock(return_value=True)
    bot.client.pin_chat_message = AsyncMock(return_value=True)
    return bot


@pytest.mark.asyncio
async def test_playwright_mobile_web_ui_e2e_auth_privacy_streaming_and_tabs(
    e2e_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    playwright = pytest.importorskip("playwright.async_api")

    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    (proj_dir / "README.md").write_text("# Demo App\n", encoding="utf-8")
    e2e_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    e2e_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    async def fake_synth_mp3(text: str, lang: str = "zh", output_path=None, **kwargs):
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"ID3fake-mp3-audio")
        return p

    monkeypatch.setattr("gateway.web_ui.synthesize_voice_mp3", fake_synth_mp3)

    art_dir = tmp_path / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)
    (art_dir / "e2e_report.html").write_text(
        "<!DOCTYPE html><html><body><h1>E2E Report</h1></body></html>",
        encoding="utf-8",
    )

    tool_visible = asyncio.Event()
    release_reply = asyncio.Event()

    rich_md = (
        "### Summary\n"
        "- Item **one** with [demo.py](file:///tmp/demo.py)\n"
        "- Item `code`\n\n"
        "```python\n"
        "print(42)\n"
        "```\n\n"
        "Confidential E2E Answer 42"
    )
    full_response = (
        f"{rich_md}\n\n"
        "[AGY_ACTIONS]\n"
        "- 🧪 Run Smoke Check: pytest -q\n"
        "[END_AGY_ACTIONS]\n\n"
        '[AGY_VOICE lang="en"]\nDone.\n[END_AGY_VOICE]'
    )

    async def controlled_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-pw-e2e-1")
        for idx in range(1, 11):
            yield AgyEvent(
                type="tool",
                step_index=idx,
                tool_name="view_file",
                tool_state="DONE",
                tool_info={"AbsolutePath": f"/tmp/file_{idx}.py"},
            )
        tool_visible.set()
        await release_reply.wait()
        yield AgyEvent(type="text_delta", text_delta=rich_md)
        yield AgyEvent(
            type="result",
            response=full_response,
            duration_seconds=1.1,
            usage={"total_tokens": 21},
        )

    monkeypatch.setattr(AgyBridge, "run_streaming", controlled_stream)

    port = await e2e_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with playwright.async_playwright() as pw:
            browser = await _launch_headless_browser(pw)
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},
                is_mobile=True,
                has_touch=True,
            )
            page = await context.new_page()

            page_errors: list[str] = []
            console_errors: list[str] = []
            bad_responses: list[str] = []
            authenticated = False

            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on(
                "response",
                lambda resp: bad_responses.append(f"{resp.status} {resp.url}")
                if resp.status >= 400 and not (not authenticated and resp.status == 401)
                else None,
            )

            def _on_console(msg) -> None:
                if msg.type == "error":
                    # Ignore the expected pre-login 401 probe on initial page load
                    if not authenticated and "401" in msg.text:
                        return
                    console_errors.append(msg.text)

            page.on("console", _on_console)

            try:
                # Flow 1: Auth overlay -> unlock -> lands directly on compact single-header Chat
                await page.goto(f"{base_url}/", wait_until="domcontentloaded")
                await page.locator("#auth-overlay.open").wait_for(state="visible", timeout=5000)
                await page.fill("#auth-token-input", "e2e-test-token")
                await page.click("#btn-auth-submit")
                await page.locator("#auth-overlay").wait_for(state="hidden", timeout=5000)
                authenticated = True

                await page.locator("#chat-project-select option", has_text="demoapp").wait_for(
                    state="attached",
                    timeout=5000,
                )
                await page.wait_for_function(
                    "() => !document.getElementById('conn-dot')?.classList.contains('offline')",
                    timeout=5000,
                )
                topbar_box = await page.locator(".topbar").bounding_box()
                assert topbar_box is not None and topbar_box["height"] <= 60
                has_overflow = await page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth + 2"
                )
                assert has_overflow is False

                # Flow 2: Single-header TG Sync selector -> switch to "off"
                await page.select_option("#chat-sync-mode", "off")
                await page.wait_for_function(
                    "() => document.getElementById('chat-sync-mode').value === 'off'",
                    timeout=5000,
                )
                assert e2e_bot.control_plane.get_setting("telegram_sync_web_turns:demoapp") == "off"
                assert e2e_bot.control_plane.get_setting("telegram_sync_web_turns") == ""

                # Flow 3: Verify composer fits 844px mobile viewport, send message, inspect Rich Markdown + TG=off
                send_box = await page.locator("#btn-chat-send").bounding_box()
                assert send_box is not None and send_box["y"] + send_box["height"] <= 844

                await page.fill("#chat-input", "Private mobile prompt XYZ")
                await page.click("#btn-chat-send")

                await page.locator("#chat-messages .msg.user").filter(
                    has_text="Private mobile prompt XYZ"
                ).wait_for(state="visible", timeout=5000)
                await asyncio.wait_for(tool_visible.wait(), timeout=5000)
                tool_log = page.locator("#chat-messages .tool-log")
                await tool_log.wait_for(state="visible", timeout=5000)
                tool_box = await tool_log.bounding_box()
                assert tool_box is not None and tool_box["height"] <= 125
                assert release_reply.is_set() is False

                # Switch to Settings mid-turn and back to Chat: live stream bubble must stay visible!
                await _open_menu(page)
                await page.click("#tab-settings")
                await page.locator("#panel-settings.active").wait_for(state="visible", timeout=5000)
                await page.click("#btn-subpage-close")
                await page.locator("#panel-chat.active").wait_for(state="visible", timeout=5000)
                await page.locator("#chat-messages .tool-log").wait_for(state="visible", timeout=5000)

                # Mid-turn page reload must still preserve #active-turn-bubble (zero dead gap!)
                await page.reload(wait_until="networkidle")
                active_bubble = page.locator("#active-turn-bubble")
                await active_bubble.wait_for(state="visible", timeout=5000)
                active_log = active_bubble.locator(".tool-log")
                await active_log.wait_for(state="visible", timeout=5000)
                active_log_box = await active_log.bounding_box()
                assert active_log_box is not None and active_log_box["height"] <= 125
                assert "Tools (10)" in (await active_bubble.locator(".tool-panel-head").inner_text())

                # Releasing the server turn auto-transitions via /api/events into finished reply
                release_reply.set()
                await active_bubble.wait_for(state="detached", timeout=5000)
                assistant_msg = page.locator("#chat-messages .msg.assistant").filter(
                    has_text="Confidential E2E Answer 42"
                )
                await assistant_msg.wait_for(state="visible", timeout=5000)
                await page.wait_for_function(
                    "() => !document.getElementById('btn-chat-send').disabled",
                    timeout=5000,
                )
                await asyncio.sleep(0.05)

                # Rich Markdown DOM, collapsed completed tools, & zero raw syntax check
                rendered_text = await assistant_msg.inner_text()
                assert "###" not in rendered_text
                assert "file:///tmp/demo.py" not in rendered_text
                assert await assistant_msg.locator("h3").filter(has_text="Summary").count() == 1
                assert await assistant_msg.locator("ul li").count() == 2
                assert await assistant_msg.locator("pre code").filter(has_text="print(42)").count() == 1
                assert await assistant_msg.locator(".file-chip").filter(has_text="demo.py").count() == 1
                assert await assistant_msg.locator(".action-chip").filter(has_text="Run Smoke Check").count() == 1
                meta_bar = assistant_msg.locator(".msg-meta-bar")
                await meta_bar.wait_for(state="visible", timeout=5000)
                meta_txt = await meta_bar.inner_text()
                assert ("💎" in meta_txt or "🔑" in meta_txt) and "🧠" in meta_txt and "🪙" in meta_txt
                details_open = await assistant_msg.locator("details.tool-details").evaluate("el => el.open")
                assert details_open is False

                # With TG: Off selected in single header, Telegram stays completely quiet
                e2e_bot.client.send_message.assert_not_called()

                # Flow 4: Click Listen to mount inline voice audio player, then reload preserves state
                listen_btn = assistant_msg.locator(".btn-voice-play")
                await listen_btn.wait_for(state="visible", timeout=5000)
                await listen_btn.click()
                audio_el = assistant_msg.locator("audio.voice-audio")
                await audio_el.wait_for(state="visible", timeout=5000)
                audio_src = await audio_el.get_attribute("src")
                assert audio_src is not None and audio_src.startswith("/api/voice/")

                await page.reload(wait_until="networkidle")
                assert (await page.locator("#auth-overlay").is_visible()) is False
                assert (await page.locator("#chat-sync-mode").input_value()) == "off"
                await page.locator("#chat-messages .msg.user").filter(
                    has_text="Private mobile prompt XYZ"
                ).wait_for(state="visible", timeout=5000)
                await page.locator("#chat-messages .msg.assistant").filter(
                    has_text="Confidential E2E Answer 42"
                ).wait_for(state="visible", timeout=5000)

                # Flow 5: Hamburger menu session controls, Board (2x2 KPIs), Files, Tasks, and Reports
                await _open_menu(page)
                await page.click("#tab-settings")
                await page.locator("#panel-settings.active").wait_for(state="visible", timeout=5000)
                await page.select_option("#menu-effort-select", "high")
                await page.select_option("#menu-perm-select", "turbo")
                await page.wait_for_timeout(150)
                sess = e2e_bot.session_manager.get_session(100)
                assert sess.effort == "high"
                assert sess.get_permission_preset("demoapp") == "turbo"
                e2e_bot.client.send_message.assert_not_called()

                await _open_menu(page)
                await page.click("#tab-board")
                await page.locator("#board-projects .card").filter(has_text="demoapp").wait_for(
                    state="visible",
                    timeout=5000,
                )
                kpi_rows = await page.evaluate(
                    "Array.from(document.querySelectorAll('#board-kpis .kpi')).map(k => Math.round(k.getBoundingClientRect().top))"
                )
                assert len(kpi_rows) == 4
                assert kpi_rows[0] == kpi_rows[1] and kpi_rows[2] == kpi_rows[3] and kpi_rows[2] > kpi_rows[0]

                await _open_menu(page)
                await page.click("#tab-files")
                await page.locator("#files-list").filter(has_text="README.md").wait_for(
                    state="visible",
                    timeout=5000,
                )
                overflow_files = await page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth + 2"
                )
                assert overflow_files is False

                for tab_id in ("#tab-schedules", "#tab-reports"):
                    await _open_menu(page)
                    if tab_id == "#tab-reports":
                        await page.evaluate("() => { const d = document.getElementById('menu-more-details'); if (d) d.open = true; }")
                    await page.click(tab_id)
                    await page.wait_for_timeout(150)
                    overflow = await page.evaluate(
                        "document.documentElement.scrollWidth > window.innerWidth + 2"
                    )
                    assert overflow is False

                await page.locator("#reports-list").filter(has_text="e2e_report.html").wait_for(
                    state="visible",
                    timeout=5000,
                )
                assert page_errors == []
                assert bad_responses == []
                assert console_errors == []
            finally:
                await context.close()
                await browser.close()
    finally:
        release_reply.set()
        await e2e_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_playwright_mobile_composer_upload_stages_chip_and_sends_attachment_prompt(
    e2e_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    playwright = pytest.importorskip("playwright.async_api")

    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    e2e_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    e2e_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    captured_prompts = []

    async def quick_stream(self, prompt, **kwargs):
        captured_prompts.append(prompt)
        yield AgyEvent(type="init", conversation_id="conv-pw-upload")
        yield AgyEvent(type="result", response="Received the file.", duration_seconds=0.1, usage={})

    monkeypatch.setattr(AgyBridge, "run_streaming", quick_stream)

    upload_src = tmp_path / "notes.txt"
    upload_src.write_text("meeting notes", encoding="utf-8")

    port = await e2e_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with playwright.async_playwright() as pw:
            browser = await _launch_headless_browser(pw)
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
            )
            page = await context.new_page()
            page_errors = []
            console_errors = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            try:
                await page.goto(f"{base_url}/?token=e2e-test-token#/chat/demoapp", wait_until="networkidle")
                await page.locator("#chat-input").wait_for(state="visible", timeout=5000)

                # Stage a file through the hidden input; the chip appears above the composer
                await page.set_input_files("#chat-file-input", str(upload_src))
                chip = page.locator("#pending-attachments .att-chip").filter(has_text="notes.txt")
                await chip.wait_for(state="visible", timeout=5000)
                await page.wait_for_function(
                    "!document.querySelector('#pending-attachments .att-chip.uploading')",
                    timeout=5000,
                )

                # Composer stays inside the 390px viewport
                assert await page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2") is False
                send_box = await page.locator("#btn-chat-send").bounding_box()
                assert send_box is not None and send_box["x"] + send_box["width"] <= 390

                # Removing the chip clears the staged attachment; re-stage and send with no text
                await chip.locator(".att-x").click()
                assert await page.locator("#pending-attachments .att-chip").count() == 0
                await page.set_input_files("#chat-file-input", str(upload_src))
                await page.locator("#pending-attachments .att-chip").filter(has_text="notes.txt").wait_for(
                    state="visible", timeout=5000
                )
                await page.wait_for_function(
                    "!document.querySelector('#pending-attachments .att-chip.uploading')",
                    timeout=5000,
                )
                await page.click("#btn-chat-send")

                await page.locator("#chat-messages .msg.assistant").filter(
                    has_text="Received the file."
                ).wait_for(state="visible", timeout=8000)
                assert await page.locator("#pending-attachments .att-chip").count() == 0
                assert len(captured_prompts) == 1
                assert "[User Uploaded File]" in captured_prompts[0]
                assert "Original File Name: notes.txt" in captured_prompts[0]
                assert page_errors == []
                assert console_errors == []
            finally:
                await context.close()
                await browser.close()
    finally:
        await e2e_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_playwright_mobile_skills_and_artifacts_panel(
    e2e_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    playwright = pytest.importorskip("playwright.async_api")

    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    e2e_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    e2e_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    store = tmp_path / "artifact_store"
    store.mkdir()
    plan_md = store / "implementation_plan.md"
    plan_md.write_text("# Implementation Plan\n\n- first step\n", encoding="utf-8")

    def fake_collect(conversation_id, workspace_path):
        return [
            {"name": plan_md.name, "path": plan_md, "size": plan_md.stat().st_size, "mtime": 1700000000.0, "source": "brain"},
        ]

    async def fake_readonly(agy_bin, slash_cmd):
        return {
            "command": {
                "data": {
                    "skills": [
                        {"name": "run-workflow", "description": "Write and run a dynamic workflow script " + "x" * 120},
                        {"name": "firebase:auth", "description": "Guide for Firebase Authentication", "plugin": "firebase"},
                        {"name": "firebase:firestore", "description": "Firestore databases", "plugin": "firebase"},
                    ]
                }
            }
        }

    monkeypatch.setattr("gateway.web_ui._collect_conversation_artifacts", fake_collect)
    monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", fake_readonly)

    port = await e2e_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with playwright.async_playwright() as pw:
            browser = await _launch_headless_browser(pw)
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
            )
            page = await context.new_page()
            page_errors = []
            console_errors = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            try:
                await page.goto(f"{base_url}/?token=e2e-test-token#/chat/demoapp", wait_until="networkidle")
                await _open_menu(page)

                # Menu is a full-screen page: a 2x3 grid of sub-pages plus a full-width Usage entry
                tops = await page.evaluate(
                    "Array.from(document.querySelectorAll('#nav-menu .tab-btn')).map(b => Math.round(b.getBoundingClientRect().top))"
                )
                assert len(tops) == 7

                await page.evaluate("() => { const d = document.getElementById('menu-more-details'); if (d) d.open = true; }")
                await page.click("#tab-skills")
                row = page.locator("#artifacts-list .file-row").filter(has_text="implementation_plan.md")
                await row.wait_for(state="visible", timeout=5000)
                assert await row.locator(".src-badge").inner_text() == "brain"

                skill_group = page.locator("#skills-list details.skill-group").filter(has_text="firebase")
                await skill_group.wait_for(state="visible", timeout=5000)
                assert "3 of 3 skills shown" in await page.locator("#skills-summary").inner_text()

                # Filtering narrows the list and auto-expands matching groups
                await page.fill("#skills-filter", "firestore")
                await page.wait_for_function(
                    "document.querySelectorAll('#skills-list .skill-item').length === 1",
                    timeout=5000,
                )
                assert "1 of 3 skills shown" in await page.locator("#skills-summary").inner_text()
                await page.fill("#skills-filter", "")

                # No horizontal overflow even with a very long description
                assert await page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2") is False

                # Viewing the artifact opens the rendered document in a new tab
                async with context.expect_page() as new_page_info:
                    await row.locator("a.btn.primary").click()
                viewer = await new_page_info.value
                await viewer.wait_for_load_state("domcontentloaded")
                assert "first step" in await viewer.content()
                await viewer.close()

                assert page_errors == []
                assert console_errors == []
            finally:
                await context.close()
                await browser.close()
    finally:
        await e2e_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_playwright_mobile_fullscreen_menu_subpages_and_quota(
    e2e_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    playwright = pytest.importorskip("playwright.async_api")

    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    e2e_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    e2e_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    async def fake_readonly(agy_bin, slash_cmd):
        if slash_cmd == "/usage":
            return {"command": {"data": {"groups": [
                {"name": "Gemini Models", "buckets": [
                    {"name": "Weekly Limit Remaining", "remaining_fraction": 0.56, "reset_time": "2026-12-13T17:30:55Z"},
                    {"name": "Five Hour Limit Remaining", "remaining_fraction": 0.08, "reset_time": "2026-12-09T17:42:45Z"},
                ]},
            ]}}}
        return {"command": {"data": {"remaining_credits": 7}}}

    monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", fake_readonly)

    port = await e2e_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with playwright.async_playwright() as pw:
            browser = await _launch_headless_browser(pw)
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},
                device_scale_factor=2,
                is_mobile=True,
                has_touch=True,
            )
            page = await context.new_page()
            page_errors = []
            console_errors = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            async def no_overflow() -> bool:
                return not await page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")

            try:
                await page.goto(f"{base_url}/?token=e2e-test-token#/chat/demoapp", wait_until="networkidle")

                # Chat is the home view: topbar visible, no sub-page bar
                assert await page.locator(".topbar-row").is_visible()
                assert await page.locator("#subbar").is_visible() is False

                # Menu covers the whole viewport, has no Chat entry and no conversation id
                await page.click("#btn-menu-toggle")
                await page.locator("#nav-menu.open").wait_for(state="visible", timeout=5000)
                box = await page.locator("#nav-menu").bounding_box()
                assert box is not None
                assert box["x"] == 0 and box["y"] == 0
                assert box["width"] >= 389 and box["height"] >= 843
                assert await page.locator("#tab-chat").count() == 0
                menu_text = await page.locator("#nav-menu").inner_text()
                assert "conv=" not in menu_text and "conv" not in menu_text.lower().split()

                # Compact quota bars (Wk / 5h) are visible inline inside the Usage & Quota menu button
                await page.locator("#menu-quota .quota-row").first.wait_for(state="visible", timeout=5000)
                menu_quota_text = await page.locator("#menu-quota").inner_text()
                assert "56%" in menu_quota_text
                assert "8%" in menu_quota_text
                assert await page.locator("#menu-quota .quota-fill.crit").count() == 1
                assert await no_overflow()

                # Opening a page closes the menu and shows a full-screen sub-page with a back bar
                await page.click("#tab-usage")
                await page.locator("#panel-usage.active").wait_for(state="visible", timeout=5000)
                assert await page.locator("#nav-menu.open").count() == 0
                assert await page.locator(".topbar-row").is_visible() is False
                assert "Usage" in await page.locator("#subbar-title").inner_text()
                await page.locator("#usage-quota .quota-row").first.wait_for(state="visible", timeout=5000)
                usage_text = await page.locator("#usage-quota").inner_text()
                assert "56% left" in usage_text and "44% used" in usage_text
                assert "Resets" in usage_text
                assert "Weekly Limit" in usage_text and "Remaining" not in usage_text
                await page.locator("#usage-session .stat").first.wait_for(state="visible", timeout=5000)
                assert await no_overflow()

                # Sub-page header stays fixed at top when scrolling, with back-to-menu and close-to-chat buttons
                await page.evaluate("window.scrollTo(0, 120)")
                sub_box = await page.locator("#subbar").bounding_box()
                assert sub_box is not None and sub_box["y"] <= 10

                # Back button returns to the menu
                await page.click("#btn-subpage-back")
                await page.locator("#nav-menu.open").wait_for(state="visible", timeout=5000)
                await page.click("#tab-usage")
                await page.locator("#panel-usage.active").wait_for(state="visible", timeout=5000)

                # Close button goes straight back to chat
                await page.click("#btn-subpage-close")
                await page.locator("#panel-chat.active").wait_for(state="visible", timeout=5000)
                assert await page.locator(".topbar-row").is_visible()
                assert await page.locator("#subbar").is_visible() is False
                assert page.url.endswith("#/chat/demoapp")

                # Settings is also a full-screen sub-page; Escape returns to chat
                await page.click("#btn-menu-toggle")
                await page.click("#tab-settings")
                await page.locator("#menu-model-select").wait_for(state="visible", timeout=5000)
                sel_box = await page.locator("#menu-perm-select").bounding_box()
                assert sel_box is not None and sel_box["width"] > 300
                assert await page.locator("#menu-voice-zh-select option").count() >= 2
                assert await page.locator("#menu-voice-en-select option").count() >= 2
                assert await no_overflow()
                await page.keyboard.press("Escape")
                await page.locator("#panel-chat.active").wait_for(state="visible", timeout=5000)

                # Menu close button returns to chat without changing page
                await page.click("#btn-menu-toggle")
                await page.click("#btn-menu-close")
                assert await page.locator("#nav-menu.open").count() == 0
                assert await page.locator("#panel-chat.active").is_visible()

                assert page_errors == []
                assert console_errors == []
            finally:
                await context.close()
                await browser.close()
    finally:
        await e2e_bot.web_ui.stop()
