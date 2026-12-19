"""Unit and integration tests for gateway.maintenance (size-based storage maintenance)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from gateway.bot import AgyTelegramBot
from gateway.config import Config
from gateway.control_plane import ControlPlaneDB
from gateway.maintenance import (
    MaintenanceManager,
    parse_compact_dry_run_output,
    prune_runtime_caches,
)


def test_parse_compact_dry_run_output():
    sample = """
Matched 3 conversation(s) to compact (70.0 MB on disk):
  ID                                    SIZE     MODIFIED    TITLE
  4440a156-a52a-40f7-9321-baaa756fe184  39.9 MB  2026-12-06  (untitled)
  927fa553-a9e3-4863-bd6a-5f1e65b7e223  512 KB   2026-11-08  Small Conv
  19dc936f-f307-4543-9ab5-e76ee14135ba  1.5 GB   2026-12-14  Huge Conv
Skipping 1 conversation(s) open in another process.
"""
    items = parse_compact_dry_run_output(sample)
    assert len(items) == 3
    assert items[0] == {
        "conversation_id": "4440a156-a52a-40f7-9321-baaa756fe184",
        "size_mb": 39.9,
        "modified": "2026-12-06",
    }
    assert items[1]["size_mb"] == 0.5
    assert items[2]["size_mb"] == 1536.0


def test_prune_runtime_caches_oldest_first_and_never_touches_outside(tmp_path: Path):
    rt = tmp_path / "runtime"
    (rt / "voice").mkdir(parents=True)
    (rt / "documents").mkdir(parents=True)
    (rt / "artifacts").mkdir(parents=True)
    src_file = tmp_path / "keep_me.py"
    src_file.write_bytes(b"x" * (2 * 1024 * 1024))

    now = time.time()
    f_old = rt / "voice" / "old.ogg"
    f_mid = rt / "documents" / "mid.html"
    f_new = rt / "artifacts" / "new.html"
    for idx, (fp, age) in enumerate(((f_old, 300), (f_mid, 200), (f_new, 100))):
        fp.write_bytes(bytes([idx]) * (1024 * 1024))  # 1 MiB each = 3 MiB total
        os.utime(fp, (now - age, now - age))

    # Dry-run reports 2 deletions without removing files
    preview = prune_runtime_caches(rt, max_mb=1.5, dry_run=True)
    assert preview["dry_run"] is True
    assert preview["deleted_files"] == 2
    assert f_old.is_file() and f_mid.is_file() and f_new.is_file()

    # Real prune removes oldest two and keeps newest + outside source file
    res = prune_runtime_caches(rt, max_mb=1.5, dry_run=False)
    assert res["deleted_files"] == 2
    assert not f_old.exists()
    assert not f_mid.exists()
    assert f_new.is_file()
    assert src_file.is_file()

    # Cap <= 0 disables pruning
    off = prune_runtime_caches(rt, max_mb=0, dry_run=False)
    assert off["deleted_files"] == 0


def test_control_plane_prune_messages_per_project(tmp_path: Path):
    cp = ControlPlaneDB(tmp_path / "cp.db")
    for i in range(6):
        cp.record_message(project="alpha", role="user", content=f"alpha-{i}")
    for i in range(2):
        cp.record_message(project="beta", role="user", content=f"beta-{i}")

    stats = cp.get_message_stats()
    assert stats["total_messages"] == 8
    assert stats["per_project"]["alpha"] == 6
    assert stats["per_project"]["beta"] == 2

    # Dry-run deletes nothing
    dry = cp.prune_messages_per_project(max_per_project=3, dry_run=True)
    assert dry["deleted"] == 3
    assert dry["per_project"] == {"alpha": 3}
    assert cp.get_message_stats()["total_messages"] == 8

    # Real prune keeps newest 3 in alpha and leaves beta (2 < 3) untouched
    real = cp.prune_messages_per_project(max_per_project=3, dry_run=False)
    assert real["deleted"] == 3
    assert cp.get_message_stats()["per_project"] == {"alpha": 3, "beta": 2}
    remaining = [m["content"] for m in cp.list_messages(project="alpha", limit=10)]
    assert remaining == ["alpha-3", "alpha-4", "alpha-5"]


@pytest.mark.asyncio
async def test_maintenance_manager_compacts_threshold_skips_busy_and_dedupes(tmp_path: Path):
    cfg = Config(
        bot_token="123456:TESTTOKEN",
        control_plane_db=str(tmp_path / "cp.db"),
        agy_compact_max_mb=20,
        db_messages_max_per_project=5,
        runtime_cache_max_mb=10,
    )
    cp = ControlPlaneDB(cfg.control_plane_db)
    released = []
    commands_run = []

    async def fake_release(cid: str) -> bool:
        released.append(cid)
        return True

    mgr = MaintenanceManager(
        config=cfg,
        control_plane=cp,
        runtime_dir=tmp_path / "runtime",
        release_bridge_by_conv=fake_release,
        get_busy_conv_ids=lambda: {"22222222-2222-2222-2222-222222222222"},
    )

    async def fake_run_agy(args, timeout=60):
        commands_run.append(args)
        if args == ["conversations", "compact", "--dry-run"]:
            return (
                0,
                "  11111111-1111-1111-1111-111111111111  25.0 MB  2026-12-10  Big Idle\n"
                "  22222222-2222-2222-2222-222222222222  35.0 MB  2026-12-19  Big Busy\n"
                "  33333333-3333-3333-3333-333333333333  12.0 MB  2026-12-11  Under Threshold\n",
                "",
            )
        return (0, "Compacted OK", "")

    mgr._run_agy_cmd = fake_run_agy  # type: ignore[method-assign]

    # First real run compacts only the idle >= 20 MB conversation
    r1 = await mgr.run_once(dry_run=False)
    assert r1["agy"]["matched"] == 2
    assert r1["agy"]["compacted"] == 1
    assert r1["agy"]["skipped_busy"] == 1
    assert r1["agy"]["ids"] == ["11111111-1111-1111-1111-111111111111"]
    assert released == ["11111111-1111-1111-1111-111111111111"]

    # Second run with unchanged size/date skips it (no repeated work!)
    r2 = await mgr.run_once(dry_run=False)
    assert r2["agy"]["compacted"] == 0
    assert r2["agy"]["skipped_unchanged"] == 1

    # Settings persistence via update_settings
    updated = mgr.update_settings({
        "enabled": False,
        "agy_compact_max_mb": 40,
        "db_messages_max_per_project": 200,
        "runtime_cache_max_mb": 50,
    })
    assert updated["enabled"] is False
    assert updated["agy_compact_max_mb"] == 40
    assert updated["db_messages_max_per_project"] == 200
    assert updated["runtime_cache_max_mb"] == 50


@pytest.mark.asyncio
async def test_web_ui_maintenance_endpoints(tmp_path: Path):
    import aiohttp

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
        web_ui_token="maint-tok",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 1})
    bot.maintenance.scan_agy_conversations = AsyncMock(return_value={"ok": True, "count": 1, "total_mb": 22.5, "items": []})
    for i in range(5):
        bot.control_plane.record_message(project="demo", role="user", content=f"msg-{i}")

    port = await bot.web_ui.start()
    try:
        headers = {"Authorization": "Bearer maint-tok"}
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(f"http://127.0.0.1:{port}/api/settings/maintenance") as r:
                assert r.status == 200
                data = await r.json()
                assert data["ok"] is True
                assert data["settings"]["agy_compact_max_mb"] == 20
                assert data["settings"]["db_messages_max_per_project"] == 500
                assert data["usage"]["agy_conversations"]["total_mb"] == 22.5

            async with session.post(
                f"http://127.0.0.1:{port}/api/settings/maintenance",
                json={"db_messages_max_per_project": 2, "agy_compact_max_mb": 0, "action": "run"},
            ) as r:
                assert r.status == 200
                res = await r.json()
                assert res["ok"] is True
                assert res["settings"]["db_messages_max_per_project"] == 2
                assert res["result"]["database"]["deleted"] == 3
                assert bot.control_plane.get_message_stats()["per_project"]["demo"] == 2
    finally:
        await bot.stop()
