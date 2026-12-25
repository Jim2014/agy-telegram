"""gateway/web_ui.py — Thin Parallel Mobile Web UI Adapter (aiohttp).

Delegates all business logic, turn execution, locking, protocol extraction, and
canonical storage to GatewayCore + ControlPlaneDB + EventBus. Disabled by default
(WEB_UI_ENABLED=false).
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import mimetypes
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import aiohttp
from aiohttp import web

from gateway.commands import _collect_conversation_artifacts, _run_agy_readonly_cmd
from gateway.quota_fallback import AVAILABLE_FALLBACK_MODELS
from gateway.dir_tree import get_file_icon
from gateway.fs_browser import (
    list_directories,
    normalize_root_list,
    search_directories_global,
    search_directories_in_root,
)
from gateway.file_renderers import (
    classify_media_kind,
    format_file_size,
    render_file_to_html,
    render_media_preview_html,
)
from gateway.message_formatter import format_duration, format_local_reset_time, format_tokens
from gateway.lan_media import _normalize_public_host, detect_lan_ip, detect_tailscale_ip
from gateway.service_registry import discover_project_service, is_port_listening
from gateway.ui_keyboards import fetch_agy_models
from gateway.voice_tts import (
    DEFAULT_VOICE_EN,
    DEFAULT_VOICE_ZH,
    VOICE_OPTIONS_EN,
    VOICE_OPTIONS_ZH,
    resolve_voice_name,
    synthesize_voice_mp3,
)
from gateway.web_ui_template import render_web_ui_spa

logger = logging.getLogger(__name__)

AUTH_COOKIE_NAME = "agy_web_token"

# Maximum size of a single file uploaded from the chat composer (matches Telegram Bot API limit).
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ATTACHMENTS_PER_PROMPT = 8
UPLOAD_PREFIX = "web_"
_UPLOAD_NAME_RE = re.compile(r"^web_(\d{9,12})_([0-9a-f]{6})_(.+)$")
SKILLS_CACHE_TTL_SECONDS = 300.0
QUOTA_CACHE_TTL_SECONDS = 60.0
MAX_ARTIFACTS_LISTED = 200


def _chmod_0600(path: Path) -> None:
    try:
        if path.exists():
            os.chmod(path, 0o600)
    except OSError:
        pass


class WebUIServer:
    """Thin aiohttp HTTP/SSE adapter over GatewayCore and EventBus."""

    def __init__(
        self,
        bot: Any,
        bind_host: str = "0.0.0.0",
        port: int = 8765,
        public_host: str = "",
        token: str = "",
        token_file: str | Path = "runtime/web_ui_token.txt",
    ) -> None:
        self.bot = bot
        self.bind_host = (bind_host or "0.0.0.0").strip()
        self.port = max(0, int(port))
        self.public_host = _normalize_public_host(public_host)
        self.token_file = Path(token_file).expanduser()

        raw_tok = (token or "").strip()
        if raw_tok.lower() == "none":
            self.auth_enabled = False
            self.auth_token = ""
        elif raw_tok:
            self.auth_enabled = True
            self.auth_token = raw_tok
        else:
            self.auth_enabled = True
            self.auth_token = self._load_or_create_token()

        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self.is_running = False
        self.boot_id: str = secrets.token_hex(6)
        self._skills_cache: Optional[Tuple[float, List[Dict[str, Any]]]] = None
        self._quota_cache: Optional[Tuple[float, Dict[str, Any]]] = None

    def _load_or_create_token(self) -> str:
        """Load persistent Web UI access token or create a 0600 random token."""
        if self.token_file.is_file():
            try:
                existing = self.token_file.read_text(encoding="utf-8").strip()
                if existing:
                    _chmod_0600(self.token_file)
                    return existing
            except OSError:
                pass
        generated = secrets.token_urlsafe(24)
        try:
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(generated + "\n", encoding="utf-8")
            _chmod_0600(self.token_file)
        except OSError as e:
            logger.warning("Failed persisting Web UI token to %s: %s", self.token_file, e)
        return generated

    def record_chat_message(
        self,
        project: str,
        role: str,
        text: str,
        source: str = "web",
    ) -> None:
        """Backward-compatible wrapper delegating message recording to ControlPlaneDB."""
        if hasattr(self.bot, "control_plane"):
            self.bot.control_plane.record_message(
                project=project,
                role=role,
                content=text,
                source=source,
            )

    def get_host_mode(self) -> str:
        """Return persisted Web UI host mode ('lan', 'tailscale', or '' for config default)."""
        cp = getattr(self.bot, "control_plane", None)
        if cp is not None and hasattr(cp, "get_setting"):
            val = str(cp.get_setting("web_ui_host_mode", "") or "").strip().lower()
            if val in ("lan", "tailscale"):
                return val
        return ""

    def set_host_mode(self, mode: str) -> str:
        """Persist Web UI host mode ('lan', 'tailscale', or ''/auto) in ControlPlaneDB."""
        norm = (mode or "").strip().lower()
        if norm in ("ts", "tailscale"):
            norm = "tailscale"
        elif norm in ("local", "lan"):
            norm = "lan"
        else:
            norm = ""
        cp = getattr(self.bot, "control_plane", None)
        if cp is not None and hasattr(cp, "set_setting"):
            cp.set_setting("web_ui_host_mode", norm)
        return norm

    def get_effective_host_mode(self) -> str:
        """Return the effective host mode ('lan' or 'tailscale') currently in use."""
        override = self.get_host_mode()
        if override:
            return override
        if (self.public_host or "").strip().lower() == "tailscale":
            return "tailscale"
        return "lan"

    def resolve_bind_host(self) -> str:
        """Resolve TCP bind host ('tailscale' binds directly to the Tailscale IPv4 interface)."""
        if self.bind_host.lower() == "tailscale":
            return detect_tailscale_ip() or "127.0.0.1"
        return self.bind_host or "0.0.0.0"

    def resolve_public_host(self) -> str:
        """Resolve the public/LAN/Tailscale host embedded in clickable Web UI deep links."""
        override = self.get_host_mode()
        if override == "lan":
            bind_resolved = self.resolve_bind_host()
            if bind_resolved in ("127.0.0.1", "localhost"):
                return "127.0.0.1"
            return detect_lan_ip()
        if override == "tailscale":
            return detect_tailscale_ip() or detect_lan_ip()

        if self.public_host:
            if self.public_host.lower() == "tailscale":
                return detect_tailscale_ip() or detect_lan_ip()
            return self.public_host
        bind_resolved = self.resolve_bind_host()
        if bind_resolved in ("127.0.0.1", "localhost"):
            return "127.0.0.1"
        if bind_resolved != "0.0.0.0":
            return bind_resolved
        return detect_lan_ip()

    def build_url(
        self,
        path: str = "/",
        fragment: str = "",
        include_token: bool = True,
        host_override: Optional[str] = None,
    ) -> Optional[str]:
        """Build an external URL to the running Web UI, optionally with auth token & hash route."""
        if not self.is_running:
            return None
        clean_path = path if path.startswith("/") else f"/{path}"
        host = (host_override or "").strip() or self.resolve_public_host()
        base = f"http://{host}:{self.port}{clean_path}"
        if include_token and self.auth_enabled and self.auth_token:
            sep = "&" if "?" in base else "?"
            base = f"{base}{sep}token={quote(self.auth_token, safe='')}"
        if fragment:
            frag = fragment if fragment.startswith("/") else f"/{fragment}"
            base = f"{base}#{frag}"
        return base

    def _is_token_valid(self, candidate: str) -> bool:
        if not self.auth_enabled:
            return True
        if not candidate or not self.auth_token:
            return False
        return hmac.compare_digest(candidate.strip(), self.auth_token)

    def _extract_request_token(self, request: web.Request) -> str:
        cookie_tok = request.cookies.get(AUTH_COOKIE_NAME, "").strip()
        if cookie_tok and self._is_token_valid(cookie_tok):
            return cookie_tok
        auth_hdr = request.headers.get("Authorization", "").strip()
        if auth_hdr.lower().startswith("bearer "):
            hdr_tok = auth_hdr[7:].strip()
            if self._is_token_valid(hdr_tok):
                return hdr_tok
        q_tok = request.query.get("token", "").strip()
        if q_tok and self._is_token_valid(q_tok):
            return q_tok
        return ""

    def _check_auth(self, request: web.Request) -> bool:
        if not self.auth_enabled:
            return True
        return bool(self._extract_request_token(request))

    def _default_chat_id(self) -> int:
        if hasattr(self.bot, "core"):
            return self.bot.core.resolve_default_chat_id()
        provider = getattr(self.bot, "_default_chat_id_provider", None)
        if callable(provider):
            cid = provider()
            if cid:
                return int(cid)
        allowed = getattr(getattr(self.bot, "config", None), "allowed_chat_ids", set())
        if allowed:
            return int(sorted(allowed)[0])
        return 0

    def _artifacts_dir(self) -> Path:
        runtime_dir = getattr(self.bot, "_runtime_dir", Path("runtime"))
        return Path(runtime_dir) / "artifacts"

    def _voice_cache_dir(self) -> Path:
        runtime_dir = getattr(self.bot, "_runtime_dir", Path("runtime"))
        return Path(runtime_dir) / "voice"

    def _uploads_dir(self) -> Path:
        """Directory receiving chat composer uploads (same location Telegram documents use)."""
        runtime_dir = getattr(self.bot, "_runtime_dir", Path("runtime"))
        return Path(runtime_dir) / "documents"

    def _build_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self._handle_index)
        app.router.add_post("/api/auth", self._handle_auth)
        app.router.add_get("/api/events", self._handle_events_sse)
        app.router.add_get("/api/state", self._handle_get_state)
        app.router.add_get("/api/models", self._handle_models)
        app.router.add_post("/api/projects", self._handle_project_create)
        app.router.add_post("/api/projects/sync-rules", self._handle_projects_sync_rules)
        app.router.add_delete("/api/projects/{name}", self._handle_project_delete)
        app.router.add_post("/api/projects/{name}/rename", self._handle_project_rename)
        app.router.add_post("/api/projects/{name}/status", self._handle_project_status)
        app.router.add_post("/api/projects/{name}/role", self._handle_project_role)
        app.router.add_post("/api/projects/{name}/type", self._handle_project_type)
        app.router.add_post("/api/projects/{name}/init-rule", self._handle_project_init_rule)
        app.router.add_post("/api/projects/{name}/open", self._handle_project_open)
        app.router.add_post("/api/projects/{name}/retry-turbo", self._handle_project_retry_turbo)
        app.router.add_post("/api/projects/{name}/service", self._handle_project_service)
        app.router.add_post("/api/schedules", self._handle_schedule_add)
        app.router.add_post("/api/schedules/{task_id}/toggle", self._handle_schedule_toggle)
        app.router.add_post("/api/schedules/{task_id}/run", self._handle_schedule_run)
        app.router.add_delete("/api/schedules/{task_id}", self._handle_schedule_delete)
        app.router.add_get("/api/chat/history", self._handle_chat_history)
        app.router.add_post("/api/chat/send", self._handle_chat_send)
        app.router.add_post("/api/chat/steer", self._handle_chat_steer)
        app.router.add_post("/api/chat/stop", self._handle_chat_stop)
        app.router.add_post("/api/chat/reset", self._handle_chat_reset)
        app.router.add_post("/api/chat/upload", self._handle_chat_upload)
        app.router.add_get("/api/uploads/{filename}", self._handle_upload_file)
        app.router.add_get("/api/reports", self._handle_reports_list)
        app.router.add_get("/reports/{filename}", self._handle_report_file)
        app.router.add_get("/api/logs", self._handle_logs)
        app.router.add_get("/api/files", self._handle_files_list)
        app.router.add_get("/api/files/view", self._handle_files_view)
        app.router.add_get("/api/files/raw", self._handle_files_raw)
        app.router.add_get("/api/voice/{message_id}", self._handle_voice_audio)
        app.router.add_get("/api/skills", self._handle_skills)
        app.router.add_get("/api/usage", self._handle_usage)
        app.router.add_get("/api/artifacts", self._handle_artifacts_list)
        app.router.add_get("/api/artifacts/view/{key}", self._handle_artifact_view)
        app.router.add_get("/api/artifacts/raw/{key}", self._handle_artifact_raw)
        app.router.add_post("/api/settings/telegram-sync", self._handle_set_telegram_sync)
        app.router.add_post("/api/settings/session", self._handle_set_session)
        app.router.add_post("/api/restart", self._handle_restart)
        app.router.add_get("/api/settings/project-roots", self._handle_get_project_roots)
        app.router.add_post("/api/settings/project-roots", self._handle_set_project_roots)
        app.router.add_get("/api/settings/bots-root", self._handle_get_bots_root)
        app.router.add_post("/api/settings/bots-root", self._handle_set_bots_root)
        app.router.add_get("/api/settings/gemini-fallback", self._handle_get_gemini_fallback)
        app.router.add_post("/api/settings/gemini-fallback", self._handle_set_gemini_fallback)
        app.router.add_get("/api/settings/maintenance", self._handle_get_maintenance)
        app.router.add_post("/api/settings/maintenance", self._handle_set_maintenance)
        app.router.add_get("/api/fs/dirs", self._handle_fs_dirs)
        return app

    async def start(self) -> int:
        """Start the aiohttp Web UI server and return the actual bound TCP port."""
        if self.is_running and self._site is not None:
            return self.port

        app = self._build_app()
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        bind_addr = self.resolve_bind_host()
        site = web.TCPSite(runner, host=bind_addr, port=self.port)
        try:
            await site.start()
        except Exception:
            await runner.cleanup()
            raise

        self._runner = runner
        self._site = site
        if getattr(site, "_server", None) and site._server.sockets:
            self.port = int(site._server.sockets[0].getsockname()[1])
        self.is_running = True
        logger.info("Parallel Web UI listening on http://%s:%d (public=%s)", bind_addr, self.port, self.resolve_public_host())
        return self.port

    async def stop(self) -> None:
        """Close all SSE subscribers and shut down the aiohttp Web UI server cleanly."""
        self.is_running = False
        if hasattr(self.bot, "event_bus"):
            self.bot.event_bus.close_all_subscribers()
        self._site = None
        if self._runner is not None:
            try:
                await self._runner.cleanup()
            except Exception as e:
                logger.warning("Error cleaning up Web UI runner: %s", e)
            self._runner = None

    def _require_auth_or_401(self, request: web.Request) -> Optional[web.Response]:
        if not self._check_auth(request):
            return web.json_response({"ok": False, "error": "Unauthorized"}, status=401)
        return None

    async def _handle_index(self, request: web.Request) -> web.Response:
        html_doc = render_web_ui_spa(auth_required=self.auth_enabled)
        resp = web.Response(
            text=html_doc,
            content_type="text/html",
            charset="utf-8",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
            },
        )
        q_tok = request.query.get("token", "").strip()
        if self.auth_enabled and q_tok and self._is_token_valid(q_tok):
            resp.set_cookie(
                AUTH_COOKIE_NAME,
                self.auth_token,
                httponly=True,
                samesite="Lax",
                path="/",
                max_age=2592000,
            )
        return resp

    async def _handle_auth(self, request: web.Request) -> web.Response:
        if not self.auth_enabled:
            return web.json_response({"ok": True, "auth_enabled": False})
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        cand = str(body.get("token") or "").strip() if isinstance(body, dict) else ""
        if not self._is_token_valid(cand):
            return web.json_response({"ok": False, "error": "Invalid access token"}, status=403)
        resp = web.json_response({"ok": True})
        resp.set_cookie(
            AUTH_COOKIE_NAME,
            self.auth_token,
            httponly=True,
            samesite="Lax",
            path="/",
            max_age=2592000,
        )
        return resp

    async def _handle_events_sse(self, request: web.Request) -> web.StreamResponse:
        """Global EventBus SSE stream pushing real-time Telegram/Scheduler/Bus updates to browsers."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "text/event-stream; charset=utf-8",
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
        await response.prepare(request)
        await response.write(
            f'data: {json.dumps({"type": "connected", "boot_id": self.boot_id})}\n\n'.encode("utf-8")
        )

        event_bus = getattr(self.bot, "event_bus", None)
        if event_bus is None:
            await response.write_eof()
            return response

        try:
            async with event_bus.subscribe() as q:
                while self.is_running:
                    try:
                        ev = await asyncio.wait_for(q.get(), timeout=20.0)
                    except asyncio.TimeoutError:
                        await response.write(b": keepalive\n\n")
                        continue
                    if ev is None:
                        break
                    line = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
                    await response.write(line)
        except (asyncio.CancelledError, ConnectionResetError, OSError):
            pass
        except Exception as e:
            logger.debug("Global SSE stream closed: %s", e)

        try:
            await response.write_eof()
        except Exception:
            pass
        return response

    async def _handle_get_state(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        if session and session.projects and hasattr(self.bot, "control_plane"):
            self.bot.control_plane.sync_from_session(
                chat_id=chat_id,
                projects=session.projects,
                default_max_schedules=int(getattr(self.bot.config, "bus_max_schedules_per_project", 5)),
                default_min_interval=int(getattr(self.bot.config, "bus_min_schedule_interval", 300)),
                default_rate_limit=int(getattr(self.bot.config, "bus_rate_limit_per_hour", 20)),
            )

        projects = self.bot.control_plane.list_projects() if hasattr(self.bot, "control_plane") else []
        if session and projects:
            def_model = getattr(self.bot.config, "default_model", "") or ""
            def_effort = getattr(self.bot.config, "default_effort", "") or ""
            def_perm = getattr(self.bot.config, "default_permission_preset", "auto") or "auto"
            for proj in projects:
                pname = str(proj.get("name") or "")
                pmeta = (session.projects or {}).get(pname) or {}
                proj["model_override"] = str(pmeta.get("model") or "").strip()
                proj["effort_override"] = str(pmeta.get("effort") or "").strip()
                proj["effective_model"] = session.get_model(project_name=pname, default=def_model) or ""
                proj["effective_effort"] = session.get_effort(project_name=pname, default=def_effort) or ""
                proj["permission_preset"] = session.get_permission_preset(project_name=pname, default=def_perm)
                proj["last_active_at"] = float(pmeta.get("last_active_at") or 0.0)
                if hasattr(self.bot, "core"):
                    proj["telegram_sync_override"] = self.bot.core.get_telegram_sync_override(pname)
                    proj["telegram_sync_mode"] = self.bot.core.get_telegram_sync_mode(project=pname)
        if projects and hasattr(self.bot, "control_plane"):
            cp_ref = self.bot.control_plane
            gw_port = int(self.port or 8765)

            def _enrich_services() -> None:
                for proj in projects:
                    sport = int(proj.get("service_port") or 0)
                    pname = str(proj.get("name") or "")
                    if sport <= 0 and pname not in ("agy-telegram", "default"):
                        disc = discover_project_service(
                            str(proj.get("path") or ""),
                            exclude_ports={gw_port},
                        )
                        if disc and disc.get("port"):
                            sport = int(disc["port"])
                            cp_ref.set_project_service(
                                pname,
                                port=sport,
                                path=str(disc.get("path") or "/"),
                                desc=str(disc.get("desc") or proj.get("service_desc") or ""),
                            )
                            proj["service_port"] = sport
                            proj["service_path"] = str(disc.get("path") or "/")
                            if disc.get("desc"):
                                proj["service_desc"] = str(disc["desc"])
                    proj["service_alive"] = is_port_listening(sport) if sport > 0 else False

            await asyncio.to_thread(_enrich_services)
        tasks = self.bot.scheduler.list_tasks(chat_id=chat_id if chat_id else None) if hasattr(self.bot, "scheduler") else []
        runs = self.bot.control_plane.list_schedule_runs(limit=25) if hasattr(self.bot, "control_plane") else []
        events = self.bot.control_plane.list_events(limit=30) if hasattr(self.bot, "control_plane") else []
        digest = (
            self.bot.control_plane.build_digest_data(window_hours=24.0, scheduled_tasks=tasks)
            if hasattr(self.bot, "control_plane")
            else {}
        )

        usage = self.bot.core.get_session_usage(chat_id) if (chat_id and hasattr(self.bot, "core")) else {}
        cp = getattr(self.bot, "control_plane", None)
        tts_voice_zh = (cp.get_setting("tts_voice_zh", "") if cp else "") or DEFAULT_VOICE_ZH
        tts_voice_en = (cp.get_setting("tts_voice_en", "") if cp else "") or DEFAULT_VOICE_EN
        agy_version = await self.bot.core.get_agy_version() if hasattr(self.bot, "core") else ""
        return web.json_response({
            "ok": True,
            "boot_id": self.boot_id,
            "agy_version": agy_version,
            "chat_id": chat_id,
            "active_project": session.active_project if session else None,
            "model": (session.model if session else None) or getattr(self.bot.config, "default_model", ""),
            "effort": (session.effort if session else None) or getattr(self.bot.config, "default_effort", ""),
            "permission_preset": usage.get("permission_preset", getattr(self.bot.config, "default_permission_preset", "auto")),
            "busy_mode": usage.get("busy_mode", "steer"),
            "tts_voice_zh": tts_voice_zh,
            "tts_voice_en": tts_voice_en,
            "tts_voices": {"zh": VOICE_OPTIONS_ZH, "en": VOICE_OPTIONS_EN},
            "usage": usage,
            "busy": self.bot.core.is_project_busy(chat_id, session.active_project if session else "") if chat_id else False,
            "running_projects": self.bot.core.get_running_projects() if hasattr(self.bot, "core") else [],
            "live_turn": self.bot.core.get_live_turn((session.active_project or "") if session else ""),
            "telegram_sync_mode": self.bot.core.get_telegram_sync_mode(),
            "privacy_mode": self.bot.core.is_privacy_mode(),
            "projects": projects,
            "schedules": [t.to_dict() for t in tasks],
            "recent_runs": runs,
            "recent_events": events,
            "digest": digest,
        })

    async def _handle_restart(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        if not hasattr(self.bot, "request_gateway_restart"):
            return web.json_response({"ok": False, "error": "Restart handler unavailable"}, status=501)
        res = self.bot.request_gateway_restart(defer_if_busy=True)
        status = 200 if res.get("ok") else 500
        return web.json_response(res, status=status)

    async def _handle_project_status(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        new_status = str((body or {}).get("status") or "").strip().lower()
        try:
            updated = self.bot.core.set_project_status(pname, new_status, source="web")
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        if updated is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        return web.json_response({"ok": True, "project": updated})

    async def _handle_project_role(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        role_txt = str((body or {}).get("role") or "").strip()
        updated = self.bot.core.set_project_role(pname, role_txt, source="web")
        if updated is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        return web.json_response({"ok": True, "project": updated})

    async def _handle_project_type(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        ptype = str((body or {}).get("project_type") or "").strip().lower()
        try:
            updated = self.bot.core.set_project_type(pname, ptype, source="web")
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        if updated is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        return web.json_response({"ok": True, "project": updated})

    async def _handle_projects_sync_rules(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        res = self.bot.core.sync_all_project_rules(source="web")
        return web.json_response({"ok": True, **res})

    async def _handle_project_init_rule(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        rule_path, err = self.bot.core.init_project_rule(pname, source="web")
        if rule_path is None:
            status = 404 if "not found" in err else 400
            return web.json_response({"ok": False, "error": err}, status=status)
        return web.json_response({"ok": True, "rule_path": str(rule_path)})

    async def _handle_project_open(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session available"}, status=400)
        ok, err = self.bot.core.open_project(chat_id, pname, source="web")
        if not ok:
            status = 409 if "running" in err else 404
            return web.json_response({"ok": False, "error": err}, status=status)
        return web.json_response({"ok": True, "active_project": pname})

    async def _handle_project_retry_turbo(self, request: web.Request) -> web.Response:
        """Switch a project to turbo permissions and return its last user prompt for retry."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session available"}, status=400)
        try:
            self.bot.core.set_permission_preset(chat_id, "turbo", project=pname, source="web")
        except ValueError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

        last_prompt = ""
        cp = getattr(self.bot, "control_plane", None)
        if cp is not None:
            msgs = cp.list_messages(project=pname, limit=20)
            for m in reversed(msgs):
                if m.get("role") == "user":
                    content = str(m.get("content") or "").strip()
                    if content and not content.startswith("[Steer] "):
                        last_prompt = content
                        break
        return web.json_response({
            "ok": True,
            "project": pname,
            "permission_preset": "turbo",
            "prompt": last_prompt,
        })

    async def _handle_project_service(self, request: web.Request) -> web.Response:
        """Update a project's registered web service port, path, and short description."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)

        cp = getattr(self.bot, "control_plane", None)
        if cp is None or cp.get_project(pname) is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        try:
            updated = cp.set_project_service(
                pname,
                port=int(body.get("port") or 0),
                path=str(body.get("path") or "/"),
                desc=str(body.get("desc") or ""),
            )
        except (TypeError, ValueError) as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

        self.bot.event_bus.publish(
            event_type="project.updated",
            project=pname,
            chat_id=self._default_chat_id(),
            source="web",
            payload={"action": "service", "service_port": (updated or {}).get("service_port", 0)},
        )
        return web.json_response({"ok": True, "project": updated})

    async def _handle_schedule_add(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No target chat_id available"}, status=400)
        project = str((body or {}).get("project") or "default").strip()
        schedule = str((body or {}).get("schedule") or "").strip()
        prompt = str((body or {}).get("prompt") or "").strip()
        kind = str((body or {}).get("kind") or "cron").strip().lower()
        try:
            task = self.bot.core.add_schedule(
                chat_id=chat_id,
                project=project,
                schedule=schedule,
                prompt=prompt,
                kind=kind,
                source="web",
            )
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        return web.json_response({"ok": True, "task": task.to_dict()})

    async def _handle_schedule_toggle(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        tid = request.match_info["task_id"].strip()
        updated = self.bot.core.toggle_schedule(tid, source="web")
        if updated is None:
            return web.json_response({"ok": False, "error": "Task not found"}, status=404)
        return web.json_response({"ok": True, "task": updated.to_dict()})

    async def _handle_schedule_run(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        tid = request.match_info["task_id"].strip()
        task = self.bot.scheduler.get_task(tid)
        if task is None:
            return web.json_response({"ok": False, "error": "Task not found"}, status=404)
        asyncio.create_task(self.bot._execute_scheduled_task(task))
        return web.json_response({"ok": True, "triggered": tid})

    async def _handle_schedule_delete(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        tid = request.match_info["task_id"].strip()
        removed = self.bot.core.delete_schedule(tid, source="web")
        if not removed:
            return web.json_response({"ok": False, "error": "Task not found"}, status=404)
        return web.json_response({"ok": True, "deleted": tid})

    async def _handle_chat_history(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        proj = request.query.get("project", "").strip() or (session.active_project if session else "") or "default"
        conv_id = None
        if session and proj in session.projects:
            conv_id = session.projects[proj].get("conversation_id")
        messages = self.bot.control_plane.list_messages(project=proj, limit=50)
        return web.json_response({
            "ok": True,
            "project": proj,
            "conversation_id": conv_id,
            "model": (session.model if session else None) or getattr(self.bot.config, "default_model", ""),
            "busy": self.bot.core.is_project_busy(chat_id, proj) if (chat_id and hasattr(self.bot, "core")) else False,
            "live_turn": self.bot.core.get_live_turn(proj),
            "messages": messages,
        })

    async def _handle_chat_send(self, request: web.Request) -> web.StreamResponse:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

        prompt = str((body or {}).get("prompt") or "").strip()
        raw_attachments = (body or {}).get("attachments") or []
        if raw_attachments:
            prompt, att_err = self._compose_attachment_prompt(prompt, raw_attachments)
            if att_err:
                return web.json_response({"ok": False, "error": att_err}, status=400)
        if not prompt:
            return web.json_response({"ok": False, "error": "Prompt cannot be empty"}, status=400)

        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat_id configured"}, status=400)

        req_proj = str((body or {}).get("project") or "").strip()
        if self.bot.core.is_project_busy(chat_id, req_proj):
            return web.json_response(
                {"ok": False, "error": "This project is currently busy. Use Steer or Stop first."},
                status=409,
            )

        response = web.StreamResponse(
            status=200,
            headers={
                "Content-Type": "text/event-stream; charset=utf-8",
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
        await response.prepare(request)

        emit_lock = asyncio.Lock()
        turn_start = time.time()

        async def emit(ev_payload: Dict[str, Any]) -> None:
            line = f"data: {json.dumps(ev_payload, ensure_ascii=False)}\n\n".encode("utf-8")
            async with emit_lock:
                await response.write(line)

        async def _keepalive_loop() -> None:
            try:
                while True:
                    await asyncio.sleep(1.5)
                    await emit({
                        "type": "ping",
                        "elapsed": round(time.time() - turn_start, 1),
                    })
            except (asyncio.CancelledError, ConnectionResetError, OSError):
                pass
            except Exception:
                pass

        ev_queue, _turn_task = self.bot.core.start_background_turn(
            chat_id=chat_id,
            project=req_proj,
            prompt=prompt,
            source="web",
        )
        keepalive_task = asyncio.create_task(_keepalive_loop())
        try:
            while True:
                ev = await ev_queue.get()
                if ev is None:
                    break
                await emit(ev)
        except (ConnectionResetError, OSError, aiohttp.ClientConnectionError, asyncio.CancelledError):
            logger.info("Web UI client disconnected mid-turn; background turn continues to completion")
        except Exception as e:
            logger.error("Web UI chat send error: %s", e, exc_info=True)
            try:
                await emit({"type": "error", "error": str(e)})
            except Exception:
                pass
        finally:
            keepalive_task.cancel()
            try:
                await keepalive_task
            except (asyncio.CancelledError, Exception):
                pass

        try:
            await response.write_eof()
        except Exception:
            pass
        return response

    @staticmethod
    def _sanitize_upload_name(raw_name: str) -> str:
        """Reduce a client-supplied filename to a safe basename."""
        base = (raw_name or "").replace("\\", "/").split("/")[-1].strip()
        base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")
        base = re.sub(r"\s+", "_", base)
        base = re.sub(r"\.{2,}", ".", base)
        if not base or base in (".", ".."):
            base = "upload"
        if len(base) > 100:
            stem, dot, ext = base.rpartition(".")
            if dot and len(ext) <= 10:
                base = stem[: 100 - len(ext) - 1] + "." + ext
            else:
                base = base[:100]
        return base

    def _resolve_upload(self, stored_name: str) -> Optional[Path]:
        """Resolve a stored upload name to a real file, or None if invalid/unknown."""
        name = str(stored_name or "")
        if not _UPLOAD_NAME_RE.match(name):
            return None
        up_dir = self._uploads_dir().resolve()
        try:
            target = (up_dir / name).resolve()
            target.relative_to(up_dir)
        except (OSError, ValueError):
            return None
        return target if target.is_file() else None

    def _upload_metadata(self, path: Path) -> Dict[str, Any]:
        m = _UPLOAD_NAME_RE.match(path.name)
        original = m.group(3) if m else path.name
        mime_type = mimetypes.guess_type(original)[0] or "application/octet-stream"
        size = path.stat().st_size
        return {
            "id": path.name,
            "filename": original,
            "abs_path": str(path.resolve()),
            "size": size,
            "size_human": format_file_size(size),
            "mime_type": mime_type,
            "is_image": mime_type in ("image/png", "image/jpeg", "image/gif", "image/webp"),
            "preview_url": f"/api/uploads/{quote(path.name, safe='')}",
        }

    def _compose_attachment_prompt(
        self,
        caption: str,
        attachments: Any,
    ) -> Tuple[str, str]:
        """Build the agy prompt for uploaded files (mirrors the Telegram document prompt)."""
        if not isinstance(attachments, list):
            return "", "attachments must be a list"
        if len(attachments) > MAX_ATTACHMENTS_PER_PROMPT:
            return "", f"Too many attachments (max {MAX_ATTACHMENTS_PER_PROMPT})"
        metas: List[Dict[str, Any]] = []
        for item in attachments:
            path = self._resolve_upload(str(item))
            if path is None:
                return "", "Unknown or expired attachment"
            metas.append(self._upload_metadata(path))

        lines = [
            "📎 [User Uploaded File]" if len(metas) == 1 else f"📎 [User Uploaded Files: {len(metas)}]",
            "The user sent " + ("a file" if len(metas) == 1 else "files") + " from the Web UI:",
        ]
        for meta in metas:
            lines.append(f"• Original File Name: {meta['filename']}")
            lines.append(f"• Local File Path: {meta['abs_path']}")
            lines.append(f"• File Size: {meta['size']} bytes")
            lines.append(f"• MIME Type: {meta['mime_type']}")
        if caption:
            lines.append(f"• User Instructions/Caption: {caption}")
        lines.append("")
        lines.append("Please inspect " + ("this file" if len(metas) == 1 else "these files") + " and execute the requested task.")
        return "\n".join(lines), ""

    async def _handle_chat_upload(self, request: web.Request) -> web.Response:
        """Receive one multipart file from the chat composer and stage it for the next prompt."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        if not request.content_type.startswith("multipart/"):
            return web.json_response({"ok": False, "error": "Expected multipart/form-data"}, status=400)

        try:
            reader = await request.multipart()
            field = await reader.next()
            while field is not None and getattr(field, "name", "") != "file":
                field = await reader.next()
        except Exception:
            return web.json_response({"ok": False, "error": "Malformed multipart body"}, status=400)
        if field is None or not getattr(field, "filename", None):
            return web.json_response({"ok": False, "error": "Missing 'file' field"}, status=400)

        safe_name = self._sanitize_upload_name(field.filename)
        up_dir = self._uploads_dir()
        up_dir.mkdir(parents=True, exist_ok=True)
        stored = f"{UPLOAD_PREFIX}{int(time.time())}_{secrets.token_hex(3)}_{safe_name}"
        dest = up_dir / stored

        total = 0
        try:
            with dest.open("wb") as fh:
                while True:
                    chunk = await field.read_chunk(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_UPLOAD_BYTES:
                        raise ValueError("too large")
                    fh.write(chunk)
        except ValueError:
            dest.unlink(missing_ok=True)
            return web.json_response(
                {"ok": False, "error": f"File exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit"},
                status=413,
            )
        except Exception as exc:
            dest.unlink(missing_ok=True)
            logger.warning("Web UI upload failed: %s", exc)
            return web.json_response({"ok": False, "error": "Upload failed"}, status=500)

        if total == 0:
            dest.unlink(missing_ok=True)
            return web.json_response({"ok": False, "error": "Empty file"}, status=400)

        _chmod_0600(dest)
        meta = self._upload_metadata(dest)
        meta["ok"] = True
        return web.json_response(meta)

    async def _handle_upload_file(self, request: web.Request) -> web.StreamResponse:
        """Serve a previously uploaded composer file (only web_* uploads, never Telegram documents)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        path = self._resolve_upload(request.match_info.get("filename", ""))
        if path is None:
            return web.Response(status=404, text="Upload not found")
        meta = self._upload_metadata(path)
        headers = {
            "Content-Type": meta["mime_type"],
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox",
            "Cache-Control": "private, max-age=3600",
        }
        if not meta["is_image"]:
            safe = meta["filename"].replace('"', "")
            headers["Content-Disposition"] = f'attachment; filename="{safe}"'
        return web.FileResponse(path, headers=headers)

    async def _handle_chat_steer(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        inst = str((body or {}).get("instruction") or "").strip()
        req_proj = str((body or {}).get("project") or "").strip()
        if not inst:
            return web.json_response({"ok": False, "error": "Instruction cannot be empty"}, status=400)
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session"}, status=400)
        ok = await self.bot.core.steer_turn(chat_id, inst, project=req_proj, source="web")
        if ok:
            return web.json_response({"ok": True})
        return web.json_response({"ok": False, "error": "No active running turn to steer"}, status=409)

    async def _handle_chat_stop(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        req_proj = ""
        try:
            body = await request.json()
            if isinstance(body, dict):
                req_proj = str(body.get("project") or "").strip()
        except Exception:
            pass
        chat_id = self._default_chat_id()
        if chat_id:
            await self.bot.core.stop_turn(chat_id, project=req_proj, source="web")
        return web.json_response({"ok": True})

    async def _handle_reports_list(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        art_dir = self._artifacts_dir()
        reports: List[Dict[str, Any]] = []
        if art_dir.is_dir():
            for p in art_dir.iterdir():
                if p.is_file() and p.suffix.lower() in (".html", ".htm"):
                    st = p.stat()
                    reports.append({
                        "filename": p.name,
                        "size": st.st_size,
                        "mtime": st.st_mtime,
                        "url": f"/reports/{quote(p.name, safe='')}",
                    })
            reports.sort(key=lambda r: r["mtime"], reverse=True)
        return web.json_response({"ok": True, "reports": reports[:50]})

    async def _handle_report_file(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        raw_name = request.match_info["filename"]
        if "/" in raw_name or "\\" in raw_name or ".." in raw_name or not raw_name:
            return web.Response(status=400, text="Invalid filename")
        art_dir = self._artifacts_dir().resolve()
        try:
            target = (art_dir / raw_name).resolve()
            target.relative_to(art_dir)
        except (OSError, ValueError):
            return web.Response(status=403, text="Forbidden")
        if not target.is_file():
            return web.Response(status=404, text="Report not found")
        if request.query.get("download", "").strip() in ("1", "true", "yes"):
            safe_name = target.name.replace('"', "")
            return web.FileResponse(
                target,
                headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
            )
        raw_html = target.read_text(encoding="utf-8", errors="replace")
        dl_url = f"/reports/{quote(target.name, safe='')}?download=1"
        resp = web.Response(
            text=self._inject_preview_close_button(
                raw_html,
                fallback_url="/#/reports",
                download_url=dl_url,
                download_filename=target.name,
            ),
            content_type="text/html",
            charset="utf-8",
        )
        q_tok = request.query.get("token", "").strip()
        if self.auth_enabled and q_tok and self._is_token_valid(q_tok):
            resp.set_cookie(
                AUTH_COOKIE_NAME,
                self.auth_token,
                httponly=True,
                samesite="Lax",
                path="/",
                max_age=2592000,
            )
        return resp

    async def _handle_logs(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        def _tail(path_str: str, n: int = 30) -> List[str]:
            p = Path(path_str)
            if not p.is_file():
                return []
            try:
                lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
                return lines[-n:]
            except OSError:
                return []

        err_lines = _tail(getattr(self.bot.config, "error_log_file", "runtime/errors.log"), 30)
        trace_lines = _tail(getattr(self.bot.config, "traces_file", "runtime/traces.jsonl"), 25)
        return web.json_response({"ok": True, "errors": err_lines, "traces": trace_lines})

    async def _handle_set_telegram_sync(self, request: web.Request) -> web.Response:
        """Update Web-to-Telegram sync mode / Privacy Mode from Web UI."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)

        if "mode" in body and body["mode"] is not None:
            target_mode = str(body.get("mode") or "").strip().lower()
        elif "privacy_mode" in body:
            if bool(body.get("privacy_mode")):
                target_mode = "link_only"
            else:
                cfg_default = str(
                    getattr(self.bot.config, "telegram_sync_web_turns", "summary") or "summary"
                ).strip().lower()
                target_mode = cfg_default if cfg_default not in ("link_only", "") else "summary"
        else:
            return web.json_response(
                {"ok": False, "error": "Provide 'mode' or 'privacy_mode'"},
                status=400,
            )

        req_proj = str(body.get("project") or "").strip() or None
        try:
            mode = self.bot.core.set_telegram_sync_mode(target_mode, project=req_proj, source="web")
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)

        return web.json_response({
            "ok": True,
            "project": req_proj or "",
            "telegram_sync_override": self.bot.core.get_telegram_sync_override(req_proj) if req_proj else "",
            "telegram_sync_mode": mode,
            "privacy_mode": mode == "link_only",
        })

    async def _handle_models(self, request: web.Request) -> web.Response:
        """List available agy models via CLI discovery (with cache & optional ?refresh=1)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        force = request.query.get("refresh", "").strip() in ("1", "true", "yes")
        agy_bin = None
        if hasattr(self.bot.config, "get_resolved_agy_bin"):
            agy_bin = self.bot.config.get_resolved_agy_bin()
        models = await fetch_agy_models(agy_bin=agy_bin, force_refresh=force)
        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        return web.json_response({
            "ok": True,
            "current_model": (session.model if session else None) or getattr(self.bot.config, "default_model", "") or "default",
            "models": models,
        })

    async def _handle_set_session(self, request: web.Request) -> web.Response:
        """Silently update shared SessionManager controls (model, effort, permission_preset, busy_mode)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session available"}, status=400)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)

        try:
            req_project = body.get("project")
            if "model" in body:
                self.bot.core.set_model(chat_id, body.get("model"), project=req_project, source="web")
            if "effort" in body:
                self.bot.core.set_effort(chat_id, body.get("effort"), project=req_project, source="web")
            if "permission_preset" in body and body.get("permission_preset") is not None:
                self.bot.core.set_permission_preset(
                    chat_id,
                    str(body.get("permission_preset")),
                    project=req_project,
                    source="web",
                )
            if "busy_mode" in body and body.get("busy_mode") is not None:
                self.bot.core.set_busy_mode(chat_id, str(body.get("busy_mode")), source="web")
            cp = getattr(self.bot, "control_plane", None)
            if cp is not None:
                if "tts_voice_zh" in body:
                    v_zh = str(body.get("tts_voice_zh") or "").strip()
                    valid_zh = {o["id"] for o in VOICE_OPTIONS_ZH}
                    if v_zh and v_zh not in valid_zh:
                        raise ValueError(f"Unsupported Chinese TTS voice: {v_zh}")
                    cp.set_setting("tts_voice_zh", v_zh)
                if "tts_voice_en" in body:
                    v_en = str(body.get("tts_voice_en") or "").strip()
                    valid_en = {o["id"] for o in VOICE_OPTIONS_EN}
                    if v_en and v_en not in valid_en:
                        raise ValueError(f"Unsupported English TTS voice: {v_en}")
                    cp.set_setting("tts_voice_en", v_en)
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)

        cp = getattr(self.bot, "control_plane", None)
        return web.json_response({
            "ok": True,
            "usage": self.bot.core.get_session_usage(chat_id),
            "tts_voice_zh": (cp.get_setting("tts_voice_zh", "") if cp else "") or DEFAULT_VOICE_ZH,
            "tts_voice_en": (cp.get_setting("tts_voice_en", "") if cp else "") or DEFAULT_VOICE_EN,
        })

    def _registered_project_paths(self) -> List[str]:
        """Collect all known registered project directory paths."""
        paths: List[str] = []
        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        if session:
            for meta in (session.projects or {}).values():
                p = (meta or {}).get("path")
                if p:
                    paths.append(str(p))
        cp = getattr(self.bot, "control_plane", None)
        if cp is not None:
            for proj in cp.list_projects():
                p = (proj or {}).get("path")
                if p:
                    paths.append(str(p))
        return paths

    def _get_project_roots_state(self) -> Tuple[List[str], str]:
        """Load normalized project root presets and active default root from ControlPlaneDB."""
        candidates: List[str] = []
        work_dir = getattr(self.bot.config, "agy_working_dir", "") or os.getcwd()
        try:
            work_parent = Path(work_dir).expanduser().resolve().parent
            candidates.append(str(work_parent))
        except Exception:
            pass
        candidates.append(str(Path.home()))

        cp = getattr(self.bot, "control_plane", None)
        raw_roots: List[str] = []
        default_root = ""
        if cp is not None:
            raw_json = cp.get_setting("project_roots", "")
            if raw_json:
                try:
                    parsed = json.loads(raw_json)
                    if isinstance(parsed, list):
                        raw_roots = [str(item) for item in parsed if item]
                except Exception:
                    raw_roots = []
            default_root = (cp.get_setting("default_project_root", "") or "").strip()

        roots = normalize_root_list(raw_roots, default_candidates=candidates)
        if default_root:
            try:
                resolved_def = str(Path(default_root).expanduser().resolve())
                if Path(resolved_def).is_dir():
                    if resolved_def not in roots:
                        roots.insert(0, resolved_def)
                    default_root = resolved_def
                else:
                    default_root = ""
            except Exception:
                default_root = ""
        if not default_root:
            default_root = roots[0] if roots else str(Path.home())
        return roots, default_root

    def _save_project_roots_state(self, roots: List[str], default_root: str) -> None:
        """Persist project root presets and default root in ControlPlaneDB."""
        cp = getattr(self.bot, "control_plane", None)
        if cp is None:
            return
        cp.set_setting("project_roots", json.dumps(roots))
        cp.set_setting("default_project_root", default_root)

    def _get_bots_root_dir(self) -> str:
        """Resolve the managed root directory for autonomous bots."""
        cp = getattr(self.bot, "control_plane", None)
        stored = (cp.get_setting("bots_root_dir", "") if cp is not None else "").strip()
        if stored:
            return str(Path(stored).expanduser().resolve())
        cfg_val = str(getattr(self.bot.config, "bots_root_dir", "") or "").strip()
        if cfg_val:
            return str(Path(cfg_val).expanduser().resolve())
        return str((Path.home() / "agy-bots").resolve())

    async def _handle_get_bots_root(self, request: web.Request) -> web.Response:
        """Return the configured root directory where new bots are created."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        return web.json_response({"ok": True, "bots_root": self._get_bots_root_dir()})

    async def _handle_set_bots_root(self, request: web.Request) -> web.Response:
        """Persist a custom root directory for autonomous bots."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        raw_path = str((body or {}).get("bots_root") or "").strip()
        if not raw_path:
            return web.json_response({"ok": False, "error": "bots_root cannot be empty"}, status=400)
        resolved = str(Path(raw_path).expanduser().resolve())
        self.bot.control_plane.set_setting("bots_root_dir", resolved)
        return web.json_response({"ok": True, "bots_root": resolved})

    async def _handle_get_project_roots(self, request: web.Request) -> web.Response:
        """Return saved workspace root presets and the active default root."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        roots, default_root = self._get_project_roots_state()
        return web.json_response({"ok": True, "roots": roots, "default_root": default_root})

    async def _handle_set_project_roots(self, request: web.Request) -> web.Response:
        """Add, remove, or select a workspace root preset."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)

        action = str(body.get("action") or "select").strip().lower()
        raw_path = str(body.get("path") or "").strip()
        if not raw_path:
            return web.json_response({"ok": False, "error": "Root directory path cannot be empty"}, status=400)

        try:
            resolved = Path(raw_path).expanduser().resolve()
        except Exception as exc:
            return web.json_response({"ok": False, "error": f"Invalid path: {exc}"}, status=400)

        roots, default_root = self._get_project_roots_state()
        target = str(resolved)

        if action == "remove":
            if len(roots) <= 1 and target in roots:
                return web.json_response({"ok": False, "error": "Cannot remove the last workspace root"}, status=400)
            roots = [r for r in roots if r != target]
            if not roots:
                roots = normalize_root_list([], default_candidates=[str(Path.home())])
            if default_root == target or default_root not in roots:
                default_root = roots[0]
        elif action in {"add", "select"}:
            if not resolved.is_dir():
                return web.json_response({"ok": False, "error": f"Directory does not exist: {resolved}"}, status=400)
            if target not in roots:
                roots.append(target)
            if action == "select" or body.get("make_default", True):
                default_root = target
        else:
            return web.json_response({"ok": False, "error": f"Unsupported action: {action}"}, status=400)

        self._save_project_roots_state(roots, default_root)
        return web.json_response({"ok": True, "roots": roots, "default_root": default_root})

    async def _handle_fs_dirs(self, request: web.Request) -> web.Response:
        """Browse subdirectories or search folder names in root/global scope."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        roots, default_root = self._get_project_roots_state()
        raw_path = (request.query.get("path") or "").strip() or default_root
        query = (request.query.get("q") or "").strip()
        scope = (request.query.get("scope") or "").strip().lower()
        registered = self._registered_project_paths()

        if scope == "global":
            if not query:
                return web.json_response({"ok": False, "error": "Search query is required for global search"}, status=400)
            res = await asyncio.to_thread(
                search_directories_global,
                query,
                registered_paths=registered,
                limit=60,
                fallback_root=default_root,
            )
        elif scope == "root" and query:
            res = await asyncio.to_thread(
                search_directories_in_root,
                raw_path,
                query,
                registered_paths=registered,
                max_depth=3,
                limit=80,
            )
        else:
            res = await asyncio.to_thread(
                list_directories,
                raw_path,
                registered_paths=registered,
                query=query,
                limit=200,
            )

        status = 200 if res.get("ok") else 400
        return web.json_response(res, status=status)

    async def _handle_chat_reset(self, request: web.Request) -> web.Response:
        """Reset conversation_id and usage stats for the target (or active) project cleanly."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session"}, status=400)
        proj = ""
        try:
            body = await request.json()
            if isinstance(body, dict):
                proj = str(body.get("project") or "").strip()
        except Exception:
            proj = ""
        ok, err = await self.bot.core.reset_conversation(chat_id, source="web", project=proj or None)
        if not ok:
            status = 409 if "running" in err else 400
            return web.json_response({"ok": False, "error": err}, status=status)
        return web.json_response({
            "ok": True,
            "project": proj or None,
            "usage": self.bot.core.get_session_usage(chat_id),
        })

    async def _handle_project_create(self, request: web.Request) -> web.Response:
        """Create and register a new project backed by an existing directory."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session"}, status=400)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)
        name = str(body.get("name") or "").strip()
        path = str(body.get("path") or "").strip()
        init_rule = bool(body.get("init_rule", False))
        create_dir = bool(body.get("create_dir", False))
        project_type = str(body.get("project_type") or "project").strip().lower()
        perm_preset = str(body.get("permission_preset") or "").strip().lower()
        try:
            proj, err = self.bot.core.create_project(
                chat_id,
                name,
                path,
                init_rule=init_rule,
                create_dir=create_dir,
                project_type=project_type,
                source="web",
            )
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        if proj is None:
            return web.json_response({"ok": False, "error": err}, status=400)
        if perm_preset:
            try:
                self.bot.core.set_permission_preset(
                    chat_id,
                    perm_preset,
                    project=proj["name"],
                    source="web",
                )
            except ValueError:
                pass
        return web.json_response({"ok": True, "project": proj})

    async def _handle_project_delete(self, request: web.Request) -> web.Response:
        """Delete a registered project from SessionManager and ControlPlaneDB."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session"}, status=400)
        pname = request.match_info["name"].strip()
        ok, err = await self.bot.core.delete_project(chat_id, pname, source="web")
        if not ok:
            status = 409 if "running" in err else 404
            return web.json_response({"ok": False, "error": err}, status=status)
        return web.json_response({"ok": True, "deleted": pname})

    async def _handle_project_rename(self, request: web.Request) -> web.Response:
        """Rename a registered project/bot and optionally its workspace folder."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session"}, status=400)
        pname = request.match_info["name"].strip()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)
        new_name = str(body.get("new_name") or "").strip() or pname
        rename_dir = bool(body.get("rename_dir", False))
        new_dir_name = str(body.get("new_dir_name") or "").strip() or None
        updated, err = await self.bot.core.rename_project(
            chat_id,
            pname,
            new_name,
            rename_dir=rename_dir,
            new_dir_name=new_dir_name,
            source="web",
        )
        if updated is None:
            status = 409 if ("running" in err or "exists" in err) else 400
            return web.json_response({"ok": False, "error": err}, status=status)
        return web.json_response({"ok": True, "old_name": pname, "project": updated})

    @staticmethod
    def _is_sensitive_env_file(name: str) -> bool:
        low = (name or "").lower()
        if low == ".env.example":
            return False
        return low == ".env" or low.startswith(".env.")

    def _resolve_workspace_path(
        self,
        project: str,
        rel_path: str,
    ) -> Tuple[Optional[Path], Optional[Path], str]:
        """Resolve a relative path safely inside a project's workspace root."""
        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        pname = (project or "").strip() or (session.active_project if session else "") or "default"

        root_str: Optional[str] = None
        if session and pname in session.projects:
            root_str = session.projects[pname].get("path")
        if not root_str and hasattr(self.bot, "control_plane"):
            cp = self.bot.control_plane.get_project(pname)
            if cp:
                root_str = cp.get("path")
        if not root_str:
            root_str = getattr(self.bot.config, "agy_working_dir", "") or os.getcwd()

        try:
            proj_root = Path(root_str).expanduser().resolve()
        except OSError as exc:
            return None, None, f"Invalid project directory: {exc}"
        if not proj_root.is_dir():
            return None, None, f"Project directory does not exist: {proj_root}"

        raw_rel = (rel_path or "").strip()
        if raw_rel.startswith("/") or "\\" in raw_rel or ".." in Path(raw_rel).parts:
            return None, None, "Invalid relative path"

        try:
            target = (proj_root / raw_rel).resolve() if raw_rel else proj_root
            target.relative_to(proj_root)
        except (OSError, ValueError):
            return None, None, "Path escapes project workspace"

        if self._is_sensitive_env_file(target.name):
            return None, None, "Access to .env files is restricted"
        return proj_root, target, ""

    async def _handle_files_list(self, request: web.Request) -> web.Response:
        """List files and subdirectories within a managed project workspace."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        proj = request.query.get("project", "").strip()
        rel = request.query.get("path", "").strip()
        proj_root, target, err = self._resolve_workspace_path(proj, rel)
        if proj_root is None or target is None:
            status = 403 if "restricted" in err or "escapes" in err else 400
            return web.json_response({"ok": False, "error": err}, status=status)
        if not target.is_dir():
            return web.json_response({"ok": False, "error": "Directory not found"}, status=404)

        ignored = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", "venv"}
        entries: List[Dict[str, Any]] = []
        try:
            children = list(target.iterdir())
        except OSError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=403)

        children.sort(key=lambda p: (not p.is_dir(), p.name.lower()))
        for child in children[:300]:
            if child.name in ignored or self._is_sensitive_env_file(child.name):
                continue
            try:
                st = child.stat()
                is_dir = child.is_dir()
                rel_item = child.resolve().relative_to(proj_root).as_posix()
                entries.append({
                    "name": child.name,
                    "rel_path": rel_item,
                    "is_dir": is_dir,
                    "size": 0 if is_dir else st.st_size,
                    "size_human": "" if is_dir else format_file_size(st.st_size),
                    "mtime": st.st_mtime,
                    "icon": "📁" if is_dir else get_file_icon(child.name),
                    "media_kind": "dir" if is_dir else classify_media_kind(child),
                })
            except OSError:
                continue

        rel_cur = target.relative_to(proj_root).as_posix()
        if rel_cur == ".":
            rel_cur = ""
        parent_rel = Path(rel_cur).parent.as_posix() if rel_cur else ""
        if parent_rel == ".":
            parent_rel = ""

        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        eff_proj = proj or (session.active_project if session else "") or proj_root.name
        return web.json_response({
            "ok": True,
            "project": eff_proj,
            "path": rel_cur,
            "parent": parent_rel,
            "entries": entries,
        })

    @staticmethod
    def _inject_preview_close_button(
        html_doc: str,
        fallback_url: str = "/",
        download_url: str = "",
        download_filename: str = "",
    ) -> str:
        """Inject a non-overlapping fixed top-right Download + Close toolbar into preview HTML pages."""
        if "agy-preview-close-btn" in html_doc:
            return html_doc
        safe_url = fallback_url.replace('"', "&quot;").replace("'", "&#39;")
        pill_style = (
            "display:inline-flex;align-items:center;gap:4px;padding:6px 12px;border-radius:999px;"
            "border:1px solid rgba(148,163,184,0.45);background:rgba(15,23,42,0.82);color:#f8fafc;"
            "font:600 13px/1 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;cursor:pointer;"
            "box-shadow:0 4px 12px rgba(0,0,0,0.28);backdrop-filter:blur(6px);text-decoration:none;white-space:nowrap;"
        )
        dl_html = ""
        if download_url:
            safe_dl = download_url.replace('"', "&quot;").replace("'", "&#39;")
            safe_fn = download_filename.replace('"', "").replace("'", "")
            dl_attr = f' download="{safe_fn}"' if safe_fn else " download"
            dl_html = (
                f'<a id="agy-preview-download-btn" href="{safe_dl}"{dl_attr} '
                f'aria-label="Download file" style="{pill_style}">⬇ Download</a>'
            )
        snippet = (
            '<div id="agy-preview-controls" '
            'style="position:fixed;top:calc(10px + env(safe-area-inset-top,0px));right:12px;z-index:99999;'
            'display:inline-flex;align-items:center;gap:6px;max-width:calc(100vw - 24px);">'
            f'{dl_html}'
            f'<button id="agy-preview-close-btn" type="button" aria-label="Close preview" style="{pill_style}" '
            f'onclick="window.close();setTimeout(function(){{if(history.length>1){{history.back();}}else{{location.href=\'{safe_url}\';}}}},80);">'
            '✕ Close</button>'
            '</div>'
        )
        lower = html_doc.lower()
        idx = lower.rfind("</body>")
        if idx != -1:
            return html_doc[:idx] + snippet + html_doc[idx:]
        return html_doc + snippet

    async def _handle_files_view(self, request: web.Request) -> web.Response:
        """Render a workspace file into syntax-highlighted HTML or media preview card."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        proj = request.query.get("project", "").strip()
        rel = request.query.get("path", "").strip()
        if not rel:
            return web.Response(status=400, text="Missing path query parameter")
        proj_root, target, err = self._resolve_workspace_path(proj, rel)
        if proj_root is None or target is None:
            status = 403 if "restricted" in err or "escapes" in err else 400
            return web.Response(status=status, text=err)
        if not target.is_file():
            return web.Response(status=404, text="File not found")

        eff_proj = proj or proj_root.name
        rel_norm = target.relative_to(proj_root).as_posix()
        fallback_url = f"/#/workspace/{quote(eff_proj, safe='')}"
        download_url = f"/api/files/raw?project={quote(eff_proj, safe='')}&path={quote(rel_norm, safe='/')}&download=1"
        if target.suffix.lower() in (".html", ".htm"):
            raw_html = target.read_text(encoding="utf-8", errors="replace")
            return web.Response(
                text=self._inject_preview_close_button(
                    raw_html,
                    fallback_url=fallback_url,
                    download_url=download_url,
                    download_filename=target.name,
                ),
                content_type="text/html",
                charset="utf-8",
            )

        converted, html_doc, _ = render_file_to_html(target, project_name=eff_proj, rel_path=rel_norm)
        if not converted:
            raw_url = f"/api/files/raw?project={quote(eff_proj, safe='')}&path={quote(rel_norm, safe='/')}"
            html_doc = render_media_preview_html(
                target,
                rel_path=rel_norm,
                project_name=eff_proj,
                lan_url=raw_url,
            )
        return web.Response(
            text=self._inject_preview_close_button(
                html_doc,
                fallback_url=fallback_url,
                download_url=download_url,
                download_filename=target.name,
            ),
            content_type="text/html",
            charset="utf-8",
        )

    async def _handle_files_raw(self, request: web.Request) -> web.StreamResponse:
        """Serve raw workspace file content (inline or attachment via ?download=1)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        proj = request.query.get("project", "").strip()
        rel = request.query.get("path", "").strip()
        if not rel:
            return web.Response(status=400, text="Missing path query parameter")
        proj_root, target, err = self._resolve_workspace_path(proj, rel)
        if proj_root is None or target is None:
            status = 403 if "restricted" in err or "escapes" in err else 400
            return web.Response(status=status, text=err)
        if not target.is_file():
            return web.Response(status=404, text="File not found")

        headers: Dict[str, str] = {}
        if request.query.get("download", "").strip() in ("1", "true", "yes"):
            safe_name = target.name.replace('"', "")
            headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
        return web.FileResponse(target, headers=headers)

    async def _handle_voice_audio(self, request: web.Request) -> web.StreamResponse:
        """Synthesize (or serve cached) MP3 voice audio for a message on demand."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        raw_id = request.match_info.get("message_id", "").strip()
        try:
            msg_id = int(raw_id)
        except ValueError:
            return web.Response(status=400, text="Invalid message_id")

        msg = self.bot.control_plane.get_message(msg_id)
        if msg is None:
            return web.Response(status=404, text="Message not found")

        voice_meta = msg.get("voice") or {}
        v_text = str(voice_meta.get("text") or "").strip() if isinstance(voice_meta, dict) else ""
        v_lang = str(voice_meta.get("lang") or "").strip() if isinstance(voice_meta, dict) else ""
        if not v_text:
            raw_content = str(msg.get("content") or "")
            cleaned = re.sub(r"```[\s\S]*?```", " ", raw_content)
            cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
            cleaned = re.sub(r"[`*_#>|]+", " ", cleaned)
            v_text = re.sub(r"\s+", " ", cleaned).strip()[:1500]
        if not v_text:
            return web.Response(status=404, text="No speakable content for this message")
        if not v_lang:
            v_lang = "zh" if re.search(r"[\u4e00-\u9fff]", v_text) else "en"

        cp = getattr(self.bot, "control_plane", None)
        chosen_voice = resolve_voice_name(
            v_lang,
            cp.get_setting("tts_voice_zh", "") if cp else "",
            cp.get_setting("tts_voice_en", "") if cp else "",
        )
        v_slug = re.sub(r"[^A-Za-z0-9_-]", "", chosen_voice)[:24] or "default"
        cache_dir = self._voice_cache_dir()
        cache_dir.mkdir(parents=True, exist_ok=True)
        mp3_path = cache_dir / f"web_msg_{msg_id}_{v_slug}.mp3"

        if not mp3_path.is_file() or mp3_path.stat().st_size == 0:
            out = await synthesize_voice_mp3(
                v_text,
                lang=v_lang,
                output_path=mp3_path,
                voice=chosen_voice,
                voice_id=f"msg_{msg_id}_{v_slug}",
            )
            if out is None or not mp3_path.is_file():
                return web.Response(status=500, text="TTS synthesis unavailable")

        return web.FileResponse(
            mp3_path,
            headers={
                "Content-Type": "audio/mpeg",
                "Cache-Control": "private, max-age=3600",
            },
        )


    # ------------------------------------------------------------------
    # Skills & Artifacts panel
    # ------------------------------------------------------------------

    async def _handle_skills(self, request: web.Request) -> web.Response:
        """List Antigravity skills (built-in and plugin) with a short in-memory cache."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        force = request.query.get("refresh", "").strip() in ("1", "true", "yes")
        now = time.time()
        cached = self._skills_cache
        if cached is not None and not force and now - cached[0] < SKILLS_CACHE_TTL_SECONDS:
            skills = cached[1]
        else:
            agy_bin = self.bot.config.get_resolved_agy_bin()
            data = await _run_agy_readonly_cmd(agy_bin, "/skills")
            raw_list: List[Any] = []
            if isinstance(data, dict):
                raw_list = (((data.get("command") or {}).get("data") or {}).get("skills")) or []
            if not isinstance(raw_list, list):
                raw_list = []
            skills = []
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                name = str(item.get("name") or "").strip()
                if not name:
                    continue
                skills.append({
                    "name": name,
                    "description": str(item.get("description") or "").strip(),
                    "plugin": str(item.get("plugin") or "").strip(),
                })
            if skills or data is not None:
                self._skills_cache = (now, skills)
            elif cached is not None:
                skills = cached[1]

        return web.json_response({
            "ok": True,
            "skills": skills,
            "count": len(skills),
            "builtin_count": sum(1 for s in skills if not s["plugin"]),
            "plugin_count": len({s["plugin"] for s in skills if s["plugin"]}),
        })

    def _project_artifacts(self, project: str) -> Tuple[str, str, List[Dict[str, Any]]]:
        """Collect artifacts for a project's active conversation (brain dir + workspace)."""
        chat_id = self._default_chat_id()
        session = self.bot.session_manager.get_session(chat_id) if chat_id else None
        pname = (project or "").strip() or (session.active_project if session else "") or "default"

        proj_info: Dict[str, Any] = {}
        if session and pname in session.projects:
            proj_info = session.projects[pname] or {}
        conv_id = str(proj_info.get("conversation_id") or "")
        workspace = str(proj_info.get("path") or "")
        if not workspace and hasattr(self.bot, "control_plane"):
            cp = self.bot.control_plane.get_project(pname)
            if cp:
                workspace = str(cp.get("path") or "")
        if not workspace:
            workspace = getattr(self.bot.config, "agy_working_dir", "") or ""

        items = _collect_conversation_artifacts(conv_id or None, workspace or None)
        out: List[Dict[str, Any]] = []
        for item in items[:MAX_ARTIFACTS_LISTED]:
            path = Path(item["path"])
            key = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:20]
            out.append({**item, "path": path, "key": key})
        return pname, conv_id, out

    def _find_artifact(self, project: str, key: str) -> Optional[Dict[str, Any]]:
        """Resolve an opaque artifact key ONLY against the current collected list."""
        if not re.fullmatch(r"[0-9a-f]{20}", key or ""):
            return None
        _, _, items = self._project_artifacts(project)
        for item in items:
            if item["key"] == key and item["path"].is_file():
                return item
        return None

    async def _handle_artifacts_list(self, request: web.Request) -> web.Response:
        """List conversation artifacts (Antigravity brain dir + workspace runtime/artifacts)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        pname, conv_id, items = self._project_artifacts(request.query.get("project", ""))
        proj_q = quote(pname, safe="")
        artifacts = []
        for item in items:
            key = item["key"]
            artifacts.append({
                "key": key,
                "name": item["name"],
                "size": item["size"],
                "size_human": format_file_size(item["size"]),
                "mtime": item["mtime"],
                "source": item["source"],
                "icon": get_file_icon(item["name"]),
                "view_url": f"/api/artifacts/view/{key}?project={proj_q}",
                "download_url": f"/api/artifacts/raw/{key}?project={proj_q}&download=1",
            })
        return web.json_response({
            "ok": True,
            "project": pname,
            "has_conversation": bool(conv_id),
            "artifacts": artifacts,
        })

    async def _handle_artifact_view(self, request: web.Request) -> web.Response:
        """Render an artifact into a mobile HTML view (syntax highlighting / media preview)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        proj = request.query.get("project", "").strip()
        item = self._find_artifact(proj, request.match_info.get("key", ""))
        if item is None:
            return web.Response(status=404, text="Artifact not found")
        target: Path = item["path"]

        eff_proj = proj or "artifacts"
        fallback_url = "/#/skills"
        download_url = f"/api/artifacts/raw/{item['key']}?project={quote(proj, safe='')}&download=1"
        if target.suffix.lower() in (".html", ".htm"):
            raw_html = target.read_text(encoding="utf-8", errors="replace")
            return web.Response(
                text=self._inject_preview_close_button(
                    raw_html,
                    fallback_url=fallback_url,
                    download_url=download_url,
                    download_filename=target.name,
                ),
                content_type="text/html",
                charset="utf-8",
                headers={"Content-Security-Policy": "sandbox allow-scripts allow-popups allow-downloads"},
            )

        converted, html_doc, _ = render_file_to_html(target, project_name=eff_proj, rel_path=target.name)
        if not converted:
            raw_url = f"/api/artifacts/raw/{item['key']}?project={quote(proj, safe='')}"
            html_doc = render_media_preview_html(
                target,
                rel_path=target.name,
                project_name=eff_proj,
                lan_url=raw_url,
            )
        return web.Response(
            text=self._inject_preview_close_button(
                html_doc,
                fallback_url=fallback_url,
                download_url=download_url,
                download_filename=target.name,
            ),
            content_type="text/html",
            charset="utf-8",
        )

    async def _handle_artifact_raw(self, request: web.Request) -> web.StreamResponse:
        """Serve raw artifact bytes (inline or attachment via ?download=1)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        item = self._find_artifact(request.query.get("project", "").strip(), request.match_info.get("key", ""))
        if item is None:
            return web.Response(status=404, text="Artifact not found")
        target: Path = item["path"]

        headers: Dict[str, str] = {
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox",
        }
        if request.query.get("download", "").strip() in ("1", "true", "yes"):
            safe_name = target.name.replace('"', "")
            headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
        return web.FileResponse(target, headers=headers)

    # ------------------------------------------------------------------
    # Usage & quota page
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_quota(usage_data: Any, credits_data: Any) -> Dict[str, Any]:
        """Normalize `agy /usage` and `/credits` JSON into used/remaining quota buckets."""
        groups: List[Dict[str, Any]] = []
        if isinstance(usage_data, dict):
            block = (usage_data.get("command") or {}).get("data") or {}
            for group in block.get("groups") or []:
                if not isinstance(group, dict):
                    continue
                buckets = []
                for b in group.get("buckets") or []:
                    if not isinstance(b, dict):
                        continue
                    try:
                        rem = float(b.get("remaining_fraction", 1.0))
                    except (TypeError, ValueError):
                        rem = 1.0
                    rem = max(0.0, min(1.0, rem))
                    buckets.append({
                        "name": str(b.get("name") or "Limit"),
                        "remaining_pct": round(rem * 100, 1),
                        "used_pct": round((1.0 - rem) * 100, 1),
                        "reset": format_local_reset_time(str(b.get("reset_time") or "")),
                    })
                groups.append({"name": str(group.get("name") or "Models"), "buckets": buckets})

        credits: Optional[Any] = None
        if isinstance(credits_data, dict):
            c_block = (credits_data.get("command") or {}).get("data") or {}
            if "remaining_credits" in c_block:
                credits = c_block.get("remaining_credits")
        return {
            "groups": groups,
            "credits": credits,
            "available": bool(groups) or credits is not None,
        }

    @staticmethod
    def _pick_model_quota_summary(quota: Dict[str, Any], model: Optional[str] = None) -> Dict[str, Any]:
        """Extract 5h and 5d/weekly remaining percentages for the active model group."""
        groups = quota.get("groups") or []
        if not groups:
            return {}
        m_low = (model or "").strip().lower()
        chosen = groups[0]
        if any(k in m_low for k in ("claude", "gpt", "o1", "o3", "o4")):
            for g in groups:
                g_low = str(g.get("name") or "").lower()
                if "claude" in g_low or "gpt" in g_low:
                    chosen = g
                    break
        elif "gemini" in m_low:
            for g in groups:
                if "gemini" in str(g.get("name") or "").lower():
                    chosen = g
                    break

        out: Dict[str, Any] = {}
        for b in chosen.get("buckets") or []:
            b_low = str(b.get("name") or "").lower()
            rem = b.get("remaining_pct")
            if rem is None:
                continue
            if any(k in b_low for k in ("five", "5h", "5-hour", "hour")):
                out["quota_5h"] = rem
            elif any(k in b_low for k in ("week", "5d", "5-day", "day")):
                out["quota_5d"] = rem
        return out

    async def get_model_quota_summary(self, model: Optional[str] = None) -> Dict[str, Any]:
        """Return cached (or freshly queried) 5h and 5d quota percentages for a model."""
        now = time.time()
        cached = self._quota_cache
        if cached is not None and now - cached[0] < QUOTA_CACHE_TTL_SECONDS:
            quota = cached[1]
        else:
            agy_bin = self.bot.config.get_resolved_agy_bin()
            usage_data = await _run_agy_readonly_cmd(agy_bin, "/usage")
            quota = self._parse_quota(usage_data, None)
            if quota["available"]:
                self._quota_cache = (now, quota)
            elif cached is not None:
                quota = cached[1]
        return self._pick_model_quota_summary(quota, model=model)

    async def _handle_usage(self, request: web.Request) -> web.Response:
        """Quota (used/remaining), AI credits, and active-session usage for the Usage page."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied

        force = request.query.get("refresh", "").strip() in ("1", "true", "yes")
        now = time.time()
        cached = self._quota_cache
        if cached is not None and not force and now - cached[0] < QUOTA_CACHE_TTL_SECONDS:
            quota = cached[1]
        else:
            agy_bin = self.bot.config.get_resolved_agy_bin()
            usage_data, credits_data = await asyncio.gather(
                _run_agy_readonly_cmd(agy_bin, "/usage"),
                _run_agy_readonly_cmd(agy_bin, "/credits"),
            )
            quota = self._parse_quota(usage_data, credits_data)
            if quota["available"]:
                self._quota_cache = (now, quota)
            elif cached is not None:
                quota = cached[1]

        session: Dict[str, Any] = {}
        chat_id = self._default_chat_id()
        if chat_id:
            u = self.bot.core.get_session_usage(chat_id)
            session = {
                "project": u.get("active_project"),
                "turns": u.get("turns", 0),
                "tokens": format_tokens(int(u.get("tokens") or 0)),
                "thinking_tokens": format_tokens(int(u.get("thinking_tokens") or 0)),
                "duration": format_duration(float(u.get("duration_seconds") or 0.0)),
                "all_turns": u.get("all_projects_turns", 0),
                "all_tokens": format_tokens(int(u.get("all_projects_tokens") or 0)),
            }
        qf = getattr(self.bot, "quota_fallback", None)
        gemini_fallback = qf.get_public_status() if qf is not None else {}
        return web.json_response({"ok": True, "quota": quota, "session": session, "gemini_fallback": gemini_fallback})

    async def _handle_get_gemini_fallback(self, request: web.Request) -> web.Response:
        """Return Gemini API Key fallback settings & usage stats (key masked)."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        qf = getattr(self.bot, "quota_fallback", None)
        if qf is None:
            return web.json_response({"ok": False, "error": "quota_fallback not initialized"}, status=500)
        from gateway.ui_keyboards import fetch_agy_gemini_fallback_models

        force_refresh = str(request.query.get("refresh") or "").strip().lower() in ("1", "true", "yes")
        agy_bin = str(getattr(getattr(self.bot, "config", None), "agy_bin", "") or "") or None
        available_models, model_groups = await fetch_agy_gemini_fallback_models(
            agy_bin=agy_bin,
            force_refresh=force_refresh,
        )
        return web.json_response({
            "ok": True,
            "status": qf.get_public_status(),
            "available_models": available_models,
            "model_groups": model_groups,
        })

    async def _handle_set_gemini_fallback(self, request: web.Request) -> web.Response:
        """Update Gemini API Key fallback settings or trigger quota check / stats reset."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        qf = getattr(self.bot, "quota_fallback", None)
        if qf is None:
            return web.json_response({"ok": False, "error": "quota_fallback not initialized"}, status=500)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "invalid json"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "invalid body"}, status=400)

        if "api_key" in body:
            raw_key = str(body.get("api_key") or "").strip()
            if raw_key:
                qf.set_api_key(raw_key)
        if "enabled" in body:
            qf.set_enabled(bool(body.get("enabled")))
        if "force_api_key" in body:
            qf.set_force_api_key(bool(body.get("force_api_key")))
        if "fallback_model" in body:
            m_val = str(body.get("fallback_model") or "").strip()
            if m_val:
                qf.set_fallback_model(m_val)

        action = str(body.get("action") or "").strip().lower()
        if action == "reset_usage":
            qf.reset_api_usage()
        elif action == "switch_back":
            qf.deactivate_fallback()
        elif action == "check_quota":
            core = getattr(self.bot, "core", None)
            if core is not None:
                await qf.check_and_sync_quota(core._fetch_agy_usage_json)

        from gateway.ui_keyboards import fetch_agy_gemini_fallback_models

        agy_bin = str(getattr(getattr(self.bot, "config", None), "agy_bin", "") or "") or None
        available_models, model_groups = await fetch_agy_gemini_fallback_models(agy_bin=agy_bin)
        return web.json_response({
            "ok": True,
            "status": qf.get_public_status(),
            "available_models": available_models,
            "model_groups": model_groups,
        })

    async def _handle_get_maintenance(self, request: web.Request) -> web.Response:
        """Return storage maintenance settings and live usage across agy/DB/runtime caches."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        mgr = getattr(self.bot, "maintenance", None)
        if mgr is None:
            return web.json_response({"ok": False, "error": "maintenance not initialized"}, status=500)
        status = await mgr.get_status()
        return web.json_response({"ok": True, **status})

    async def _handle_set_maintenance(self, request: web.Request) -> web.Response:
        """Save maintenance settings, or preview/execute a cleanup pass."""
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        mgr = getattr(self.bot, "maintenance", None)
        if mgr is None:
            return web.json_response({"ok": False, "error": "maintenance not initialized"}, status=500)
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "invalid json"}, status=400)
        if not isinstance(body, dict):
            return web.json_response({"ok": False, "error": "invalid body"}, status=400)

        try:
            if any(k in body for k in ("enabled", "agy_compact_max_mb", "db_messages_max_per_project", "runtime_cache_max_mb", "agy_compact_idle_seconds")):
                mgr.update_settings(body)
        except ValueError as exc:
            return web.json_response({"ok": False, "error": str(exc)}, status=400)

        action = str(body.get("action") or "").strip().lower()
        result: Optional[Dict[str, Any]] = None
        if action == "preview":
            result = await mgr.run_once(dry_run=True)
        elif action == "run":
            result = await mgr.run_once(dry_run=False)

        status = await mgr.get_status()
        return web.json_response({"ok": True, "result": result, **status})
