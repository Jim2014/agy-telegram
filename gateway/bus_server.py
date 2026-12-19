"""gateway/bus_server.py — Local Unix Domain Socket Bus Server for agy-telegram.

Provides a zero-port local IPC bus over a 0600 Unix domain socket so registered projects
(both agy sessions and standalone scripts) can:
- Check identity (ping, whoami)
- Report live state/heartbeats (heartbeat)
- Send user notifications with control status & rate-limit guards (notify)
- Query and manage their own scheduled tasks with min-interval & max-count guardrails (schedule_*)
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, Optional

from gateway.control_plane import ControlPlaneDB
from gateway.lan_media import resolve_gateway_network_info
from gateway.scheduler import ScheduledTask, TaskScheduler, estimate_min_cron_interval_seconds

logger = logging.getLogger(__name__)

MAX_BUS_LINE_BYTES = 1024 * 1024  # 1 MiB
VALID_NOTIFY_LEVELS = ("silent", "normal", "alert")

NotifyCallback = Callable[[int, str, str, str, str], Awaitable[None]]
ReceiptCallback = Callable[[int, str, str, ScheduledTask], Awaitable[None]]
ChatIdProvider = Callable[[], Optional[int]]


class BusServer:
    """Async Unix domain socket RPC server bridging external projects to the Control Plane."""

    def __init__(
        self,
        socket_path: str | Path,
        control_plane: ControlPlaneDB,
        scheduler: TaskScheduler,
        notify_callback: Optional[NotifyCallback] = None,
        receipt_callback: Optional[ReceiptCallback] = None,
        default_chat_id_provider: Optional[ChatIdProvider] = None,
        default_min_interval: int = 300,
        default_max_schedules: int = 5,
        default_rate_limit: int = 20,
        public_host: str = "",
        bind_host: str = "",
        gateway_core: Optional[Any] = None,
    ) -> None:
        self.socket_path = Path(socket_path)
        self.control_plane = control_plane
        self.scheduler = scheduler
        self.notify_callback = notify_callback
        self.receipt_callback = receipt_callback
        self.default_chat_id_provider = default_chat_id_provider
        self.default_min_interval = max(60, int(default_min_interval))
        self.default_max_schedules = max(1, int(default_max_schedules))
        self.public_host = public_host
        self.bind_host = bind_host
        self.default_rate_limit = max(1, int(default_rate_limit))
        self.gateway_core = gateway_core
        self._server: Optional[asyncio.AbstractServer] = None
        self.is_running = False

    async def start(self) -> Path:
        """Start listening on the Unix domain socket with 0600 permissions."""
        if self.is_running and self._server is not None:
            return self.socket_path

        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.socket_path.exists() or self.socket_path.is_symlink():
                self.socket_path.unlink()
        except OSError as e:
            logger.warning("Failed removing stale bus socket %s: %s", self.socket_path, e)

        self._server = await asyncio.start_unix_server(
            self._handle_client,
            path=str(self.socket_path),
            limit=MAX_BUS_LINE_BYTES,
        )
        try:
            os.chmod(self.socket_path, 0o600)
        except OSError as e:
            logger.warning("Failed setting 0600 permissions on %s: %s", self.socket_path, e)
        self.is_running = True
        logger.info("Local bus server listening on %s", self.socket_path)
        return self.socket_path

    async def stop(self) -> None:
        """Close the Unix domain socket server and remove the socket file."""
        self.is_running = False
        if self._server is not None:
            self._server.close()
            try:
                await self._server.wait_closed()
            except Exception:
                pass
            self._server = None
        try:
            if self.socket_path.exists() or self.socket_path.is_symlink():
                self.socket_path.unlink()
        except OSError:
            pass

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Read one JSON line request, dispatch it, and write one JSON line response."""
        try:
            raw = await asyncio.wait_for(reader.readline(), timeout=15.0)
            if not raw:
                return
            try:
                req = json.loads(raw.decode("utf-8"))
            except Exception as e:
                resp: Dict[str, Any] = {"ok": False, "error": f"Invalid JSON request: {e}"}
            else:
                if not isinstance(req, dict):
                    resp = {"ok": False, "error": "Request payload must be a JSON object."}
                else:
                    resp = await self.handle_request(req)
            out = (json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8")
            writer.write(out)
            await writer.drain()
        except asyncio.TimeoutError:
            try:
                writer.write(b'{"ok": false, "error": "Request read timed out"}\n')
                await writer.drain()
            except Exception:
                pass
        except Exception as e:
            logger.error("Bus client handling error: %s", e, exc_info=True)
            try:
                err_out = (json.dumps({"ok": False, "error": str(e)}) + "\n").encode("utf-8")
                writer.write(err_out)
                await writer.drain()
            except Exception:
                pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    def _resolve_caller(self, req: Dict[str, Any]) -> tuple[Optional[Dict[str, Any]], str]:
        """Identify the calling project by explicit --project or working directory match."""
        proj_name = str(req.get("project") or "").strip()
        cwd = str(req.get("cwd") or "").strip()

        if proj_name:
            proj = self.control_plane.get_project(proj_name)
            if proj is None:
                return None, f"Project '{proj_name}' is not registered in agy-telegram."
            return proj, ""

        if cwd:
            proj = self.control_plane.resolve_project_by_cwd(cwd)
            if proj is None:
                return None, (
                    f"Could not match working directory '{cwd}' to any registered project. "
                    "Register it via /new in Telegram or pass --project <name>."
                )
            return proj, ""

        return None, "Caller project could not be determined. Pass --project <name> or run inside a registered project directory."

    def _resolve_chat_id(self, proj: Dict[str, Any]) -> Optional[int]:
        """Resolve target Telegram chat_id for notifications/schedules owned by proj."""
        cid = int(proj.get("chat_id") or 0)
        if cid:
            return cid
        if self.default_chat_id_provider is not None:
            fallback = self.default_chat_id_provider()
            if fallback:
                return int(fallback)
        return None

    async def handle_request(self, req: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch a bus RPC action and return a structured JSON-serializable dict."""
        action = str(req.get("action") or "").strip().lower()
        if not action:
            return {"ok": False, "error": "Missing required field 'action'."}

        if action == "ping":
            return {
                "ok": True,
                "version": "1.0",
                "projects_count": len(self.control_plane.list_projects()),
            }

        if action == "host":
            info = await asyncio.to_thread(
                resolve_gateway_network_info,
                self.control_plane,
                self.public_host or os.environ.get("WEB_UI_PUBLIC_HOST", ""),
                self.bind_host or os.environ.get("WEB_UI_BIND", ""),
            )
            return {"ok": True, **info}

        proj, err = self._resolve_caller(req)
        if proj is None:
            return {"ok": False, "error": err}
        pname = proj["name"]

        if action == "whoami":
            return {"ok": True, "project": proj}

        if action == "service":
            try:
                port_val = int(req.get("port") or 0)
            except (TypeError, ValueError):
                return {"ok": False, "error": "Invalid 'port' integer."}
            path_val = str(req.get("path") or "/").strip() or "/"
            desc_val = str(req.get("desc") or "").strip()
            try:
                updated = self.control_plane.set_project_service(pname, port=port_val, path=path_val, desc=desc_val)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            return {
                "ok": True,
                "project": pname,
                "service_port": (updated or proj).get("service_port", port_val),
                "service_path": (updated or proj).get("service_path", path_val),
                "service_desc": (updated or proj).get("service_desc", desc_val),
            }

        if action == "rename":
            new_name = str(req.get("new_name") or "").strip() or pname
            rename_dir = bool(req.get("rename_dir", False))
            new_dir_name = str(req.get("new_dir_name") or "").strip() or None
            if new_name == pname and not rename_dir and not new_dir_name:
                return {"ok": False, "error": "Provide --to <new-name>, --rename-dir, or --dir-name <folder>."}
            core = getattr(self, "gateway_core", None)
            if core is not None and hasattr(core, "rename_project"):
                chat_id = self._resolve_chat_id(proj) or 0
                updated, r_err = await core.rename_project(
                    chat_id,
                    pname,
                    new_name,
                    rename_dir=rename_dir,
                    new_dir_name=new_dir_name,
                    source="bus",
                    allow_while_busy=True,
                )
                if updated is None:
                    return {"ok": False, "error": r_err or "Rename failed"}
                return {
                    "ok": True,
                    "old_name": pname,
                    "name": updated.get("name", new_name),
                    "path": updated.get("path", ""),
                    "project": updated,
                }
            # Fallback if BusServer is tested standalone without GatewayCore
            old_path_str = str(proj.get("path") or "")
            final_path_str = old_path_str
            target_folder = new_dir_name or (new_name if rename_dir else "")
            if target_folder:
                if any(sep in target_folder for sep in ("/", "\\")) or target_folder in (".", "..") or ".." in target_folder:
                    return {"ok": False, "error": f"Invalid folder name '{target_folder}'."}
                old_p = Path(old_path_str).expanduser().resolve()
                new_p = old_p.parent / target_folder
                if new_p != old_p:
                    if not old_p.exists():
                        return {"ok": False, "error": f"Directory does not exist: {old_p}"}
                    if new_p.exists():
                        return {"ok": False, "error": f"Target directory already exists: {new_p}"}
                    old_p.rename(new_p)
                    final_path_str = str(new_p)
            try:
                updated = self.control_plane.rename_project(pname, new_name, new_path=final_path_str or None)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            if updated is None:
                return {"ok": False, "error": f"Project '{pname}' not found."}
            return {
                "ok": True,
                "old_name": pname,
                "name": updated.get("name", new_name),
                "path": updated.get("path", ""),
                "project": updated,
            }

        if action == "heartbeat":
            state = str(req.get("state") or "ok").strip().lower()
            summary = str(req.get("summary") or "").strip()
            try:
                updated = self.control_plane.record_heartbeat(pname, state=state, summary=summary)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            return {
                "ok": True,
                "project": pname,
                "state": state,
                "control_status": (updated or proj)["status"],
            }

        if action == "status":
            tasks = [t.to_dict() for t in self.scheduler.list_tasks_for_project(pname)]
            runs = self.control_plane.list_schedule_runs(project=pname, limit=5)
            return {
                "ok": True,
                "project": proj,
                "schedules": tasks,
                "recent_runs": runs,
            }

        if action == "notify":
            return await self._handle_notify(proj, req)

        if action == "schedule_list":
            tasks = [t.to_dict() for t in self.scheduler.list_tasks_for_project(pname)]
            return {"ok": True, "project": pname, "tasks": tasks}

        if action == "schedule_add":
            return await self._handle_schedule_add(proj, req)

        if action in ("schedule_pause", "schedule_resume", "schedule_delete"):
            return self._handle_schedule_mutate(proj, action, req)

        if action == "ipc_ask":
            return await self._handle_ipc_ask(proj, req)

        if action == "ipc_dispatch":
            return self._handle_ipc_dispatch(proj, req)

        if action == "ipc_wait":
            return await self._handle_ipc_wait(req)

        if action == "ipc_jobs":
            return self._handle_ipc_jobs(proj, req)

        return {"ok": False, "error": f"Unknown action '{action}'."}

    async def _handle_ipc_ask(self, proj: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
        if self.gateway_core is None:
            return {"ok": False, "error": "Session-to-session IPC is unavailable (gateway_core not attached)."}
        target = str(req.get("to") or "").strip()
        message = str(req.get("message") or "").strip()
        mode = str(req.get("mode") or "session").strip().lower()
        if not target or not message:
            return {"ok": False, "error": "Both 'to' and 'message' are required for ipc_ask."}
        timeout_val = req.get("timeout_seconds")
        busy_wait_val = req.get("busy_wait_seconds")
        res = await self.gateway_core.dispatch_project_message(
            source_project=proj["name"],
            target_project=target,
            message=message,
            mode=mode,
            timeout_seconds=float(timeout_val) if timeout_val is not None else None,
            busy_wait_seconds=float(busy_wait_val) if busy_wait_val is not None else None,
        )
        return {
            "ok": res.status == "SUCCESS",
            "blocked": bool(res.blocked_reason),
            "code": res.blocked_reason,
            "error": res.error_message,
            "result": self.gateway_core._ipc_result_to_dict(res),
        }

    def _handle_ipc_dispatch(self, proj: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
        if self.gateway_core is None:
            return {"ok": False, "error": "Session-to-session IPC is unavailable (gateway_core not attached)."}
        target = str(req.get("to") or "").strip()
        message = str(req.get("message") or "").strip()
        mode = str(req.get("mode") or "session").strip().lower()
        if not target or not message:
            return {"ok": False, "error": "Both 'to' and 'message' are required for ipc_dispatch."}
        timeout_val = req.get("timeout_seconds")
        busy_wait_val = req.get("busy_wait_seconds")
        return self.gateway_core.start_ipc_job(
            source_project=proj["name"],
            target_project=target,
            message=message,
            mode=mode,
            timeout_seconds=float(timeout_val) if timeout_val is not None else None,
            busy_wait_seconds=float(busy_wait_val) if busy_wait_val is not None else None,
        )

    async def _handle_ipc_wait(self, req: Dict[str, Any]) -> Dict[str, Any]:
        if self.gateway_core is None:
            return {"ok": False, "error": "Session-to-session IPC is unavailable (gateway_core not attached)."}
        job_ids = req.get("job_ids") or []
        if not isinstance(job_ids, list) or not job_ids:
            return {"ok": False, "error": "'job_ids' must be a non-empty list."}
        timeout_val = float(req.get("timeout_seconds") or 300.0)
        return await self.gateway_core.wait_ipc_jobs(job_ids, timeout_seconds=timeout_val)

    def _handle_ipc_jobs(self, proj: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
        if self.gateway_core is None:
            return {"ok": False, "error": "Session-to-session IPC is unavailable (gateway_core not attached)."}
        job_id = str(req.get("job_id") or "").strip()
        if job_id:
            job = self.gateway_core.get_ipc_job(job_id)
            if job is None:
                return {"ok": False, "error": f"Unknown IPC job ID '{job_id}'."}
            return {"ok": True, "job": job, "rate_limits": self.gateway_core.ipc_rate_limiter.get_status()}
        limit = int(req.get("limit") or 20)
        jobs = self.gateway_core.list_ipc_jobs(limit=limit)
        return {
            "ok": True,
            "project": proj["name"],
            "jobs": jobs,
            "rate_limits": self.gateway_core.ipc_rate_limiter.get_status(),
        }

    async def _handle_notify(self, proj: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
        pname = proj["name"]
        level = str(req.get("level") or "normal").strip().lower()
        title = str(req.get("title") or "").strip()
        message = str(req.get("message") or "").strip()

        if level not in VALID_NOTIFY_LEVELS:
            return {
                "ok": False,
                "error": f"Invalid notify level '{level}'. Must be one of: {', '.join(VALID_NOTIFY_LEVELS)}.",
            }
        if not message:
            return {"ok": False, "error": "Notification message cannot be empty."}

        if proj["status"] in ("paused", "stopped"):
            reason = f"project_{proj['status']}"
            self.control_plane.record_event(
                event_type="notify",
                source_project=pname,
                target="user",
                level=level,
                title=title,
                summary=message,
                delivered=False,
                blocked_reason=reason,
            )
            return {
                "ok": False,
                "blocked": True,
                "error": f"Project '{pname}' is currently {proj['status']}; notification blocked.",
            }

        if level == "silent":
            self.control_plane.record_event(
                event_type="notify",
                source_project=pname,
                target="user",
                level="silent",
                title=title,
                summary=message,
                delivered=False,
            )
            return {"ok": True, "project": pname, "delivered": False, "mode": "silent"}

        rate_limit = int(proj.get("rate_limit_per_hour") or self.default_rate_limit)
        recent_count = self.control_plane.count_recent_notifications(pname, window_seconds=3600.0)
        if recent_count >= rate_limit:
            self.control_plane.record_event(
                event_type="notify",
                source_project=pname,
                target="user",
                level=level,
                title=title,
                summary=message,
                delivered=False,
                blocked_reason="rate_limit_exceeded",
            )
            return {
                "ok": False,
                "blocked": True,
                "error": f"Hourly notification rate limit ({rate_limit}/hr) reached for '{pname}'.",
            }

        chat_id = self._resolve_chat_id(proj)
        if not chat_id:
            return {"ok": False, "error": f"No target Telegram chat_id configured for project '{pname}'."}

        if self.notify_callback is not None:
            try:
                await self.notify_callback(chat_id, pname, level, title, message)
            except Exception as e:
                self.control_plane.record_event(
                    event_type="notify",
                    source_project=pname,
                    target="user",
                    level=level,
                    title=title,
                    summary=message,
                    delivered=False,
                    blocked_reason=f"delivery_error: {e}",
                )
                return {"ok": False, "error": f"Failed to deliver Telegram notification: {e}"}

        self.control_plane.record_event(
            event_type="notify",
            source_project=pname,
            target="user",
            level=level,
            title=title,
            summary=message,
            delivered=True,
        )
        return {"ok": True, "project": pname, "delivered": True, "level": level}

    async def _handle_schedule_add(self, proj: Dict[str, Any], req: Dict[str, Any]) -> Dict[str, Any]:
        pname = proj["name"]
        if proj["status"] != "active":
            return {
                "ok": False,
                "blocked": True,
                "error": f"Project '{pname}' is '{proj['status']}'. Cannot add schedules unless active.",
            }

        spec = str(req.get("schedule") or "").strip()
        prompt = str(req.get("prompt") or "").strip()
        kind = str(req.get("kind") or "cron").strip().lower()
        if kind not in ("cron", "heartbeat"):
            return {"ok": False, "error": f"Invalid schedule kind '{kind}'. Must be 'cron' or 'heartbeat'."}
        mode = str(req.get("mode") or "ephemeral").strip().lower()
        if mode not in ("ephemeral", "session"):
            return {"ok": False, "error": f"Invalid schedule mode '{mode}'. Must be 'ephemeral' or 'session'."}
        if not spec or not prompt:
            return {"ok": False, "error": "Both 'schedule' and 'prompt' are required."}

        max_schedules = int(proj.get("max_schedules") or self.default_max_schedules)
        existing_tasks = self.scheduler.list_tasks_for_project(pname)
        if len(existing_tasks) >= max_schedules:
            return {
                "ok": False,
                "blocked": True,
                "error": (
                    f"Schedule limit reached for '{pname}' ({len(existing_tasks)}/{max_schedules}). "
                    "Delete an existing schedule first."
                ),
            }

        min_interval = max(60, int(proj.get("min_interval_seconds") or self.default_min_interval))
        try:
            est_gap = estimate_min_cron_interval_seconds(
                spec,
                min_interval_seconds=self.scheduler.min_interval_seconds,
            )
        except ValueError as e:
            return {"ok": False, "error": str(e)}

        if est_gap < min_interval:
            return {
                "ok": False,
                "blocked": True,
                "error": (
                    f"Schedule '{spec}' runs as often as every {est_gap}s, which is below the "
                    f"minimum allowed interval ({min_interval}s) for project '{pname}'."
                ),
            }

        chat_id = self._resolve_chat_id(proj)
        if not chat_id:
            return {"ok": False, "error": f"No target Telegram chat_id configured for project '{pname}'."}

        try:
            task = self.scheduler.add_task(
                chat_id=chat_id,
                project=pname,
                schedule=spec,
                prompt=prompt,
                kind=kind,
                mode=mode,
            )
        except ValueError as e:
            return {"ok": False, "error": str(e)}

        self.control_plane.record_event(
            event_type="schedule_op",
            source_project=pname,
            target="scheduler",
            level="info",
            title=f"Added {kind} {task.task_id}",
            summary=f"{task.schedule} | {task.prompt[:120]}",
            delivered=True,
        )

        if self.receipt_callback is not None:
            try:
                await self.receipt_callback(chat_id, pname, "add", task)
            except Exception as e:
                logger.warning("Failed sending schedule receipt for %s/%s: %s", pname, task.task_id, e)

        return {"ok": True, "project": pname, "task": task.to_dict()}

    def _handle_schedule_mutate(self, proj: Dict[str, Any], action: str, req: Dict[str, Any]) -> Dict[str, Any]:
        pname = proj["name"]
        task_id = str(req.get("task_id") or "").strip()
        if not task_id:
            return {"ok": False, "error": "Missing required 'task_id'."}

        task = self.scheduler.get_task(task_id)
        if task is None or task.project != pname:
            return {"ok": False, "error": f"Scheduled task '{task_id}' not found for project '{pname}'."}

        if action == "schedule_pause":
            updated = self.scheduler.set_enabled(task_id, enabled=False)
            self.control_plane.record_event(
                event_type="schedule_op",
                source_project=pname,
                target="scheduler",
                level="info",
                title=f"Paused {task_id}",
                summary=f"Schedule {task.schedule} paused by project.",
                delivered=True,
            )
            return {"ok": True, "project": pname, "task": updated.to_dict() if updated else None}

        if action == "schedule_resume":
            if proj["status"] != "active":
                return {
                    "ok": False,
                    "blocked": True,
                    "error": f"Project '{pname}' is '{proj['status']}'. Cannot resume schedule unless active.",
                }
            updated = self.scheduler.set_enabled(task_id, enabled=True)
            self.control_plane.record_event(
                event_type="schedule_op",
                source_project=pname,
                target="scheduler",
                level="info",
                title=f"Resumed {task_id}",
                summary=f"Schedule {task.schedule} resumed by project.",
                delivered=True,
            )
            return {"ok": True, "project": pname, "task": updated.to_dict() if updated else None}

        # schedule_delete
        removed = self.scheduler.remove_task(task_id)
        if not removed:
            return {"ok": False, "error": f"Failed to remove scheduled task '{task_id}'."}
        self.control_plane.record_event(
            event_type="schedule_op",
            source_project=pname,
            target="scheduler",
            level="info",
            title=f"Deleted {task_id}",
            summary=f"Schedule {task.schedule} deleted by project.",
            delivered=True,
        )
        return {"ok": True, "project": pname, "deleted": task_id}
