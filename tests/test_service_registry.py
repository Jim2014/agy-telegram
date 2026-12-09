"""Unit and integration tests for gateway.service_registry, agy-bus service, and /web app links."""

from __future__ import annotations

import asyncio
import json
import socket
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock

import aiohttp
import pytest

from gateway import service_registry
from gateway.bot import AgyTelegramBot
from gateway.bus_cli import _build_parser, _build_request_payload, _format_human_output, send_bus_request
from gateway.bus_server import BusServer
from gateway.config import Config
from gateway.control_plane import ControlPlaneDB
from gateway.scheduler import TaskScheduler


def test_service_registry_discovery_probe_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    proj_file = tmp_path / "app_json"
    proj_file.mkdir()
    (proj_file / ".agy-service.json").write_text(
        json.dumps({"port": 8899, "path": "ui", "desc": "Todo manager"}),
        encoding="utf-8",
    )
    res_file = service_registry.discover_project_service(str(proj_file))
    assert res_file is not None
    assert res_file["port"] == 8899
    assert res_file["path"] == "/ui"
    assert res_file["desc"] == "Todo manager"

    proj_script = tmp_path / "app_script"
    proj_script.mkdir()
    (proj_script / "restart.sh").write_text("uvicorn app:app --host 0.0.0.0 --port 5004\n", encoding="utf-8")
    res_script = service_registry.discover_project_service(str(proj_script))
    assert res_script is not None
    assert res_script["port"] == 5004

    # Excluded port is skipped
    assert service_registry.discover_project_service(str(proj_script), exclude_ports={5004}) is None

    # Live socket probe
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(5)
        bound_port = srv.getsockname()[1]
        assert service_registry.is_port_listening(bound_port) is True
        rc = service_registry.main(["probe", str(bound_port)])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["alive"] is True

    urls = service_registry.build_service_urls(8899, "/ui", lan_ip="192.168.1.10", tailscale_ip="100.64.0.2")
    assert urls["lan_url"] == "http://192.168.1.10:8899/ui"
    assert urls["tailscale_url"] == "http://100.64.0.2:8899/ui"


@pytest.mark.asyncio
async def test_bus_service_registration_and_cli(tmp_path: Path) -> None:
    db = ControlPlaneDB(tmp_path / "cp.db")
    proj_dir = tmp_path / "readx"
    proj_dir.mkdir()
    db.register_project("ReadX", str(proj_dir))
    scheduler = TaskScheduler(tmp_path / "sched.json")

    with tempfile.TemporaryDirectory(dir="/tmp") as sock_dir:
        sock_path = Path(sock_dir) / "bus.sock"
        server = BusServer(sock_path, db, scheduler)
        await server.start()
        try:
            args = _build_parser().parse_args(["service", "--port", "5004", "--path", "/app", "--desc", "Reader"])
            payload = _build_request_payload(args)
            payload["project"] = "ReadX"
            resp = await asyncio.to_thread(send_bus_request, str(sock_path), payload)
            assert resp["ok"] is True
            assert resp["service_port"] == 5004
            assert resp["service_path"] == "/app"
            assert resp["service_desc"] == "Reader"
            assert "5004" in _format_human_output("service", None, resp)

            stored = db.get_project("ReadX")
            assert stored is not None
            assert stored["service_port"] == 5004
            assert stored["service_path"] == "/app"
            assert stored["service_desc"] == "Reader"
        finally:
            await server.stop()


@pytest.mark.asyncio
async def test_web_ui_service_api_and_telegram_web_lists_project_apps(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gw_dir = tmp_path / "agy-telegram"
    todox_dir = tmp_path / "TodoX"
    gw_dir.mkdir()
    todox_dir.mkdir()

    cfg = Config(
        bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
        allowed_chat_ids={100},
        agy_working_dir=str(gw_dir),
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
        web_ui_bind="0.0.0.0",
        web_ui_port=0,
        web_ui_token="test-secret-token",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 201})
    bot.core.create_project(100, "agy-telegram", str(gw_dir))
    bot.core.create_project(100, "TodoX", str(todox_dir))

    monkeypatch.setattr("gateway.lan_media.detect_lan_ip", lambda: "192.168.1.50")
    monkeypatch.setattr("gateway.lan_media.detect_tailscale_ip", lambda timeout=1.5: "100.64.0.9")

    port = await bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.get(f"{base_url}/?token=test-secret-token") as resp:
                assert resp.status == 200

            async with client.post(
                f"{base_url}/api/projects/TodoX/service",
                json={"port": 8899, "path": "/", "desc": "Task board"},
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert data["project"]["service_port"] == 8899

            async with client.get(f"{base_url}/api/state") as resp:
                assert resp.status == 200
                st = await resp.json()
                todox = [p for p in st["projects"] if p["name"] == "TodoX"][0]
                assert todox["service_port"] == 8899
                assert todox["service_desc"] == "Task board"
                assert "service_alive" in todox

        sent_texts = []

        async def fake_send(chat_id, text, reply_markup=None, **kwargs):
            sent_texts.append(text)
            return {"message_id": 300}

        monkeypatch.setattr(bot, "_safe_send_message", fake_send)
        await bot.handle_cmd_web(100)
        assert sent_texts
        msg = sent_texts[-1]
        assert "TodoX" in msg
        assert "http://192.168.1.50:8899/" in msg
        assert "http://100.64.0.9:8899/" in msg
    finally:
        await bot.web_ui.stop()
