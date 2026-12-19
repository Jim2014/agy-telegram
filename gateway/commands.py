import asyncio
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_repo_root = str(Path(__file__).resolve().parent.parent)
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from gateway.agy_bridge import parse_permission_preset
from gateway.board_renderer import format_digest_telegram_html, render_control_board_html
from gateway.control_plane import install_project_bus_rule
from gateway.dir_tree import generate_dir_tree_html, scan_directory_tree
from gateway.file_renderers import render_file_to_html
from gateway.message_formatter import (
    escape_html,
    format_duration,
    format_local_reset_time,
    format_tokens,
    generate_standalone_html,
)
from gateway.ui_keyboards import (
    build_artifacts_keyboard,
    build_apikey_keyboard,
    build_board_keyboard,
    build_busy_mode_keyboard,
    build_effort_keyboard,
    build_help_keyboard,
    build_html_keyboard,
    build_logs_keyboard,
    build_model_keyboard,
    build_permissions_keyboard,
    build_projects_keyboard,
    build_schedules_keyboard,
    build_skills_keyboard,
    build_usage_keyboard,
    build_voice_keyboard,
    fetch_agy_models,
)
from gateway.quota_fallback import AVAILABLE_FALLBACK_MODELS

logger = logging.getLogger(__name__)


async def handle_cmd_help(bot: Any, chat_id: int, edit_message_id: Optional[int] = None) -> None:
    """Send interactive help manual & master command dashboard."""
    session = bot.session_manager.get_session(chat_id)
    active_proj = session.active_project or "(none)"
    conv_id = session.conversation_id
    conv_text = f"<code>{escape_html(conv_id[:8])}...</code>" if conv_id else "<i>(New session)</i>"
    help_text = (
        "🤖 <b>agy-telegram Command Center</b>\n\n"
        "Direct interface to <b>agy</b> (Antigravity CLI) with real-time streaming, project isolation, multi-agent tools, and HTML exports.\n\n"
        "<b>Core Commands:</b>\n"
        "• <code>/usage</code> / <code>/quota</code> — View real-time Google model limits & credits\n"
        "• <code>/status</code> — Show active project, model, tokens & metrics\n"
        "• <code>/projects</code> — List & switch workspaces (<code>/open &lt;name&gt;</code>, <code>/new</code>)\n"
        "• <code>/model</code> — Switch model (<code>/model gemini-3.8-flash</code> | <code>pro</code>)\n"
        "• <code>/effort</code> — Set reasoning effort (<code>low</code> | <code>medium</code> | <code>high</code>)\n"
        "• <code>/permissions</code> / <code>/perm</code> — Set permission preset (<code>auto</code> | <code>accept-edits</code> | <code>plan</code> | <code>turbo</code>)\n"
        "• <code>/skills</code> — Explore active agent skills & plugins\n"
        "• <code>/artifacts</code> — View & download conversation artifacts/scripts\n"
        "• <code>/dir</code> — Browse workspace file tree & interactive HTML navigator\n"
        "• <code>/file &lt;path&gt;</code> — Send workspace file document to Telegram\n"
        "• <code>/export</code> — Export conversation report as standalone HTML\n"
        "• <code>/voice</code> — Configure voice podcast broadcast mode\n"
        "• <code>/html</code> — Configure automatic HTML attachment mode\n"
        "• <code>/busy</code> — Set busy input policy (<code>steer</code> | <code>queue</code> | <code>clear</code>)\n"
        "• <code>/schedule</code> / <code>/heartbeat</code> — Manage recurring cron &amp; heartbeat tasks\n"
        "• <code>/board</code> — Control board, project lifecycle &amp; bus rule installer\n"
        "• <code>/web</code> — Open parallel live Web UI (Board, Chat, Schedules, Reports)\n"
        "• <code>/digest</code> — System-wide summary report &amp; scheduled daily digest\n"
        "• <code>/logs</code> / <code>/traces</code> — Inspect recent error logs &amp; structured execution traces\n"
        "• <code>/steer &lt;text&gt;</code> — Steer/guide currently running agy prompt\n"
        "• <code>/stop</code> — Interrupt currently executing agy prompt\n"
        "• <code>/reset</code> — Clear conversation history for active project\n\n"
        f"<b>Active Project:</b> <code>{escape_html(active_proj)}</code> ({conv_text})\n\n"
        "💡 <i>Tap any quick action button below or type slash commands directly.</i>"
    )
    reply_markup = build_help_keyboard()
    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=help_text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=help_text, reply_markup=reply_markup)


async def handle_cmd_new(bot: Any, chat_id: int, arg: str) -> None:
    """Create a new project workspace (/new [--init] <name> <path>) or open if exists."""
    if bot.session_manager.is_busy(chat_id):
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ A task is currently running. Please /stop it first before switching projects.",
        )
        return

    raw_tokens = (arg or "").split()
    init_rule = False
    clean_tokens: List[str] = []
    for tok in raw_tokens:
        if tok in ("--init", "-i"):
            init_rule = True
        else:
            clean_tokens.append(tok)

    parts = [clean_tokens[0], " ".join(clean_tokens[1:])] if len(clean_tokens) >= 2 else clean_tokens
    session = bot.session_manager.get_session(chat_id)

    if len(parts) == 0:
        await bot._safe_send_message(
            chat_id=chat_id,
            text=(
                "⚠️ Usage: <code>/new [--init] &lt;name&gt; &lt;path&gt;</code>\n"
                "Create and switch to a new project workspace."
            ),
        )
        return

    name = parts[0].strip()

    # If project already exists, treat as /open
    if name in session.projects:
        bot.session_manager.open_project(chat_id, name)
        path_val = session.active_path() or ""
        path_note = ""
        if path_val:
            p_obj = Path(path_val)
            if not p_obj.exists():
                p_obj.mkdir(parents=True, exist_ok=True)
                path_note = " <i>(Directory created)</i>"
        if hasattr(bot, "control_plane"):
            bot.control_plane.register_project(
                name=name,
                path=path_val,
                chat_id=chat_id,
                max_schedules=getattr(bot.config, "bus_max_schedules_per_project", 5),
                min_interval_seconds=getattr(bot.config, "bus_min_schedule_interval", 300),
                rate_limit_per_hour=getattr(bot.config, "bus_rate_limit_per_hour", 20),
            )
        rule_note = ""
        if init_rule and path_val:
            fallback_cli = str((Path(_repo_root) / "agy-bus").resolve())
            install_project_bus_rule(name, path_val, fallback_cli_path=fallback_cli)
            if hasattr(bot, "control_plane"):
                bot.control_plane.mark_rule_installed(name, True)
            rule_note = "\n• <b>Bus Rule:</b> <code>.agents/rules/agy-bus.md</code> installed"
        conv_id = session.conversation_id
        conv_text = f"<code>{escape_html(conv_id[:8])}...</code>" if conv_id else "<i>(New session)</i>"
        await bot._safe_send_message(
            chat_id=chat_id,
            text=(
                f"📂 Project <b>{escape_html(name)}</b> already exists. Switched to it!\n"
                f"• <b>Path:</b> <code>{escape_html(path_val)}</code>{path_note}\n"
                f"• <b>Conversation:</b> {conv_text}{rule_note}"
            ),
        )
        return

    # Name does not exist yet; requires path
    if len(parts) < 2:
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"⚠️ Usage: <code>/new {escape_html(name)} &lt;path&gt;</code>\nPlease provide the directory path for the new project.",
        )
        return

    path_str = parts[1].strip()
    target_path_obj = Path(path_str).expanduser().resolve()
    dir_existed = target_path_obj.is_dir()
    target_path_obj.mkdir(parents=True, exist_ok=True)
    target_path = str(target_path_obj)
    bot.session_manager.create_project(chat_id, name, target_path)
    if hasattr(bot, "control_plane"):
        bot.control_plane.register_project(
            name=name,
            path=target_path,
            chat_id=chat_id,
            max_schedules=getattr(bot.config, "bus_max_schedules_per_project", 5),
            min_interval_seconds=getattr(bot.config, "bus_min_schedule_interval", 300),
            rate_limit_per_hour=getattr(bot.config, "bus_rate_limit_per_hour", 20),
        )
    rule_note = ""
    if init_rule:
        fallback_cli = str((Path(_repo_root) / "agy-bus").resolve())
        install_project_bus_rule(name, target_path, fallback_cli_path=fallback_cli)
        if hasattr(bot, "control_plane"):
            bot.control_plane.mark_rule_installed(name, True)
        rule_note = "\n• <b>Bus Rule:</b> <code>.agents/rules/agy-bus.md</code> installed"
    asyncio.create_task(bot.update_pinned_banner(chat_id))

    dir_status = " <i>(Existing directory)</i>" if dir_existed else " <i>(Directory created)</i>"
    await bot._safe_send_message(
        chat_id=chat_id,
        text=(
            f"✨ <b>Project created and activated!</b>\n"
            f"• <b>Project:</b> <code>{escape_html(name)}</code>\n"
            f"• <b>Path:</b> <code>{escape_html(target_path)}</code>{dir_status}\n"
            f"• <b>Conversation:</b> <i>(New session)</i>{rule_note}"
        ),
    )


async def handle_cmd_open(bot: Any, chat_id: int, arg: str) -> None:
    """Open and switch to an existing project (/open <name>)."""
    if bot.session_manager.is_busy(chat_id):
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ A task is currently running. Please /stop it first before switching projects.",
        )
        return

    if not arg:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ Usage: <code>/open &lt;name&gt;</code>\nUse <code>/projects</code> to see available projects.",
        )
        return

    name = arg.strip()
    session = bot.session_manager.get_session(chat_id)

    if name not in session.projects:
        projects = bot.session_manager.list_projects(chat_id)
        if projects:
            plist = "\n".join([f"• <code>{escape_html(p)}</code>" for p in projects.keys()])
            msg = f"❌ Project <code>{escape_html(name)}</code> not found.\n\n<b>Available projects:</b>\n{plist}\n\nUse <code>/projects</code> to view details."
        else:
            msg = f"❌ Project <code>{escape_html(name)}</code> not found. No projects exist yet.\nUse <code>/new &lt;name&gt; &lt;path&gt;</code> to create one."
        await bot._safe_send_message(chat_id=chat_id, text=msg)
        return

    if hasattr(bot, "active_bridges") and chat_id in bot.active_bridges:
        bridge = bot.active_bridges[chat_id]
        if bridge and bridge.is_running():
            await bridge.stop()

    bot.session_manager.open_project(chat_id, name)
    asyncio.create_task(bot.update_pinned_banner(chat_id))
    path_val = session.active_path() or ""
    path_note = ""
    if path_val:
        p_obj = Path(path_val)
        if not p_obj.exists():
            p_obj.mkdir(parents=True, exist_ok=True)
            path_note = " <i>(Directory created)</i>"
    conv_id = session.conversation_id
    conv_text = f"<code>{escape_html(conv_id[:8])}...</code>" if conv_id else "<i>(New session)</i>"

    await bot._safe_send_message(
        chat_id=chat_id,
        text=(
            f"📂 <b>Opened project:</b> <code>{escape_html(name)}</code>\n"
            f"• <b>Path:</b> <code>{escape_html(path_val)}</code>{path_note}\n"
            f"• <b>Conversation:</b> {conv_text}"
        ),
    )


async def handle_cmd_projects(bot: Any, chat_id: int, edit_message_id: Optional[int] = None) -> None:
    """List all projects in current session with interactive inline option buttons."""
    session = bot.session_manager.get_session(chat_id)
    projects = session.projects
    full_text, reply_markup = build_projects_keyboard(projects, session.active_project)

    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=full_text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(
            chat_id=chat_id,
            text=full_text,
            reply_markup=reply_markup,
        )


async def handle_cmd_delete(bot: Any, chat_id: int, arg: str) -> None:
    """Delete a project workspace (/delete <name>)."""
    if bot.session_manager.is_busy(chat_id):
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ A task is currently running. Please /stop it first before deleting projects.",
        )
        return

    if not arg:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ Usage: <code>/delete &lt;name&gt;</code>\nDelete a project workspace from session manager.",
        )
        return

    name = arg.strip()
    session = bot.session_manager.get_session(chat_id)

    if name not in session.projects:
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"❌ Project <code>{escape_html(name)}</code> does not exist.",
        )
        return

    if session.active_project == name:
        if hasattr(bot, "active_bridges") and chat_id in bot.active_bridges:
            bridge = bot.active_bridges[chat_id]
            if bridge and bridge.is_running():
                await bridge.stop()

    bot.session_manager.delete_project(chat_id, name)
    await bot._safe_send_message(
        chat_id=chat_id,
        text=f"🗑️ Project <b>{escape_html(name)}</b> deleted successfully.",
    )


async def handle_cmd_reset(bot: Any, chat_id: int) -> None:
    """Reset conversation_id for active project."""
    if bot.session_manager.is_busy(chat_id):
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ A task is currently running. Please /stop it first before resetting.",
        )
        return

    session = bot.session_manager.get_session(chat_id)
    active = session.active_project
    bot.session_manager.reset_session(chat_id)

    if hasattr(bot, "active_bridges") and chat_id in bot.active_bridges:
        bridge = bot.active_bridges[chat_id]
        if bridge and bridge.is_running():
            await bridge.stop()

    proj_info = f" for project <b>{escape_html(active)}</b>" if active else ""
    await bot._safe_send_message(
        chat_id=chat_id,
        text=f"🔄 <b>Session reset{proj_info}.</b> Next message will start a fresh conversation.",
    )


async def handle_cmd_status(bot: Any, chat_id: int) -> None:
    """Display current bot & session status with cumulative conversation statistics."""
    session = bot.session_manager.get_session(chat_id)
    conv_id = session.conversation_id or "<i>(None - new conversation)</i>"
    if session.conversation_id:
        conv_id = f"<code>{escape_html(session.conversation_id)}</code>"

    active_proj = session.active_project or "<i>(default / none)</i>"
    active_path = session.active_path() or bot.config.agy_working_dir or os.getcwd()
    model_str = session.model or bot.config.default_model or "gemini-3.8-flash"
    effort_str = session.effort or bot.config.default_effort or "high"
    perm_str = session.get_permission_preset(default=getattr(bot.config, "default_permission_preset", "auto"))
    busy_mode_str = bot.session_manager.normalize_busy_mode(
        getattr(session, "busy_mode", None) or getattr(bot.config, "busy_mode", "steer")
    )
    queued_cnt = len(getattr(bot, "_prompt_queues", {}).get(chat_id, []))
    sched_cnt = len(bot.scheduler.list_tasks(chat_id=chat_id)) if hasattr(bot, "scheduler") else 0
    busy_status = "🔴 Busy (Running prompt)" if session.is_busy else "🟢 Idle"

    # Startup time + uptime
    started_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(bot.started_at))
    uptime = max(0, int(time.time() - bot.started_at))
    if uptime < 60:
        uptime_str = f"{uptime}s"
    elif uptime < 3600:
        uptime_str = f"{uptime // 60}m {uptime % 60}s"
    else:
        uptime_str = f"{uptime // 3600}h {(uptime % 3600) // 60}m"

    # Cumulative session statistics
    active_stats = bot.session_manager.get_active_stats(chat_id)
    total_turns = active_stats.get("total_turns", 0)
    cum_tokens = active_stats.get("total_tokens", 0)
    cum_thinking = active_stats.get("thinking_tokens", 0)
    cum_duration = active_stats.get("total_duration_seconds", 0.0)
    session_start = active_stats.get("session_started_at", session.created_at)

    tok_str = format_tokens(cum_tokens, cum_thinking)
    dur_str = format_duration(cum_duration)
    session_age = max(0, int(time.time() - session_start))
    sess_age_str = format_duration(session_age)

    agy_ver = await bot.core.get_agy_version() if hasattr(bot, "core") else ""
    agy_ver_line = f"• <b>agy CLI:</b> <code>{escape_html(agy_ver)}</code>\n" if agy_ver else ""
    status_text = (
        "📊 <b>Session &amp; System Status:</b>\n\n"
        f"• <b>Status:</b> {busy_status}\n"
        f"• <b>Gateway Uptime:</b> <code>{uptime_str}</code> (started <code>{started_str}</code>)\n"
        + agy_ver_line
        + f"• <b>Active Project:</b> <code>{escape_html(active_proj)}</code>\n"
        f"• <b>Working Directory:</b> <code>{escape_html(active_path)}</code>\n"
        f"• <b>Model:</b> <code>{escape_html(model_str)}</code>\n"
        f"• <b>Effort:</b> <code>{escape_html(effort_str)}</code>\n"
        f"• <b>Permissions:</b> <code>{escape_html(perm_str)}</code>\n"
        f"• <b>Busy Policy:</b> <code>{escape_html(busy_mode_str)}</code>"
        + (f" ({queued_cnt} queued)" if queued_cnt else "")
        + "\n"
        + f"• <b>Scheduled Tasks:</b> <code>{sched_cnt}</code>\n\n"
        "📈 <b>Active Session Cumulative Stats:</b>\n"
        f"• <b>Conversation ID:</b> {conv_id}\n"
        f"• <b>Session Age:</b> <code>{sess_age_str}</code>\n"
        f"• <b>Total Turns:</b> <code>{total_turns} turn(s)</code>\n"
        f"• <b>Total Tokens:</b> <code>{tok_str}</code>\n"
        f"• <b>Cumulative Runtime:</b> <code>{dur_str}</code>\n\n"
        f"📁 <b>Configured Projects:</b> {len(session.projects)}\n"
    )
    await bot._safe_send_message(chat_id=chat_id, text=status_text)


async def handle_cmd_model(bot: Any, chat_id: int, arg: str = "", edit_message_id: Optional[int] = None) -> None:
    """Change or view model with interactive option buttons showing active status."""
    session = bot.session_manager.get_session(chat_id)
    force_refresh = False
    if arg:
        val = arg.strip()
        if val.lower() == "refresh":
            force_refresh = True
        elif val.lower() != "show":
            if val.lower() in ("reset", "default"):
                bot.session_manager.set_model(chat_id, None)
            else:
                bot.session_manager.set_model(chat_id, val)
            asyncio.create_task(bot.update_pinned_banner(chat_id))

    cur_model = session.model or bot.config.default_model or "gemini-3.8-flash"
    cur_effort = session.effort or bot.config.default_effort or "high"

    # Dynamically fetch available models from agy CLI
    if hasattr(bot.config, "get_resolved_agy_bin"):
        agy_bin = bot.config.get_resolved_agy_bin()
    else:
        agy_bin = getattr(bot.config, "agy_bin_path", str(Path.home() / ".local" / "bin" / "agy"))
    models = await fetch_agy_models(agy_bin=agy_bin, force_refresh=force_refresh)

    text, reply_markup = build_model_keyboard(cur_model, cur_effort, models=models)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_effort(bot: Any, chat_id: int, arg: str = "", edit_message_id: Optional[int] = None) -> None:
    """Change reasoning effort with interactive option buttons showing active status."""
    session = bot.session_manager.get_session(chat_id)
    if arg and arg.lower() != "show":
        val = arg.strip().lower()
        if val not in ("low", "medium", "high"):
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Invalid effort value. Allowed: <code>low</code>, <code>medium</code>, <code>high</code>.",
            )
            return
        bot.session_manager.set_effort(chat_id, val)
        asyncio.create_task(bot.update_pinned_banner(chat_id))

    cur_model = session.model or bot.config.default_model or "gemini-3.8-flash"
    cur_effort = session.effort or bot.config.default_effort or "high"

    text, reply_markup = build_effort_keyboard(cur_model, cur_effort)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_permissions(bot: Any, chat_id: int, arg: str = "", edit_message_id: Optional[int] = None) -> None:
    """Change or view permission preset (/permissions auto | accept-edits | plan | turbo)."""
    session = bot.session_manager.get_session(chat_id)
    if arg and arg.strip().lower() != "show":
        raw_val = arg.strip().lower()
        if raw_val in ("reset", "default"):
            bot.session_manager.set_permission_preset(chat_id, None)
        else:
            parsed = parse_permission_preset(raw_val)
            if parsed is None:
                await bot._safe_send_message(
                    chat_id=chat_id,
                    text=(
                        "⚠️ Invalid permission preset. Allowed: "
                        "<code>auto</code>, <code>accept-edits</code>, <code>plan</code>, <code>turbo</code> (or <code>default</code>)."
                    ),
                )
                return
            bot.session_manager.set_permission_preset(chat_id, parsed)
        asyncio.create_task(bot.update_pinned_banner(chat_id))

    cur_preset = session.get_permission_preset(default=getattr(bot.config, "default_permission_preset", "auto"))
    cur_model = session.model or bot.config.default_model or "gemini-3.8-flash"

    text, reply_markup = build_permissions_keyboard(cur_preset, cur_model, project_name=session.active_project)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_pin(bot: Any, chat_id: int, reply_to_id: Optional[int] = None) -> None:
    """Update or re-pin the project hub status banner at top of chat (/pin, /banner)."""
    msg_id = await bot.update_pinned_banner(chat_id, force_repin=True)
    if msg_id:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="📌 <b>Pinned project banner updated and pinned to top of chat.</b>",
            reply_to_message_id=reply_to_id,
        )
    else:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ Failed to pin banner. Please check bot permissions in chat.",
            reply_to_message_id=reply_to_id,
        )


async def handle_cmd_voice(bot: Any, chat_id: int, arg: str = "", edit_message_id: Optional[int] = None) -> None:
    """Configure voice podcast summary mode (/voice disable | ondemand | autosend)."""
    session = bot.session_manager.get_session(chat_id)
    if arg and arg.lower() != "show":
        val = arg.strip().lower()
        if val in ("disable", "off"):
            mode = "disable"
            bot.session_manager.set_tts_mode(chat_id, mode)
        elif val in ("ondemand", "autogen", "script", "manual"):
            mode = "ondemand"
            bot.session_manager.set_tts_mode(chat_id, mode)
        elif val in ("autosend", "autoplay", "direct", "auto", "on"):
            mode = "autosend"
            bot.session_manager.set_tts_mode(chat_id, mode)
        else:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/voice disable</code> | <code>/voice ondemand</code> | <code>/voice autosend</code>",
            )
            return

    cur_mode = session.tts_mode or getattr(bot.config, "tts_mode", "ondemand")
    text, reply_markup = build_voice_keyboard(cur_mode)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_html(bot: Any, chat_id: int, arg: str = "", edit_message_id: Optional[int] = None) -> None:
    """Configure automatic HTML attachment mode (/html auto | explicit | off)."""
    session = bot.session_manager.get_session(chat_id)
    if arg and arg.lower() != "show":
        val = arg.strip().lower()
        if val in ("auto", "on", "enable", "all"):
            bot.session_manager.set_html_mode(chat_id, "auto")
        elif val in ("explicit", "manual", "ondemand", "agy_file"):
            bot.session_manager.set_html_mode(chat_id, "explicit")
        elif val in ("off", "disable", "disabled", "none"):
            bot.session_manager.set_html_mode(chat_id, "off")
        else:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/html auto</code> | <code>/html explicit</code> | <code>/html off</code>",
            )
            return

    cur_mode = getattr(session, "html_mode", None) or getattr(bot.config, "html_mode", "auto")
    text, reply_markup = build_html_keyboard(cur_mode)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_dir(bot: Any, chat_id: int, arg: str = "", reply_to_id: Optional[int] = None) -> None:
    """Browse workspace directory and export interactive collapsible HTML file tree viewer."""
    session = bot.session_manager.get_session(chat_id)
    active_proj = session.active_project or "default"
    base_dir = session.active_path() or bot.config.agy_working_dir or os.getcwd()

    if arg:
        target_dir = (Path(base_dir) / arg.strip()).expanduser().resolve()
    else:
        target_dir = Path(base_dir).expanduser().resolve()

    if not target_dir.is_dir():
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"⚠️ Directory does not exist: <code>{escape_html(str(target_dir))}</code>",
            reply_to_message_id=reply_to_id,
        )
        return

    await bot._safe_send_chat_action(chat_id, "upload_document")
    scan_data = scan_directory_tree(target_dir)

    html_doc = generate_dir_tree_html(
        root_path=target_dir,
        project_name=active_proj,
        scan_data=scan_data,
    )

    rel_title = f"{active_proj}_{target_dir.name}" if target_dir.name != active_proj else active_proj
    filename = f"tree_{rel_title}.html"

    total_files = scan_data.get("total_files", 0)
    total_dirs = scan_data.get("total_dirs", 0)
    total_size = scan_data.get("total_size_str", "0 B")

    # Top level preview (up to 8 items)
    top_items = scan_data.get("tree", [])[:8]
    preview_lines: List[str] = []
    for item in top_items:
        icon = "📁" if item.get("is_dir") else item.get("icon", "📄")
        sz_badge = f" ({item.get('size_str')})" if not item.get("is_dir") else ""
        preview_lines.append(f"  {icon} <code>{escape_html(item['name'])}</code>{sz_badge}")

    if len(scan_data.get("tree", [])) > 8:
        preview_lines.append(f"  <i>...and {len(scan_data['tree']) - 8} more items</i>")

    preview_text = "\n".join(preview_lines) if preview_lines else "  <i>(Empty directory)</i>"

    caption = (
        f"📁 <b>{escape_html(active_proj)} Workspace Tree</b>\n\n"
        f"• <b>Folders:</b> {total_dirs} | <b>Files:</b> {total_files} | <b>Total:</b> {total_size}\n"
        f"• <b>Path:</b> <code>{escape_html(str(target_dir))}</code>\n\n"
        f"<b>Top-Level Preview:</b>\n{preview_text}\n\n"
        f"💡 <i>Open the attached HTML to expand/collapse folders and tap any file to copy its <code>/file</code> command!</i>"
    )

    doc_res = await bot._safe_send_document(
        chat_id=chat_id,
        document_content=html_doc,
        filename=filename,
        caption=caption,
        reply_to_message_id=reply_to_id,
    )

    if not doc_res:
        await bot._safe_send_message(
            chat_id=chat_id,
            text=caption,
            reply_to_message_id=reply_to_id,
        )


async def handle_cmd_file(bot: Any, chat_id: int, arg: str, reply_to_id: Optional[int]) -> None:
    """Send a project workspace file as document (/file [-h] <relative_or_abs_path>)."""
    parts = arg.strip().split() if arg else []
    as_html = False
    path_parts: List[str] = []
    for p in parts:
        if p in ("-h", "--html", "-H"):
            as_html = True
        else:
            path_parts.append(p)

    file_arg = " ".join(path_parts).strip()
    if not file_arg:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ Usage: <code>/file [-h] &lt;relative_or_abs_path&gt;</code>\nSend a workspace file directly to Telegram (use <code>-h</code> to render as HTML).",
            reply_to_message_id=reply_to_id,
        )
        return

    session = bot.session_manager.get_session(chat_id)
    active_proj = session.active_project or "default"
    base_dir = Path(session.active_path() or bot.config.agy_working_dir or os.getcwd())
    raw_path = Path(file_arg).expanduser()

    target_file = (base_dir / raw_path).resolve() if not raw_path.is_absolute() else raw_path.resolve()

    if not target_file.is_file():
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"❌ File not found: <code>{escape_html(str(target_file))}</code>",
            reply_to_message_id=reply_to_id,
        )
        return

    size_kb = target_file.stat().st_size / 1024
    size_str = f"{size_kb:.1f} KB" if size_kb >= 1 else f"{target_file.stat().st_size} bytes"

    await bot._safe_send_chat_action(chat_id, "upload_document")

    if as_html:
        try:
            rel_path = str(target_file.relative_to(base_dir))
        except ValueError:
            rel_path = target_file.name

        is_converted, html_doc, out_filename = render_file_to_html(
            target_file=target_file,
            project_name=active_proj,
            rel_path=rel_path,
        )

        if is_converted:
            caption = f"🌐 <b>{escape_html(out_filename)}</b>\nHTML view of <code>{escape_html(target_file.name)}</code> ({size_str})"
            res = await bot._safe_send_document(
                chat_id=chat_id,
                document_content=html_doc,
                filename=out_filename,
                caption=caption,
                reply_to_message_id=reply_to_id,
            )
        else:
            # Binary or unsupported -> return original file directly
            caption = f"📄 <b>{escape_html(target_file.name)}</b> ({size_str})\n<i>(HTML conversion not supported for binary file, sent original)</i>"
            res = await bot._safe_send_document(
                chat_id=chat_id,
                document_content=target_file,
                filename=target_file.name,
                caption=caption,
                reply_to_message_id=reply_to_id,
            )
    else:
        # Raw file
        res = await bot._safe_send_document(
            chat_id=chat_id,
            document_content=target_file,
            filename=target_file.name,
            caption=f"📄 <b>{escape_html(target_file.name)}</b> ({size_str})",
            reply_to_message_id=reply_to_id,
        )

    if not res:
        logger.error("Failed to send file %s to chat %d", target_file, chat_id)
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"❌ Failed to send document: <code>{escape_html(target_file.name)}</code>",
            reply_to_message_id=reply_to_id,
        )


async def handle_cmd_export(bot: Any, chat_id: int, reply_to_id: Optional[int] = None) -> None:
    """Export current session status and conversation report as standalone HTML document."""
    session = bot.session_manager.get_session(chat_id)
    active_proj = session.active_project or "default"
    active_path = session.active_path() or bot.config.agy_working_dir or os.getcwd()
    conv_id = session.conversation_id or "New session"

    report_md = f"""# Project Report: {active_proj}

### Workspace Details
- **Project Name:** `{active_proj}`
- **Working Directory:** `{active_path}`
- **Conversation ID:** `{conv_id}`
- **Model:** `{session.model or bot.config.default_model or 'Default'}`
- **Effort:** `{session.effort or bot.config.default_effort or 'medium'}`

### Recent Status
Session is currently {'busy' if session.is_busy else 'idle and ready for tasks'}.
"""
    html_doc = generate_standalone_html(
        title=f"Session Report - {active_proj}",
        markdown_content=report_md,
        metadata={
            "model": session.model or bot.config.default_model,
            "conversation_id": session.conversation_id,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
    )
    filename = f"session_report_{active_proj}_{int(time.time())}.html"

    await bot._safe_send_chat_action(chat_id, "upload_document")
    await bot._safe_send_document(
        chat_id=chat_id,
        document_content=html_doc,
        filename=filename,
        caption=f"📄 <b>{escape_html(filename)}</b>",
        reply_to_message_id=reply_to_id,
    )


async def handle_cmd_steer(bot: Any, chat_id: int, arg: str, reply_to_id: Optional[int]) -> None:
    """Steer/guide the currently executing agy prompt with new instruction."""
    if not arg:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="⚠️ Usage: <code>/steer &lt;instruction&gt;</code>\nInjects instruction into ongoing agy execution.",
            reply_to_message_id=reply_to_id,
        )
        return

    bridge = bot.active_bridges.get(chat_id)
    if bridge and bridge.is_running():
        steered = await bot.perform_steering(chat_id, arg, reply_to_id)
        if not steered:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Could not steer: the current task is already concluding.",
                reply_to_message_id=reply_to_id,
            )
    else:
        await bot._safe_send_message(
            chat_id=chat_id,
            text="ℹ️ No task is currently running to steer. Send a regular prompt to start.",
            reply_to_message_id=reply_to_id,
        )


async def handle_cmd_stop(bot: Any, chat_id: int) -> None:
    """Interrupt active agy prompt execution immediately and clear queued prompts."""
    dropped = 0
    if hasattr(bot, "_prompt_queues"):
        dropped = len(bot._prompt_queues.pop(chat_id, []))
    bridge = bot.active_bridges.get(chat_id)
    if bridge:
        await bridge.stop()
        bot.active_bridges.pop(chat_id, None)
        if hasattr(bot, "active_progress_messages"):
            bot.active_progress_messages.pop(chat_id, None)
        if hasattr(bot, "active_reply_to_ids"):
            bot.active_reply_to_ids.pop(chat_id, None)
        bot.session_manager.set_busy(chat_id, False)
        asyncio.create_task(bot.update_pinned_banner(chat_id, is_busy=False))
        extra = f" ({dropped} queued prompt(s) cleared.)" if dropped else ""
        await bot._safe_send_message(chat_id=chat_id, text=f"🛑 <b>Task interrupted by user.</b>{extra}")
    elif dropped:
        await bot._safe_send_message(chat_id=chat_id, text=f"🧹 Cleared {dropped} queued prompt(s).")
    else:
        await bot._safe_send_message(chat_id=chat_id, text="ℹ️ No active task is currently running.")


async def handle_cmd_busy(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
) -> None:
    """Configure or view busy-input policy (/busy steer | queue | clear)."""
    session = bot.session_manager.get_session(chat_id)
    raw = (arg or "").strip().lower()
    if raw and raw != "show":
        if raw in ("clear", "flush"):
            dropped = len(getattr(bot, "_prompt_queues", {}).pop(chat_id, []))
            if not edit_message_id:
                await bot._safe_send_message(
                    chat_id=chat_id,
                    text=f"🧹 Cleared {dropped} queued prompt(s)." if dropped else "ℹ️ Prompt queue is already empty.",
                )
                return
        elif raw in ("steer", "interrupt", "queue", "queued", "wait"):
            bot.session_manager.set_busy_mode(chat_id, raw)
        else:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/busy steer</code> | <code>/busy queue</code> | <code>/busy clear</code>",
            )
            return

    cur_mode = bot.session_manager.normalize_busy_mode(
        getattr(session, "busy_mode", None) or getattr(bot.config, "busy_mode", "steer")
    )
    queued_count = len(getattr(bot, "_prompt_queues", {}).get(chat_id, []))
    text, reply_markup = build_busy_mode_keyboard(cur_mode, queued_count=queued_count)

    if edit_message_id:
        await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=reply_markup)
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


def _parse_pipe_task_args(raw_spec_and_prompt: str, session: Any) -> Tuple[str, str, str]:
    """Parse '<schedule> | <prompt>' or '<schedule> | <project> | <prompt>'."""
    parts = [p.strip() for p in raw_spec_and_prompt.split("|")]
    if len(parts) == 2:
        sched, prompt = parts
        proj = session.active_project or "default"
        return sched, proj, prompt
    if len(parts) >= 3:
        sched = parts[0]
        proj = parts[1] or (session.active_project or "default")
        prompt = " | ".join(parts[2:]).strip()
        return sched, proj, prompt
    raise ValueError(
        "Use <code>&lt;schedule&gt; | &lt;prompt&gt;</code> or <code>&lt;schedule&gt; | &lt;project&gt; | &lt;prompt&gt;</code>."
    )


async def handle_cmd_schedule(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
    default_kind: str = "cron",
) -> None:
    """Create, list, pause, resume, run, or delete scheduled cron & heartbeat tasks."""
    if not hasattr(bot, "scheduler"):
        await bot._safe_send_message(chat_id=chat_id, text="⚠️ Task scheduler is not enabled.")
        return

    session = bot.session_manager.get_session(chat_id)
    cleaned = (arg or "").strip()

    if not cleaned or cleaned.lower() in ("list", "show", "ls"):
        tasks = bot.scheduler.list_tasks(chat_id=chat_id)
        text, markup = build_schedules_keyboard(tasks)
        if edit_message_id:
            await bot._safe_edit_message_text(chat_id=chat_id, message_id=edit_message_id, text=text, reply_markup=markup)
        else:
            await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=markup)
        return

    parts = cleaned.split(maxsplit=1)
    subcmd = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""

    if default_kind == "heartbeat" and subcmd not in ("add", "heartbeat", "pause", "resume", "del", "delete", "rm", "remove", "run", "list", "show") and "|" in cleaned:
        subcmd = "heartbeat"
        rest = cleaned

    if subcmd in ("add", "heartbeat"):
        kind = "heartbeat" if (subcmd == "heartbeat" or default_kind == "heartbeat") else "cron"
        try:
            sched_spec, target_proj, task_prompt = _parse_pipe_task_args(rest, session)
            if session.projects and target_proj not in session.projects:
                avail = ", ".join(session.projects.keys())
                raise ValueError(f"Project '<code>{escape_html(target_proj)}</code>' not found. Available: {escape_html(avail)}")
            task = bot.scheduler.add_task(
                chat_id=chat_id,
                project=target_proj,
                schedule=sched_spec,
                prompt=task_prompt,
                kind=kind,
            )
            next_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(task.next_run_at))
            icon = "💓" if task.kind == "heartbeat" else "⏰"
            await bot._safe_send_message(
                chat_id=chat_id,
                text=(
                    f"{icon} <b>Scheduled {escape_html(task.kind.title())} Created</b>\n\n"
                    f"• <b>ID:</b> <code>{escape_html(task.task_id)}</code>\n"
                    f"• <b>Project:</b> <code>{escape_html(task.project)}</code>\n"
                    f"• <b>Schedule:</b> <code>{escape_html(task.schedule)}</code>\n"
                    f"• <b>Next Run:</b> <code>{next_str}</code>\n"
                    f"• <b>Prompt:</b> <i>{escape_html(task.prompt[:160])}</i>"
                ),
            )
        except Exception as e:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=(
                    f"⚠️ Could not create scheduled task: {e}\n\n"
                    "Example: <code>/schedule add 30m | Check tests</code> or "
                    "<code>/heartbeat 15m | Check disk space</code>"
                ),
            )
        return

    if subcmd in ("pause", "resume") and rest:
        updated = bot.scheduler.set_enabled(rest, enabled=(subcmd == "resume"), chat_id=chat_id)
        if updated:
            state_lbl = "▶️ Resumed" if updated.enabled else "⏸️ Paused"
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"{state_lbl} task <code>{escape_html(updated.task_id)}</code>.",
            )
        else:
            await bot._safe_send_message(chat_id=chat_id, text=f"❌ Scheduled task <code>{escape_html(rest)}</code> not found.")
        return

    if subcmd in ("del", "delete", "rm", "remove") and rest:
        if bot.scheduler.remove_task(rest, chat_id=chat_id):
            await bot._safe_send_message(chat_id=chat_id, text=f"🗑️ Deleted scheduled task <code>{escape_html(rest)}</code>.")
        else:
            await bot._safe_send_message(chat_id=chat_id, text=f"❌ Scheduled task <code>{escape_html(rest)}</code> not found.")
        return

    if subcmd == "run" and rest:
        task = bot.scheduler.get_task(rest, chat_id=chat_id)
        if task and hasattr(bot, "_execute_scheduled_task"):
            asyncio.create_task(bot._execute_scheduled_task(task))
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"🚀 Running task <code>{escape_html(task.task_id)}</code> on project <code>{escape_html(task.project)}</code> in background.",
            )
        else:
            await bot._safe_send_message(chat_id=chat_id, text=f"❌ Scheduled task <code>{escape_html(rest)}</code> not found.")
        return

    await bot._safe_send_message(
        chat_id=chat_id,
        text=(
            "⚠️ Usage:\n"
            "• <code>/schedule</code> — List tasks\n"
            "• <code>/schedule add &lt;30m | cron&gt; | &lt;prompt&gt;</code>\n"
            "• <code>/heartbeat &lt;15m | cron&gt; | &lt;prompt&gt;</code>\n"
            "• <code>/schedule pause|resume|run|del &lt;id&gt;</code>"
        ),
    )


async def _run_agy_readonly_cmd(agy_bin: str, slash_cmd: str) -> Optional[Dict[str, Any]]:
    """Execute a read-only slash command via agy print mode and return parsed JSON data."""
    try:
        proc = await asyncio.create_subprocess_exec(
            agy_bin,
            "-p",
            slash_cmd,
            "--output-format",
            "json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
        if proc.returncode == 0 and stdout:
            return json.loads(stdout.decode("utf-8", errors="replace"))
    except Exception as e:
        logger.warning("Error running read-only agy command %s: %s", slash_cmd, e)
    return None


def _format_progress_bar(fraction: float, length: int = 10) -> str:
    """Format a text progress bar e.g. [███████░░░]."""
    safe_f = max(0.0, min(1.0, float(fraction)))
    filled = int(round(safe_f * length))
    return f"[{'█' * filled}{'░' * (length - filled)}]"


async def handle_cmd_usage(
    bot: Any,
    chat_id: int,
    edit_message_id: Optional[int] = None,
    reply_to_id: Optional[int] = None,
) -> None:
    """Display real-time model quota and AI credits from Google Antigravity."""
    agy_bin = bot.config.get_resolved_agy_bin()
    usage_data = await _run_agy_readonly_cmd(agy_bin, "/usage")
    credits_data = await _run_agy_readonly_cmd(agy_bin, "/credits")

    lines = ["🪙 <b>Google Antigravity Quota Monitor</b>\n"]

    if usage_data and "command" in usage_data and "data" in usage_data["command"]:
        data_block = usage_data["command"]["data"]
        groups = data_block.get("groups", [])

        for group in groups:
            g_name = group.get("name", "Models")
            lines.append(f"<b>{escape_html(g_name)}:</b>")
            buckets = group.get("buckets", [])
            for b in buckets:
                b_name = b.get("name", "Limit")
                rem_frac = b.get("remaining_fraction", 1.0)
                pct_str = f"{rem_frac * 100:.1f}%"
                bar = _format_progress_bar(rem_frac)
                reset_t = b.get("reset_time", "")
                local_reset_str = format_local_reset_time(reset_t)
                reset_hint = f" <i>(Resets: {escape_html(local_reset_str)})</i>" if local_reset_str else ""
                lines.append(f"• {escape_html(b_name)}: <code>{bar} {pct_str}</code>{reset_hint}")
            lines.append("")

    if credits_data and "command" in credits_data and "data" in credits_data["command"]:
        c_block = credits_data["command"]["data"]
        rem_credits = c_block.get("remaining_credits", 0)
        lines.append(f"💳 <b>G1 AI Credits Balance:</b> <code>{rem_credits} credits</code>\n")

    if not usage_data and not credits_data:
        lines.append("⚠️ <i>Could not fetch real-time quota from agy. Check CLI authentication.</i>\n")

    qf = getattr(bot, "quota_fallback", None)
    if qf is not None:
        if usage_data:
            async def _pre_fetched() -> Optional[Dict[str, Any]]:
                return usage_data
            await qf.check_and_sync_quota(_pre_fetched)
        st = qf.get_public_status()
        u = st.get("api_usage") or {}
        mode_tag = "🟡 ACTIVE FALLBACK" if st.get("active_fallback") else ("🟢 Standby" if st.get("enabled") else "⚪ Disabled")
        lines.append("🔑 <b>Gemini API Key Fallback &amp; Usage:</b>")
        lines.append(
            f"• <b>Status:</b> <code>{mode_tag}</code> · <b>Key:</b> <code>{escape_html(str(st.get('api_key_masked') or '(not set)'))}</code>"
        )
        lines.append(f"• <b>Fallback Model:</b> <code>{escape_html(str(st.get('fallback_model') or ''))}</code>")
        if st.get("active_fallback") and st.get("reset_at_iso"):
            local_fb_reset = format_local_reset_time(str(st.get("reset_at_iso")))
            lines.append(f"• <b>Auto Switch-Back:</b> <code>{escape_html(local_fb_reset or str(st.get('reset_at_iso')))}</code>")
        in_tok = int(u.get("total_input_tokens", 0) or 0)
        out_tok = int(u.get("total_output_tokens", 0) or 0)
        think_tok = int(u.get("total_thinking_tokens", 0) or 0)
        tot_tok = int(u.get("total_tokens", 0) or 0)
        turns = int(u.get("total_turns", 0) or 0)
        cost = float(u.get("estimated_cost_usd", 0.0) or 0.0)
        lines.append(
            f"• <b>API Usage:</b> <code>{turns} turn(s)</code> · <code>{tot_tok:,} tokens</code> "
            f"(in: <code>{in_tok:,}</code>, out: <code>{out_tok:,}</code>, think: <code>{think_tok:,}</code>)"
        )
        lines.append(f"• <b>Est. Spend:</b> <code>~${cost:.4f} USD</code>\n")

    session = bot.session_manager.get_session(chat_id)
    proj_name = session.active_project or "default"
    proj = session.projects.get(proj_name, {})
    stats = proj.get("stats", {})
    if stats:
        tot_tok = stats.get("total_tokens", 0)
        tot_th = stats.get("thinking_tokens", 0)
        tot_dur = stats.get("total_duration_seconds", 0.0)
        tot_turns = stats.get("total_turns", 0)
        tok_formatted = format_tokens(tot_tok, tot_th)
        dur_formatted = format_duration(tot_dur)
        lines.append(
            f"📊 <b>Active Session Usage:</b>\n"
            f"• <b>Tokens:</b> <code>{tok_formatted}</code>\n"
            f"• <b>Runtime:</b> <code>{dur_formatted}</code> across <code>{tot_turns} turn(s)</code>"
        )

    lines.append("\n💡 <i>Limits refresh automatically based on your subscription tier.</i>")
    text = "\n".join(lines)
    reply_markup = build_usage_keyboard()

    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, reply_to_message_id=reply_to_id)


async def handle_cmd_apikey(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
    message_id: Optional[int] = None,
) -> None:
    """Configure Gemini API Key fallback, enable/disable toggle, and fallback model."""
    qf = getattr(bot, "quota_fallback", None)
    if qf is None:
        await bot._safe_send_message(chat_id=chat_id, text="⚠️ QuotaFallbackManager is not initialized.")
        return

    raw_arg = (arg or "").strip()
    lower_arg = raw_arg.lower()

    if lower_arg.startswith("set "):
        new_key = raw_arg[4:].strip()
        if new_key:
            qf.set_api_key(new_key)
            if message_id:
                try:
                    await bot.client.delete_message(chat_id=chat_id, message_id=message_id)
                except Exception:
                    pass
    elif lower_arg in ("on", "enable", "true", "1"):
        qf.set_enabled(True)
    elif lower_arg in ("off", "disable", "false", "0"):
        qf.set_enabled(False)
    elif lower_arg in ("force on", "force_on", "force"):
        qf.set_force_api_key(True)
    elif lower_arg in ("force off", "force_off"):
        qf.set_force_api_key(False)
    elif lower_arg == "reset":
        qf.reset_api_usage()
    elif lower_arg == "check":
        if hasattr(bot, "core"):
            await qf.check_and_sync_quota(bot.core._fetch_agy_usage_json)
    elif lower_arg.startswith("model "):
        m_val = raw_arg[6:].strip()
        if m_val:
            qf.set_fallback_model(m_val)

    from gateway.ui_keyboards import fetch_agy_gemini_fallback_models

    agy_bin = str(getattr(getattr(bot, "config", None), "agy_bin", "") or "") or None
    live_models, _ = await fetch_agy_gemini_fallback_models(agy_bin=agy_bin)
    text, reply_markup = build_apikey_keyboard(qf.get_public_status(), live_models or AVAILABLE_FALLBACK_MODELS)
    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_cmd_skills(
    bot: Any,
    chat_id: int,
    edit_message_id: Optional[int] = None,
    reply_to_id: Optional[int] = None,
) -> None:
    """Explore and list available skills and plugins."""
    agy_bin = bot.config.get_resolved_agy_bin()
    skills_data = await _run_agy_readonly_cmd(agy_bin, "/skills")

    lines = ["🧩 <b>Antigravity Skills & Plugin Tools</b>\n"]

    skill_list = []
    if skills_data and "command" in skills_data and "data" in skills_data["command"]:
        skill_list = skills_data["command"]["data"].get("skills", [])

    if skill_list:
        builtin_skills = []
        plugin_skills: Dict[str, List[Dict[str, Any]]] = {}

        for s in skill_list:
            s_plugin = s.get("plugin")
            if s_plugin:
                plugin_skills.setdefault(s_plugin, []).append(s)
            else:
                builtin_skills.append(s)

        if builtin_skills:
            lines.append("<b>Built-in Core Skills:</b>")
            for bs in builtin_skills[:4]:
                s_name = bs.get("name", "")
                s_desc = bs.get("description", "")
                lines.append(f"• <b>{escape_html(s_name)}</b>: {escape_html(s_desc[:70])}{'...' if len(s_desc)>70 else ''}")
            lines.append("")

        if plugin_skills:
            lines.append("<b>Installed Plugin Packages:</b>")
            for p_name, p_skills in plugin_skills.items():
                s_names = ", ".join([sk.get("name", "").split(":")[-1] for sk in p_skills])
                lines.append(f"• 🔌 <b>{escape_html(p_name)}</b> ({len(p_skills)} skills): <code>{escape_html(s_names[:60])}{'...' if len(s_names)>60 else ''}</code>")
            lines.append("")

        lines.append(f"✨ <i>Total {len(skill_list)} skills registered and model-invocable.</i>")
    else:
        lines.append("ℹ️ <i>No custom skills discovered. Standard tools (bash, file, search) are active.</i>")

    text = "\n".join(lines)
    reply_markup = build_skills_keyboard()

    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, reply_to_message_id=reply_to_id)


def _collect_conversation_artifacts(conversation_id: Optional[str], workspace_path: Optional[str]) -> List[Dict[str, Any]]:
    """Scan brain directory and workspace runtime/artifacts for artifacts."""
    artifacts: List[Dict[str, Any]] = []
    seen_paths = set()

    # 1. Brain directory
    if conversation_id:
        brain_dir = Path.home() / ".gemini" / "antigravity-cli" / "brain" / conversation_id
        if brain_dir.is_dir():
            for p in sorted(brain_dir.rglob("*")):
                if p.is_file() and not p.name.startswith(".") and ".system_generated" not in p.parts:
                    if p not in seen_paths:
                        seen_paths.add(p)
                        artifacts.append({
                            "name": p.name,
                            "path": p,
                            "size": p.stat().st_size,
                            "mtime": p.stat().st_mtime,
                            "source": "brain",
                        })

    # 2. Workspace runtime/artifacts
    if workspace_path:
        w_art = Path(workspace_path) / "runtime" / "artifacts"
        if w_art.is_dir():
            for p in sorted(w_art.glob("*")):
                if p.is_file() and not p.name.startswith("."):
                    if p not in seen_paths:
                        seen_paths.add(p)
                        artifacts.append({
                            "name": p.name,
                            "path": p,
                            "size": p.stat().st_size,
                            "mtime": p.stat().st_mtime,
                            "source": "workspace",
                        })

    # Sort by mtime descending
    artifacts.sort(key=lambda x: x["mtime"], reverse=True)
    return artifacts


async def handle_cmd_artifacts(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
    reply_to_id: Optional[int] = None,
) -> None:
    """List or download conversation artifacts and reports."""
    session = bot.session_manager.get_session(chat_id)
    conv_id = session.conversation_id
    w_path = session.active_path() or bot.config.agy_working_dir

    artifacts = _collect_conversation_artifacts(conv_id, w_path)

    # If argument provided, attempt direct download
    if arg.strip():
        arg_clean = arg.strip()
        target_art: Optional[Dict[str, Any]] = None
        if arg_clean.isdigit():
            idx = int(arg_clean) - 1
            if 0 <= idx < len(artifacts):
                target_art = artifacts[idx]
        else:
            for art in artifacts:
                if art["name"].lower() == arg_clean.lower() or arg_clean.lower() in art["name"].lower():
                    target_art = art
                    break

        if target_art:
            p = target_art["path"]
            sz_kb = target_art["size"] / 1024
            sz_str = f"{sz_kb:.1f} KB" if sz_kb >= 1 else f"{target_art['size']} B"
            await bot._safe_send_chat_action(chat_id, "upload_document")
            await bot._safe_send_document(
                chat_id=chat_id,
                document_content=p,
                filename=p.name,
                caption=f"📦 <b>{escape_html(p.name)}</b> ({sz_str})\nSource: <code>{escape_html(target_art['source'])}</code>",
                reply_to_message_id=reply_to_id,
            )
            return
        else:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"❌ Artifact <code>{escape_html(arg_clean)}</code> not found.",
                reply_to_message_id=reply_to_id,
            )
            return

    # List view
    lines = ["📦 <b>Conversation Artifacts & Reports:</b>\n"]
    if not artifacts:
        conv_str = f"<code>{escape_html(conv_id[:8])}...</code>" if conv_id else "<i>(None)</i>"
        lines.append(
            f"ℹ️ No artifacts found for active session ({conv_str}).\n\n"
            "Artifacts (HTML reports, code diffs, diagrams) generated during conversations will automatically appear here."
        )
    else:
        for idx, art in enumerate(artifacts[:10], 1):
            sz_kb = art["size"] / 1024
            sz_str = f"{sz_kb:.1f} KB" if sz_kb >= 1 else f"{art['size']} B"
            t_str = time.strftime("%m-%d %H:%M", time.localtime(art["mtime"]))
            lines.append(
                f"<b>{idx}.</b> <code>{escape_html(art['name'])}</code> ({sz_str}, {t_str})\n"
                f"    Download: <code>/artifacts {idx}</code>"
            )
        lines.append(f"\n💡 <i>Total {len(artifacts)} artifact(s). Tap a button below to download directly.</i>")

    text = "\n".join(lines)
    reply_markup = build_artifacts_keyboard(artifacts)

    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup, reply_to_message_id=reply_to_id)


def _tail_file_lines(path: Path, max_lines: int = 20, max_bytes: int = 65536) -> List[str]:
    """Read up to the last `max_lines` non-empty lines from `path` in bounded memory."""
    if not path.is_file() or max_lines <= 0:
        return []
    try:
        file_size = path.stat().st_size
        with open(path, "rb") as f:
            seek_pos = max(0, file_size - max_bytes)
            if seek_pos > 0:
                f.seek(seek_pos)
            raw_bytes = f.read()
        lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
        if seek_pos > 0 and len(lines) > 1:
            # Drop potentially truncated leading line after mid-file seek
            lines = lines[1:]
        non_empty = [ln.rstrip() for ln in lines if ln.strip()]
        return non_empty[-max_lines:]
    except OSError as e:
        return [f"(Error reading {path}: {e})"]


def _format_trace_span_line(raw_line: str) -> str:
    """Format a JSONL trace span entry into a concise single-line summary."""
    try:
        rec = json.loads(raw_line)
    except Exception:
        return raw_line[:180]

    status = str(rec.get("status", "UNKNOWN")).upper()
    if status == "SUCCESS":
        icon = "✅"
    elif status in ("CANCELLED", "TIMEOUT"):
        icon = "⚠️"
    elif status in ("BLOCKED", "CYCLE", "MAX_HOPS", "SELF_DELEGATION", "UNREGISTERED_PROJECT"):
        icon = "🚫"
    else:
        icon = "❌"

    ts = str(rec.get("timestamp", ""))
    ts_short = ts[11:19] if len(ts) >= 19 else ts
    op = str(rec.get("operation", "span"))
    src = str(rec.get("source_project", "") or "-")
    tgt = str(rec.get("target_project", "") or "")
    proj_route = f"{src}->{tgt}" if tgt else src

    dur_ms = float(rec.get("duration_ms", 0.0) or 0.0)
    dur_str = f"{dur_ms / 1000.0:.1f}s" if dur_ms >= 1000.0 else f"{dur_ms:.0f}ms"
    tokens = int(rec.get("tokens", 0) or 0)
    perm = str(rec.get("permission_preset", "") or "")
    tid = str(rec.get("trace_id", "") or "")[:8]

    parts = [f"{icon} {ts_short} {op} [{proj_route}] {status} {dur_str}"]
    if tokens:
        parts.append(f"{tokens}tok")
    if perm:
        parts.append(f"perm={perm}")
    if tid:
        parts.append(f"trace={tid}")
    err = str(rec.get("error", "") or "").strip().replace("\n", " ")
    if err:
        parts.append(f"err={err[:80]}")
    return " | ".join(parts)


async def handle_cmd_logs(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
    default_view: str = "errors",
) -> None:
    """Inspect recent rotating error logs (/logs, /errors) or execution traces (/traces)."""
    view = "traces" if (default_view or "").strip().lower() == "traces" else "errors"
    explicit_limit: Optional[int] = None
    for tok in (arg or "").strip().split():
        low = tok.lower()
        if low in ("trace", "traces"):
            view = "traces"
        elif low in ("err", "error", "errors", "log", "logs"):
            view = "errors"
        elif low.isdigit():
            explicit_limit = max(1, min(40, int(low)))

    limit = explicit_limit if explicit_limit is not None else (12 if view == "traces" else 15)

    if view == "traces":
        trace_path = Path(getattr(bot.config, "traces_file", "runtime/traces.jsonl"))
        raw_lines = _tail_file_lines(trace_path, max_lines=limit)
        formatted_lines = [_format_trace_span_line(ln) for ln in raw_lines]
        source_label = str(trace_path)
        title = "🔎 <b>Recent Execution Traces</b>"
        empty_note = "<i>No trace spans recorded yet.</i>"
    else:
        err_path = Path(getattr(bot.config, "error_log_file", "runtime/errors.log"))
        formatted_lines = _tail_file_lines(err_path, max_lines=limit)
        source_label = str(err_path)
        if not formatted_lines:
            gw_path = Path(getattr(bot.config, "log_file", "runtime/gateway.log"))
            if gw_path.is_file():
                recent_gw = _tail_file_lines(gw_path, max_lines=200)
                matched = [
                    ln for ln in recent_gw
                    if any(tag in ln for tag in ("[WARNING]", "[ERROR]", "[CRITICAL]", "Traceback"))
                ]
                if matched:
                    formatted_lines = matched[-limit:]
                    source_label = f"{gw_path} (filtered)"
        title = "🚨 <b>Recent Gateway Warnings &amp; Errors</b>"
        empty_note = "<i>No warnings or errors recorded yet.</i>"

    if not formatted_lines:
        text = (
            f"{title}\n"
            f"• <b>Source:</b> <code>{escape_html(source_label)}</code>\n\n"
            f"{empty_note}"
        )
    else:
        kept = list(formatted_lines)
        while len(kept) > 1 and len("\n".join(kept)) > 3200:
            kept.pop(0)
        snippet = "\n".join(kept)
        if len(snippet) > 3200:
            snippet = snippet[-3197:]
            snippet = "..." + snippet
        text = (
            f"{title} <i>(last {len(kept)})</i>\n"
            f"• <b>Source:</b> <code>{escape_html(source_label)}</code>\n\n"
            f"<pre>{escape_html(snippet)}</pre>"
        )

    reply_markup = build_logs_keyboard(view)
    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=text,
            reply_markup=reply_markup,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=text, reply_markup=reply_markup)


async def handle_callback_query(bot: Any, callback_query: Dict[str, Any]) -> None:
    """Handle Telegram inline keyboard button presses."""
    cq_id = callback_query.get("id")
    if not cq_id:
        return

    message = callback_query.get("message", {})
    from_user = callback_query.get("from", {})
    chat_id = message.get("chat", {}).get("id") or from_user.get("id")
    message_id = message.get("message_id")
    data = callback_query.get("data", "")

    if not chat_id:
        await bot._safe_answer_callback_query(cq_id)
        return

    # Check authorization whitelist / DM pairing
    authorized = bot.is_chat_authorized(chat_id) if hasattr(bot, "is_chat_authorized") else bot.config.is_chat_allowed(chat_id)
    if not authorized:
        logger.warning("Unauthorized callback query from chat_id %d", chat_id)
        await bot._safe_answer_callback_query(cq_id, text="⛔ Access Denied", show_alert=True)
        return

    session = bot.session_manager.get_session(chat_id)

    if data.startswith("open:"):
        proj_name = data[5:].strip()
        if bot.session_manager.is_busy(chat_id):
            await bot._safe_answer_callback_query(
                cq_id,
                text="⚠️ A task is currently running. Please /stop it first before switching projects.",
                show_alert=True,
            )
            return

        if proj_name in session.projects:
            if hasattr(bot, "active_bridges") and chat_id in bot.active_bridges:
                bridge = bot.active_bridges[chat_id]
                if bridge and bridge.is_running():
                    await bridge.stop()
            bot.session_manager.open_project(chat_id, proj_name)
            await bot._safe_answer_callback_query(cq_id, text=f"Opened project: {proj_name}")
            await handle_cmd_projects(bot, chat_id, edit_message_id=message_id)
        else:
            await bot._safe_answer_callback_query(cq_id, text=f"Project '{proj_name}' not found", show_alert=True)

    elif data in ("projects:refresh", "projects:show"):
        await bot._safe_answer_callback_query(cq_id, text="Projects refreshed")
        await handle_cmd_projects(bot, chat_id, edit_message_id=message_id)

    elif data == "effort:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_effort(bot, chat_id, edit_message_id=message_id)

    elif data.startswith("effort:"):
        effort_val = data[7:].strip()
        await handle_cmd_effort(bot, chat_id, arg=effort_val, edit_message_id=message_id)
        await bot._safe_answer_callback_query(cq_id, text=f"Reasoning effort set to {effort_val}")

    elif data == "perm:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_permissions(bot, chat_id, edit_message_id=message_id)

    elif data.startswith("perm:"):
        perm_val = data[5:].strip()
        await handle_cmd_permissions(bot, chat_id, arg=perm_val, edit_message_id=message_id)
        await bot._safe_answer_callback_query(cq_id, text=f"Permission preset set to {perm_val}")

    elif data in ("model:show", "model:refresh"):
        hint = "Refreshing models from agy..." if data == "model:refresh" else None
        await bot._safe_answer_callback_query(cq_id, text=hint)
        arg_val = "refresh" if data == "model:refresh" else "show"
        await handle_cmd_model(bot, chat_id, arg=arg_val, edit_message_id=message_id)

    elif data.startswith("model:"):
        model_val = data[6:].strip()
        await handle_cmd_model(bot, chat_id, arg=model_val, edit_message_id=message_id)
        await bot._safe_answer_callback_query(cq_id, text=f"Model set to {model_val}")

    elif data == "status":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_status(bot, chat_id)

    elif data in ("usage:show", "usage:refresh"):
        await bot._safe_answer_callback_query(cq_id, text="Refreshing quota...")
        await handle_cmd_usage(bot, chat_id, edit_message_id=message_id)

    elif data == "apikey:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_apikey(bot, chat_id, edit_message_id=message_id)

    elif data == "apikey:on":
        await bot._safe_answer_callback_query(cq_id, text="API Key fallback enabled")
        await handle_cmd_apikey(bot, chat_id, arg="on", edit_message_id=message_id)

    elif data == "apikey:off":
        await bot._safe_answer_callback_query(cq_id, text="API Key fallback disabled")
        await handle_cmd_apikey(bot, chat_id, arg="off", edit_message_id=message_id)

    elif data == "apikey:force_on":
        await bot._safe_answer_callback_query(cq_id, text="Force API Key: ON (Test mode)")
        await handle_cmd_apikey(bot, chat_id, arg="force on", edit_message_id=message_id)

    elif data == "apikey:force_off":
        await bot._safe_answer_callback_query(cq_id, text="Force API Key: OFF")
        await handle_cmd_apikey(bot, chat_id, arg="force off", edit_message_id=message_id)

    elif data == "apikey:check":
        await bot._safe_answer_callback_query(cq_id, text="Checking subscription quota...")
        await handle_cmd_apikey(bot, chat_id, arg="check", edit_message_id=message_id)

    elif data == "apikey:reset_stats":
        await bot._safe_answer_callback_query(cq_id, text="API Key usage stats reset")
        await handle_cmd_apikey(bot, chat_id, arg="reset", edit_message_id=message_id)

    elif data.startswith("apikey:model:"):
        m_val = data[13:].strip()
        await bot._safe_answer_callback_query(cq_id, text=f"Fallback model: {m_val}")
        await handle_cmd_apikey(bot, chat_id, arg=f"model {m_val}", edit_message_id=message_id)

    elif data == "skills:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_skills(bot, chat_id, edit_message_id=message_id)

    elif data == "artifacts:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_artifacts(bot, chat_id, edit_message_id=message_id)

    elif data.startswith("artifact:dl:"):
        idx_str = data[12:].strip()
        await bot._safe_answer_callback_query(cq_id, text="Downloading artifact...")
        await handle_cmd_artifacts(bot, chat_id, arg=str(int(idx_str) + 1))

    elif data == "help:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_help(bot, chat_id, edit_message_id=message_id)

    elif data == "voice:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_voice(bot, chat_id, edit_message_id=message_id)

    elif data == "html:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_html(bot, chat_id, edit_message_id=message_id)

    elif data.startswith("html_mode:"):
        html_mode_val = data[10:].strip()
        await handle_cmd_html(bot, chat_id, arg=html_mode_val, edit_message_id=message_id)
        await bot._safe_answer_callback_query(cq_id, text=f"HTML mode: {html_mode_val}")

    elif data.startswith("tts:"):
        tts_mode_val = data[4:].strip()
        await handle_cmd_voice(bot, chat_id, arg=tts_mode_val, edit_message_id=message_id)
        await bot._safe_answer_callback_query(cq_id, text=f"Voice mode: {tts_mode_val}")

    elif data.startswith("dlfile:"):
        dl_id = data[7:].strip()
        dl_info = session.pending_file_downloads.get(dl_id)
        if dl_info and dl_info.get("path"):
            await bot._safe_answer_callback_query(cq_id, text="📤 Sending original file...")
            await handle_cmd_file(bot, chat_id, arg=dl_info["path"], reply_to_id=message_id)
        else:
            await bot._safe_answer_callback_query(
                cq_id,
                text="⚠️ File link expired — run /file <path>",
                show_alert=True,
            )

    elif data.startswith("voice:"):
        voice_id = data[6:].strip()
        voice_info = session.pending_voice_data.get(voice_id)
        if voice_info:
            await bot._safe_answer_callback_query(cq_id, text="🔊 Sending audio note...")
            if hasattr(bot, "_generate_and_send_voice"):
                asyncio.create_task(
                    bot._generate_and_send_voice(
                        chat_id=chat_id,
                        text=voice_info["text"],
                        lang=voice_info.get("lang", "zh"),
                        voice_id=voice_id,
                        reply_to_id=message_id,
                    )
                )
    elif data.startswith("pair:"):
        # Only primary configured owners (not paired guests) can approve/reject pairing requests
        if not bot.config.is_chat_allowed(chat_id) or not hasattr(bot, "pairing_manager"):
            await bot._safe_answer_callback_query(cq_id, text="⛔ Owner permission required", show_alert=True)
            return
        parts = data.split(":", 2)
        if len(parts) == 3:
            action, pcode = parts[1], parts[2].strip()
            if action == "approve":
                rec = bot.pairing_manager.approve_code(pcode)
                if rec:
                    await bot._safe_answer_callback_query(cq_id, text=f"✅ Approved chat {rec['chat_id']}")
                    if message_id:
                        await bot._safe_edit_message_text(
                            chat_id=chat_id,
                            message_id=message_id,
                            text=f"✅ <b>Pairing Approved</b>\n• <b>Chat ID:</b> <code>{rec['chat_id']}</code>\n• <b>Code:</b> <code>{escape_html(pcode)}</code>",
                        )
                    await bot._safe_send_message(
                        chat_id=int(rec["chat_id"]),
                        text="✅ <b>Pairing Approved!</b>\nYou are now authorized. Send /help to get started.",
                    )
                else:
                    await bot._safe_answer_callback_query(cq_id, text="⚠️ Code expired or already handled", show_alert=True)
            elif action == "reject":
                rec = bot.pairing_manager.reject_code(pcode)
                if rec:
                    await bot._safe_answer_callback_query(cq_id, text="❌ Rejected pairing request")
                    if message_id:
                        await bot._safe_edit_message_text(
                            chat_id=chat_id,
                            message_id=message_id,
                            text=f"❌ <b>Pairing Rejected</b>\n• <b>Chat ID:</b> <code>{rec['chat_id']}</code>\n• <b>Code:</b> <code>{escape_html(pcode)}</code>",
                        )
                else:
                    await bot._safe_answer_callback_query(cq_id, text="⚠️ Code expired or already handled", show_alert=True)

    elif data.startswith("unpin_ipc:"):
        target_proj = data[10:].strip()
        if message_id:
            try:
                await bot.client.unpin_chat_message(chat_id=chat_id, message_id=message_id)
            except Exception as e:
                logger.debug("Failed to unpin chat message %s: %s", message_id, e)
        if target_proj in session.pinned_ipc_message_ids:
            session.pinned_ipc_message_ids.pop(target_proj, None)
            bot.session_manager.save()
        await bot._safe_answer_callback_query(cq_id, text=f"📌 Unpinned [{target_proj}] card")
        try:
            await bot.client.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup={"inline_keyboard": []})
        except Exception:
            pass

    elif data == "dir:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_dir(bot, chat_id)

    elif data == "export:show":
        await bot._safe_answer_callback_query(cq_id)
        await handle_cmd_export(bot, chat_id)

    elif data in ("busy:show", "busy:steer", "busy:queue", "busy:clear"):
        arg_val = data.split(":", 1)[1]
        await handle_cmd_busy(bot, chat_id, arg=arg_val, edit_message_id=message_id)
        msg_map = {
            "show": None,
            "steer": "Busy policy set to steer",
            "queue": "Busy policy set to queue",
            "clear": "Prompt queue cleared",
        }
        await bot._safe_answer_callback_query(cq_id, text=msg_map.get(arg_val))

    elif data in ("logs:errors", "logs:traces", "logs:refresh:errors", "logs:refresh:traces"):
        mode = "traces" if data.endswith(":traces") else "errors"
        hint = "Refreshed" if ":refresh:" in data else None
        await bot._safe_answer_callback_query(cq_id, text=hint)
        await handle_cmd_logs(bot, chat_id, default_view=mode, edit_message_id=message_id)

    elif data == "sched:refresh":
        await bot._safe_answer_callback_query(cq_id, text="Schedules refreshed")
        await handle_cmd_schedule(bot, chat_id, edit_message_id=message_id)

    elif data == "board:refresh":
        await bot._safe_answer_callback_query(cq_id, text="Board refreshed")
        await handle_cmd_board(bot, chat_id, edit_message_id=message_id)

    elif data == "board:digest":
        await bot._safe_answer_callback_query(cq_id, text="Generating digest")
        await handle_cmd_digest(bot, chat_id)

    elif data == "board:init_all":
        await bot._safe_answer_callback_query(cq_id, text="Installing agy-bus rules")
        await handle_cmd_board(bot, chat_id, arg="init all")

    elif data == "restart:trigger":
        await bot._safe_answer_callback_query(cq_id, text="🔄 Restarting gateway...")
        if hasattr(bot, "handle_cmd_restart"):
            await bot.handle_cmd_restart(chat_id)

    elif data.startswith("board:toggle:") and hasattr(bot, "control_plane"):
        pname = data[len("board:toggle:"):].strip()
        proj = bot.control_plane.get_project(pname)
        if proj:
            new_status = "paused" if proj["status"] == "active" else "active"
            bot.control_plane.set_project_status(pname, new_status)
            await bot._safe_answer_callback_query(cq_id, text=f"{pname} -> {new_status}")
            await handle_cmd_board(bot, chat_id, edit_message_id=message_id)
        else:
            await bot._safe_answer_callback_query(cq_id, text="Project not found", show_alert=True)

    elif data.startswith("board:pause:") and hasattr(bot, "control_plane"):
        pname = data[len("board:pause:"):].strip()
        proj = bot.control_plane.set_project_status(pname, "paused")
        if proj:
            await bot._safe_answer_callback_query(cq_id, text=f"Paused {pname}")
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"⏸️ Project <code>{escape_html(pname)}</code> paused.",
            )
        else:
            await bot._safe_answer_callback_query(cq_id, text="Project not found", show_alert=True)

    elif data.startswith("board:open:"):
        pname = data[len("board:open:"):].strip()
        await bot._safe_answer_callback_query(cq_id, text=f"Switching to {pname}")
        await handle_cmd_open(bot, chat_id, pname)

    elif data.startswith("sched:toggle:") and hasattr(bot, "scheduler"):
        tid = data[len("sched:toggle:"):].strip()
        task = bot.scheduler.get_task(tid, chat_id=chat_id)
        if task:
            updated = bot.scheduler.set_enabled(tid, enabled=not task.enabled, chat_id=chat_id)
            state_txt = "Resumed" if (updated and updated.enabled) else "Paused"
            await bot._safe_answer_callback_query(cq_id, text=f"{state_txt} {tid}")
            await handle_cmd_schedule(bot, chat_id, edit_message_id=message_id)
        else:
            await bot._safe_answer_callback_query(cq_id, text="Task not found", show_alert=True)

    elif data.startswith("sched:run:") and hasattr(bot, "scheduler"):
        tid = data[len("sched:run:"):].strip()
        task = bot.scheduler.get_task(tid, chat_id=chat_id)
        if task and hasattr(bot, "_execute_scheduled_task"):
            asyncio.create_task(bot._execute_scheduled_task(task))
            await bot._safe_answer_callback_query(cq_id, text=f"Triggered {tid}")
        else:
            await bot._safe_answer_callback_query(cq_id, text="Task not found", show_alert=True)

    elif data.startswith("sched:del:") and hasattr(bot, "scheduler"):
        tid = data[len("sched:del:"):].strip()
        if bot.scheduler.remove_task(tid, chat_id=chat_id):
            await bot._safe_answer_callback_query(cq_id, text=f"Deleted {tid}")
            await handle_cmd_schedule(bot, chat_id, edit_message_id=message_id)
        else:
            await bot._safe_answer_callback_query(cq_id, text="Task not found", show_alert=True)

    elif data.startswith("webhost:"):
        mode = data[len("webhost:"):].strip().lower()
        web_ui = getattr(bot, "web_ui", None)
        if web_ui is None or not getattr(web_ui, "is_running", False):
            await bot._safe_answer_callback_query(cq_id, text="Web UI is not running", show_alert=True)
            return
        web_ui.set_host_mode(mode)
        label = "Tailscale" if web_ui.get_effective_host_mode() == "tailscale" else "LAN"
        await bot._safe_answer_callback_query(cq_id, text=f"Web UI host: {label}")
        await handle_cmd_web(bot, chat_id, edit_message_id=message_id)

    elif data.startswith("dec:"):
        idx_str = data[4:].strip()
        opt_text = ""
        try:
            idx = int(idx_str)
            if 0 <= idx < len(session.pending_decisions):
                opt_text = session.pending_decisions[idx]
        except Exception:
            pass

        if opt_text:
            await bot._safe_answer_callback_query(cq_id, text=f"Selected: {opt_text[:30]}")
            session.pending_decisions = []
            await bot.handle_prompt(chat_id=chat_id, prompt=opt_text, reply_to_id=None)
        else:
            await bot._safe_answer_callback_query(cq_id, text="Option expired or unavailable", show_alert=True)

    elif data.startswith("act:"):
        idx_str = data[4:].strip()
        action_item = None
        try:
            idx = int(idx_str)
            if 0 <= idx < len(session.pending_actions):
                action_item = session.pending_actions[idx]
        except Exception:
            pass

        if action_item:
            act_prompt = action_item.get("action", "")
            act_label = action_item.get("label", "Action")
            await bot._safe_answer_callback_query(cq_id, text=f"Running: {act_label[:30]}")
            if act_prompt.startswith("__AGY_RETRY_TURBO__:"):
                target_proj = act_prompt.split(":", 1)[1].strip() or session.active_project or "default"
                if hasattr(bot, "core"):
                    bot.core.set_permission_preset(chat_id, "turbo", project=target_proj, source="telegram")
                else:
                    bot.session_manager.set_permission_preset(chat_id, "turbo", project_name=target_proj)
                last_prompt = ""
                if hasattr(bot, "control_plane"):
                    msgs = bot.control_plane.list_messages(project=target_proj, limit=20)
                    for m in reversed(msgs):
                        if m.get("role") == "user":
                            content = str(m.get("content") or "").strip()
                            if content and not content.startswith("[Steer] "):
                                last_prompt = content
                                break
                if last_prompt:
                    if target_proj and session.active_project != target_proj:
                        bot.session_manager.open_project(chat_id, target_proj)
                    await bot.handle_prompt(chat_id=chat_id, prompt=last_prompt, reply_to_id=None)
                else:
                    await bot._safe_send_message(
                        chat_id=chat_id,
                        text=f"⚡ Switched <code>{escape_html(target_proj)}</code> to <b>turbo</b> permissions.",
                    )
            elif act_prompt.startswith("/"):
                parts = act_prompt.split(None, 1)
                cmd = parts[0]
                arg = parts[1] if len(parts) > 1 else ""
                await bot.dispatch_slash_command(chat_id=chat_id, cmd=cmd, arg=arg, message_id=None)
            else:
                await bot.handle_prompt(chat_id=chat_id, prompt=act_prompt, reply_to_id=None)
        else:
            await bot._safe_answer_callback_query(cq_id, text="Action expired or unavailable", show_alert=True)

    else:
        await bot._safe_answer_callback_query(cq_id)


async def handle_cmd_board(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
) -> None:
    """Manage Control Plane projects, install agy-bus rules, and export mobile HTML Control Board."""
    if not hasattr(bot, "control_plane"):
        await bot._safe_send_message(chat_id=chat_id, text="⚠️ Control plane is not initialized.")
        return

    session = bot.session_manager.get_session(chat_id)
    bot.control_plane.sync_from_session(
        chat_id=chat_id,
        projects=session.projects,
        default_max_schedules=getattr(bot.config, "bus_max_schedules_per_project", 5),
        default_min_interval=getattr(bot.config, "bus_min_schedule_interval", 300),
        default_rate_limit=getattr(bot.config, "bus_rate_limit_per_hour", 20),
    )

    cleaned = (arg or "").strip()
    parts = cleaned.split(None, 1) if cleaned else []
    subcmd = parts[0].lower() if parts else "show"
    rest = parts[1].strip() if len(parts) > 1 else ""

    if subcmd in ("pause", "stop", "resume"):
        if not rest:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"⚠️ Usage: <code>/board {escape_html(subcmd)} &lt;project_name&gt;</code>",
            )
            return
        target_status = {"pause": "paused", "stop": "stopped", "resume": "active"}[subcmd]
        if hasattr(bot, "core"):
            updated = bot.core.set_project_status(rest, target_status, source="telegram")
            disabled_cnt = 0
        else:
            updated = bot.control_plane.set_project_status(rest, target_status)
            disabled_cnt = (
                bot.scheduler.set_project_tasks_enabled(rest, enabled=False)
                if (updated is not None and target_status == "stopped" and hasattr(bot, "scheduler"))
                else 0
            )
        if updated is None:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"⚠️ Project <code>{escape_html(rest)}</code> not found in Control Plane.",
            )
            return
        extra = ""
        if target_status == "stopped" and disabled_cnt:
            extra = f"\n• Disabled {disabled_cnt} scheduled task(s)."
        icon = {"active": "🟢", "paused": "⏸️", "stopped": "🛑"}[target_status]
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"{icon} Project <code>{escape_html(rest)}</code> is now <b>{target_status}</b>.{extra}",
        )
        return

    if subcmd == "role":
        role_parts = rest.split(None, 1) if rest else []
        if len(role_parts) < 2:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/board role &lt;project_name&gt; &lt;role description&gt;</code>",
            )
            return
        pname, role_txt = role_parts[0].strip(), role_parts[1].strip()
        updated = (
            bot.core.set_project_role(pname, role_txt, source="telegram")
            if hasattr(bot, "core")
            else bot.control_plane.set_project_role(pname, role_txt)
        )
        if updated is None:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=f"⚠️ Project <code>{escape_html(pname)}</code> not found in Control Plane.",
            )
            return
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"🏷️ Updated role for <code>{escape_html(pname)}</code>: {escape_html(role_txt)}",
        )
        return

    if subcmd == "init":
        target = rest or (session.active_project or "")
        if not target:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/board init &lt;project_name|all&gt;</code>",
            )
            return
        projects = bot.control_plane.list_projects()
        if target.lower() == "all":
            targets = projects
        else:
            proj = bot.control_plane.get_project(target)
            if proj is None:
                await bot._safe_send_message(
                    chat_id=chat_id,
                    text=f"⚠️ Project <code>{escape_html(target)}</code> not found in Control Plane.",
                )
                return
            targets = [proj]

        fallback_cli = str((Path(_repo_root) / "agy-bus").resolve())
        installed_lines: List[str] = []
        for p in targets:
            ppath = Path(p["path"])
            if not ppath.is_dir():
                installed_lines.append(f"• ⚠️ <code>{escape_html(p['name'])}</code>: directory missing ({escape_html(p['path'])})")
                continue
            if hasattr(bot, "core"):
                rule_path, err = bot.core.init_project_rule(p["name"], fallback_cli_path=fallback_cli, source="telegram")
                if rule_path is None:
                    installed_lines.append(f"• ⚠️ <code>{escape_html(p['name'])}</code>: {escape_html(err)}")
                    continue
            else:
                rule_path = install_project_bus_rule(p["name"], ppath, fallback_cli_path=fallback_cli)
                bot.control_plane.mark_rule_installed(p["name"], True)
            installed_lines.append(f"• ✅ <code>{escape_html(p['name'])}</code> → <code>{escape_html(str(rule_path))}</code>")

        await bot._safe_send_message(
            chat_id=chat_id,
            text="🧩 <b>agy-bus Rule Installation</b>\n\n" + "\n".join(installed_lines),
        )
        return

    if subcmd != "show":
        await bot._safe_send_message(
            chat_id=chat_id,
            text=(
                "🎛️ <b>Control Board Usage:</b>\n"
                "• <code>/board</code> — Show summary &amp; export HTML Control Board\n"
                "• <code>/board pause &lt;project&gt;</code> / <code>resume</code> / <code>stop</code>\n"
                "• <code>/board role &lt;project&gt; &lt;description&gt;</code>\n"
                "• <code>/board init &lt;project|all&gt;</code> — Install <code>.agents/rules/agy-bus.md</code>"
            ),
        )
        return

    projects = bot.control_plane.list_projects()
    tasks = bot.scheduler.list_tasks(chat_id=chat_id) if hasattr(bot, "scheduler") else []
    runs = bot.control_plane.list_schedule_runs(limit=30)
    events = bot.control_plane.list_events(limit=40)

    active_cnt = sum(1 for p in projects if p["status"] == "active")
    paused_cnt = sum(1 for p in projects if p["status"] == "paused")
    stopped_cnt = sum(1 for p in projects if p["status"] == "stopped")
    lines = [
        f"🎛️ <b>Control Board ({len(projects)} Projects)</b>",
        f"• <b>Lifecycle:</b> 🟢 {active_cnt} active · ⏸️ {paused_cnt} paused · 🛑 {stopped_cnt} stopped",
        f"• <b>Schedules:</b> {len(tasks)} configured",
    ]
    for p in projects[:10]:
        icon = "🟢" if p["status"] == "active" else ("⏸️" if p["status"] == "paused" else "🛑")
        summary = (p.get("last_summary") or "").strip()[:60]
        sum_txt = f" — {escape_html(summary)}" if summary else ""
        lines.append(
            f"{icon} <b>{escape_html(p['name'])}</b> "
            f"[<code>{escape_html(p['comm_mode'])}</code> | <code>{escape_html(p['last_state'])}</code>]{sum_txt}"
        )
    if len(projects) > 10:
        lines.append(f"<i>...and {len(projects) - 10} more in the attached HTML board.</i>")

    if hasattr(bot, "get_web_ui_link"):
        web_link = bot.get_web_ui_link(fragment="/board", label="Open Live Web Control Board")
        if web_link:
            lines.append(web_link.lstrip("\n"))

    summary_text = "\n".join(lines)
    markup = build_board_keyboard(projects)

    if edit_message_id:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=summary_text,
            reply_markup=markup,
        )
        return

    await bot._safe_send_message(chat_id=chat_id, text=summary_text, reply_markup=markup)

    html_doc = render_control_board_html(projects, tasks, runs, events)
    runtime_dir = getattr(bot, "_runtime_dir", Path("runtime"))
    artifacts_dir = Path(runtime_dir) / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    board_path = artifacts_dir / "control_board.html"
    board_path.write_text(html_doc, encoding="utf-8")

    try:
        await bot.client.send_document(
            chat_id=chat_id,
            file_bytes=html_doc.encode("utf-8"),
            filename="control_board.html",
            caption="🎛️ Interactive Mobile Control Board (1-tap copy commands)",
        )
    except Exception as e:
        logger.warning("Failed sending control_board.html document: %s", e)


async def handle_cmd_digest(bot: Any, chat_id: int, arg: str = "") -> None:
    """Generate an on-demand zero-token System Digest or configure recurring digest schedules."""
    if not hasattr(bot, "control_plane"):
        await bot._safe_send_message(chat_id=chat_id, text="⚠️ Control plane is not initialized.")
        return

    session = bot.session_manager.get_session(chat_id)
    bot.control_plane.sync_from_session(
        chat_id=chat_id,
        projects=session.projects,
        default_max_schedules=getattr(bot.config, "bus_max_schedules_per_project", 5),
        default_min_interval=getattr(bot.config, "bus_min_schedule_interval", 300),
        default_rate_limit=getattr(bot.config, "bus_rate_limit_per_hour", 20),
    )

    cleaned = (arg or "").strip()
    parts = cleaned.split(None, 1) if cleaned else []
    subcmd = parts[0].lower() if parts else ""
    rest = parts[1].strip() if len(parts) > 1 else ""

    if subcmd == "schedule":
        if not hasattr(bot, "scheduler"):
            await bot._safe_send_message(chat_id=chat_id, text="⚠️ Task scheduler is not enabled.")
            return
        if not rest:
            await bot._safe_send_message(
                chat_id=chat_id,
                text="⚠️ Usage: <code>/digest schedule &lt;cron_or_interval&gt;</code> (e.g. <code>/digest schedule 0 9 * * *</code>)",
            )
            return
        # Remove previous system digest schedule(s) for this chat before adding the new one
        for t in list(bot.scheduler.list_tasks(chat_id=chat_id)):
            if t.kind == "digest" or t.project == "__system__":
                bot.scheduler.remove_task(t.task_id, chat_id=chat_id)
        try:
            task = bot.scheduler.add_task(
                chat_id=chat_id,
                project="__system__",
                schedule=rest,
                prompt="System-wide zero-token digest report",
                kind="digest",
            )
            await bot._safe_send_message(
                chat_id=chat_id,
                text=(
                    f"📋 <b>System Digest scheduled!</b>\n"
                    f"• <b>Task ID:</b> <code>{escape_html(task.task_id)}</code>\n"
                    f"• <b>Schedule:</b> <code>{escape_html(task.schedule)}</code>\n"
                    f"• <b>Mode:</b> Zero-token DB aggregation"
                ),
            )
        except ValueError as e:
            await bot._safe_send_message(chat_id=chat_id, text=f"⚠️ Invalid schedule: {escape_html(str(e))}")
        return

    if subcmd == "off":
        removed = 0
        if hasattr(bot, "scheduler"):
            for t in list(bot.scheduler.list_tasks(chat_id=chat_id)):
                if t.kind == "digest" or t.project == "__system__":
                    if bot.scheduler.remove_task(t.task_id, chat_id=chat_id):
                        removed += 1
        await bot._safe_send_message(
            chat_id=chat_id,
            text=f"🛑 Disabled and removed {removed} system digest schedule(s).",
        )
        return

    window_hours = 24.0
    if cleaned:
        try:
            raw_num = cleaned.rstrip("hH")
            window_hours = max(0.5, min(720.0, float(raw_num)))
        except ValueError:
            await bot._safe_send_message(
                chat_id=chat_id,
                text=(
                    "📋 <b>Digest Usage:</b>\n"
                    "• <code>/digest</code> — Last 24h system summary\n"
                    "• <code>/digest 12h</code> — Custom trailing window\n"
                    "• <code>/digest schedule 0 9 * * *</code> — Schedule recurring digest\n"
                    "• <code>/digest off</code> — Remove recurring digest schedule"
                ),
            )
            return

    tasks = bot.scheduler.list_tasks(chat_id=chat_id) if hasattr(bot, "scheduler") else []
    digest_data = bot.control_plane.build_digest_data(window_hours=window_hours, scheduled_tasks=tasks)
    msg = format_digest_telegram_html(digest_data)
    if hasattr(bot, "get_web_ui_link"):
        msg += bot.get_web_ui_link(fragment="/schedules", label="Open Schedules & Digest in Web UI")
    bot.control_plane.record_event(
        event_type="digest",
        source_project="__system__",
        target="user",
        level="info",
        title=f"System Digest ({window_hours:g}h)",
        summary=f"{digest_data['counts']['total']} projects, {digest_data['counts']['runs_total']} runs",
        delivered=True,
    )
    await bot._safe_send_message(chat_id=chat_id, text=msg)


async def handle_cmd_web(
    bot: Any,
    chat_id: int,
    arg: str = "",
    edit_message_id: Optional[int] = None,
) -> None:
    """Display live parallel Web UI URLs with auto-auth links and LAN/Tailscale switcher."""
    web_ui = getattr(bot, "web_ui", None)
    if web_ui is None or not getattr(web_ui, "is_running", False):
        await bot._safe_send_message(
            chat_id=chat_id,
            text=(
                "🌐 <b>Parallel Web UI is currently disabled.</b>\n\n"
                "To enable it, add the following to your <code>.env</code> and restart:\n"
                "<code>WEB_UI_ENABLED=true</code>\n"
                "<code>WEB_UI_PORT=8765</code>\n"
                "<code>WEB_UI_PUBLIC_HOST=tailscale</code> <i>(or leave blank for local LAN IP)</i>"
            ),
        )
        return

    clean_arg = (arg or "").strip().lower()
    if clean_arg in ("lan", "local", "ts", "tailscale", "auto", "default"):
        web_ui.set_host_mode("" if clean_arg in ("auto", "default") else clean_arg)

    from gateway.lan_media import detect_lan_ip, detect_tailscale_ip
    from gateway.service_registry import build_service_urls, is_port_listening

    session = bot.session_manager.get_session(chat_id)
    active_proj = session.active_project or "default"
    bind_resolved = web_ui.resolve_bind_host()
    lan_host = "127.0.0.1" if bind_resolved in ("127.0.0.1", "localhost") else detect_lan_ip()
    ts_ip = detect_tailscale_ip()

    lan_url = web_ui.build_url(path="/", fragment=f"/chat/{active_proj}", host_override=lan_host)
    lines = [
        f"🌐 <b>Web UI</b> (<code>{escape_html(active_proj)}</code>)",
        f"• 🏠 <a href=\"{escape_html(lan_url or '')}\">LAN ({escape_html(lan_host)}:{web_ui.port})</a>",
    ]
    if ts_ip:
        ts_url = web_ui.build_url(path="/", fragment=f"/chat/{active_proj}", host_override=ts_ip)
        lines.append(
            f"• 🔒 <a href=\"{escape_html(ts_url or '')}\">Tailscale ({escape_html(ts_ip)}:{web_ui.port})</a>"
        )

    cp = getattr(bot, "control_plane", None)
    if cp is not None:
        svc_projects = [
            p for p in cp.list_projects()
            if int(p.get("service_port") or 0) > 0 and p.get("name") not in ("agy-telegram", "default")
        ]
        if svc_projects:
            lines.append("\n🧩 <b>Project Web Apps</b>")
            for p in svc_projects:
                sport = int(p.get("service_port") or 0)
                spath = str(p.get("service_path") or "/")
                sdesc = str(p.get("service_desc") or "").strip()
                alive = is_port_listening(sport)
                dot = "🟢" if alive else "⚪"
                urls = build_service_urls(sport, spath, lan_ip=lan_host, tailscale_ip=ts_ip)
                links = [f"<a href=\"{escape_html(urls['lan_url'] or '')}\">🏠 LAN (:{sport})</a>"]
                if urls.get("tailscale_url"):
                    links.append(f"<a href=\"{escape_html(urls['tailscale_url'] or '')}\">🔒 Tailscale (:{sport})</a>")
                desc_part = f" — <i>{escape_html(sdesc)}</i>" if sdesc else ""
                lines.append(f"{dot} <b>{escape_html(p['name'])}</b>{desc_part}: {' · '.join(links)}")

    msg_text = "\n".join(lines)
    if edit_message_id is not None:
        await bot._safe_edit_message_text(
            chat_id=chat_id,
            message_id=edit_message_id,
            text=msg_text,
            reply_markup=None,
        )
    else:
        await bot._safe_send_message(chat_id=chat_id, text=msg_text)


if __name__ == "__main__":
    print("Commands module initialized.")
