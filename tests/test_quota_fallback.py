"""Unit tests for Gemini API Key fallback, quota monitoring, auto-switch-back, and cost tracking."""

from __future__ import annotations

import os
import stat
from typing import Any, Dict, Optional

import pytest

from gateway.agy_bridge import AgyBridge
from gateway.message_formatter import format_final_result
from gateway.quota_fallback import (
    DEFAULT_FALLBACK_MODEL,
    QuotaFallbackManager,
    estimate_gemini_cost_usd,
    extract_group_quota_status,
    is_quota_exhausted_error,
    mask_api_key,
)


def test_mask_api_key_and_cost_estimation() -> None:
    assert mask_api_key("") == "(not set)"
    assert mask_api_key("short") == "*****"
    assert mask_api_key("AIzaSyTestKey1234567890") == "AIza...7890"

    cost_neon = estimate_gemini_cost_usd("gemini-4-neon-medium", 1_000_000, 1_000_000, 0)
    assert cost_neon == pytest.approx(2.80, rel=1e-4)

    cost_hydrogen = estimate_gemini_cost_usd("gemini-4-hydrogen-medium", 1_000_000, 0, 1_000_000)
    assert cost_hydrogen == pytest.approx(5.75, rel=1e-4)

    # Cached input reads get 90% discount, and thinking_tokens inside output_tokens are not double-counted
    cost_cached = estimate_gemini_cost_usd(
        "gemini-4-hydrogen-medium",
        1_000_000,
        200_000,
        thinking_tokens=100_000,
        cache_read_tokens=900_000,
        total_tokens=1_200_000,
    )
    # 100k uncached * 0.75 + 900k cached * 0.075 + 200k out * 5.00 = 0.075 + 0.0675 + 1.00 = 1.1425
    assert cost_cached == pytest.approx(1.1425, rel=1e-4)


def test_quota_exhausted_error_detection() -> None:
    assert is_quota_exhausted_error("Error 429: RESOURCE_EXHAUSTED: quota exceeded")
    assert is_quota_exhausted_error("Five hour limit reached for Gemini Models")
    assert is_quota_exhausted_error("Weekly limit exhausted")
    assert not is_quota_exhausted_error("Error 400: API_KEY_INVALID: API key not valid")
    assert not is_quota_exhausted_error("SyntaxError: invalid syntax")


def test_dual_condition_and_persistence(tmp_path: Any) -> None:
    state_file = tmp_path / "gemini_fallback.json"
    mgr = QuotaFallbackManager(state_file=str(state_file))

    assert not mgr.should_use_api_key()
    mgr.set_api_key("AIzaSySecretKey9999")
    mgr.set_enabled(True)
    # Enabled + key set, but quota is NOT exhausted yet -> stay on AGY subscription
    assert not mgr.should_use_api_key()
    prov, model, settings, env = mgr.get_execution_overrides("gemini-4-hydrogen-medium")
    assert prov == "agy"
    assert model == "gemini-4-hydrogen-medium"
    assert settings is None
    assert env is None

    # File permissions should be 0600
    mode = stat.S_IMODE(os.stat(state_file).st_mode)
    assert mode == 0o600

    # Activate fallback when quota runs out
    activated = mgr.activate_fallback(
        reason="Five Hour Limit Remaining 0%",
        group="Gemini Models",
        reset_at_iso="2026-12-20T17:30:55Z",
    )
    assert activated is True
    assert mgr.should_use_api_key()

    prov2, model2, settings2, env2 = mgr.get_execution_overrides("gemini-4-hydrogen-medium")
    assert prov2 == "gemini"
    assert model2 == DEFAULT_FALLBACK_MODEL
    assert settings2 == {"modelProvider": "gemini"}
    assert env2 == {"GEMINI_API_KEY": "AIzaSySecretKey9999"}

    # Reload from disk and verify state persisted
    mgr2 = QuotaFallbackManager(state_file=str(state_file))
    assert mgr2.should_use_api_key()
    assert mgr2.state.reset_at_iso == "2026-12-20T17:30:55Z"


def test_agy_bridge_build_command_with_extra_settings() -> None:
    bridge = AgyBridge(agy_bin="/usr/local/bin/agy")
    cmd = bridge.build_command(
        model="gemini-4-hydrogen-medium",
        extra_settings={"modelProvider": "gemini"},
    )
    assert "--settings" in cmd
    idx = cmd.index("--settings")
    assert cmd[idx + 1] == '{"modelProvider":"gemini"}'


@pytest.mark.asyncio
async def test_check_and_sync_quota_auto_activates_and_switches_back(tmp_path: Any) -> None:
    state_file = tmp_path / "gemini_fallback.json"
    mgr = QuotaFallbackManager(state_file=str(state_file))
    mgr.set_api_key("AIzaSySecretKey1234")
    mgr.set_enabled(True)

    exhausted_payload: Dict[str, Any] = {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [
                            {
                                "name": "Five Hour Limit Remaining",
                                "remaining_fraction": 0.0,
                                "reset_time": "2026-12-14T00:51:26Z",
                            },
                            {
                                "name": "Weekly Limit Remaining",
                                "remaining_fraction": 0.5,
                                "reset_time": "2026-12-20T17:30:55Z",
                            },
                        ],
                    }
                ]
            }
        }
    }

    async def _fetch_exhausted() -> Optional[Dict[str, Any]]:
        return exhausted_payload

    res1 = await mgr.check_and_sync_quota(_fetch_exhausted)
    assert res1["checked"] is True
    assert res1["activated"] is True
    assert mgr.should_use_api_key() is True
    assert mgr.state.reset_at_iso == "2026-12-14T00:51:26Z"

    # Record API usage while in fallback mode
    mgr.record_api_usage(
        "gemini-4-hydrogen-medium",
        {"input_tokens": 50000, "output_tokens": 10000, "thinking_tokens": 2000, "total_tokens": 62000},
    )
    pub = mgr.get_public_status()
    assert pub["api_usage"]["total_turns"] == 1
    assert pub["api_usage"]["total_tokens"] == 62000
    assert pub["api_usage"]["estimated_cost_usd"] > 0.0

    # Now subscription quota resets
    restored_payload: Dict[str, Any] = {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [
                            {"name": "Five Hour Limit Remaining", "remaining_fraction": 1.0},
                            {"name": "Weekly Limit Remaining", "remaining_fraction": 1.0},
                        ],
                    }
                ]
            }
        }
    }

    async def _fetch_restored() -> Optional[Dict[str, Any]]:
        return restored_payload

    res2 = await mgr.check_and_sync_quota(_fetch_restored)
    assert res2["checked"] is True
    assert res2["switched_back"] is True
    assert mgr.should_use_api_key() is False
    assert mgr.state.active_fallback is False

    # Usage stats should remain preserved for reporting
    pub2 = mgr.get_public_status()
    assert pub2["api_usage"]["total_turns"] == 1
    assert pub2["api_usage"]["total_tokens"] == 62000


def test_extract_group_quota_status_weekly_and_5h() -> None:
    payload = {
        "command": {
            "data": {
                "groups": [
                    {
                        "name": "Gemini Models",
                        "buckets": [
                            {"name": "Five Hour Limit Remaining", "remaining_fraction": 0.8},
                            {
                                "name": "Weekly Limit Remaining",
                                "remaining_fraction": 0.0,
                                "reset_time": "2026-12-20T17:30:55Z",
                            },
                        ],
                    }
                ]
            }
        }
    }
    parsed = extract_group_quota_status(payload)
    assert parsed["found"] is True
    assert parsed["exhausted"] is True
    assert "Weekly Limit Remaining" in parsed["exhausted_bucket"]
    assert parsed["reset_at_iso"] == "2026-12-20T17:30:55Z"


def test_force_api_key_and_footer_provider_icons(tmp_path: Any) -> None:
    state_file = tmp_path / "gemini_fallback.json"
    mgr = QuotaFallbackManager(state_file=str(state_file))
    mgr.set_api_key("AIzaSyTestKey1234")
    # Even with enabled=False and active_fallback=False, force_api_key=True routes to gemini
    assert mgr.should_use_api_key() is False
    mgr.set_force_api_key(True)
    assert mgr.should_use_api_key() is True
    prov, model, settings, env = mgr.get_execution_overrides("gemini-4-hydrogen-medium")
    assert prov == "gemini"
    assert settings == {"modelProvider": "gemini"}
    assert env == {"GEMINI_API_KEY": "AIzaSyTestKey1234"}

    mgr.set_force_api_key(False)
    assert mgr.should_use_api_key() is False

    sub_msg = format_final_result("Hello", duration_seconds=1.2, total_tokens=100, provider="agy", model="gemini-4-hydrogen-medium")
    assert "💎" in sub_msg
    assert "🔑 API" not in sub_msg

    api_msg = format_final_result("Hello", duration_seconds=1.2, total_tokens=100, provider="gemini", model="gemini-4-hydrogen-medium")
    assert "🔑 API" in api_msg
    assert "💎" not in api_msg


@pytest.mark.asyncio
async def test_pre_turn_quota_recovery_switches_back_automatically(tmp_path: Any, monkeypatch: Any) -> None:
    from gateway.agy_bridge import AgyBridge, AgyEvent
    from gateway.config import Config
    from gateway.control_plane import ControlPlaneDB
    from gateway.core import GatewayCore
    from gateway.event_bus import EventBus
    from gateway.scheduler import TaskScheduler
    from gateway.session_manager import SessionManager

    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    cfg = Config(
        bot_token="123:abc",
        allowed_chat_ids={100},
        traces_file=str(tmp_path / "traces.jsonl"),
        gemini_fallback_file=str(tmp_path / "gemini_fallback.json"),
    )
    sm = SessionManager(tmp_path / "sessions.json")
    cp = ControlPlaneDB(tmp_path / "cp.db")
    sched = TaskScheduler(tmp_path / "schedules.json")
    eb = EventBus()
    sm.create_project(100, "demo", str(proj_dir))
    cp.register_project("demo", str(proj_dir), chat_id=100)

    core = GatewayCore(cfg, sm, cp, sched, event_bus=eb)
    core.quota_fallback.set_api_key("AIzaSyTestKey1234")
    core.quota_fallback.set_enabled(True)
    core.quota_fallback.activate_fallback(reason="5h limit reached", group="Gemini Models")
    core.quota_fallback.state.last_checked_ts = 0.0

    async def fake_usage():
        return {
            "command": {
                "data": {
                    "groups": [
                        {
                            "name": "Gemini Models",
                            "buckets": [
                                {"name": "Five Hour Limit Remaining", "remaining_fraction": 0.99, "reset_time": "2026-12-20T05:00:00Z"},
                            ],
                        }
                    ]
                }
            }
        }

    monkeypatch.setattr(core, "_fetch_agy_usage_json", fake_usage)

    seen_envs = []

    async def fake_stream(self, prompt, **kwargs):
        seen_envs.append(kwargs.get("extra_env") or {})
        yield AgyEvent(type="init", conversation_id="conv-1")
        yield AgyEvent(type="result", response="OK", duration_seconds=0.2, usage={"total_tokens": 10})

    monkeypatch.setattr(AgyBridge, "run_streaming", fake_stream)

    events = [ev async for ev in core.run_streaming_turn(100, "demo", "hi", skip_voice=True)]
    assert any(e.get("type") == "done" for e in events)
    assert core.quota_fallback.state.active_fallback is False
    assert seen_envs and "GEMINI_API_KEY" not in seen_envs[0]


@pytest.mark.asyncio
async def test_fetch_agy_usage_json_parses_stream_json(tmp_path: Any, monkeypatch: Any) -> None:
    import asyncio
    from gateway.config import Config
    from gateway.control_plane import ControlPlaneDB
    from gateway.core import GatewayCore
    from gateway.event_bus import EventBus
    from gateway.scheduler import TaskScheduler
    from gateway.session_manager import SessionManager

    cfg = Config(bot_token="123:abc", allowed_chat_ids={100}, traces_file=str(tmp_path / "traces.jsonl"))
    core = GatewayCore(
        cfg,
        SessionManager(tmp_path / "s.json"),
        ControlPlaneDB(tmp_path / "cp.db"),
        TaskScheduler(tmp_path / "sch.json"),
        event_bus=EventBus(),
    )

    class _FakeProc:
        async def communicate(self):
            line = b'{"event":"command_result","command":{"name":"usage","data":{"groups":[{"name":"Gemini Models","buckets":[{"remaining_fraction":0.95}]}]}}}\n'
            return line, b""

    async def fake_exec(*args, **kwargs):
        return _FakeProc()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    parsed = await core._fetch_agy_usage_json()
    assert parsed is not None
    assert parsed["command"]["name"] == "usage"


def test_compute_usage_delta_handles_cumulative_and_reset() -> None:
    from gateway.core import compute_usage_delta

    # First turn in a conversation returns raw values as-is
    first = compute_usage_delta(
        {"input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 200, "thinking_tokens": 50, "total_tokens": 1200},
        None,
        "conv-1",
    )
    assert first["total_tokens"] == 1200
    assert first["input_tokens"] == 1000

    # Second turn in same conversation subtracts cumulative prior snapshot
    second = compute_usage_delta(
        {"input_tokens": 1500, "cache_read_tokens": 900, "output_tokens": 350, "thinking_tokens": 80, "total_tokens": 1850},
        {
            "conversation_id": "conv-1",
            "input_tokens": 1000,
            "cache_read_tokens": 0,
            "output_tokens": 200,
            "thinking_tokens": 50,
            "total_tokens": 1200,
        },
        "conv-1",
    )
    assert second == {
        "input_tokens": 500,
        "cache_read_tokens": 900,
        "output_tokens": 150,
        "thinking_tokens": 30,
        "total_tokens": 650,
    }

    # Different conversation_id returns raw values without subtracting old conversation
    new_conv = compute_usage_delta(
        {"input_tokens": 400, "output_tokens": 100, "total_tokens": 500},
        {"conversation_id": "conv-1", "input_tokens": 1500, "output_tokens": 350, "total_tokens": 1850},
        "conv-2",
    )
    assert new_conv["total_tokens"] == 500
