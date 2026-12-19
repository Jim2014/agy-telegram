"""Unit tests for gateway.config."""

import os
from pathlib import Path
import pytest
from gateway.config import Config


def test_default_config():
    cfg = Config()
    assert cfg.default_model == "gemini-3.8-flash"
    assert cfg.default_effort == "high"
    assert cfg.default_permission_preset == "auto"
    assert cfg.busy_mode == "steer"
    assert cfg.ipc_max_hops == 3
    assert cfg.traces_file == "runtime/traces.jsonl"
    assert cfg.schedules_file == "runtime/schedules.json"
    assert cfg.scheduler_enabled is True
    assert cfg.stream_throttle_seconds == 1.0
    assert cfg.agy_timeout_seconds == 300
    assert cfg.log_file == "runtime/gateway.log"
    assert cfg.error_log_file == "runtime/errors.log"
    assert cfg.sessions_file == "runtime/sessions.json"
    assert cfg.allow_all_chats is False
    assert cfg.dm_pairing_enabled is True
    assert cfg.is_chat_allowed(123456) is False


def test_token_validation():
    cfg = Config(bot_token="")
    assert cfg.is_token_valid() is False

    cfg = Config(bot_token="your_bot_token_here")
    assert cfg.is_token_valid() is False

    cfg = Config(bot_token="invalid_token_no_colon")
    assert cfg.is_token_valid() is False

    cfg = Config(bot_token="abc:def123")
    assert cfg.is_token_valid() is False

    cfg = Config(bot_token="123456789:ABCdefGHIjklMNOpqrsTUVwxyz")
    assert cfg.is_token_valid() is True


def test_chat_whitelist():
    cfg = Config(allowed_chat_ids={111, 222})
    assert cfg.is_chat_allowed(111) is True
    assert cfg.is_chat_allowed(222) is True
    assert cfg.is_chat_allowed(333) is False

    # Empty whitelist denies all by default
    cfg_empty = Config(allowed_chat_ids=set())
    assert cfg_empty.is_chat_allowed(999) is False

    # Explicit open-access override allows all
    cfg_open = Config(allowed_chat_ids=set(), allow_all_chats=True)
    assert cfg_open.is_chat_allowed(999) is True


def test_load_from_env_file(tmp_path):
    env_file = tmp_path / ".test.env"
    env_file.write_text(
        "BOT_TOKEN=999999:SecReTtOkEn\n"
        "ALLOWED_CHAT_IDS=123,456\n"
        "DEFAULT_MODEL=gemini-2.5-pro\n"
        "DEFAULT_EFFORT=high\n"
        "STREAM_THROTTLE_SECONDS=2.5\n"
        "AGY_TIMEOUT_SECONDS=180\n"
    )

    cfg = Config.load(env_path=env_file)
    assert cfg.bot_token == "999999:SecReTtOkEn"
    assert cfg.is_token_valid() is True
    assert cfg.allowed_chat_ids == {123, 456}
    assert cfg.default_model == "gemini-2.5-pro"
    assert cfg.default_effort == "high"
    assert cfg.stream_throttle_seconds == 2.5
    assert cfg.agy_timeout_seconds == 180


def test_default_system_prompt():
    cfg = Config.load(env_path=Path("/non_existent_env_file"))
    assert "[AGY_FILE]" in cfg.system_prompt
    assert "[END_AGY_FILE]" in cfg.system_prompt
    assert "mobile" in cfg.system_prompt
    assert "Markdown" in cfg.system_prompt
    assert "Raw HTML" in cfg.system_prompt
    assert "File Path" in cfg.system_prompt
    assert "agy-telegram" in cfg.system_prompt


def test_system_prompt_env_override(tmp_path):
    env_file = tmp_path / ".test.prompt.env"
    env_file.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "AGY_SYSTEM_PROMPT=Custom instruction line 1\\nCustom instruction line 2\n"
    )
    cfg = Config.load(env_path=env_file)
    assert "Custom instruction line 1\nCustom instruction line 2" == cfg.system_prompt


def test_system_prompt_file_override(tmp_path):
    prompt_file = tmp_path / "custom_prompt.md"
    prompt_file.write_text("# Custom Instructions\nFollow strict rules for output.", encoding="utf-8")

    env_file = tmp_path / ".test.prompt_file.env"
    env_file.write_text(
        f"BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        f"AGY_SYSTEM_PROMPT_FILE={prompt_file}\n"
        f"AGY_SYSTEM_PROMPT=Should be overridden by file\n"
    )
    cfg = Config.load(env_path=env_file)
    assert cfg.system_prompt == "# Custom Instructions\nFollow strict rules for output."


def test_permission_preset_config(tmp_path):
    env_auto = tmp_path / ".perm.env"
    env_auto.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "AGY_PERMISSION_PRESET=auto\n"
    )
    assert Config.load(env_path=env_auto).default_permission_preset == "auto"

    env_plan = tmp_path / ".plan.env"
    env_plan.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "AGY_PERMISSION_PRESET=plan\n"
    )
    assert Config.load(env_path=env_plan).default_permission_preset == "plan"

    env_bad = tmp_path / ".bad.env"
    env_bad.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "AGY_PERMISSION_PRESET=unknown_mode\n"
        "BUSY_MODE=queue\n"
        "SCHEDULER_ENABLED=false\n"
        "SCHEDULES_FILE=runtime/custom_sched.json\n"
        "IPC_MAX_HOPS=5\n"
        "TRACES_FILE=runtime/custom_traces.jsonl\n"
        "ERROR_LOG_FILE=runtime/custom_errors.log\n"
    )
    cfg_bad = Config.load(env_path=env_bad)
    assert cfg_bad.default_permission_preset == "auto"
    assert cfg_bad.busy_mode == "queue"
    assert cfg_bad.scheduler_enabled is False
    assert cfg_bad.schedules_file == "runtime/custom_sched.json"
    assert cfg_bad.ipc_max_hops == 5
    assert cfg_bad.traces_file == "runtime/custom_traces.jsonl"
    assert cfg_bad.error_log_file == "runtime/custom_errors.log"


def test_lan_file_config_defaults_and_overrides(tmp_path):
    default_cfg = Config()
    assert default_cfg.lan_file_base_url == ""

    env_file = tmp_path / ".lan.env"
    env_file.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "LAN_FILE_BASE_URL=http://{lan_ip}:9423/\n"
        f"LAN_FILE_ROOT_DIR={tmp_path}\n"
    )
    cfg = Config.load(env_path=env_file)
    assert cfg.lan_file_base_url == "http://{lan_ip}:9423"
    assert cfg.lan_file_root_dir == str(tmp_path)


def test_web_ui_config_defaults_and_overrides(tmp_path):
    default_cfg = Config()
    assert default_cfg.web_ui_enabled is False
    assert default_cfg.web_ui_port == 8765
    assert default_cfg.web_ui_bind == "0.0.0.0"
    assert default_cfg.web_ui_public_host == ""
    assert default_cfg.web_ui_token == ""
    assert default_cfg.web_ui_token_file == "runtime/web_ui_token.txt"
    assert default_cfg.telegram_sync_web_turns == "summary"

    env_file = tmp_path / ".web.env"
    env_file.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "WEB_UI_ENABLED=true\n"
        "WEB_UI_PORT=9000\n"
        "WEB_UI_BIND=tailscale\n"
        "WEB_UI_PUBLIC_HOST=tailscale\n"
        "WEB_UI_TOKEN=custom-tok\n"
        "WEB_UI_TOKEN_FILE=runtime/custom_web_tok.txt\n"
        "TELEGRAM_SYNC_WEB_TURNS=full\n"
    )
    cfg = Config.load(env_path=env_file)
    assert cfg.web_ui_enabled is True
    assert cfg.web_ui_port == 9000
    assert cfg.web_ui_bind == "tailscale"
    assert cfg.web_ui_public_host == "tailscale"
    assert cfg.web_ui_token == "custom-tok"
    assert cfg.web_ui_token_file == "runtime/custom_web_tok.txt"
    assert cfg.telegram_sync_web_turns == "full"


def test_ipc_guardrail_config_defaults_and_overrides(tmp_path):
    default_cfg = Config()
    assert default_cfg.ipc_max_hops == 3
    assert default_cfg.ipc_max_calls_per_trace == 12
    assert default_cfg.ipc_pair_limit_per_window == 4
    assert default_cfg.ipc_pair_window_seconds == 600
    assert default_cfg.ipc_global_limit_per_hour == 30
    assert default_cfg.ipc_busy_wait_seconds == 120
    assert default_cfg.ipc_timeout_seconds == 300

    env_file = tmp_path / ".ipc.env"
    env_file.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "IPC_MAX_HOPS=4\n"
        "IPC_MAX_CALLS_PER_TRACE=20\n"
        "IPC_PAIR_LIMIT_PER_10MIN=6\n"
        "IPC_PAIR_WINDOW_SECONDS=300\n"
        "IPC_GLOBAL_LIMIT_PER_HOUR=60\n"
        "IPC_BUSY_WAIT_SECONDS=45\n"
        "IPC_TIMEOUT_SECONDS=180\n"
    )
    cfg = Config.load(env_path=env_file)
    assert cfg.ipc_max_hops == 4
    assert cfg.ipc_max_calls_per_trace == 20
    assert cfg.ipc_pair_limit_per_window == 6
    assert cfg.ipc_pair_window_seconds == 300
    assert cfg.ipc_global_limit_per_hour == 60
    assert cfg.ipc_busy_wait_seconds == 45
    assert cfg.ipc_timeout_seconds == 180


def test_maintenance_config_defaults_and_overrides(tmp_path):
    default_cfg = Config()
    assert default_cfg.auto_maintenance_enabled is True
    assert default_cfg.agy_compact_max_mb == 20
    assert default_cfg.agy_compact_idle_seconds == 1800
    assert default_cfg.db_messages_max_per_project == 500
    assert default_cfg.runtime_cache_max_mb == 100

    env_file = tmp_path / ".maint.env"
    env_file.write_text(
        "BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrsTUVwxyz\n"
        "AUTO_MAINTENANCE_ENABLED=false\n"
        "AGY_COMPACT_MAX_MB=30\n"
        "AGY_COMPACT_IDLE_SECONDS=3600\n"
        "DB_MESSAGES_MAX_PER_PROJECT=250\n"
        "RUNTIME_CACHE_MAX_MB=80\n"
    )
    cfg = Config.load(env_path=env_file)
    assert cfg.auto_maintenance_enabled is False
    assert cfg.agy_compact_max_mb == 30
    assert cfg.agy_compact_idle_seconds == 3600
    assert cfg.db_messages_max_per_project == 250
    assert cfg.runtime_cache_max_mb == 80

