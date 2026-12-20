"""Integration and unit tests for gateway/bus_server.py and gateway/bus_cli.py."""

from __future__ import annotations

import asyncio
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from gateway.bus_cli import send_bus_request
from gateway.bus_server import BusServer
from gateway.control_plane import ControlPlaneDB
from gateway.scheduler import TaskScheduler


@pytest.mark.asyncio
async def test_bus_server_and_cli_roundtrip(tmp_path: Path) -> None:
    db = ControlPlaneDB(tmp_path / "cp.db")
    scheduler = TaskScheduler(schedules_file=tmp_path / "sched.json", min_interval_seconds=60)

    news_dir = tmp_path / "news"
    other_dir = tmp_path / "learner"
    news_dir.mkdir()
    other_dir.mkdir()

    db.register_project("news", str(news_dir), chat_id=100, max_schedules=2, min_interval_seconds=300, rate_limit_per_hour=2)
    db.register_project("learner", str(other_dir), chat_id=100, max_schedules=2, min_interval_seconds=300, rate_limit_per_hour=2)

    notified: List[Tuple[int, str, str, str, str]] = []
    receipts: List[Tuple[int, str, str, str]] = []

    async def on_notify(chat_id: int, proj: str, level: str, title: str, message: str) -> None:
        notified.append((chat_id, proj, level, title, message))

    async def on_receipt(chat_id: int, proj: str, action: str, task: Any) -> None:
        receipts.append((chat_id, proj, action, task.task_id))

    # macOS AF_UNIX socket paths have a 104-byte limit; keep socket under /tmp.
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="agybus_") as sock_dir:
        sock_path = Path(sock_dir) / "bus.sock"
        server = BusServer(
            socket_path=sock_path,
            control_plane=db,
            scheduler=scheduler,
            notify_callback=on_notify,
            receipt_callback=on_receipt,
        )
        await server.start()
        try:
            assert stat.S_IMODE(os.stat(sock_path).st_mode) == 0o600

            # 1. Ping & Whoami via real Unix socket using pure-stdlib send_bus_request
            ping_resp = await asyncio.to_thread(send_bus_request, sock_path, {"action": "ping"})
            assert ping_resp["ok"] is True
            assert ping_resp["projects_count"] == 2

            who_resp = await asyncio.to_thread(send_bus_request, sock_path, {"action": "whoami", "cwd": str(news_dir)})
            assert who_resp["ok"] is True
            assert who_resp["project"]["name"] == "news"

            # 2. Subprocess CLI test (`./agy-bus`)
            cli_bin = str(Path(__file__).resolve().parent.parent / "agy-bus")
            proc = await asyncio.to_thread(
                subprocess.run,
                [sys.executable, cli_bin, "--socket", str(sock_path), "--json", "heartbeat", "--state", "ok", "--summary", "Digest ready"],
                cwd=str(news_dir),
                capture_output=True,
                text=True,
                check=True,
            )
            hb_out = json.loads(proc.stdout)
            assert hb_out["ok"] is True
            assert hb_out["project"] == "news"
            assert db.get_project("news")["last_summary"] == "Digest ready"

            # 3. Silent notify logs without calling Telegram notify_callback
            silent_resp = await server.handle_request({
                "action": "notify",
                "cwd": str(news_dir),
                "level": "silent",
                "title": "Background",
                "message": "Cached 3 feeds",
            })
            assert silent_resp["ok"] is True
            assert silent_resp["delivered"] is False
            assert len(notified) == 0

            # 4. Normal & alert notifications deliver up to rate_limit_per_hour=2, then block 3rd
            n1 = await server.handle_request({"action": "notify", "project": "news", "level": "normal", "message": "Msg 1"})
            n2 = await server.handle_request({"action": "notify", "project": "news", "level": "alert", "title": "Urgent", "message": "Msg 2"})
            n3 = await server.handle_request({"action": "notify", "project": "news", "level": "normal", "message": "Msg 3"})
            assert n1["ok"] is True and n2["ok"] is True
            assert n3["ok"] is False and n3.get("blocked") is True
            assert len(notified) == 2

            # 5. Self-scheduling guardrails: reject < 5m interval and 1m cron
            too_fast_iv = await server.handle_request({
                "action": "schedule_add",
                "project": "news",
                "schedule": "2m",
                "prompt": "Too fast",
            })
            assert too_fast_iv["ok"] is False and too_fast_iv.get("blocked") is True

            too_fast_cron = await server.handle_request({
                "action": "schedule_add",
                "project": "news",
                "schedule": "* * * * *",
                "prompt": "Every minute cron",
            })
            assert too_fast_cron["ok"] is False and too_fast_cron.get("blocked") is True

            # 6. Valid self-schedules succeed up to max_schedules=2 and trigger receipt
            s1 = await server.handle_request({
                "action": "schedule_add",
                "project": "news",
                "schedule": "15m",
                "prompt": "Check news feeds",
                "kind": "heartbeat",
            })
            s2 = await server.handle_request({
                "action": "schedule_add",
                "project": "news",
                "schedule": "0 9 * * *",
                "prompt": "Morning summary",
                "kind": "cron",
            })
            s3 = await server.handle_request({
                "action": "schedule_add",
                "project": "news",
                "schedule": "1h",
                "prompt": "Exceeds max_schedules=2",
            })
            assert s1["ok"] is True and s2["ok"] is True
            assert s3["ok"] is False and s3.get("blocked") is True
            assert len(receipts) == 2

            tid = s1["task"]["task_id"]

            # 7. Cross-project schedule isolation: learner cannot see or mutate news's tasks
            learner_list = await server.handle_request({"action": "schedule_list", "project": "learner"})
            assert learner_list["ok"] is True
            assert learner_list["tasks"] == []

            cross_del = await server.handle_request({"action": "schedule_delete", "project": "learner", "task_id": tid})
            assert cross_del["ok"] is False

            # Owner can pause, resume, and delete
            p_res = await server.handle_request({"action": "schedule_pause", "project": "news", "task_id": tid})
            assert p_res["ok"] is True and p_res["task"]["enabled"] is False
            r_res = await server.handle_request({"action": "schedule_resume", "project": "news", "task_id": tid})
            assert r_res["ok"] is True and r_res["task"]["enabled"] is True
            d_res = await server.handle_request({"action": "schedule_delete", "project": "news", "task_id": tid})
            assert d_res["ok"] is True

            # 8. Paused project cannot notify or add/resume schedules
            db.set_project_status("news", "paused")
            blocked_notify = await server.handle_request({"action": "notify", "project": "news", "message": "Should block"})
            assert blocked_notify["ok"] is False and blocked_notify.get("blocked") is True
            blocked_sched = await server.handle_request({"action": "schedule_add", "project": "news", "schedule": "15m", "prompt": "Blocked"})
            assert blocked_sched["ok"] is False and blocked_sched.get("blocked") is True
        finally:
            await server.stop()
            assert not sock_path.exists()


@pytest.mark.asyncio
async def test_bus_host_action_reflects_lan_and_tailscale_switches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import tempfile

    db = ControlPlaneDB(tmp_path / "cp.db")
    scheduler = TaskScheduler(tmp_path / "sched.json")
    monkeypatch.delenv("WEB_UI_PUBLIC_HOST", raising=False)
    monkeypatch.delenv("WEB_UI_BIND", raising=False)
    monkeypatch.setattr("gateway.lan_media.detect_lan_ip", lambda: "192.168.1.50")
    monkeypatch.setattr("gateway.lan_media.detect_tailscale_ip", lambda timeout=1.5: "100.88.77.66")

    with tempfile.TemporaryDirectory(dir="/tmp") as sock_dir:
        sock_path = Path(sock_dir) / "bus.sock"
        server = BusServer(sock_path, db, scheduler)
        await server.start()
        try:
            # Default mode -> lan
            res_lan = await asyncio.to_thread(send_bus_request, str(sock_path), {"action": "host"})
            assert res_lan["ok"] is True
            assert res_lan["mode"] == "lan"
            assert res_lan["host"] == "192.168.1.50"
            assert res_lan["lan_ip"] == "192.168.1.50"
            assert res_lan["tailscale_ip"] == "100.88.77.66"

            # Switch ControlPlaneDB host mode -> tailscale
            db.set_setting("web_ui_host_mode", "tailscale")
            res_ts = await asyncio.to_thread(send_bus_request, str(sock_path), {"action": "host"})
            assert res_ts["ok"] is True
            assert res_ts["mode"] == "tailscale"
            assert res_ts["host"] == "100.88.77.66"

            # CLI payload + human output formatting
            from gateway.bus_cli import _build_parser, _build_request_payload, _format_human_output

            args = _build_parser().parse_args(["host"])
            assert _build_request_payload(args)["action"] == "host"
            formatted = _format_human_output("host", None, res_ts)
            assert "tailscale" in formatted and "100.88.77.66" in formatted
        finally:
            await server.stop()


@pytest.mark.asyncio
async def test_bus_ipc_ask_dispatch_wait_jobs_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from gateway.agy_bridge import AgyBridge, AgyEvent
    from gateway.bot import AgyTelegramBot
    from gateway.bus_cli import _build_parser, _build_request_payload, _format_human_output
    from gateway.config import Config

    cfg = Config(
        bot_token="123456:TESTTOKEN",
        allowed_chat_ids={100},
        sessions_file=str(tmp_path / "sessions.json"),
        control_plane_db=str(tmp_path / "cp.db"),
        schedules_file=str(tmp_path / "sched.json"),
        traces_file=str(tmp_path / "traces.jsonl"),
        log_file=str(tmp_path / "gw.log"),
        error_log_file=str(tmp_path / "err.log"),
        gemini_fallback_file=str(tmp_path / "fallback.json"),
    )
    bot = AgyTelegramBot(cfg)
    admin_dir = tmp_path / "admin"
    target_dir = tmp_path / "ReadX"
    admin_dir.mkdir()
    target_dir.mkdir()
    bot.core.create_project(100, "admin", str(admin_dir))
    bot.core.create_project(100, "ReadX", str(target_dir))

    async def fake_stream(self, prompt, **kwargs):
        yield AgyEvent(type="init", conversation_id="conv-readx")
        yield AgyEvent(type="result", response="ReadX scripts ready", duration_seconds=0.1)

    monkeypatch.setattr(AgyBridge, "run_streaming", fake_stream)

    with tempfile.TemporaryDirectory(dir="/tmp", prefix="agyipc_") as sock_dir:
        sock_path = Path(sock_dir) / "bus.sock"
        server = BusServer(sock_path, bot.control_plane, bot.scheduler, gateway_core=bot.core)
        await server.start()
        try:
            # 1. Sync ask
            ask_resp = await asyncio.to_thread(
                send_bus_request,
                str(sock_path),
                {"action": "ipc_ask", "project": "admin", "to": "ReadX", "message": "Add scripts"},
                10.0,
            )
            assert ask_resp["ok"] is True
            assert ask_resp["result"]["response_content"] == "ReadX scripts ready"

            # 2. Async dispatch + wait + jobs
            disp_resp = await asyncio.to_thread(
                send_bus_request,
                str(sock_path),
                {"action": "ipc_dispatch", "project": "admin", "to": "ReadX", "message": "Verify scripts"},
                10.0,
            )
            assert disp_resp["ok"] is True
            jid = disp_resp["job"]["job_id"]

            wait_resp = await asyncio.to_thread(
                send_bus_request,
                str(sock_path),
                {"action": "ipc_wait", "project": "admin", "job_ids": [jid], "timeout_seconds": 5.0},
                10.0,
            )
            assert wait_resp["ok"] is True and wait_resp["all_done"] is True
            assert wait_resp["jobs"][0]["status"] == "completed"

            jobs_resp = await asyncio.to_thread(
                send_bus_request,
                str(sock_path),
                {"action": "ipc_jobs", "project": "admin"},
                10.0,
            )
            assert jobs_resp["ok"] is True
            assert jobs_resp["rate_limits"]["global_last_hour"] == 2
            assert len(jobs_resp["jobs"]) == 1

            # 3. CLI parsing & formatting
            parser = _build_parser()
            a_args = parser.parse_args(["ask", "--to", "ReadX", "Hello"])
            assert _build_request_payload(a_args)["action"] == "ipc_ask"
            assert "ReadX scripts ready" in _format_human_output("ask", None, ask_resp)

            d_args = parser.parse_args(["dispatch", "--to", "ReadX", "Hello"])
            assert _build_request_payload(d_args)["action"] == "ipc_dispatch"
            assert jid in _format_human_output("dispatch", None, disp_resp)

            w_args = parser.parse_args(["wait", jid])
            assert _build_request_payload(w_args)["action"] == "ipc_wait"
            assert jid in _format_human_output("wait", None, wait_resp)

            j_args = parser.parse_args(["jobs"])
            assert _build_request_payload(j_args)["action"] == "ipc_jobs"
            assert "2/30/hr" in _format_human_output("jobs", None, jobs_resp)

            s_args = parser.parse_args(["schedule", "add", "--every", "30m", "--kind", "heartbeat", "--mode", "session", "--prompt", "Wake self"])
            s_payload = _build_request_payload(s_args)
            assert s_payload["action"] == "schedule_add" and s_payload["mode"] == "session"

            bad_mode = await server.handle_request({
                "action": "schedule_add",
                "project": "admin",
                "schedule": "30m",
                "prompt": "Bad mode",
                "mode": "invalid",
            })
            assert bad_mode["ok"] is False

            ok_sess = await server.handle_request({
                "action": "schedule_add",
                "project": "admin",
                "schedule": "30m",
                "prompt": "Wake self",
                "kind": "heartbeat",
                "mode": "session",
            })
            assert ok_sess["ok"] is True and ok_sess["task"]["mode"] == "session"
            assert "mode=session" in _format_human_output("schedule", "add", ok_sess)
        finally:
            await server.stop()


@pytest.mark.asyncio
async def test_bus_rename_name_only_and_with_directory(tmp_path):
    from gateway.bus_cli import _build_parser, _build_request_payload, _format_human_output
    from gateway.bus_server import BusServer
    from gateway.control_plane import ControlPlaneDB
    from gateway.core import GatewayCore
    from gateway.event_bus import EventBus
    from gateway.scheduler import TaskScheduler
    from gateway.session_manager import SessionManager

    bot_dir = tmp_path / "draft-bot"
    bot_dir.mkdir()

    cp = ControlPlaneDB(tmp_path / "cp.db")
    sm = SessionManager(tmp_path / "sessions.json")
    sched = TaskScheduler(tmp_path / "schedules.json", min_interval_seconds=60)
    eb = EventBus()

    sm.create_project(100, "draft-bot", str(bot_dir))
    sm.set_conversation_id(100, "conv-old-dir-123", project_name="draft-bot")
    cp.register_project("draft-bot", str(bot_dir), chat_id=100, project_type="bot")
    cp.record_message(project="draft-bot", role="user", content="hello", source="web", chat_id=100)
    sched.add_task(chat_id=100, project="draft-bot", kind="heartbeat", schedule="30m", prompt="check")

    class _Cfg:
        agy_bin = "agy"
        default_model = ""
        default_effort = ""
        permission_preset = "default"
        busy_mode = "steer"
        bus_max_schedules_per_project = 5
        bus_min_schedule_interval = 300
        bus_rate_limit_per_hour = 20

    core = GatewayCore(
        config=_Cfg(),
        session_manager=sm,
        control_plane=cp,
        scheduler=sched,
        event_bus=eb,
    )
    server = BusServer(
        socket_path=tmp_path / "bus.sock",
        control_plane=cp,
        scheduler=sched,
        default_chat_id_provider=lambda: 100,
        gateway_core=core,
    )

    parser = _build_parser()
    # 1. Name-only rename (keeps original folder on disk)
    args1 = parser.parse_args(["rename", "--to", "chief-bot"])
    req1 = _build_request_payload(args1)
    req1["project"] = "draft-bot"
    resp1 = await server.handle_request(req1)
    assert resp1["ok"] is True
    assert resp1["name"] == "chief-bot"
    assert Path(resp1["path"]) == bot_dir.resolve()
    assert bot_dir.exists()
    assert cp.get_project("draft-bot") is None
    assert cp.get_project("chief-bot") is not None
    assert cp.list_messages("chief-bot", limit=10)[0]["content"] == "hello"
    assert "chief-bot" in sm.get_session(100).projects
    assert sm.get_session(100).projects["chief-bot"]["name"] == "chief-bot"
    assert sm.get_session(100).projects["chief-bot"]["conversation_id"] == "conv-old-dir-123"
    assert sm.get_session(100).active_project == "chief-bot"
    assert len(sched.list_tasks_for_project("chief-bot")) == 1
    assert "Renamed 'draft-bot' -> 'chief-bot'" in _format_human_output("rename", None, resp1)

    # 2. Rename both name AND folder on disk (auto-resets CLI conversation_id for the new folder)
    args2 = parser.parse_args(["rename", "--to", "ops-bot", "--rename-dir"])
    req2 = _build_request_payload(args2)
    req2["project"] = "chief-bot"
    resp2 = await server.handle_request(req2)
    assert resp2["ok"] is True
    assert resp2["name"] == "ops-bot"
    expected_dir = (tmp_path / "ops-bot").resolve()
    assert Path(resp2["path"]) == expected_dir
    assert expected_dir.exists()
    assert not bot_dir.exists()
    assert Path(sm.get_session(100).projects["ops-bot"]["path"]) == expected_dir
    assert sm.get_session(100).projects["ops-bot"]["conversation_id"] is None

    # 3. Custom folder name while keeping registered name
    args3 = parser.parse_args(["rename", "--dir-name", "ops-workspace"])
    req3 = _build_request_payload(args3)
    req3["project"] = "ops-bot"
    resp3 = await server.handle_request(req3)
    assert resp3["ok"] is True
    assert resp3["name"] == "ops-bot"
    custom_dir = (tmp_path / "ops-workspace").resolve()
    assert Path(resp3["path"]) == custom_dir
    assert custom_dir.exists()
    assert not expected_dir.exists()

    # 4. Reject invalid path traversal in folder name
    bad = await server.handle_request({
        "action": "rename",
        "project": "ops-bot",
        "new_name": "ops-bot",
        "new_dir_name": "../escape",
    })
    assert bad["ok"] is False
