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
        lan_media_store_file=str(tmp_path / "lan_media.json"),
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
    e2e_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    e2e_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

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
        yield AgyEvent(
            type="tool",
            step_index=1,
            tool_name="view_file",
            tool_state="ACTIVE",
            tool_info={"AbsolutePath": "/tmp/a.py"},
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
                # Flow 1: Auth overlay -> unlock -> Board renders cleanly
                await page.goto(f"{base_url}/", wait_until="domcontentloaded")
                await page.locator("#auth-overlay.open").wait_for(state="visible", timeout=5000)
                await page.fill("#auth-token-input", "e2e-test-token")
                await page.click("#btn-auth-submit")
                await page.locator("#auth-overlay").wait_for(state="hidden", timeout=5000)
                authenticated = True

                await page.locator("#board-projects .card").filter(has_text="demoapp").wait_for(
                    state="visible",
                    timeout=5000,
                )
                has_overflow = await page.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth + 2"
                )
                assert has_overflow is False

                # All 4 tabs fit within 390px mobile viewport without clipping
                tab_boxes = await page.evaluate(
                    "Array.from(document.querySelectorAll('.tab-btn')).map(b => {"
                    "  const r = b.getBoundingClientRect();"
                    "  return {id: b.id, left: r.left, right: r.right};"
                    "})"
                )
                assert len(tab_boxes) == 4
                assert all(tb["left"] >= 0 and tb["right"] <= 390.5 for tb in tab_boxes)

                # Board KPIs form a clean 2x2 grid on 390px mobile
                kpi_rows = await page.evaluate(
                    "Array.from(document.querySelectorAll('#board-kpis .kpi')).map(k => Math.round(k.getBoundingClientRect().top))"
                )
                assert len(kpi_rows) == 4
                assert kpi_rows[0] == kpi_rows[1] and kpi_rows[2] == kpi_rows[3] and kpi_rows[2] > kpi_rows[0]

                # Flow 2: Toggle Privacy Mode ON from Web UI topbar
                await page.click("#btn-privacy-toggle")
                await page.locator("#btn-privacy-toggle.privacy-on").wait_for(
                    state="visible",
                    timeout=5000,
                )
                assert "Privacy" in (await page.locator("#btn-privacy-toggle").inner_text())
                assert e2e_bot.control_plane.get_setting("telegram_sync_web_turns") == "link_only"

                # Flow 3: Open Chat, verify composer fits viewport + live tools BEFORE release, then Privacy sync
                await page.locator("#board-projects .card button", has_text="Open Chat").first.click()
                await page.locator("#chat-privacy-banner").wait_for(state="visible", timeout=5000)
                assert (await page.locator("#chat-sync-mode").input_value()) == "link_only"

                send_box = await page.locator("#btn-chat-send").bounding_box()
                assert send_box is not None and send_box["y"] + send_box["height"] <= 844

                await page.fill("#chat-input", "Private mobile prompt XYZ")
                await page.click("#btn-chat-send")

                await page.locator("#chat-messages .msg.user").filter(
                    has_text="Private mobile prompt XYZ"
                ).wait_for(state="visible", timeout=5000)
                await asyncio.wait_for(tool_visible.wait(), timeout=5000)
                await page.locator("#chat-messages .tool-log").wait_for(state="visible", timeout=5000)
                assert release_reply.is_set() is False

                release_reply.set()
                assistant_msg = page.locator("#chat-messages .msg.assistant").filter(
                    has_text="Confidential E2E Answer 42"
                )
                await assistant_msg.wait_for(state="visible", timeout=5000)
                await page.wait_for_function(
                    "() => !document.getElementById('btn-chat-send').disabled",
                    timeout=5000,
                )
                await asyncio.sleep(0.05)

                # Rich Markdown DOM & zero raw syntax check
                rendered_text = await assistant_msg.inner_text()
                assert "###" not in rendered_text
                assert "file:///tmp/demo.py" not in rendered_text
                assert await assistant_msg.locator("h3").filter(has_text="Summary").count() == 1
                assert await assistant_msg.locator("ul li").count() == 2
                assert await assistant_msg.locator("pre code").filter(has_text="print(42)").count() == 1
                assert await assistant_msg.locator(".file-chip").filter(has_text="demo.py").count() == 1
                assert await assistant_msg.locator(".action-chip").filter(has_text="Run Smoke Check").count() == 1

                assert e2e_bot.client.send_message.await_count >= 1
                tg_text = e2e_bot.client.send_message.call_args_list[-1][1]["text"]
                assert "Private Reply" in tg_text
                assert "#/chat/demoapp" in tg_text
                for secret in ("Private mobile prompt", "XYZ", "Confidential", "Answer 42"):
                    assert secret not in tg_text

                # Flow 4: Full page reload preserves auth cookie, Privacy Mode, and SQLite transcript
                await page.reload(wait_until="networkidle")
                assert (await page.locator("#auth-overlay").is_visible()) is False
                await page.locator("#btn-privacy-toggle.privacy-on").wait_for(
                    state="visible",
                    timeout=5000,
                )
                await page.locator("#chat-messages .msg.user").filter(
                    has_text="Private mobile prompt XYZ"
                ).wait_for(state="visible", timeout=5000)
                await page.locator("#chat-messages .msg.assistant").filter(
                    has_text="Confidential E2E Answer 42"
                ).wait_for(state="visible", timeout=5000)

                # Flow 5: Schedules & Reports tabs render with zero horizontal overflow or JS errors
                for tab_id in ("#tab-schedules", "#tab-reports"):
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
