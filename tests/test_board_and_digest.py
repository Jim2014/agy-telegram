"""Tests for /board, /digest, HTML board rendering, and bot Control Plane wiring."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from gateway.board_renderer import format_digest_telegram_html, render_control_board_html
from gateway.bot import AgyTelegramBot
from gateway.config import Config
from gateway.scheduler import ScheduledTask


@pytest.fixture
def board_bot(tmp_path: Path) -> AgyTelegramBot:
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
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 101})
    bot.client.edit_message_text = AsyncMock(return_value={"message_id": 101})
    bot.client.send_document = AsyncMock(return_value={"message_id": 102})
    bot.client.answer_callback_query = AsyncMock(return_value=True)
    bot.client.pin_chat_message = AsyncMock(return_value=True)
    return bot


def test_render_control_board_html_and_digest_xss_safe(tmp_path: Path) -> None:
    projects = [
        {
            "name": "news",
            "path": str(tmp_path / "news"),
            "role": "News <script>alert(1)</script>",
            "status": "active",
            "comm_mode": "isolated",
            "last_state": "ok",
            "last_heartbeat_at": 1700000000.0,
            "last_summary": "Fetched 5 items",
            "rule_installed": True,
        }
    ]
    tasks = [
        ScheduledTask(
            task_id="abc123",
            chat_id=100,
            project="news",
            schedule="30m",
            prompt="Check feeds",
            enabled=True,
            kind="heartbeat",
        )
    ]
    html_out = render_control_board_html(projects, tasks, [], [], generated_at=1700000060.0)
    assert "<!DOCTYPE html>" in html_out
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "/board pause news" in html_out
    assert "/board stop news" in html_out
    assert "/schedule pause abc123" in html_out

    digest_html = format_digest_telegram_html({
        "generated_at": 1700000060.0,
        "window_hours": 24.0,
        "counts": {
            "total": 1, "active": 1, "paused": 0, "stopped": 0,
            "enabled_schedules": 1, "runs_total": 0, "runs_success": 0,
            "runs_error": 0, "runs_skipped": 0, "alerts_count": 0, "ipc_count": 0,
        },
        "projects": projects,
        "notable_events": [],
    })
    assert "System Digest (24h)" in digest_html
    assert "news" in digest_html


@pytest.mark.asyncio
async def test_bot_new_init_board_pause_stop_and_digest(board_bot: AgyTelegramBot, tmp_path: Path) -> None:
    proj_dir = tmp_path / "news_repo"

    # 1. /new --init registers project & installs .agents/rules/agy-bus.md
    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": f"/new --init news {proj_dir}", "message_id": 1}
    })
    rule_file = proj_dir / ".agents" / "rules" / "agy-bus.md"
    assert rule_file.is_file()
    assert "`news`" in rule_file.read_text(encoding="utf-8")
    proj_rec = board_bot.control_plane.get_project("news")
    assert proj_rec is not None
    assert proj_rec["comm_mode"] == "isolated"
    assert proj_rec["rule_installed"] is True

    # 2. /board sends summary + HTML attachment
    board_bot.client.send_message.reset_mock()
    board_bot.client.send_document.reset_mock()
    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": "/board", "message_id": 2}
    })
    board_bot.client.send_message.assert_called()
    assert "Control Board" in board_bot.client.send_message.call_args[1]["text"]
    board_bot.client.send_document.assert_called_once()
    assert board_bot.client.send_document.call_args[1]["filename"] == "control_board.html"

    # 3. /board role & /board pause & /board stop disable scheduled tasks
    task = board_bot.scheduler.add_task(chat_id=100, project="news", schedule="30m", prompt="Check")
    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": "/board role news Daily AI news collector", "message_id": 3}
    })
    assert board_bot.control_plane.get_project("news")["role"] == "Daily AI news collector"

    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": "/board pause news", "message_id": 4}
    })
    assert board_bot.control_plane.get_project("news")["status"] == "paused"

    # Paused project scheduled run must skip cleanly without invoking agy
    await board_bot._execute_scheduled_task(task)
    runs = board_bot.control_plane.list_schedule_runs(project="news")
    assert len(runs) == 1
    assert runs[0]["status"] == "SKIPPED"

    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": "/board stop news", "message_id": 5}
    })
    assert board_bot.control_plane.get_project("news")["status"] == "stopped"
    assert board_bot.scheduler.get_task(task.task_id).enabled is False

    # 4. /digest schedule creates zero-token digest task and runs without agy
    board_bot.client.send_message.reset_mock()
    await board_bot.process_update({
        "message": {"chat": {"id": 100}, "text": "/digest schedule 0 9 * * *", "message_id": 6}
    })
    digest_tasks = [t for t in board_bot.scheduler.list_tasks(chat_id=100) if t.kind == "digest"]
    assert len(digest_tasks) == 1

    board_bot.client.send_message.reset_mock()
    await board_bot._execute_scheduled_task(digest_tasks[0])
    board_bot.client.send_message.assert_called_once()
    assert "System Digest" in board_bot.client.send_message.call_args[1]["text"]
