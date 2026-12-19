"""Unit tests for gateway/control_plane.py SQLite Control Plane & rule installer."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from gateway.control_plane import ControlPlaneDB, install_project_bus_rule


def test_control_plane_registration_and_cwd_resolution(tmp_path: Path) -> None:
    db_file = tmp_path / "control_plane.db"
    db = ControlPlaneDB(db_file)

    assert stat.S_IMODE(os.stat(db_file).st_mode) == 0o600

    p_parent = tmp_path / "workspace"
    p_child = p_parent / "sub_service"
    p_parent.mkdir(parents=True)
    p_child.mkdir(parents=True)

    rec1 = db.register_project("workspace", str(p_parent), role="Main workspace", chat_id=100)
    rec2 = db.register_project("sub_service", str(p_child), role="Sub service", chat_id=100)
    assert rec1["status"] == "active"
    assert rec1["comm_mode"] == "isolated"
    assert rec2["name"] == "sub_service"

    # Deepest ancestor match should pick sub_service for nested dir inside sub_service
    nested = p_child / "src" / "utils"
    nested.mkdir(parents=True)
    resolved = db.resolve_project_by_cwd(str(nested))
    assert resolved is not None
    assert resolved["name"] == "sub_service"

    # Unrelated directory returns None
    unrelated = tmp_path / "other"
    unrelated.mkdir()
    assert db.resolve_project_by_cwd(str(unrelated)) is None


def test_sync_from_session_preserves_control_state(tmp_path: Path) -> None:
    db = ControlPlaneDB(tmp_path / "cp.db")
    proj_dir = tmp_path / "news"
    proj_dir.mkdir()

    synced = db.sync_from_session(chat_id=42, projects={"news": {"path": str(proj_dir)}})
    assert synced == 1

    db.set_project_status("news", "paused")
    db.set_project_role("news", "Daily news aggregator")
    db.record_heartbeat("news", state="ok", summary="Fetched 10 articles")

    # Re-syncing must NOT reset status/role/heartbeat
    new_dir = tmp_path / "news_v2"
    new_dir.mkdir()
    db.sync_from_session(chat_id=42, projects={"news": {"path": str(new_dir)}})

    rec = db.get_project("news")
    assert rec is not None
    assert rec["status"] == "paused"
    assert rec["comm_mode"] == "isolated"
    assert rec["role"] == "Daily news aggregator"
    assert rec["last_state"] == "ok"
    assert rec["last_summary"] == "Fetched 10 articles"
    assert rec["path"] == str(new_dir.resolve())


def test_heartbeat_runs_events_and_digest_aggregation(tmp_path: Path) -> None:
    db = ControlPlaneDB(tmp_path / "cp.db")
    p1 = tmp_path / "alpha"
    p1.mkdir()
    db.register_project("alpha", str(p1), chat_id=10)
    db.record_heartbeat("alpha", state="warning", summary="High latency detected")

    now = time.time()
    db.record_schedule_run("t1", "alpha", "cron", "30m", now - 60, 120.5, "SUCCESS", "OK", notified=True)
    db.record_schedule_run("t1", "alpha", "cron", "30m", now - 30, 80.0, "ERROR", "Timeout", notified=True)
    db.record_event("notify", "alpha", target="user", level="alert", title="Alert", summary="Check logs", delivered=True)
    db.record_event("notify", "alpha", target="user", level="normal", title="Suppressed", summary="Blocked", delivered=False, blocked_reason="project_paused")

    assert db.count_recent_notifications("alpha", window_seconds=3600) == 1

    digest = db.build_digest_data(
        window_hours=24.0,
        scheduled_tasks=[{"project": "alpha", "enabled": True}],
    )
    assert digest["counts"]["total"] == 1
    assert digest["counts"]["active"] == 1
    assert digest["counts"]["runs_total"] == 2
    assert digest["counts"]["runs_success"] == 1
    assert digest["counts"]["runs_error"] == 1
    assert digest["counts"]["alerts_count"] >= 2  # warning heartbeat + alert notify
    assert digest["projects"][0]["schedules_enabled"] == 1


def test_install_project_bus_rule_and_cli_inspect(tmp_path: Path) -> None:
    proj_dir = tmp_path / "learner"
    proj_dir.mkdir()
    agents_md = proj_dir / "AGENTS.md"
    agents_md.write_text("# Original Agents Doc\nDo not modify.\n", encoding="utf-8")

    rule_path = install_project_bus_rule(
        "learner",
        proj_dir,
        cli_command="agy-bus",
        fallback_cli_path="/opt/agy/agy-bus",
    )
    assert rule_path == proj_dir / ".agents" / "rules" / "agy-bus.md"
    content = rule_path.read_text(encoding="utf-8")
    assert "`learner`" in content
    assert "agy-bus --help" in content
    assert "/opt/agy/agy-bus" in content
    # AGENTS.md must remain untouched
    assert agents_md.read_text(encoding="utf-8") == "# Original Agents Doc\nDo not modify.\n"

    # Test python -m gateway.control_plane CLI
    db_file = tmp_path / "cp.db"
    db = ControlPlaneDB(db_file)
    db.register_project("learner", str(proj_dir), chat_id=1)

    res = subprocess.run(
        [sys.executable, "-m", "gateway.control_plane", "--db", str(db_file), "--json", "list"],
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(res.stdout)
    assert len(parsed) == 1
    assert parsed[0]["name"] == "learner"


def test_project_and_bot_templates_gitignore_and_type_switch(tmp_path: Path) -> None:
    db = ControlPlaneDB(tmp_path / "cp.db")
    proj_dir = tmp_path / "jobx"
    bot_dir = tmp_path / "admin"
    proj_dir.mkdir()
    bot_dir.mkdir()
    (proj_dir / ".gitignore").write_text("*.pyc\n", encoding="utf-8")

    p_rec = db.register_project("jobx", str(proj_dir), project_type="project")
    b_rec = db.register_project("admin", str(bot_dir), project_type="bot")
    assert p_rec["project_type"] == "project"
    assert b_rec["project_type"] == "bot"

    p_rule = install_project_bus_rule("jobx", proj_dir, project_type="project")
    b_rule = install_project_bus_rule("admin", bot_dir, project_type="bot")

    p_txt = p_rule.read_text(encoding="utf-8")
    b_txt = b_rule.read_text(encoding="utf-8")
    assert "Project Workspace" in p_txt and ".project/" in p_txt and "`jobx`" in p_txt
    assert "Autonomous Bot" in b_txt and ".bot/memory.md" in b_txt and ".bot/goals.md" in b_txt and ".bot/heartbeat.md" in b_txt

    # .gitignore updated cleanly without overwriting existing lines or duplicating on re-run
    p_gi = (proj_dir / ".gitignore").read_text(encoding="utf-8")
    assert "*.pyc" in p_gi and ".project/" in p_gi and ".agents/rules/agy-bus.md" in p_gi
    b_gi = (bot_dir / ".gitignore").read_text(encoding="utf-8")
    assert ".bot/" in b_gi and ".agents/rules/agy-bus.md" in b_gi

    install_project_bus_rule("jobx", proj_dir, project_type="project")
    assert (proj_dir / ".gitignore").read_text(encoding="utf-8").count(".project/") == 1

    # set_project_type validates and persists
    updated = db.set_project_type("jobx", "bot")
    assert updated is not None and updated["project_type"] == "bot"
    with pytest.raises(ValueError):
        db.set_project_type("jobx", "invalid_type")


@pytest.mark.asyncio
async def test_web_ui_project_type_and_sync_rules_endpoints(tmp_path: Path) -> None:
    import aiohttp
    from unittest.mock import AsyncMock
    from gateway.bot import AgyTelegramBot
    from gateway.config import Config

    cfg = Config(
        bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
        allowed_chat_ids={100},
        agy_working_dir=str(tmp_path),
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
        web_ui_token="sync-tok",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 1})
    bot_dir = tmp_path / "admin_bot"
    proj_dir = tmp_path / "app_proj"
    bot_dir.mkdir()
    proj_dir.mkdir()

    port = await bot.web_ui.start()
    try:
        headers = {"Authorization": "Bearer sync-tok"}
        async with aiohttp.ClientSession(headers=headers) as session:
            # Create bot project via API
            async with session.post(
                f"http://127.0.0.1:{port}/api/projects",
                json={"name": "admin_bot", "path": str(bot_dir), "project_type": "bot", "init_rule": True},
            ) as r:
                assert r.status == 200
                data = await r.json()
                assert data["project"]["project_type"] == "bot"
                assert "Autonomous Bot" in (bot_dir / ".agents" / "rules" / "agy-bus.md").read_text(encoding="utf-8")

            # Create standard project via API then toggle to bot
            async with session.post(
                f"http://127.0.0.1:{port}/api/projects",
                json={"name": "app_proj", "path": str(proj_dir), "project_type": "project", "init_rule": True},
            ) as r:
                assert r.status == 200
                assert "Project Workspace" in (proj_dir / ".agents" / "rules" / "agy-bus.md").read_text(encoding="utf-8")

            async with session.post(
                f"http://127.0.0.1:{port}/api/projects/app_proj/type",
                json={"project_type": "bot"},
            ) as r:
                assert r.status == 200
                d2 = await r.json()
                assert d2["project"]["project_type"] == "bot"
                assert "Autonomous Bot" in (proj_dir / ".agents" / "rules" / "agy-bus.md").read_text(encoding="utf-8")

            # Sync rules across all workspaces
            async with session.post(f"http://127.0.0.1:{port}/api/projects/sync-rules", json={}) as r:
                assert r.status == 200
                d3 = await r.json()
                assert d3["ok"] is True
                names = {item["name"] for item in d3["updated"]}
                assert {"admin_bot", "app_proj"}.issubset(names)

            # Bots root directory get/set API
            custom_bots_root = tmp_path / "my-bots"
            async with session.post(
                f"http://127.0.0.1:{port}/api/settings/bots-root",
                json={"bots_root": str(custom_bots_root)},
            ) as r:
                assert r.status == 200
                br = await r.json()
                assert br["ok"] is True and br["bots_root"] == str(custom_bots_root.resolve())
            async with session.get(f"http://127.0.0.1:{port}/api/settings/bots-root") as r:
                assert r.status == 200
                br2 = await r.json()
                assert br2["bots_root"] == str(custom_bots_root.resolve())
    finally:
        await bot.stop()
