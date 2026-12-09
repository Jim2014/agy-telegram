"""Unit and integration tests for gateway.fs_browser and Web UI project browser endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from gateway import fs_browser
from gateway.bot import AgyTelegramBot
from gateway.config import Config


def test_list_directories_filters_ignored_and_marks_git_and_registered(tmp_path: Path) -> None:
    alpha = tmp_path / "alpha"
    alpha.mkdir()
    (alpha / ".git").mkdir()

    beta = tmp_path / "beta"
    beta.mkdir()

    (tmp_path / "node_modules").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "plain.txt").write_text("file", encoding="utf-8")

    res = fs_browser.list_directories(
        str(tmp_path),
        registered_paths=[str(beta)],
    )
    assert res["ok"] is True
    names = [d["name"] for d in res["dirs"]]
    assert names == ["alpha", "beta"]

    by_name = {d["name"]: d for d in res["dirs"]}
    assert by_name["alpha"]["is_git"] is True
    assert by_name["alpha"]["is_registered"] is False
    assert by_name["beta"]["is_git"] is False
    assert by_name["beta"]["is_registered"] is True

    filtered = fs_browser.list_directories(str(tmp_path), query="alp")
    assert [d["name"] for d in filtered["dirs"]] == ["alpha"]

    # Symlink / alias pointing to the same directory still matches is_registered via (st_dev, st_ino)
    alias = tmp_path / "beta-alias"
    alias.symlink_to(beta)
    res_alias = fs_browser.list_directories(str(tmp_path), registered_paths=[str(alias)])
    by_name_alias = {d["name"]: d for d in res_alias["dirs"]}
    assert by_name_alias["beta"]["is_registered"] is True

    missing = fs_browser.list_directories(str(tmp_path / "does-not-exist"))
    assert missing["ok"] is False


def test_search_directories_in_root_depth_and_exclusions(tmp_path: Path) -> None:
    (tmp_path / "workspace" / "redux-app").mkdir(parents=True)
    (tmp_path / "workspace" / "node_modules" / "redux-pkg").mkdir(parents=True)
    (tmp_path / "a" / "b" / "c" / "deep-redux").mkdir(parents=True)

    res = fs_browser.search_directories_in_root(str(tmp_path), "redux", max_depth=3)
    assert res["ok"] is True
    assert res["scope"] == "root"
    names = [d["name"] for d in res["dirs"]]
    assert names == ["redux-app"]
    assert res["dirs"][0]["rel_path"] == str(Path("workspace") / "redux-app")


def test_search_directories_global_spotlight_and_walk_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = tmp_path / "code" / "redux"
    good.mkdir(parents=True)
    (good / ".git").mkdir()
    bad_lib = tmp_path / "Library" / "redux"
    bad_lib.mkdir(parents=True)
    bad_nm = tmp_path / "node_modules" / "redux"
    bad_nm.mkdir(parents=True)

    # pytest's tmp_path on macOS lives under /private/var/folders; keep Library/node_modules filters active.
    monkeypatch.setattr(
        fs_browser,
        "SKIP_PATH_FRAGMENTS",
        ("/Library/", "/.Trash/", "/node_modules/", "/.git/"),
    )
    fake_proc = SimpleNamespace(
        returncode=0,
        stdout=f"{good}\n{bad_lib}\n{bad_nm}\n{tmp_path / 'nonexistent'}\n",
    )
    with patch("gateway.fs_browser.sys.platform", "darwin"), \
         patch("gateway.fs_browser.shutil.which", return_value="/usr/bin/mdfind"), \
         patch("gateway.fs_browser.subprocess.run", return_value=fake_proc):
        res = fs_browser.search_directories_global("redux", registered_paths=[str(good)])

    assert res["ok"] is True
    assert res["engine"] == "spotlight"
    assert len(res["dirs"]) == 1
    assert res["dirs"][0]["path"] == str(good.resolve())
    assert res["dirs"][0]["is_registered"] is True

    # Fallback to walk when mdfind is unavailable
    with patch("gateway.fs_browser.shutil.which", return_value=None):
        walk_res = fs_browser.search_directories_global("redux", fallback_root=str(tmp_path))
    assert walk_res["ok"] is True
    assert walk_res["engine"] == "walk"
    assert [d["name"] for d in walk_res["dirs"]] == ["redux"]


def test_normalize_root_list_and_cli_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    r1 = tmp_path / "r1"
    r1.mkdir()
    r2 = tmp_path / "r2"
    r2.mkdir()
    roots = fs_browser.normalize_root_list([str(r1), str(r1), str(tmp_path / "missing"), str(r2)])
    assert roots == [str(r1.resolve()), str(r2.resolve())]

    rc = fs_browser.main(["list", str(tmp_path)])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert {d["name"] for d in payload["dirs"]} == {"r1", "r2"}


@pytest.mark.asyncio
async def test_web_ui_project_roots_fs_dirs_and_create_dir(tmp_path: Path) -> None:
    roots_base = tmp_path / "roots"
    root_a = roots_base / "root_a"
    root_b = roots_base / "root_b"
    existing_proj = root_a / "existing-repo"
    nested_proj = root_b / "nested" / "redux-legacy"
    existing_proj.mkdir(parents=True)
    (existing_proj / ".git").mkdir()
    nested_proj.mkdir(parents=True)

    cfg = Config(
        bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
        allowed_chat_ids={100},
        agy_working_dir=str(existing_proj),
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
        web_ui_token="test-secret-token",
        web_ui_token_file=str(tmp_path / "web_ui_token.txt"),
    )
    bot = AgyTelegramBot(cfg)
    bot.client.send_message = AsyncMock(return_value={"message_id": 201})
    bot.client.edit_message_text = AsyncMock(return_value={"message_id": 201})

    port = await bot.web_ui.start()
    try:
        base_url = f"http://127.0.0.1:{port}"
        async with aiohttp.ClientSession(cookie_jar=aiohttp.CookieJar(unsafe=True)) as client:
            async with client.get(f"{base_url}/?token=test-secret-token") as resp:
                assert resp.status == 200

            # 1. Default root presets include agy_working_dir parent (root_a)
            async with client.get(f"{base_url}/api/settings/project-roots") as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert str(root_a.resolve()) in data["roots"]
                assert data["default_root"] == str(root_a.resolve())

            # 2. Add and select root_b
            async with client.post(
                f"{base_url}/api/settings/project-roots",
                json={"action": "add", "path": str(root_b)},
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert str(root_b.resolve()) in data["roots"]
                assert data["default_root"] == str(root_b.resolve())

            # 3. Search inside root_b finds nested/redux-legacy
            async with client.get(
                f"{base_url}/api/fs/dirs",
                params={"path": str(root_b), "q": "redux", "scope": "root"},
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert [d["name"] for d in data["dirs"]] == ["redux-legacy"]

            # 4. Global search (mocked walk fallback)
            with patch("gateway.fs_browser.shutil.which", return_value=None):
                async with client.get(
                    f"{base_url}/api/fs/dirs",
                    params={"q": "existing", "scope": "global"},
                ) as resp:
                    assert resp.status == 200
                    data = await resp.json()
                    assert data["scope"] == "global"

            # 5. Create a brand-new folder + project with create_dir=True
            brand_new_dir = root_a / "brand-new-app"
            assert not brand_new_dir.exists()
            async with client.post(
                f"{base_url}/api/projects",
                json={
                    "name": "brand-new-app",
                    "path": str(brand_new_dir),
                    "create_dir": True,
                    "init_rule": False,
                },
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert data["ok"] is True
                assert brand_new_dir.is_dir()

            # 6. Remove root_b preset
            async with client.post(
                f"{base_url}/api/settings/project-roots",
                json={"action": "remove", "path": str(root_b)},
            ) as resp:
                assert resp.status == 200
                data = await resp.json()
                assert str(root_b.resolve()) not in data["roots"]
    finally:
        await bot.web_ui.stop()
