"""gateway/web_ui.py — Optional Parallel Mobile Web UI Server (aiohttp).

Runs alongside the Telegram bot sharing ControlPlaneDB, TaskScheduler, SessionManager,
AgyBridge, and runtime/artifacts/. Disabled by default (WEB_UI_ENABLED=false).
"""

from __future__ import annotations

import asyncio
import hmac
import html as std_html
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from aiohttp import web

from gateway.agy_bridge import AgyBridge
from gateway.config import COMPACT_TURN_REMINDER
from gateway.control_plane import install_project_bus_rule
from gateway.lan_media import _normalize_public_host, detect_lan_ip, detect_tailscale_ip
from gateway.message_formatter import (
    extract_agy_action_blocks,
    extract_agy_file_blocks,
    extract_agy_voice_block,
    format_tool_summary,
)
from gateway.web_ui_template import render_web_ui_spa

logger = logging.getLogger(__name__)

MAX_CHAT_HISTORY_PER_PROJECT = 40
AUTH_COOKIE_NAME = "agy_web_token"


def _chmod_0600(path: Path) -> None:
    try:
        if path.exists():
            os.chmod(path, 0o600)
    except OSError:
        pass


_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _html_to_plain(text: str) -> str:
    """Strip Telegram HTML formatting tags and unescape entities for plain SSE summaries."""
    stripped = _HTML_TAG_RE.sub("", text or "")
    return std_html.unescape(stripped).strip()


class WebUIServer:
    """Async aiohttp HTTP/SSE server for the parallel mobile Web Cockpit."""

    def __init__(
        self,
        bot: Any,
        bind_host: str = "0.0.0.0",
        port: int = 8765,
        public_host: str = "",
        token: str = "",
        token_file: str | Path = "runtime/web_ui_token.txt",
        history_file: Optional[str | Path] = None,
    ) -> None:
        self.bot = bot
        self.bind_host = (bind_host or "0.0.0.0").strip()
        self.port = max(0, int(port))
        self.public_host = _normalize_public_host(public_host)
        self.token_file = Path(token_file).expanduser()
        if history_file is not None:
            self.history_file = Path(history_file).expanduser()
        else:
            self.history_file = self.token_file.parent / "web_chat_history.json"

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

        self._chat_history: Dict[str, List[Dict[str, Any]]] = {}
        self._load_history()

        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self.is_running = False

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

    def _load_history(self) -> None:
        if not self.history_file.is_file():
            self._chat_history = {}
            return
        try:
            raw = json.loads(self.history_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._chat_history = {
                    str(k): [m for m in v if isinstance(m, dict)][-MAX_CHAT_HISTORY_PER_PROJECT:]
                    for k, v in raw.items()
                    if isinstance(v, list)
                }
        except Exception:
            self._chat_history = {}

    def _save_history(self) -> None:
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.history_file.with_name(f".{self.history_file.name}.{os.getpid()}.tmp")
            tmp.write_text(json.dumps(self._chat_history, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.history_file)
            _chmod_0600(self.history_file)
        except OSError as e:
            logger.warning("Failed saving Web UI chat history: %s", e)

    def record_chat_message(
        self,
        project: str,
        role: str,
        text: str,
        source: str = "web",
    ) -> None:
        """Append a user or assistant message to the shared per-project transcript."""
        pname = (project or "default").strip() or "default"
        clean_text = (text or "").strip()
        if not clean_text:
            return
        items = self._chat_history.setdefault(pname, [])
        items.append({
            "role": "user" if role == "user" else "assistant",
            "text": clean_text[:12000],
            "source": source,
            "timestamp": time.time(),
        })
        if len(items) > MAX_CHAT_HISTORY_PER_PROJECT:
            self._chat_history[pname] = items[-MAX_CHAT_HISTORY_PER_PROJECT:]
        self._save_history()

    def resolve_bind_host(self) -> str:
        """Resolve TCP bind host ('tailscale' binds directly to the Tailscale IPv4 interface)."""
        if self.bind_host.lower() == "tailscale":
            return detect_tailscale_ip() or "127.0.0.1"
        return self.bind_host or "0.0.0.0"

    def resolve_public_host(self) -> str:
        """Resolve the public/LAN/Tailscale host embedded in clickable Web UI deep links."""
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
    ) -> Optional[str]:
        """Build an external URL to the running Web UI, optionally with auth token & hash route."""
        if not self.is_running:
            return None
        clean_path = path if path.startswith("/") else f"/{path}"
        host = self.resolve_public_host()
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

    def _build_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self._handle_index)
        app.router.add_post("/api/auth", self._handle_auth)
        app.router.add_get("/api/state", self._handle_get_state)
        app.router.add_post("/api/projects/{name}/status", self._handle_project_status)
        app.router.add_post("/api/projects/{name}/role", self._handle_project_role)
        app.router.add_post("/api/projects/{name}/init-rule", self._handle_project_init_rule)
        app.router.add_post("/api/projects/{name}/open", self._handle_project_open)
        app.router.add_post("/api/schedules", self._handle_schedule_add)
        app.router.add_post("/api/schedules/{task_id}/toggle", self._handle_schedule_toggle)
        app.router.add_post("/api/schedules/{task_id}/run", self._handle_schedule_run)
        app.router.add_delete("/api/schedules/{task_id}", self._handle_schedule_delete)
        app.router.add_get("/api/chat/history", self._handle_chat_history)
        app.router.add_post("/api/chat/send", self._handle_chat_send)
        app.router.add_post("/api/chat/steer", self._handle_chat_steer)
        app.router.add_post("/api/chat/stop", self._handle_chat_stop)
        app.router.add_get("/api/reports", self._handle_reports_list)
        app.router.add_get("/reports/{filename}", self._handle_report_file)
        app.router.add_get("/api/logs", self._handle_logs)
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
        # Resolve actual bound port (supports port=0 in tests)
        if getattr(site, "_server", None) and site._server.sockets:
            self.port = int(site._server.sockets[0].getsockname()[1])
        self.is_running = True
        logger.info("Parallel Web UI listening on http://%s:%d (public=%s)", bind_addr, self.port, self.resolve_public_host())
        return self.port

    async def stop(self) -> None:
        """Shut down the aiohttp Web UI server cleanly."""
        self.is_running = False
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
        resp = web.Response(text=html_doc, content_type="text/html", charset="utf-8")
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
        tasks = self.bot.scheduler.list_tasks(chat_id=chat_id if chat_id else None) if hasattr(self.bot, "scheduler") else []
        runs = self.bot.control_plane.list_schedule_runs(limit=25) if hasattr(self.bot, "control_plane") else []
        events = self.bot.control_plane.list_events(limit=30) if hasattr(self.bot, "control_plane") else []
        digest = (
            self.bot.control_plane.build_digest_data(window_hours=24.0, scheduled_tasks=tasks)
            if hasattr(self.bot, "control_plane")
            else {}
        )

        return web.json_response({
            "ok": True,
            "chat_id": chat_id,
            "active_project": session.active_project if session else None,
            "model": (session.model if session else None) or getattr(self.bot.config, "default_model", ""),
            "effort": (session.effort if session else None) or getattr(self.bot.config, "default_effort", ""),
            "busy": bool(session.is_busy) if session else False,
            "projects": projects,
            "schedules": [t.to_dict() for t in tasks],
            "recent_runs": runs,
            "recent_events": events,
            "digest": digest,
        })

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
            updated = self.bot.control_plane.set_project_status(pname, new_status)
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        if updated is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        if new_status == "stopped" and hasattr(self.bot, "scheduler"):
            self.bot.scheduler.set_project_tasks_enabled(pname, enabled=False)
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
        updated = self.bot.control_plane.set_project_role(pname, role_txt)
        if updated is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        return web.json_response({"ok": True, "project": updated})

    async def _handle_project_init_rule(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        proj = self.bot.control_plane.get_project(pname)
        if proj is None:
            return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
        ppath = Path(proj["path"])
        if not ppath.is_dir():
            return web.json_response({"ok": False, "error": f"Directory missing: {ppath}"}, status=400)
        fallback_cli = str((Path(__file__).resolve().parent.parent / "agy-bus").resolve())
        rule_path = install_project_bus_rule(pname, ppath, fallback_cli_path=fallback_cli)
        self.bot.control_plane.mark_rule_installed(pname, True)
        return web.json_response({"ok": True, "rule_path": str(rule_path)})

    async def _handle_project_open(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        pname = request.match_info["name"].strip()
        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat session available"}, status=400)
        if self.bot.session_manager.is_busy(chat_id):
            return web.json_response({"ok": False, "error": "A turn is currently running"}, status=409)
        session = self.bot.session_manager.get_session(chat_id)
        if pname not in session.projects:
            proj = self.bot.control_plane.get_project(pname)
            if proj is None:
                return web.json_response({"ok": False, "error": f"Project '{pname}' not found"}, status=404)
            self.bot.session_manager.create_project(chat_id, pname, proj["path"])
        else:
            self.bot.session_manager.open_project(chat_id, pname)
        return web.json_response({"ok": True, "active_project": pname})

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
            task = self.bot.scheduler.add_task(
                chat_id=chat_id,
                project=project,
                schedule=schedule,
                prompt=prompt,
                kind=kind,
            )
        except ValueError as e:
            return web.json_response({"ok": False, "error": str(e)}, status=400)
        return web.json_response({"ok": True, "task": task.to_dict()})

    async def _handle_schedule_toggle(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        tid = request.match_info["task_id"].strip()
        task = self.bot.scheduler.get_task(tid)
        if task is None:
            return web.json_response({"ok": False, "error": "Task not found"}, status=404)
        updated = self.bot.scheduler.set_enabled(tid, enabled=not task.enabled)
        return web.json_response({"ok": True, "task": updated.to_dict() if updated else None})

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
        removed = self.bot.scheduler.remove_task(tid)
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
        return web.json_response({
            "ok": True,
            "project": proj,
            "conversation_id": conv_id,
            "model": (session.model if session else None) or getattr(self.bot.config, "default_model", ""),
            "busy": bool(session.is_busy) if session else False,
            "messages": list(self._chat_history.get(proj, [])),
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
        if not prompt:
            return web.json_response({"ok": False, "error": "Prompt cannot be empty"}, status=400)

        chat_id = self._default_chat_id()
        if not chat_id:
            return web.json_response({"ok": False, "error": "No active chat_id configured"}, status=400)

        req_proj = str((body or {}).get("project") or "").strip()

        async with self.bot._get_chat_lock(chat_id):
            session = self.bot.session_manager.get_session(chat_id)
            if session.is_busy:
                return web.json_response(
                    {"ok": False, "error": "Session is currently busy. Use Steer or Stop first."},
                    status=409,
                )

            target_proj = req_proj or session.active_project or "default"
            if target_proj not in session.projects:
                cp_proj = self.bot.control_plane.get_project(target_proj) if hasattr(self.bot, "control_plane") else None
                target_path = (cp_proj or {}).get("path") or self.bot.config.agy_working_dir or os.getcwd()
                self.bot.session_manager.create_project(chat_id, target_proj, target_path)
            elif session.active_project != target_proj:
                self.bot.session_manager.open_project(chat_id, target_proj)

            session = self.bot.session_manager.get_session(chat_id)
            self.bot.session_manager.set_busy(chat_id, True)
            self.bot._active_prompt_count += 1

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

        self.record_chat_message(target_proj, "user", prompt, source="web")

        effective_model = session.model or self.bot.config.default_model or None
        effective_effort = session.effort or self.bot.config.default_effort or None
        effective_perm = session.get_permission_preset(
            project_name=target_proj,
            default=getattr(self.bot.config, "default_permission_preset", "auto"),
        )
        effective_dir = session.active_path() or self.bot.config.agy_working_dir or None
        followup_prompt = (
            COMPACT_TURN_REMINDER
            if (self.bot.config.system_prompt and self.bot.config.system_prompt.strip())
            else None
        )

        await emit({
            "type": "start",
            "project": target_proj,
            "model": effective_model or "default",
        })

        bridge = self.bot.active_bridges.get(chat_id)
        if bridge is None:
            bridge = AgyBridge(
                agy_bin=self.bot.config.get_resolved_agy_bin(),
                default_working_dir=effective_dir,
                timeout_seconds=self.bot.config.agy_timeout_seconds,
                system_prompt=self.bot.config.system_prompt,
                keep_alive=True,
                followup_system_prompt=followup_prompt,
            )
            self.bot.active_bridges[chat_id] = bridge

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

        keepalive_task = asyncio.create_task(_keepalive_loop())

        final_text = ""
        dur_sec = 0.0
        usage_stats: Dict[str, Any] = {}
        try:
            async for event in bridge.run_streaming(
                prompt=prompt,
                conversation_id=session.conversation_id,
                working_dir=effective_dir,
                model=effective_model,
                effort=effective_effort,
                permission_preset=effective_perm,
            ):
                if event.type == "init":
                    if event.conversation_id:
                        self.bot.session_manager.set_conversation_id(chat_id, event.conversation_id)
                    await emit({"type": "init", "conversation_id": event.conversation_id})
                elif event.type == "tool":
                    raw_summary = format_tool_summary(
                        event.tool_name or "tool",
                        event.tool_state or "ACTIVE",
                        event.tool_info or {},
                        duration_seconds=event.duration_seconds,
                    )
                    await emit({
                        "type": "tool",
                        "step_index": event.step_index,
                        "tool_name": event.tool_name,
                        "state": event.tool_state,
                        "duration_seconds": event.duration_seconds,
                        "summary": _html_to_plain(raw_summary),
                    })
                elif event.type in ("checkpoint", "step_update"):
                    await emit({"type": "status", "text": "Thinking..."})
                elif event.type == "text_delta":
                    final_text += event.text_delta
                    await emit({"type": "text_delta", "text": event.text_delta})
                elif event.type == "result":
                    if event.response:
                        final_text = event.response
                    dur_sec = float(event.duration_seconds or 0.0)
                    usage_stats = event.usage or {}
                    if event.status == "ERROR":
                        await emit({"type": "error", "error": event.response or "Execution failed"})
                    break
                elif event.type == "error":
                    await emit({"type": "error", "error": event.response or "Bridge error"})
                    break

            clean_reply, _ = extract_agy_voice_block(final_text)
            clean_reply, _ = extract_agy_action_blocks(clean_reply)
            clean_reply, _ = extract_agy_file_blocks(clean_reply)
            clean_reply = clean_reply.strip()

            self.bot.session_manager.record_turn_stats(
                chat_id=chat_id,
                turn_tokens=usage_stats.get("total_tokens"),
                turn_thinking=usage_stats.get("thinking_tokens"),
                turn_duration=dur_sec,
            )
            if clean_reply:
                self.record_chat_message(target_proj, "assistant", clean_reply, source="web")
            await emit({"type": "done", "text": clean_reply or final_text, "duration_seconds": dur_sec})
        except Exception as e:
            logger.error("Web UI chat send error: %s", e, exc_info=True)
            try:
                await emit({"type": "error", "error": str(e)})
            except Exception:
                pass
        finally:
            self.bot.session_manager.set_busy(chat_id, False)
            self.bot._active_prompt_count = max(0, self.bot._active_prompt_count - 1)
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

    async def _handle_chat_steer(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
        inst = str((body or {}).get("instruction") or "").strip()
        if not inst:
            return web.json_response({"ok": False, "error": "Instruction cannot be empty"}, status=400)
        chat_id = self._default_chat_id()
        bridge = self.bot.active_bridges.get(chat_id) if chat_id else None
        if bridge and bridge.is_running():
            ok = await bridge.steer(inst)
            if ok and chat_id:
                session = self.bot.session_manager.get_session(chat_id)
                active_proj = session.active_project or "default"
                self.record_chat_message(active_proj, "user", f"[Steer] {inst}", source="web")
            return web.json_response({"ok": bool(ok)})
        return web.json_response({"ok": False, "error": "No active running turn to steer"}, status=409)

    async def _handle_chat_stop(self, request: web.Request) -> web.Response:
        denied = self._require_auth_or_401(request)
        if denied is not None:
            return denied
        chat_id = self._default_chat_id()
        bridge = self.bot.active_bridges.get(chat_id) if chat_id else None
        if bridge:
            await bridge.stop()
        if chat_id:
            self.bot.session_manager.set_busy(chat_id, False)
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
        resp = web.Response(
            text=target.read_text(encoding="utf-8", errors="replace"),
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
