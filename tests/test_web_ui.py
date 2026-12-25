"""Integration and unit tests for gateway.web_ui parallel Web Cockpit and Telegram deep links."""

from __future__ import annotations

import asyncio
import json
import os
import stat
from pathlib import Path
from unittest.mock import AsyncMock

import aiohttp
import pytest

from gateway.agy_bridge import AgyBridge, AgyEvent
from gateway.bot import AgyTelegramBot
from gateway.config import Config
from gateway.web_ui import WebUIServer


@pytest.fixture
def web_bot(tmp_path: Path) -> AgyTelegramBot:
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
        web_ui_token="test-secret-token",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
        gemini_fallback_file=str(tmp_path / "gemini_fallback.json"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 201})
    bot.client.edit_message_text = AsyncMock(return_value={"message_id": 201})
    bot.client.send_document = AsyncMock(return_value={"message_id": 202})
    bot.client.answer_callback_query = AsyncMock(return_value=True)
    bot.client.pin_chat_message = AsyncMock(return_value=True)
    return bot


@pytest.mark.asyncio
async def test_web_ui_auth_control_board_reports_and_deep_links(web_bot: AgyTelegramBot, tmp_path: Path) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    art_dir = tmp_path / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)
    (art_dir / "sample_report.html").write_text("<!DOCTYPE html><html><body><h1>OK</h1></body></html>", encoding="utf-8")

    # Deep links are omitted when Web UI is not running
    assert web_bot.get_web_ui_link(fragment="/board") == ""
    await web_bot.process_update({"message": {"chat": {"id": 100}, "text": "/web", "message_id": 1}})
    assert "disabled" in web_bot.client.send_message.call_args[1]["text"].lower()

    port = await web_bot.web_ui.start()
    try:
        assert port > 0
        base_url = f"http://127.0.0.1:{port}"

        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            # 1. Unauthenticated API call returns 401
            async with client.get(f"{base_url}/api/state") as resp:
                assert resp.status == 401

            # 2. Opening /?token=... sets HttpOnly cookie and preserves SPA HTML
            async with client.get(f"{base_url}/?token=test-secret-token") as resp:
                assert resp.status == 200
                html_text = await resp.text()
                assert "agy-telegram Web Cockpit" in html_text
                assert 'name="color-scheme" content="light dark"' in html_text
                assert "stripStreamingProtocolTags" in html_text
                assert "Optimistic user message bubble" in html_text

            # Cookie is now attached to subsequent client requests
            async with client.get(f"{base_url}/api/state") as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert any(p["name"] == "demoapp" for p in data["projects"])

            # 3. Project pause/role/init-rule and schedule CRUD work over REST
            async with client.post(f"{base_url}/api/projects/demoapp/status", json={"status": "paused"}) as resp:
                assert resp.status == 200
                assert (await resp.json())["project"]["status"] == "paused"

            async with client.post(f"{base_url}/api/projects/demoapp/role", json={"role": "Demo runner"}) as resp:
                assert resp.status == 200
                assert (await resp.json())["project"]["role"] == "Demo runner"

            async with client.post(f"{base_url}/api/projects/demoapp/init-rule", json={}) as resp:
                assert resp.status == 200
                assert (proj_dir / ".agents" / "rules" / "agy-bus.md").is_file()

            async with client.post(
                f"{base_url}/api/schedules",
                json={"project": "demoapp", "schedule": "30m", "prompt": "Check status", "kind": "heartbeat"},
            ) as resp:
                assert resp.status == 200
                tid = (await resp.json())["task"]["task_id"]

            async with client.post(f"{base_url}/api/schedules/{tid}/toggle", json={}) as resp:
                assert resp.status == 200
                assert (await resp.json())["task"]["enabled"] is False

            async with client.delete(f"{base_url}/api/schedules/{tid}") as resp:
                assert resp.status == 200

            # 4. Reports listing & path traversal protection
            async with client.get(f"{base_url}/api/reports") as resp:
                assert resp.status == 200
                reps = (await resp.json())["reports"]
                assert any(r["filename"] == "sample_report.html" for r in reps)

            async with client.get(f"{base_url}/reports/sample_report.html") as resp:
                assert resp.status == 200
                assert "<h1>OK</h1>" in await resp.text()

            async with client.get(f"{base_url}/reports/..%2Fsessions.json") as resp:
                assert resp.status in (400, 403, 404)

        # 5. Telegram /web, /board, /digest, and bus notify include clickable Web UI deep links
        web_bot.client.send_message.reset_mock()
        await web_bot.process_update({"message": {"chat": {"id": 100}, "text": "/web", "message_id": 2}})
        web_msg = web_bot.client.send_message.call_args[1]["text"]
        assert f"http://127.0.0.1:{port}/?token=test-secret-token#/chat/demoapp" in web_msg
        assert "#/board" not in web_msg

        web_bot.client.send_message.reset_mock()
        await web_bot._handle_bus_notify(100, "demoapp", "alert", "Disk", "Low space")
        notify_msg = web_bot.client.send_message.call_args[1]["text"]
        assert "#/chat/demoapp" in notify_msg
        assert "Open demoapp in Web UI" in notify_msg

        web_bot.client.send_message.reset_mock()
        await web_bot.process_update({"message": {"chat": {"id": 100}, "text": "/digest", "message_id": 3}})
        assert "Open Schedules &amp; Digest in Web UI" in web_bot.client.send_message.call_args[1]["text"]
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_shared_chat_sse_and_token_generation(web_bot: AgyTelegramBot, tmp_path: Path, monkeypatch) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))

    # Also verify auto-generated 0600 token file & auth=none mode
    tok_file = tmp_path / "auto_tok.txt"
    srv_auto = WebUIServer(bot=web_bot, bind_host="127.0.0.1", port=0, token="", token_file=tok_file)
    assert srv_auto.auth_enabled is True and len(srv_auto.auth_token) > 10
    assert stat.S_IMODE(os.stat(tok_file).st_mode) == 0o600

    srv_open = WebUIServer(bot=web_bot, bind_host="127.0.0.1", port=0, token="none", token_file=tmp_path / "unused.txt")
    assert srv_open.auth_enabled is False

    async def mock_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-shared-web-123")
        yield AgyEvent(
            type="tool",
            step_index=2,
            tool_name="view_file",
            tool_state="ACTIVE",
            tool_info={"AbsolutePath": "/tmp/a.py"},
        )
        yield AgyEvent(type="text_delta", text_delta="Hello from Web SSE")
        yield AgyEvent(
            type="result",
            response="Hello from Web SSE\n\n[AGY_VOICE lang=\"en\"]\nSpoken.\n[END_AGY_VOICE]",
            duration_seconds=1.2,
            usage={"total_tokens": 42},
        )

    monkeypatch.setattr(AgyBridge, "run_streaming", mock_stream)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            # Login via POST /api/auth
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # Stream SSE chat turn
            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "Say hello"},
            ) as resp:
                assert resp.status == 200
                raw_sse = await resp.text()

            events = []
            for block in raw_sse.strip().split("\n\n"):
                for line in block.splitlines():
                    if line.startswith("data: "):
                        events.append(json.loads(line[6:]))

            types = [e["type"] for e in events]
            assert types[0] == "start"
            assert "init" in types
            assert "tool" in types
            assert "text_delta" in types
            assert "done" in types
            tool_ev = [e for e in events if e["type"] == "tool"][0]
            assert tool_ev["step_index"] == 2
            assert "<code>" not in tool_ev["summary"]
            done_ev = [e for e in events if e["type"] == "done"][0]
            assert done_ev["text"] == "Hello from Web SSE"

            # Shared SessionManager now holds conversation_id from Web turn
            sess = web_bot.session_manager.get_session(100)
            assert sess.projects["demoapp"]["conversation_id"] == "conv-shared-web-123"
            assert web_bot.session_manager.is_busy(100) is False

            # Shared transcript endpoint shows both user & assistant messages
            async with client.get(f"{base_url}/api/chat/history?project=demoapp") as resp:
                hist = await resp.json()
                assert len(hist["messages"]) == 2
                assert hist["messages"][0]["text"] == "Say hello"
                assert hist["messages"][1]["text"] == "Hello from Web SSE"
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_client_disconnect_mid_turn_completes_and_syncs_telegram(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-disconnect-1")
        started.set()
        await release.wait()
        yield AgyEvent(type="text_delta", text_delta="Completed after disconnect")
        yield AgyEvent(
            type="result",
            response="Completed after disconnect",
            duration_seconds=2.0,
            usage={"total_tokens": 55},
        )

    monkeypatch.setattr(AgyBridge, "run_streaming", slow_stream)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            resp = await client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "Disconnect test"},
            )
            assert resp.status == 200
            first_line = await asyncio.wait_for(resp.content.readline(), timeout=3.0)
            assert b"start" in first_line
            await asyncio.wait_for(started.wait(), timeout=3.0)
            # Simulate mobile browser tab going to background / TCP disconnect
            resp.close()

        # Turn must remain running on server while client is gone
        assert web_bot.session_manager.is_busy(100) is True
        turn_task = web_bot.core._active_turn_tasks.get(100)
        assert turn_task is not None and not turn_task.done()

        # Let the model finish after disconnect
        release.set()
        await asyncio.wait_for(turn_task, timeout=5.0)
        # Allow EventBus -> Telegram sync listener task to flush
        await asyncio.sleep(0.05)

        assert web_bot.session_manager.is_busy(100) is False
        msgs = web_bot.control_plane.list_messages(project="demoapp", limit=10)
        assert len(msgs) == 2
        assert msgs[0]["role"] == "user" and msgs[0]["content"] == "Disconnect test"
        assert msgs[1]["role"] == "assistant" and msgs[1]["content"] == "Completed after disconnect"

        assert web_bot.client.send_message.await_count >= 1
        tg_texts = [c[1]["text"] for c in web_bot.client.send_message.call_args_list]
        assert any("Web Turn" in t and "Completed after disconnect" in t for t in tg_texts)
    finally:
        release.set()
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_privacy_mode_toggle_persists_and_sends_link_only_to_telegram(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    async def secret_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-privacy-1")
        yield AgyEvent(type="text_delta", text_delta="Confidential answer XYZ")
        yield AgyEvent(
            type="result",
            response="Confidential answer XYZ",
            duration_seconds=1.5,
            usage={"total_tokens": 30},
        )

    monkeypatch.setattr(AgyBridge, "run_streaming", secret_stream)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # Initial state defaults to summary (Privacy Mode OFF)
            async with client.get(f"{base_url}/api/state") as resp:
                assert resp.status == 200
                st = await resp.json()
                assert st["privacy_mode"] is False
                assert st["telegram_sync_mode"] == "summary"

            # Toggle Privacy Mode ON from Web UI
            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"privacy_mode": True},
            ) as resp:
                assert resp.status == 200
                res = await resp.json()
                assert res["ok"] is True
                assert res["privacy_mode"] is True
                assert res["telegram_sync_mode"] == "link_only"

            assert web_bot.control_plane.get_setting("telegram_sync_web_turns") == "link_only"

            # Run a sensitive Web UI turn
            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "Top secret salary 999999"},
            ) as resp:
                assert resp.status == 200
                await resp.text()
            await asyncio.sleep(0.05)

            # Web UI history retains the complete prompt and reply
            async with client.get(f"{base_url}/api/chat/history?project=demoapp") as resp:
                hist = await resp.json()
                assert len(hist["messages"]) == 2
                assert hist["messages"][0]["text"] == "Top secret salary 999999"
                assert hist["messages"][1]["text"] == "Confidential answer XYZ"

            # Telegram notification has ONLY the URL link (zero prompt or reply plaintext)
            assert web_bot.client.send_message.await_count >= 1
            tg_msg = web_bot.client.send_message.call_args_list[-1][1]["text"]
            assert "Private Reply" in tg_msg
            assert "#/chat/demoapp" in tg_msg
            assert "Top secret" not in tg_msg
            assert "999999" not in tg_msg
            assert "Confidential" not in tg_msg
            assert "XYZ" not in tg_msg

            # Toggle Privacy Mode OFF -> restores summary
            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"privacy_mode": False},
            ) as resp:
                assert resp.status == 200
                res = await resp.json()
                assert res["privacy_mode"] is False
                assert res["telegram_sync_mode"] == "summary"

            # Explicit mode "off" and invalid mode validation
            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"mode": "off"},
            ) as resp:
                assert resp.status == 200
                assert (await resp.json())["telegram_sync_mode"] == "off"

            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"mode": "bogus_mode"},
            ) as resp:
                assert resp.status == 400
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_session_settings_usage_reset_and_project_crud(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)
    web_bot.session_manager.set_conversation_id(100, "conv-existing-1")
    web_bot.session_manager.record_turn_stats(100, turn_tokens=120, turn_duration=2.5)

    async def fake_fetch_models(agy_bin=None, force_refresh=False, timeout=6.0):
        return [
            {"id": "gemini-flash", "label": "Gemini Flash"},
            {"id": "gemini-pro", "label": "Gemini Pro"},
        ]

    monkeypatch.setattr("gateway.web_ui.fetch_agy_models", fake_fetch_models)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # 1. Model list discovery
            async with client.get(f"{base_url}/api/models") as resp:
                assert resp.status == 200
                mdata = await resp.json()
                assert [m["id"] for m in mdata["models"]] == ["gemini-flash", "gemini-pro"]

            # 2. Update session knobs silently (no Telegram chat spam)
            async with client.post(
                f"{base_url}/api/settings/session",
                json={
                    "model": "gemini-pro",
                    "effort": "low",
                    "permission_preset": "turbo",
                    "busy_mode": "queue",
                },
            ) as resp:
                assert resp.status == 200
                sdata = await resp.json()
                assert sdata["usage"]["model"] == "gemini-pro"
                assert sdata["usage"]["effort"] == "low"
                assert sdata["usage"]["permission_preset"] == "turbo"
                assert sdata["usage"]["busy_mode"] == "queue"
                assert sdata["usage"]["turns"] == 1
                assert sdata["usage"]["tokens"] == 120

            sess = web_bot.session_manager.get_session(100)
            assert sess.model == "gemini-pro"
            assert sess.effort == "low"
            assert sess.get_permission_preset("demoapp") == "turbo"
            assert sess.busy_mode == "queue"
            web_bot.client.send_message.assert_not_called()

            # Invalid effort / permission returns 400
            async with client.post(f"{base_url}/api/settings/session", json={"effort": "ultra"}) as resp:
                assert resp.status == 400
            async with client.post(f"{base_url}/api/settings/session", json={"permission_preset": "root"}) as resp:
                assert resp.status == 400

            # 3. Reset conversation
            async with client.post(f"{base_url}/api/chat/reset", json={}) as resp:
                assert resp.status == 200
                rdata = await resp.json()
                assert rdata["usage"]["turns"] == 0
            assert web_bot.session_manager.get_session(100).conversation_id is None

            # 4. Create & Delete project
            new_dir = tmp_path / "newapp"
            new_dir.mkdir()
            async with client.post(
                f"{base_url}/api/projects",
                json={"name": "newapp", "path": str(new_dir), "init_rule": True},
            ) as resp:
                assert resp.status == 200
                cdata = await resp.json()
                assert cdata["project"]["name"] == "newapp"
            assert (new_dir / ".agents" / "rules" / "agy-bus.md").is_file()

            # Non-existent directory rejected cleanly
            async with client.post(
                f"{base_url}/api/projects",
                json={"name": "badapp", "path": str(tmp_path / "missing_dir")},
            ) as resp:
                assert resp.status == 400

            async with client.delete(f"{base_url}/api/projects/newapp") as resp:
                assert resp.status == 200
                assert (await resp.json())["deleted"] == "newapp"
            assert "newapp" not in web_bot.session_manager.get_session(100).projects
            assert web_bot.control_plane.get_project("newapp") is None
            web_bot.client.send_message.assert_not_called()
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_workspace_file_browser_viewer_and_security(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
) -> None:
    proj_dir = tmp_path / "demoapp"
    (proj_dir / "src").mkdir(parents=True)
    (proj_dir / "src" / "app.py").write_text("def greet():\n    return 'hi'\n", encoding="utf-8")
    (proj_dir / "README.md").write_text("# Demo\n\nHello world\n", encoding="utf-8")
    (proj_dir / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (proj_dir / ".env").write_text("BOT_TOKEN=secret\n", encoding="utf-8")
    (proj_dir / ".env.example").write_text("BOT_TOKEN=placeholder\n", encoding="utf-8")

    outside = tmp_path / "secret.txt"
    outside.write_text("do not leak", encoding="utf-8")

    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.control_plane.register_project("demoapp", str(proj_dir), chat_id=100)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # 1. Root listing omits .env but includes .env.example, src/, README.md
            async with client.get(f"{base_url}/api/files?project=demoapp") as resp:
                assert resp.status == 200
                flist = await resp.json()
                names = [e["name"] for e in flist["entries"]]
                assert "src" in names
                assert "README.md" in names
                assert ".env.example" in names
                assert ".env" not in names

            # Subdirectory listing
            async with client.get(f"{base_url}/api/files?project=demoapp&path=src") as resp:
                assert resp.status == 200
                sub = await resp.json()
                assert sub["path"] == "src"
                assert sub["entries"][0]["rel_path"] == "src/app.py"

            # 2. Pygments / HTML view renders code & media preview cleanly
            async with client.get(f"{base_url}/api/files/view?project=demoapp&path=src/app.py") as resp:
                assert resp.status == 200
                view_html = await resp.text()
                assert "greet" in view_html
                assert "<html" in view_html.lower()

            async with client.get(f"{base_url}/api/files/view?project=demoapp&path=logo.png") as resp:
                assert resp.status == 200
                img_html = await resp.text()
                assert "logo.png" in img_html

            # 3. Raw download & inline serving
            async with client.get(f"{base_url}/api/files/raw?project=demoapp&path=src/app.py&download=1") as resp:
                assert resp.status == 200
                assert "attachment" in resp.headers.get("Content-Disposition", "")
                assert "def greet" in await resp.text()

            # 4. Path traversal & .env blocking
            for bad_url in (
                f"{base_url}/api/files?project=demoapp&path=../",
                f"{base_url}/api/files/view?project=demoapp&path=../secret.txt",
                f"{base_url}/api/files/raw?project=demoapp&path=.env",
                f"{base_url}/api/files/view?project=demoapp&path=.env",
            ):
                async with client.get(bad_url) as resp:
                    assert resp.status in (400, 403)
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_voice_audio_endpoint_synthesizes_and_caches_mp3(
    web_bot: AgyTelegramBot,
    monkeypatch,
) -> None:
    rec = web_bot.control_plane.record_message(
        project="demoapp",
        role="assistant",
        content="Hello world **markdown**",
        source="web",
        voice={"text": "Spoken summary text", "lang": "en"},
    )
    msg_id = int(rec["id"])

    synth_calls: list[tuple[str, str]] = []

    async def fake_synth_mp3(text: str, lang: str = "zh", output_path=None, **kwargs):
        synth_calls.append((text, lang))
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"ID3dummy-mp3-bytes")
        return p

    monkeypatch.setattr("gateway.web_ui.synthesize_voice_mp3", fake_synth_mp3)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # First fetch synthesizes MP3 on demand
            async with client.get(f"{base_url}/api/voice/{msg_id}") as resp:
                assert resp.status == 200
                assert "audio/mpeg" in resp.headers.get("Content-Type", "")
                assert (await resp.read()) == b"ID3dummy-mp3-bytes"
            assert synth_calls == [("Spoken summary text", "en")]

            # Second fetch serves directly from disk cache without re-synthesizing
            async with client.get(f"{base_url}/api/voice/{msg_id}") as resp:
                assert resp.status == 200
                assert (await resp.read()) == b"ID3dummy-mp3-bytes"
            assert len(synth_calls) == 1

            # Missing message ID returns 404
            async with client.get(f"{base_url}/api/voice/999999") as resp:
                assert resp.status == 404
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_chat_file_upload_attachment_prompt_and_security(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))

    captured_prompts = []

    async def mock_stream(self, prompt, **kwargs):
        captured_prompts.append(prompt)
        yield AgyEvent(type="init", conversation_id="conv-upload-1")
        yield AgyEvent(type="result", response="Got your file", duration_seconds=0.1, usage={})

    monkeypatch.setattr(AgyBridge, "run_streaming", mock_stream)
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"

        # Unauthenticated upload and download are rejected
        async with aiohttp.ClientSession() as anon:
            form = aiohttp.FormData()
            form.add_field("file", b"x", filename="a.txt", content_type="text/plain")
            async with anon.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 401
            async with anon.get(f"{base_url}/api/uploads/web_1700000000_abcdef_a.txt") as resp:
                assert resp.status == 401

        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # 1. Image upload with a hostile filename is sanitized and stored under runtime/documents
            form = aiohttp.FormData()
            form.add_field("file", png_bytes, filename="../../etc/pho to!.png", content_type="image/png")
            async with client.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 200
                img = await resp.json()
            assert img["ok"] is True
            assert img["is_image"] is True
            assert img["mime_type"] == "image/png"
            assert img["size"] == len(png_bytes)
            assert "/" not in img["filename"] and ".." not in img["filename"]
            stored = Path(img["abs_path"])
            assert stored.parent == (tmp_path / "documents").resolve()
            assert stored.read_bytes() == png_bytes
            assert stat.S_IMODE(os.stat(stored).st_mode) == 0o600

            # 2. Document upload
            form = aiohttp.FormData()
            form.add_field("file", b"hello,world\n1,2\n", filename="data.csv", content_type="text/csv")
            async with client.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 200
                doc = await resp.json()
            assert doc["is_image"] is False
            assert doc["filename"] == "data.csv"

            # 3. Serving: image inline, document as attachment, hardened headers
            async with client.get(f"{base_url}{img['preview_url']}") as resp:
                assert resp.status == 200
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"
                assert "attachment" not in resp.headers.get("Content-Disposition", "")
                assert (await resp.read()) == png_bytes
            async with client.get(f"{base_url}{doc['preview_url']}") as resp:
                assert resp.status == 200
                assert "attachment" in resp.headers.get("Content-Disposition", "")

            # 4. Telegram documents and path traversal are never exposed
            (tmp_path / "documents" / "doc_100_secret.txt").write_text("telegram private", encoding="utf-8")
            for bad in ("doc_100_secret.txt", "..%2Fsessions.json", "web_1_x_y"):
                async with client.get(f"{base_url}/api/uploads/{bad}") as resp:
                    assert resp.status == 404

            # 5. Empty file, missing field, and wrong content type are rejected
            form = aiohttp.FormData()
            form.add_field("file", b"", filename="empty.txt", content_type="text/plain")
            async with client.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 400
            form = aiohttp.FormData()
            form.add_field("other", b"abc", filename="x.txt", content_type="text/plain")
            async with client.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 400
            async with client.post(f"{base_url}/api/chat/upload", json={"a": 1}) as resp:
                assert resp.status == 400

            # 6. Oversized upload is rejected with 413 and leaves no partial file behind
            monkeypatch.setattr("gateway.web_ui.MAX_UPLOAD_BYTES", 1024)
            before = sorted(p.name for p in (tmp_path / "documents").iterdir())
            form = aiohttp.FormData()
            form.add_field("file", b"z" * 4096, filename="big.bin", content_type="application/octet-stream")
            async with client.post(f"{base_url}/api/chat/upload", data=form) as resp:
                assert resp.status == 413
            assert sorted(p.name for p in (tmp_path / "documents").iterdir()) == before

            # 7. Forged attachment ids are rejected before any turn starts
            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "x", "attachments": ["../../etc/passwd"]},
            ) as resp:
                assert resp.status == 400
            assert captured_prompts == []

            # 8. Sending with attachments (and no caption) builds the standard attachment prompt
            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "", "attachments": [img["id"], doc["id"]]},
            ) as resp:
                assert resp.status == 200
                await resp.text()
            assert len(captured_prompts) == 1
            sent = captured_prompts[0]
            assert "[User Uploaded Files: 2]" in sent
            assert f"Local File Path: {img['abs_path']}" in sent
            assert "Original File Name: data.csv" in sent
            assert "MIME Type: image/png" in sent

            # 9. Caption is preserved alongside a single attachment
            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "What is in this?", "attachments": [doc["id"]]},
            ) as resp:
                assert resp.status == 200
                await resp.text()
            assert "[User Uploaded File]" in captured_prompts[1]
            assert "User Instructions/Caption: What is in this?" in captured_prompts[1]

            # 10. Empty prompt without attachments is still rejected
            async with client.post(f"{base_url}/api/chat/send", json={"project": "demoapp", "prompt": ""}) as resp:
                assert resp.status == 400
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_skills_and_artifacts_panel_endpoints(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))

    # Artifacts live outside the project workspace (like the Antigravity brain directory)
    brain_like = tmp_path / "brain_store"
    brain_like.mkdir()
    plan_md = brain_like / "plan.md"
    plan_md.write_text("# Plan\n\n- step one\n", encoding="utf-8")
    report_html = brain_like / "report.html"
    report_html.write_text("<!DOCTYPE html><html><body><h1>Report</h1></body></html>", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("do not leak", encoding="utf-8")

    collect_calls = []

    def fake_collect(conversation_id, workspace_path):
        collect_calls.append((conversation_id, workspace_path))
        return [
            {"name": "plan.md", "path": plan_md, "size": plan_md.stat().st_size, "mtime": 2000.0, "source": "brain"},
            {"name": "report.html", "path": report_html, "size": report_html.stat().st_size, "mtime": 1000.0, "source": "workspace"},
        ]

    monkeypatch.setattr("gateway.web_ui._collect_conversation_artifacts", fake_collect)

    skill_calls = []

    async def fake_readonly(agy_bin, slash_cmd):
        skill_calls.append(slash_cmd)
        return {
            "command": {
                "data": {
                    "skills": [
                        {"name": "review", "description": "Review code"},
                        {"name": "firebase:auth", "description": "Auth help", "plugin": "firebase"},
                        {"name": "firebase:hosting", "description": "Hosting help", "plugin": "firebase"},
                        {"description": "nameless entries are dropped"},
                    ]
                }
            }
        }

    monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", fake_readonly)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"

        async with aiohttp.ClientSession() as anon:
            for path in ("/api/skills", "/api/artifacts", "/api/artifacts/view/" + "a" * 20, "/api/artifacts/raw/" + "a" * 20):
                async with anon.get(f"{base_url}{path}") as resp:
                    assert resp.status == 401

        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # 1. Skills: grouped counts, nameless entries dropped, cached until refresh=1
            async with client.get(f"{base_url}/api/skills") as resp:
                assert resp.status == 200
                sk = await resp.json()
            assert sk["count"] == 3
            assert sk["builtin_count"] == 1
            assert sk["plugin_count"] == 1
            assert {s["name"] for s in sk["skills"]} == {"review", "firebase:auth", "firebase:hosting"}
            async with client.get(f"{base_url}/api/skills") as resp:
                assert resp.status == 200
            assert skill_calls == ["/skills"]
            async with client.get(f"{base_url}/api/skills?refresh=1") as resp:
                assert resp.status == 200
            assert skill_calls == ["/skills", "/skills"]

            # 2. Artifact list exposes opaque keys and never leaks absolute paths
            async with client.get(f"{base_url}/api/artifacts?project=demoapp") as resp:
                assert resp.status == 200
                raw_text = await resp.text()
            assert str(tmp_path) not in raw_text
            listing = json.loads(raw_text)
            assert listing["project"] == "demoapp"
            assert [a["name"] for a in listing["artifacts"]] == ["plan.md", "report.html"]
            plan, report = listing["artifacts"]
            assert plan["source"] == "brain" and report["source"] == "workspace"
            assert len(plan["key"]) == 20
            assert collect_calls[-1][1] == str(proj_dir)

            # 3. Markdown artifact renders to HTML; HTML artifact is served sandboxed
            async with client.get(f"{base_url}{plan['view_url']}") as resp:
                assert resp.status == 200
                assert "text/html" in resp.headers.get("Content-Type", "")
                assert "step one" in await resp.text()
            async with client.get(f"{base_url}{report['view_url']}") as resp:
                assert resp.status == 200
                assert "sandbox" in resp.headers.get("Content-Security-Policy", "")
                assert "<h1>Report</h1>" in await resp.text()

            # 4. Raw download is an attachment with the original bytes
            async with client.get(f"{base_url}{plan['download_url']}") as resp:
                assert resp.status == 200
                assert "attachment" in resp.headers.get("Content-Disposition", "")
                assert (await resp.read()) == plan_md.read_bytes()

            # 5. Unknown, malformed, and traversal keys never reach the filesystem
            for bad in ("0" * 20, "short", "..%2F..%2Fsecret.txt", "A" * 20, "z" * 20):
                for kind in ("view", "raw"):
                    async with client.get(f"{base_url}/api/artifacts/{kind}/{bad}?project=demoapp") as resp:
                        assert resp.status == 404

            # 6. Skills command failure with no cache yields an empty (not erroring) list
            web_bot.web_ui._skills_cache = None

            async def failing_readonly(agy_bin, slash_cmd):
                return None

            monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", failing_readonly)
            async with client.get(f"{base_url}/api/skills?refresh=1") as resp:
                assert resp.status == 200
                empty = await resp.json()
            assert empty["skills"] == [] and empty["count"] == 0
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_usage_endpoint_reports_used_and_remaining_quota(
    web_bot: AgyTelegramBot,
    monkeypatch,
) -> None:
    calls = []

    async def fake_readonly(agy_bin, slash_cmd):
        calls.append(slash_cmd)
        if slash_cmd == "/usage":
            return {"command": {"data": {"groups": [
                {"name": "Gemini Models", "buckets": [
                    {"name": "Flash", "remaining_fraction": 0.25, "reset_time": "2026-12-10T00:00:00Z"},
                    {"name": "Pro", "remaining_fraction": 1.7},
                ]},
            ]}}}
        return {"command": {"data": {"remaining_credits": 1234}}}

    monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", fake_readonly)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession() as anon:
            async with anon.get(f"{base_url}/api/usage") as resp:
                assert resp.status == 401

        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            async with client.get(f"{base_url}/api/usage") as resp:
                assert resp.status == 200
                data = await resp.json()
            buckets = data["quota"]["groups"][0]["buckets"]
            assert buckets[0]["remaining_pct"] == 25.0 and buckets[0]["used_pct"] == 75.0
            assert buckets[0]["reset"]
            assert buckets[1]["remaining_pct"] == 100.0 and buckets[1]["used_pct"] == 0.0
            assert data["quota"]["credits"] == 1234
            assert {"turns", "tokens", "duration", "project"} <= set(data["session"])

            # Cached on repeat; refresh=1 re-queries agy
            async with client.get(f"{base_url}/api/usage") as resp:
                assert resp.status == 200
            assert calls == ["/usage", "/credits"]
            async with client.get(f"{base_url}/api/usage?refresh=1") as resp:
                assert resp.status == 200
            assert calls == ["/usage", "/credits", "/usage", "/credits"]

            # agy failure with no usable cache yields available=False, not an error
            web_bot.web_ui._quota_cache = None

            async def failing(agy_bin, slash_cmd):
                return None

            monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", failing)
            async with client.get(f"{base_url}/api/usage?refresh=1") as resp:
                assert resp.status == 200
                bad = await resp.json()
            assert bad["quota"]["available"] is False and bad["quota"]["groups"] == []
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_reply_meta_persists_model_effort_tokens_and_quota(
    web_bot: AgyTelegramBot,
    tmp_path: Path,
    monkeypatch,
) -> None:
    proj_dir = tmp_path / "demoapp"
    proj_dir.mkdir()
    web_bot.session_manager.create_project(100, "demoapp", str(proj_dir))
    web_bot.session_manager.set_model(100, "claude-sonnet-5-5-medium")
    web_bot.session_manager.set_effort(100, "high")

    async def fake_readonly(agy_bin, slash_cmd):
        return {"command": {"data": {"groups": [
            {"name": "Gemini Models", "buckets": [
                {"name": "Weekly Limit Remaining", "remaining_fraction": 0.90},
                {"name": "Five Hour Limit Remaining", "remaining_fraction": 0.80},
            ]},
            {"name": "Claude and GPT models", "buckets": [
                {"name": "Weekly Limit Remaining", "remaining_fraction": 0.24},
                {"name": "Five Hour Limit Remaining", "remaining_fraction": 0.47},
            ]},
        ]}}}

    monkeypatch.setattr("gateway.web_ui._run_agy_readonly_cmd", fake_readonly)

    async def mock_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-meta-1")
        yield AgyEvent(
            type="result",
            response="Reply with quota metadata.",
            duration_seconds=0.3,
            usage={"total_tokens": 12500},
        )

    monkeypatch.setattr(AgyBridge, "run_streaming", mock_stream)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            async with client.post(
                f"{base_url}/api/chat/send",
                json={"project": "demoapp", "prompt": "Check meta"},
            ) as resp:
                assert resp.status == 200
                raw_sse = await resp.text()

            events = []
            for block in raw_sse.strip().split("\n\n"):
                for line in block.splitlines():
                    if line.startswith("data: "):
                        events.append(json.loads(line[6:]))
            done_ev = [e for e in events if e["type"] == "done"][0]
            meta = done_ev["meta"]
            assert meta["model"] == "claude-sonnet-5-5-medium"
            assert meta["effort"] == "high"
            assert meta["permission_preset"] == "auto"
            assert meta["tokens"] == 12500
            assert meta["conv_tokens"] >= 12500
            assert meta["quota_5h"] == 47.0
            assert meta["quota_5d"] == 24.0

            async with client.get(f"{base_url}/api/chat/history?project=demoapp") as resp:
                hist = await resp.json()
            asst_msg = [m for m in hist["messages"] if m["role"] == "assistant"][-1]
            assert asst_msg["meta"] == meta
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_per_project_model_and_effort_override(web_bot: AgyTelegramBot, tmp_path: Path) -> None:
    p1 = tmp_path / "bot_one"
    p2 = tmp_path / "proj_two"
    p1.mkdir()
    p2.mkdir()
    web_bot.session_manager.create_project(100, "bot_one", str(p1))
    web_bot.session_manager.create_project(100, "proj_two", str(p2))
    web_bot.control_plane.register_project("bot_one", str(p1), chat_id=100, project_type="bot")
    web_bot.control_plane.register_project("proj_two", str(p2), chat_id=100, project_type="project")
    web_bot.session_manager.set_model(100, "gemini-4-hydrogen")
    web_bot.session_manager.set_effort(100, "medium")

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # Override only bot_one
            async with client.post(
                f"{base_url}/api/settings/session",
                json={"project": "bot_one", "model": "gemini-helium", "effort": "high", "permission_preset": "turbo"},
            ) as resp:
                assert resp.status == 200

            async with client.get(f"{base_url}/api/state") as resp:
                st = await resp.json()
            by_name = {p["name"]: p for p in st["projects"]}
            assert by_name["bot_one"]["model_override"] == "gemini-helium"
            assert by_name["bot_one"]["effort_override"] == "high"
            assert by_name["bot_one"]["effective_model"] == "gemini-helium"
            assert by_name["bot_one"]["effective_effort"] == "high"
            assert by_name["bot_one"]["permission_preset"] == "turbo"

            # proj_two inherits global defaults unchanged
            assert by_name["proj_two"]["model_override"] == ""
            assert by_name["proj_two"]["effort_override"] == ""
            assert by_name["proj_two"]["effective_model"] == "gemini-4-hydrogen"
            assert by_name["proj_two"]["effective_effort"] == "medium"

            # Clearing override restores global inheritance
            async with client.post(
                f"{base_url}/api/settings/session",
                json={"project": "bot_one", "model": "", "effort": ""},
            ) as resp:
                assert resp.status == 200

            async with client.get(f"{base_url}/api/state") as resp:
                st2 = await resp.json()
            by_name2 = {p["name"]: p for p in st2["projects"]}
            assert by_name2["bot_one"]["model_override"] == ""
            assert by_name2["bot_one"]["effective_model"] == "gemini-4-hydrogen"
            assert by_name2["bot_one"]["effective_effort"] == "medium"

            # Per-project Telegram notification sync override (bot_one=off, proj_two inherits global)
            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"project": "bot_one", "mode": "off"},
            ) as resp:
                assert resp.status == 200
                sync_res = await resp.json()
                assert sync_res["telegram_sync_mode"] == "off"
                assert sync_res["telegram_sync_override"] == "off"

            async with client.get(f"{base_url}/api/state") as resp:
                st3 = await resp.json()
            by_name3 = {p["name"]: p for p in st3["projects"]}
            assert by_name3["bot_one"]["telegram_sync_mode"] == "off"
            assert by_name3["bot_one"]["telegram_sync_override"] == "off"
            assert by_name3["proj_two"]["telegram_sync_override"] == ""
            assert by_name3["proj_two"]["telegram_sync_mode"] == st3["telegram_sync_mode"]

            # Clearing per-project override restores inheritance
            async with client.post(
                f"{base_url}/api/settings/telegram-sync",
                json={"project": "bot_one", "mode": ""},
            ) as resp:
                assert resp.status == 200
                sync_clr = await resp.json()
                assert sync_clr["telegram_sync_override"] == ""
                assert sync_clr["telegram_sync_mode"] == st3["telegram_sync_mode"]
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_boot_id_in_state_and_sse_connected(web_bot: AgyTelegramBot) -> None:
    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200
            async with client.get(f"{base_url}/api/state") as resp:
                assert resp.status == 200
                state_data = await resp.json()
                assert state_data["boot_id"] == web_bot.web_ui.boot_id
            async with client.get(f"{base_url}/api/events") as resp:
                assert resp.status == 200
                line = await resp.content.readline()
                ev = json.loads(line.decode("utf-8").removeprefix("data: ").strip())
                assert ev["type"] == "connected"
                assert ev["boot_id"] == web_bot.web_ui.boot_id
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_host_mode_switch_lan_and_tailscale(web_bot: AgyTelegramBot, monkeypatch) -> None:
    monkeypatch.setattr("gateway.web_ui.detect_lan_ip", lambda: "192.168.1.50")
    monkeypatch.setattr("gateway.web_ui.detect_tailscale_ip", lambda: "100.64.0.9")
    monkeypatch.setattr("gateway.lan_media.detect_lan_ip", lambda: "192.168.1.50")
    monkeypatch.setattr("gateway.lan_media.detect_tailscale_ip", lambda: "100.64.0.9")
    web_bot.web_ui.public_host = "tailscale"

    port = await web_bot.web_ui.start()
    web_bot.web_ui.bind_host = "0.0.0.0"
    try:
        assert web_bot.web_ui.resolve_public_host() == "100.64.0.9"

        sent = []
        edited = []

        async def fake_send(chat_id, text, reply_markup=None, **kwargs):
            sent.append((text, reply_markup))

        async def fake_edit(chat_id, message_id, text, reply_markup=None, **kwargs):
            edited.append((message_id, text, reply_markup))

        async def fake_answer(cq_id, text="", show_alert=False):
            return True

        monkeypatch.setattr(web_bot, "_safe_send_message", fake_send)
        monkeypatch.setattr(web_bot, "_safe_edit_message_text", fake_edit)
        monkeypatch.setattr(web_bot, "_safe_answer_callback_query", fake_answer)

        await web_bot.handle_cmd_web(100, "lan")
        assert web_bot.web_ui.resolve_public_host() == "192.168.1.50"
        assert "192.168.1.50" in sent[-1][0]
        assert "100.64.0.9" in sent[-1][0]
        assert sent[-1][1] is None

        await web_bot.handle_callback_query({
            "id": "cq-1",
            "data": "webhost:tailscale",
            "message": {"message_id": 42, "chat": {"id": 100}},
        })
        assert web_bot.web_ui.resolve_public_host() == "100.64.0.9"
        assert edited and edited[-1][0] == 42 and "100.64.0.9" in edited[-1][1]
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_tts_voice_selection_persists_and_applies_to_audio(
    web_bot: AgyTelegramBot,
    monkeypatch,
) -> None:
    rec = web_bot.control_plane.record_message(
        project="demoapp",
        role="assistant",
        content="Voice test",
        source="web",
        voice={"text": "Testing custom voice", "lang": "en"},
    )
    msg_id = int(rec["id"])
    captured_voices: list[str] = []

    async def fake_synth_mp3(text: str, lang: str = "zh", output_path=None, voice=None, **kwargs):
        captured_voices.append(str(voice or ""))
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"ID3dummy")
        return p

    monkeypatch.setattr("gateway.web_ui.synthesize_voice_mp3", fake_synth_mp3)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            async with client.post(
                f"{base_url}/api/settings/session",
                json={"tts_voice_zh": "zh-CN-YunxiNeural", "tts_voice_en": "en-US-AriaNeural"},
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["tts_voice_zh"] == "zh-CN-YunxiNeural"
                assert data["tts_voice_en"] == "en-US-AriaNeural"

            async with client.get(f"{base_url}/api/state") as resp:
                st = await resp.json()
                assert st["tts_voice_zh"] == "zh-CN-YunxiNeural"
                assert st["tts_voice_en"] == "en-US-AriaNeural"
                assert len(st["tts_voices"]["zh"]) >= 2 and len(st["tts_voices"]["en"]) >= 2

            async with client.get(f"{base_url}/api/voice/{msg_id}") as resp:
                assert resp.status == 200
            assert captured_voices == ["en-US-AriaNeural"]

            async with client.post(
                f"{base_url}/api/settings/session",
                json={"tts_voice_zh": "invalid-voice"},
            ) as resp:
                assert resp.status == 400
    finally:
        await web_bot.web_ui.stop()


def test_web_ui_template_hides_agy_voice_in_history_and_done():
    from gateway.web_ui_template import render_web_ui_spa

    html = render_web_ui_spa(auth_required=False)
    assert 'm.role === "assistant" ? stripStreamingProtocolTags(m.text, false) : m.text' in html
    assert "cleanedDone ? renderMarkdown(cleanedDone) : \"\"" in html
    assert "stripStreamingProtocolTags(text, isStreaming = true)" in html


def test_web_ui_template_per_project_composer_and_default_project_selection():
    from gateway.web_ui_template import render_web_ui_spa

    html = render_web_ui_spa(auth_required=False)
    # Per-project streaming state & composer control sync
    assert "streamingProjects: new Set()" in html
    assert "function isProjectStreaming(proj = state.activeProject)" in html
    assert "function syncChatComposerControls(proj = state.activeProject)" in html
    assert "state.isStreaming" not in html
    # Default project prioritizes running project or server active_project over projects[0]
    assert "state.activeProject = activeRunning || runningList[0] || serverActive ||" in html


@pytest.mark.asyncio
async def test_web_ui_chat_history_busy_is_per_project(web_bot, tmp_path):
    p2 = tmp_path / "proj2"
    p2.mkdir()
    web_bot.core.create_project(100, "proj2", str(p2))
    # Simulate demoapp actively running while proj2 is idle
    pkey_demo = web_bot.core._project_key(100, "demoapp")
    web_bot.core._busy_projects.add(pkey_demo)
    web_bot.session_manager.set_busy(100, True)

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            async with client.get(f"{base_url}/api/chat/history?project=demoapp") as resp:
                assert resp.status == 200
                data_demo = await resp.json()
                assert data_demo["busy"] is True

            async with client.get(f"{base_url}/api/chat/history?project=proj2") as resp:
                assert resp.status == 200
                data_proj2 = await resp.json()
                assert data_proj2["busy"] is False
    finally:
        web_bot.core._busy_projects.discard(pkey_demo)
        web_bot.session_manager.set_busy(100, False)
        await web_bot.web_ui.stop()


def test_web_ui_template_markdown_table_rendering():
    import shutil
    import subprocess
    from gateway.web_ui_template import render_web_ui_spa

    html = render_web_ui_spa(auth_required=False)
    assert "-(2,)" not in html
    assert 's.includes("|")' in html

    node_bin = shutil.which("node")
    if node_bin:
        start = html.index("function esc(str)")
        end = html.index("function renderActionChipsHtml")
        js_snippet = html[start:end]
        script = (
            "const window = {};\n"
            + js_snippet
            + "\nconst out = renderMarkdown('| Name | Size |\\n| --- | ---: |\\n| cache | 1.2G |\\n| logs | 400M |');"
            + "\nif (!out.includes('<table class=\"md-table\">') || !out.includes('<th>Name</th>') || !out.includes('<td>1.2G</td>')) {"
            + "\n  console.error('Unexpected renderMarkdown output:', out);"
            + "\n  process.exit(1);"
            + "\n}\n"
        )
        res = subprocess.run([node_bin, "-e", script], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr or res.stdout


@pytest.mark.asyncio
async def test_web_ui_restart_endpoint_and_button(web_bot, monkeypatch):
    from gateway.web_ui_template import render_web_ui_spa

    html = render_web_ui_spa(auth_required=False)
    assert 'id="btn-restart-gateway"' in html
    assert '"/api/restart"' in html

    called = []
    monkeypatch.setattr(
        web_bot,
        "request_gateway_restart",
        lambda defer_if_busy=True: called.append(defer_if_busy) or {"ok": True, "queued": False, "message": "Restarting"},
    )

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200
            async with client.post(f"{base_url}/api/restart", json={}) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert data["queued"] is False
            assert called == [True]
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_chat_reset_targets_selected_project(web_bot, tmp_path):
    from gateway.web_ui_template import render_web_ui_spa

    html = render_web_ui_spa(auth_required=False)
    assert "🆕 Reset ${p}" in html
    assert "JSON.stringify({ project: proj })" in html

    p1 = tmp_path / "proj1"
    p1.mkdir()
    p2 = tmp_path / "proj2"
    p2.mkdir()
    web_bot.core.create_project(100, "proj1", str(p1))
    web_bot.core.create_project(100, "proj2", str(p2))
    web_bot.session_manager.set_conversation_id(100, "conv-proj2-111", project_name="proj2")
    web_bot.session_manager.open_project(100, "proj1")
    web_bot.session_manager.set_conversation_id(100, "conv-proj1-222", project_name="proj1")

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200
            async with client.post(f"{base_url}/api/chat/reset", json={"project": "proj2"}) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert data["project"] == "proj2"

        sess = web_bot.session_manager.get_session(100)
        assert sess.projects["proj2"]["conversation_id"] is None
        assert sess.projects["proj1"]["conversation_id"] == "conv-proj1-222"
    finally:
        await web_bot.web_ui.stop()


@pytest.mark.asyncio
async def test_web_ui_preview_toolbar_has_download_and_close(web_bot, tmp_path):
    proj_dir = tmp_path / "model3d"
    proj_dir.mkdir()
    sample_html = proj_dir / "viewer.html"
    sample_html.write_text("<!DOCTYPE html><html><body><h1>3D Viewer</h1></body></html>", encoding="utf-8")
    web_bot.core.create_project(100, "model3d", str(proj_dir))

    art_dir = web_bot.web_ui._artifacts_dir()
    art_dir.mkdir(parents=True, exist_ok=True)
    report_html = art_dir / "report_3d.html"
    report_html.write_text("<!DOCTYPE html><html><body><h1>Report</h1></body></html>", encoding="utf-8")

    port = await web_bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.post(f"{base_url}/api/auth", json={"token": "test-secret-token"}) as resp:
                assert resp.status == 200

            # 1. File preview has both non-overlapping Download and Close buttons
            async with client.get(f"{base_url}/api/files/view?project=model3d&path=viewer.html") as resp:
                assert resp.status == 200
                body = await resp.text()
                assert 'id="agy-preview-controls"' in body
                assert 'id="agy-preview-download-btn"' in body
                assert 'id="agy-preview-close-btn"' in body
                assert "download=1" in body

            # 2. Report preview has both Download and Close buttons, and ?download=1 returns attachment
            async with client.get(f"{base_url}/reports/report_3d.html") as resp:
                assert resp.status == 200
                rbody = await resp.text()
                assert 'id="agy-preview-controls"' in rbody
                assert 'id="agy-preview-download-btn"' in rbody
                assert 'id="agy-preview-close-btn"' in rbody
                assert "/reports/report_3d.html?download=1" in rbody

            async with client.get(f"{base_url}/reports/report_3d.html?download=1") as resp:
                assert resp.status == 200
                assert "attachment" in resp.headers.get("Content-Disposition", "")
    finally:
        await web_bot.web_ui.stop()
