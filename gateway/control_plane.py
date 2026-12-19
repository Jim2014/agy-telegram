"""gateway/control_plane.py — SQLite Project Control Plane Store & Rule Installer.

Maintains the central registry of managed projects, live heartbeat/state summaries,
scheduled execution history, and notification/IPC/control event logs using Python's
built-in sqlite3 module (zero third-party dependencies).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

VALID_PROJECT_STATUSES = ("active", "paused", "stopped")
VALID_COMM_MODES = ("isolated", "mesh")
VALID_PROJECT_TYPES = ("project", "bot")
VALID_HEARTBEAT_STATES = ("idle", "running", "ok", "warning", "error")
MAX_SCHEDULE_RUNS_ROWS = 2000
MAX_EVENTS_ROWS = 5000
MAX_MESSAGES_ROWS = 10000


def _chmod_0600(path: Path) -> None:
    """Restrict file permissions to owner read/write (0600)."""
    try:
        if path.exists():
            os.chmod(path, 0o600)
    except OSError:
        pass


class ControlPlaneDB:
    """Persistent SQLite control plane for registered projects, runs, and events."""

    def __init__(self, db_path: str | Path = "runtime/control_plane.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    name TEXT PRIMARY KEY,
                    path TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    comm_mode TEXT NOT NULL DEFAULT 'isolated',
                    chat_id INTEGER NOT NULL DEFAULT 0,
                    last_heartbeat_at REAL NOT NULL DEFAULT 0,
                    last_state TEXT NOT NULL DEFAULT 'idle',
                    last_summary TEXT NOT NULL DEFAULT '',
                    max_schedules INTEGER NOT NULL DEFAULT 5,
                    min_interval_seconds INTEGER NOT NULL DEFAULT 300,
                    rate_limit_per_hour INTEGER NOT NULL DEFAULT 20,
                    rule_installed INTEGER NOT NULL DEFAULT 0,
                    service_port INTEGER NOT NULL DEFAULT 0,
                    service_path TEXT NOT NULL DEFAULT '/',
                    service_desc TEXT NOT NULL DEFAULT '',
                    project_type TEXT NOT NULL DEFAULT 'project',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schedule_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    project TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    schedule TEXT NOT NULL,
                    started_at REAL NOT NULL,
                    duration_ms REAL NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    notified INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_schedule_runs_project_ts
                    ON schedule_runs(project, started_at DESC);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    event_type TEXT NOT NULL,
                    source_project TEXT NOT NULL,
                    target TEXT NOT NULL DEFAULT 'user',
                    level TEXT NOT NULL DEFAULT 'info',
                    title TEXT NOT NULL DEFAULT '',
                    summary TEXT NOT NULL DEFAULT '',
                    delivered INTEGER NOT NULL DEFAULT 1,
                    blocked_reason TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_events_source_ts
                    ON events(source_project, timestamp DESC);
                CREATE INDEX IF NOT EXISTS idx_events_type_ts
                    ON events(event_type, timestamp DESC);

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT NOT NULL,
                    chat_id INTEGER NOT NULL DEFAULT 0,
                    conversation_id TEXT NOT NULL DEFAULT '',
                    turn_id TEXT NOT NULL DEFAULT '',
                    role TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT 'web',
                    content TEXT NOT NULL DEFAULT '',
                    raw_content TEXT NOT NULL DEFAULT '',
                    reports_json TEXT NOT NULL DEFAULT '[]',
                    actions_json TEXT NOT NULL DEFAULT '[]',
                    voice_json TEXT NOT NULL DEFAULT '{}',
                    tools_json TEXT NOT NULL DEFAULT '[]',
                    meta_json TEXT NOT NULL DEFAULT '{}',
                    duration_ms REAL NOT NULL DEFAULT 0,
                    tokens INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'completed',
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_project_ts
                    ON messages(project, created_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_messages_turn
                    ON messages(turn_id);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                """
            )
            cols = {r[1] for r in conn.execute("PRAGMA table_info(messages)").fetchall()}
            if "meta_json" not in cols:
                conn.execute("ALTER TABLE messages ADD COLUMN meta_json TEXT NOT NULL DEFAULT '{}'")
            proj_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()}
            if "service_port" not in proj_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN service_port INTEGER NOT NULL DEFAULT 0")
            if "service_path" not in proj_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN service_path TEXT NOT NULL DEFAULT '/'")
            if "service_desc" not in proj_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN service_desc TEXT NOT NULL DEFAULT ''")
            if "project_type" not in proj_cols:
                conn.execute("ALTER TABLE projects ADD COLUMN project_type TEXT NOT NULL DEFAULT 'project'")
        _chmod_0600(self.db_path)

    def get_setting(self, key: str, default: str = "") -> str:
        """Read a persisted runtime setting from SQLite by key."""
        clean_key = (key or "").strip()
        if not clean_key:
            return default
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM settings WHERE key = ?",
                (clean_key,),
            ).fetchone()
            if row is None:
                return default
            return str(row["value"])

    def set_setting(self, key: str, value: str) -> None:
        """Persist a runtime setting to SQLite safely."""
        clean_key = (key or "").strip()
        if not clean_key:
            raise ValueError("Setting key cannot be empty")
        now = time.time()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (clean_key, str(value), now),
            )
            conn.commit()

    @staticmethod
    def _row_to_project(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["rule_installed"] = bool(d.get("rule_installed", 0))
        d["project_type"] = "bot" if str(d.get("project_type") or "").strip().lower() == "bot" else "project"
        return d

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["notified"] = bool(d.get("notified", 0))
        return d

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["delivered"] = bool(d.get("delivered", 0))
        try:
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
        except Exception:
            d["metadata"] = {}
        return d

    @staticmethod
    def _row_to_message(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        for json_col, out_key, default_val in (
            ("reports_json", "reports", []),
            ("actions_json", "actions", []),
            ("voice_json", "voice", {}),
            ("tools_json", "tools", []),
            ("meta_json", "meta", {}),
        ):
            try:
                d[out_key] = json.loads(d.get(json_col) or json.dumps(default_val))
            except Exception:
                d[out_key] = default_val
        # Compatibility aliases for frontend / legacy consumers
        d["text"] = d.get("content", "")
        d["timestamp"] = d.get("created_at", 0.0)
        return d

    def register_project(
        self,
        name: str,
        path: str,
        role: str = "",
        chat_id: int = 0,
        comm_mode: str = "isolated",
        max_schedules: int = 5,
        min_interval_seconds: int = 300,
        rate_limit_per_hour: int = 20,
        project_type: str = "project",
    ) -> Dict[str, Any]:
        """Insert or update a project registration in the control plane."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Project name cannot be empty.")
        norm_mode = (comm_mode or "isolated").strip().lower()
        if norm_mode not in VALID_COMM_MODES:
            raise ValueError(f"Invalid comm_mode '{comm_mode}'. Must be one of: {', '.join(VALID_COMM_MODES)}.")
        norm_type = (project_type or "project").strip().lower()
        if norm_type not in VALID_PROJECT_TYPES:
            raise ValueError(f"Invalid project_type '{project_type}'. Must be one of: {', '.join(VALID_PROJECT_TYPES)}.")

        resolved_path = str(Path(path).expanduser().resolve()) if path else str(Path.cwd().resolve())
        now = time.time()

        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO projects (
                        name, path, role, status, comm_mode, chat_id,
                        last_heartbeat_at, last_state, last_summary,
                        max_schedules, min_interval_seconds, rate_limit_per_hour,
                        rule_installed, project_type, created_at, updated_at
                    ) VALUES (?, ?, ?, 'active', ?, ?, 0, 'idle', '', ?, ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        clean_name,
                        resolved_path,
                        (role or "").strip(),
                        norm_mode,
                        int(chat_id),
                        max(1, int(max_schedules)),
                        max(60, int(min_interval_seconds)),
                        max(1, int(rate_limit_per_hour)),
                        norm_type,
                        now,
                        now,
                    ),
                )
            else:
                new_role = (role or "").strip() or existing["role"]
                new_chat_id = int(chat_id) if chat_id else int(existing["chat_id"])
                conn.execute(
                    """
                    UPDATE projects
                    SET path = ?, role = ?, chat_id = ?, updated_at = ?
                    WHERE name = ?
                    """,
                    (resolved_path, new_role, new_chat_id, now, clean_name),
                )
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            assert row is not None
            return self._row_to_project(row)

    def set_project_type(self, name: str, project_type: str) -> Optional[Dict[str, Any]]:
        """Update a project's workspace type ('project' or 'bot')."""
        norm_type = (project_type or "").strip().lower()
        if norm_type not in VALID_PROJECT_TYPES:
            raise ValueError(f"Invalid project_type '{project_type}'. Must be one of: {', '.join(VALID_PROJECT_TYPES)}.")
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE projects SET project_type = ?, updated_at = ? WHERE name = ?",
                (norm_type, now, name.strip()),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (name.strip(),)).fetchone()
            return self._row_to_project(row) if row is not None else None

    def sync_from_session(
        self,
        chat_id: int,
        projects: Dict[str, dict],
        default_max_schedules: int = 5,
        default_min_interval: int = 300,
        default_rate_limit: int = 20,
    ) -> int:
        """Idempotently sync session projects into the DB without overwriting control states."""
        if not projects:
            return 0
        now = time.time()
        synced = 0
        with self._connect() as conn:
            for proj_name, info in projects.items():
                if not proj_name or not isinstance(info, dict):
                    continue
                raw_path = str(info.get("path") or "").strip()
                resolved_path = str(Path(raw_path).expanduser().resolve()) if raw_path else str(Path.cwd().resolve())
                existing = conn.execute("SELECT name, chat_id FROM projects WHERE name = ?", (proj_name,)).fetchone()
                if existing is None:
                    conn.execute(
                        """
                        INSERT INTO projects (
                            name, path, role, status, comm_mode, chat_id,
                            last_heartbeat_at, last_state, last_summary,
                            max_schedules, min_interval_seconds, rate_limit_per_hour,
                            rule_installed, created_at, updated_at
                        ) VALUES (?, ?, '', 'active', 'isolated', ?, 0, 'idle', '', ?, ?, ?, 0, ?, ?)
                        """,
                        (
                            proj_name,
                            resolved_path,
                            int(chat_id),
                            max(1, int(default_max_schedules)),
                            max(60, int(default_min_interval)),
                            max(1, int(default_rate_limit)),
                            now,
                            now,
                        ),
                    )
                else:
                    eff_chat = int(chat_id) if chat_id else int(existing["chat_id"])
                    conn.execute(
                        "UPDATE projects SET path = ?, chat_id = ?, updated_at = ? WHERE name = ?",
                        (resolved_path, eff_chat, now, proj_name),
                    )
                synced += 1
        return synced

    def get_project(self, name: str) -> Optional[Dict[str, Any]]:
        """Fetch a single registered project record by exact name."""
        clean_name = (name or "").strip()
        if not clean_name:
            return None
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            return self._row_to_project(row) if row else None

    def resolve_project_by_cwd(self, cwd: str) -> Optional[Dict[str, Any]]:
        """Resolve caller working directory against registered project paths (exact or deepest ancestor)."""
        if not cwd or not str(cwd).strip():
            return None
        try:
            target = Path(cwd).expanduser().resolve()
        except OSError:
            return None

        best_row: Optional[Dict[str, Any]] = None
        best_len = -1
        for proj in self.list_projects():
            raw_path = proj.get("path") or ""
            if not raw_path:
                continue
            try:
                proj_path = Path(raw_path).expanduser().resolve()
            except OSError:
                continue
            if target == proj_path or proj_path in target.parents:
                plen = len(str(proj_path))
                if plen > best_len:
                    best_len = plen
                    best_row = proj
        return best_row

    def list_projects(self) -> List[Dict[str, Any]]:
        """List all registered projects sorted by name."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY name ASC").fetchall()
            return [self._row_to_project(r) for r in rows]

    def set_project_status(self, name: str, status: str) -> Optional[Dict[str, Any]]:
        """Update project lifecycle status ('active' | 'paused' | 'stopped') and log control event."""
        norm_status = (status or "").strip().lower()
        if norm_status not in VALID_PROJECT_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of: {', '.join(VALID_PROJECT_STATUSES)}.")
        clean_name = (name or "").strip()
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE projects SET status = ?, updated_at = ? WHERE name = ?",
                (norm_status, now, clean_name),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            proj = self._row_to_project(row) if row else None
        if proj is not None:
            self.record_event(
                event_type="control",
                source_project=clean_name,
                target="system",
                level="info",
                title=f"Project status -> {norm_status}",
                summary=f"Control status changed to {norm_status}.",
                delivered=True,
            )
        return proj

    def set_project_role(self, name: str, role: str) -> Optional[Dict[str, Any]]:
        """Update a project's role description."""
        clean_name = (name or "").strip()
        clean_role = (role or "").strip()
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE projects SET role = ?, updated_at = ? WHERE name = ?",
                (clean_role, now, clean_name),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            return self._row_to_project(row) if row else None

    def delete_project(self, name: str) -> bool:
        """Delete a project registration from ControlPlaneDB."""
        clean_name = (name or "").strip()
        if not clean_name:
            return False
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM projects WHERE name = ?", (clean_name,))
            conn.commit()
            return cur.rowcount > 0

    def rename_project(
        self,
        old_name: str,
        new_name: str,
        new_path: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Rename a project in ControlPlaneDB and migrate its history, schedules, and events."""
        src = (old_name or "").strip()
        dst = (new_name or "").strip()
        if not src or not dst:
            raise ValueError("Project name cannot be empty.")
        if any(sep in dst for sep in ("/", "\\")) or dst in (".", "..") or ".." in dst:
            raise ValueError(f"Invalid project name '{dst}'.")

        now = time.time()
        proj: Optional[Dict[str, Any]] = None
        old_path = ""
        final_path = ""

        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM projects WHERE name = ?", (src,)).fetchone()
            if existing is None:
                return None
            old_path = str(existing["path"])
            final_path = (
                str(Path(new_path).expanduser().resolve())
                if new_path
                else old_path
            )
            if dst != src:
                conflict = conn.execute("SELECT 1 FROM projects WHERE name = ?", (dst,)).fetchone()
                if conflict is not None:
                    raise ValueError(f"Project '{dst}' already exists.")
                conn.execute(
                    "UPDATE projects SET name = ?, path = ?, updated_at = ? WHERE name = ?",
                    (dst, final_path, now, src),
                )
                conn.execute("UPDATE schedule_runs SET project = ? WHERE project = ?", (dst, src))
                conn.execute("UPDATE events SET source_project = ? WHERE source_project = ?", (dst, src))
                conn.execute("UPDATE messages SET project = ? WHERE project = ?", (dst, src))
            elif final_path != old_path:
                conn.execute(
                    "UPDATE projects SET path = ?, updated_at = ? WHERE name = ?",
                    (final_path, now, src),
                )
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (dst,)).fetchone()
            proj = self._row_to_project(row) if row else None

        if proj is not None:
            self.record_event(
                event_type="control",
                source_project=dst,
                level="info",
                title="Project renamed",
                summary=f"Renamed '{src}' -> '{dst}' (path: {final_path})",
                metadata={"old_name": src, "new_name": dst, "old_path": old_path, "new_path": final_path},
            )
        return proj

    def set_project_comm_mode(self, name: str, comm_mode: str) -> Optional[Dict[str, Any]]:
        """Update communication mode ('isolated' | 'mesh') and log control event."""
        norm_mode = (comm_mode or "").strip().lower()
        if norm_mode not in VALID_COMM_MODES:
            raise ValueError(f"Invalid comm_mode '{comm_mode}'. Must be one of: {', '.join(VALID_COMM_MODES)}.")
        clean_name = (name or "").strip()
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE projects SET comm_mode = ?, updated_at = ? WHERE name = ?",
                (norm_mode, now, clean_name),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            proj = self._row_to_project(row) if row else None
        if proj is not None:
            self.record_event(
                event_type="control",
                source_project=clean_name,
                target="system",
                level="info",
                title=f"Comm mode -> {norm_mode}",
                summary=f"Communication mode set to {norm_mode}.",
                delivered=True,
            )
        return proj

    def mark_rule_installed(self, name: str, installed: bool = True) -> None:
        """Record whether the .agents/rules/agy-bus.md rule file has been installed for a project."""
        clean_name = (name or "").strip()
        if not clean_name:
            return
        with self._connect() as conn:
            conn.execute(
                "UPDATE projects SET rule_installed = ?, updated_at = ? WHERE name = ?",
                (1 if installed else 0, time.time(), clean_name),
            )

    def set_project_service(
        self,
        name: str,
        port: int,
        path: str = "/",
        desc: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Register or clear a project's local web service port, URL path, and short description."""
        try:
            clean_port = int(port)
        except (TypeError, ValueError) as exc:
            raise ValueError("Service port must be an integer between 0 and 65535.") from exc
        if clean_port < 0 or clean_port > 65535:
            raise ValueError("Service port must be between 0 and 65535.")

        raw_path = (path or "").strip() or "/"
        clean_path = raw_path if raw_path.startswith("/") else f"/{raw_path}"
        clean_desc = (desc or "").strip()[:160]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE projects
                SET service_port = ?, service_path = ?, service_desc = ?, updated_at = ?
                WHERE name = ?
                """,
                (clean_port, clean_path, clean_desc, time.time(), name),
            )
        return self.get_project(name)

    def record_heartbeat(
        self,
        project: str,
        state: str = "ok",
        summary: str = "",
    ) -> Optional[Dict[str, Any]]:
        """Update a project's live state and summary and record a heartbeat event."""
        norm_state = (state or "ok").strip().lower()
        if norm_state not in VALID_HEARTBEAT_STATES:
            raise ValueError(
                f"Invalid heartbeat state '{state}'. Must be one of: {', '.join(VALID_HEARTBEAT_STATES)}."
            )
        clean_name = (project or "").strip()
        clean_summary = (summary or "").strip()[:1000]
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE projects
                SET last_heartbeat_at = ?, last_state = ?, last_summary = ?, updated_at = ?
                WHERE name = ?
                """,
                (now, norm_state, clean_summary, now, clean_name),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM projects WHERE name = ?", (clean_name,)).fetchone()
            proj = self._row_to_project(row) if row else None

        if proj is not None:
            lvl = "warning" if norm_state in ("warning", "error") else "info"
            self.record_event(
                event_type="heartbeat",
                source_project=clean_name,
                target="system",
                level=lvl,
                title=f"Heartbeat [{norm_state}]",
                summary=clean_summary or f"State updated to {norm_state}.",
                delivered=True,
            )
        return proj

    def record_schedule_run(
        self,
        task_id: str,
        project: str,
        kind: str,
        schedule: str,
        started_at: float,
        duration_ms: float,
        status: str,
        summary: str = "",
        notified: bool = False,
    ) -> int:
        """Record one scheduled execution run and prune oldest rows beyond MAX_SCHEDULE_RUNS_ROWS."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO schedule_runs (
                    task_id, project, kind, schedule, started_at, duration_ms, status, summary, notified
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(task_id),
                    str(project),
                    str(kind),
                    str(schedule),
                    float(started_at),
                    float(duration_ms),
                    str(status).upper(),
                    (summary or "").strip()[:1000],
                    1 if notified else 0,
                ),
            )
            row_id = int(cur.lastrowid or 0)
            conn.execute(
                """
                DELETE FROM schedule_runs
                WHERE id NOT IN (
                    SELECT id FROM schedule_runs ORDER BY id DESC LIMIT ?
                )
                """,
                (MAX_SCHEDULE_RUNS_ROWS,),
            )
            return row_id

    def list_schedule_runs(
        self,
        project: Optional[str] = None,
        limit: int = 30,
    ) -> List[Dict[str, Any]]:
        """List recent scheduled task runs ordered newest first."""
        lim = max(1, min(int(limit), 500))
        with self._connect() as conn:
            if project:
                rows = conn.execute(
                    "SELECT * FROM schedule_runs WHERE project = ? ORDER BY started_at DESC, id DESC LIMIT ?",
                    (project.strip(), lim),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM schedule_runs ORDER BY started_at DESC, id DESC LIMIT ?",
                    (lim,),
                ).fetchall()
            return [self._row_to_run(r) for r in rows]

    def record_event(
        self,
        event_type: str,
        source_project: str,
        target: str = "user",
        level: str = "info",
        title: str = "",
        summary: str = "",
        delivered: bool = True,
        blocked_reason: str = "",
        metadata: Optional[Dict[str, Any]] = None,
        timestamp: Optional[float] = None,
    ) -> int:
        """Append a structured control/notify/heartbeat/ipc/digest/schedule_op event."""
        ts = time.time() if timestamp is None else float(timestamp)
        meta_json = json.dumps(metadata or {}, ensure_ascii=False)
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO events (
                    timestamp, event_type, source_project, target, level,
                    title, summary, delivered, blocked_reason, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    (event_type or "info").strip(),
                    (source_project or "system").strip(),
                    (target or "user").strip(),
                    (level or "info").strip().lower(),
                    (title or "").strip()[:200],
                    (summary or "").strip()[:1500],
                    1 if delivered else 0,
                    (blocked_reason or "").strip()[:200],
                    meta_json,
                ),
            )
            row_id = int(cur.lastrowid or 0)
            conn.execute(
                """
                DELETE FROM events
                WHERE id NOT IN (
                    SELECT id FROM events ORDER BY id DESC LIMIT ?
                )
                """,
                (MAX_EVENTS_ROWS,),
            )
            return row_id

    def list_events(
        self,
        project: Optional[str] = None,
        event_type: Optional[str] = None,
        since_ts: Optional[float] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Query recent events with optional project, type, and timestamp filters."""
        clauses: List[str] = []
        params: List[Any] = []
        if project:
            clauses.append("(source_project = ? OR target = ?)")
            params.extend([project.strip(), project.strip()])
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type.strip())
        if since_ts is not None:
            clauses.append("timestamp >= ?")
            params.append(float(since_ts))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        lim = max(1, min(int(limit), 500))
        params.append(lim)

        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM events {where_sql} ORDER BY timestamp DESC, id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
            return [self._row_to_event(r) for r in rows]

    def record_message(
        self,
        project: str,
        role: str,
        content: str,
        source: str = "web",
        chat_id: int = 0,
        conversation_id: str = "",
        turn_id: str = "",
        raw_content: str = "",
        reports: Optional[List[Dict[str, Any]]] = None,
        actions: Optional[List[Dict[str, Any]]] = None,
        voice: Optional[Dict[str, Any]] = None,
        tools: Optional[List[str]] = None,
        meta: Optional[Dict[str, Any]] = None,
        duration_ms: float = 0.0,
        tokens: int = 0,
        status: str = "completed",
        created_at: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Persist a canonical chat message shared across Telegram, Web UI, and background runners."""
        pname = (project or "default").strip() or "default"
        norm_role = (role or "user").strip().lower()
        if norm_role not in ("user", "assistant", "system"):
            norm_role = "assistant"
        ts = time.time() if created_at is None else float(created_at)

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (
                    project, chat_id, conversation_id, turn_id, role, source,
                    content, raw_content, reports_json, actions_json, voice_json, tools_json, meta_json,
                    duration_ms, tokens, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pname,
                    int(chat_id or 0),
                    (conversation_id or "").strip(),
                    (turn_id or "").strip(),
                    norm_role,
                    (source or "web").strip().lower(),
                    (content or "").strip()[:24000],
                    (raw_content or "").strip()[:48000],
                    json.dumps(reports or [], ensure_ascii=False),
                    json.dumps(actions or [], ensure_ascii=False),
                    json.dumps(voice or {}, ensure_ascii=False),
                    json.dumps(tools or [], ensure_ascii=False),
                    json.dumps(meta or {}, ensure_ascii=False),
                    float(duration_ms or 0.0),
                    int(tokens or 0),
                    (status or "completed").strip().lower(),
                    ts,
                ),
            )
            row_id = int(cur.lastrowid or 0)
            conn.execute(
                """
                DELETE FROM messages
                WHERE id NOT IN (
                    SELECT id FROM messages ORDER BY id DESC LIMIT ?
                )
                """,
                (MAX_MESSAGES_ROWS,),
            )
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (row_id,)).fetchone()
            assert row is not None
            return self._row_to_message(row)

    def get_message(self, message_id: int) -> Optional[Dict[str, Any]]:
        """Fetch a single canonical message by primary key ID."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM messages WHERE id = ?", (int(message_id),)).fetchone()
            return self._row_to_message(row) if row is not None else None

    def list_messages(
        self,
        project: str,
        limit: int = 50,
        before_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """List canonical messages for a project in chronological ascending order."""
        pname = (project or "default").strip() or "default"
        lim = max(1, min(int(limit), 500))
        with self._connect() as conn:
            if before_id is not None:
                rows = conn.execute(
                    """
                    SELECT * FROM messages
                    WHERE project = ? AND id < ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (pname, int(before_id), lim),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM messages
                    WHERE project = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (pname, lim),
                ).fetchall()
        items = [self._row_to_message(r) for r in reversed(rows)]
        return items

    def get_message_stats(self) -> Dict[str, Any]:
        """Return total row count, per-project counts, and SQLite file size in bytes."""
        with self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
            per_project: Dict[str, int] = {}
            for r in conn.execute("SELECT project, COUNT(*) AS cnt FROM messages GROUP BY project ORDER BY cnt DESC"):
                per_project[str(r["project"])] = int(r["cnt"])
        try:
            db_bytes = self.db_path.stat().st_size if self.db_path.is_file() else 0
        except OSError:
            db_bytes = 0
        return {
            "total_messages": total,
            "db_size_bytes": db_bytes,
            "per_project": per_project,
        }

    def prune_messages_per_project(
        self,
        max_per_project: int,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Prune oldest chat messages beyond max_per_project for each project.

        Does not touch agy conversation files or active session state.
        Setting max_per_project <= 0 disables pruning.
        """
        cap = int(max_per_project or 0)
        if cap <= 0:
            return {"deleted": 0, "per_project": {}, "dry_run": bool(dry_run)}

        deleted_by_project: Dict[str, int] = {}
        total_deleted = 0
        with self._connect() as conn:
            projects = [str(r[0]) for r in conn.execute("SELECT DISTINCT project FROM messages").fetchall()]
            for proj in projects:
                cnt = int(conn.execute("SELECT COUNT(*) FROM messages WHERE project = ?", (proj,)).fetchone()[0])
                excess = cnt - cap
                if excess <= 0:
                    continue
                deleted_by_project[proj] = excess
                total_deleted += excess
                if not dry_run:
                    conn.execute(
                        """
                        DELETE FROM messages
                        WHERE project = ? AND id NOT IN (
                            SELECT id FROM messages WHERE project = ? ORDER BY id DESC LIMIT ?
                        )
                        """,
                        (proj, proj, cap),
                    )
        if total_deleted > 0 and not dry_run:
            try:
                with self._connect() as conn:
                    conn.execute("VACUUM")
            except Exception as e:
                logger.debug("SQLite VACUUM after prune skipped: %s", e)
        return {
            "deleted": total_deleted,
            "per_project": deleted_by_project,
            "dry_run": bool(dry_run),
        }

    def migrate_legacy_chat_history(self, json_path: str | Path) -> int:
        """One-time import of legacy web_chat_history.json entries into SQLite messages."""
        legacy = Path(json_path).expanduser()
        if not legacy.is_file():
            return 0
        try:
            raw = json.loads(legacy.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning("Failed reading legacy chat history %s: %s", legacy, e)
            return 0
        if not isinstance(raw, dict):
            return 0

        imported = 0
        with self._connect() as conn:
            for pname, entries in raw.items():
                if not isinstance(entries, list) or not entries:
                    continue
                cnt_row = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM messages WHERE project = ?",
                    (str(pname),),
                ).fetchone()
                if cnt_row and int(cnt_row["cnt"]) > 0:
                    continue
                for item in entries:
                    if not isinstance(item, dict):
                        continue
                    txt = str(item.get("text") or "").strip()
                    if not txt:
                        continue
                    role = "user" if item.get("role") == "user" else "assistant"
                    src = str(item.get("source") or "web").strip().lower()
                    ts = float(item.get("timestamp") or time.time())
                    conn.execute(
                        """
                        INSERT INTO messages (
                            project, chat_id, conversation_id, turn_id, role, source,
                            content, raw_content, reports_json, actions_json, voice_json, tools_json,
                            duration_ms, tokens, status, created_at
                        ) VALUES (?, 0, '', '', ?, ?, ?, '', '[]', '[]', '{}', '[]', 0, 0, 'completed', ?)
                        """,
                        (str(pname), role, src, txt[:24000], ts),
                    )
                    imported += 1

        try:
            migrated_path = legacy.with_name(legacy.name + ".migrated")
            os.replace(legacy, migrated_path)
            _chmod_0600(migrated_path)
        except OSError as e:
            logger.warning("Failed renaming legacy chat history %s: %s", legacy, e)
        return imported

    def count_recent_notifications(self, project: str, window_seconds: float = 3600.0) -> int:
        """Count delivered notifications sent by a project within the trailing window."""
        cutoff = time.time() - max(1.0, float(window_seconds))
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM events
                WHERE source_project = ? AND event_type = 'notify' AND delivered = 1 AND timestamp >= ?
                """,
                (project.strip(), cutoff),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def build_digest_data(
        self,
        window_hours: float = 24.0,
        scheduled_tasks: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """Aggregate project statuses, schedule run stats, alerts, and IPC events for a system digest."""
        now = time.time()
        hrs = max(0.1, float(window_hours))
        since_ts = now - hrs * 3600.0
        projects = self.list_projects()
        tasks = list(scheduled_tasks or [])

        tasks_by_project: Dict[str, List[Any]] = {}
        for t in tasks:
            proj = getattr(t, "project", None) or (t.get("project") if isinstance(t, dict) else "default")
            tasks_by_project.setdefault(str(proj), []).append(t)

        with self._connect() as conn:
            run_rows = conn.execute(
                "SELECT * FROM schedule_runs WHERE started_at >= ? ORDER BY started_at DESC",
                (since_ts,),
            ).fetchall()
            runs = [self._row_to_run(r) for r in run_rows]

            event_rows = conn.execute(
                "SELECT * FROM events WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT 200",
                (since_ts,),
            ).fetchall()
            events = [self._row_to_event(r) for r in event_rows]

        counts = {
            "total": len(projects),
            "active": sum(1 for p in projects if p["status"] == "active"),
            "paused": sum(1 for p in projects if p["status"] == "paused"),
            "stopped": sum(1 for p in projects if p["status"] == "stopped"),
            "enabled_schedules": sum(
                1 for t in tasks if (getattr(t, "enabled", True) if not isinstance(t, dict) else t.get("enabled", True))
            ),
            "runs_total": len(runs),
            "runs_success": sum(1 for r in runs if r["status"] == "SUCCESS"),
            "runs_error": sum(1 for r in runs if r["status"] == "ERROR"),
            "runs_skipped": sum(1 for r in runs if r["status"] == "SKIPPED"),
            "alerts_count": sum(1 for e in events if e["level"] in ("alert", "error", "warning")),
            "ipc_count": sum(1 for e in events if e["event_type"] == "ipc"),
        }

        per_project: List[Dict[str, Any]] = []
        for p in projects:
            pname = p["name"]
            p_runs = [r for r in runs if r["project"] == pname]
            p_events = [e for e in events if e["source_project"] == pname]
            p_tasks = tasks_by_project.get(pname, [])
            enabled_cnt = sum(
                1 for t in p_tasks if (getattr(t, "enabled", True) if not isinstance(t, dict) else t.get("enabled", True))
            )
            per_project.append(
                {
                    "name": pname,
                    "status": p["status"],
                    "comm_mode": p["comm_mode"],
                    "role": p["role"],
                    "last_state": p["last_state"],
                    "last_summary": p["last_summary"],
                    "last_heartbeat_at": p["last_heartbeat_at"],
                    "schedules_total": len(p_tasks),
                    "schedules_enabled": enabled_cnt,
                    "runs_success": sum(1 for r in p_runs if r["status"] == "SUCCESS"),
                    "runs_error": sum(1 for r in p_runs if r["status"] == "ERROR"),
                    "notify_count": sum(1 for e in p_events if e["event_type"] == "notify"),
                }
            )

        notable_events = [
            e
            for e in events
            if e["event_type"] in ("notify", "ipc", "control", "schedule_op") or e["level"] in ("alert", "error", "warning")
        ][:15]

        return {
            "generated_at": now,
            "window_hours": hrs,
            "counts": counts,
            "projects": per_project,
            "notable_events": notable_events,
            "recent_runs": runs[:15],
        }


def _ensure_workspace_gitignore(root: Path, project_type: str = "project") -> bool:
    """Safely ensure runtime-generated bus rule and .project/ or .bot/ dirs are gitignored."""
    norm_type = "bot" if str(project_type or "").strip().lower() == "bot" else "project"
    runtime_dir_entry = ".bot/" if norm_type == "bot" else ".project/"
    required_entries = [
        ".agents/rules/agy-bus.md",
        runtime_dir_entry,
    ]
    gi = root / ".gitignore"
    existing_text = ""
    if gi.is_file():
        try:
            existing_text = gi.read_text(encoding="utf-8")
        except OSError:
            return False
    existing_lines = {line.strip() for line in existing_text.splitlines() if line.strip() and not line.strip().startswith("#")}
    missing = [e for e in required_entries if e not in existing_lines]
    if not missing:
        return False

    addition = "\n# agy-telegram runtime rule & local state\n" + "\n".join(missing) + "\n"
    if existing_text and not existing_text.endswith("\n"):
        addition = "\n" + addition
    try:
        gi.write_text(existing_text + addition, encoding="utf-8")
        return True
    except OSError:
        return False


def _load_rule_template(project_type: str) -> str:
    """Load templates/bot.md or templates/project.md from the agy-telegram repository."""
    norm_type = "bot" if str(project_type or "").strip().lower() == "bot" else "project"
    tmpl_dir = Path(__file__).resolve().parent.parent / "templates"
    tmpl_file = tmpl_dir / ("bot.md" if norm_type == "bot" else "project.md")
    if tmpl_file.is_file():
        return tmpl_file.read_text(encoding="utf-8")
    return (
        "# agy-telegram Control Plane & Bus Integration\n\n"
        "- **Registered Project Name:** `{{PROJECT_NAME}}`\n"
        "- **Workspace Type:** `" + norm_type + "`\n"
        "- **Bus CLI Command:** `{{CLI_COMMAND}}`{{FALLBACK_CLI_NOTE}}\n"
        "- Run `{{CLI_COMMAND}} --help` for live capabilities.\n"
    )


def install_project_bus_rule(
    project_name: str,
    project_path: str | Path,
    cli_command: str = "agy-bus",
    fallback_cli_path: Optional[str] = None,
    project_type: str = "project",
    update_gitignore: bool = True,
) -> Path:
    """Render templates/project.md or templates/bot.md into .agents/rules/agy-bus.md.

    Never touches dynamic state inside .bot/ or .project/. Safely appends runtime
    entries to .gitignore when update_gitignore=True.
    """
    clean_name = (project_name or "").strip()
    if not clean_name:
        raise ValueError("Project name cannot be empty.")

    norm_type = "bot" if str(project_type or "").strip().lower() == "bot" else "project"
    root = Path(project_path).expanduser().resolve()
    rules_dir = root / ".agents" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    rule_file = rules_dir / "agy-bus.md"

    fallback_line = f" (fallback executable: `{fallback_cli_path}`)" if fallback_cli_path else ""
    template = _load_rule_template(norm_type)
    content = (
        template.replace("{{PROJECT_NAME}}", clean_name)
        .replace("{{CLI_COMMAND}}", cli_command)
        .replace("{{FALLBACK_CLI_NOTE}}", fallback_line)
    )
    rule_file.write_text(content, encoding="utf-8")

    if update_gitignore:
        _ensure_workspace_gitignore(root, project_type=norm_type)
    return rule_file


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect the agy-telegram SQLite Control Plane database.",
    )
    parser.add_argument(
        "--db",
        default="runtime/control_plane.db",
        help="Path to control_plane.db (default: runtime/control_plane.db)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output machine-readable JSON",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List registered projects and live states")

    ev_p = sub.add_parser("events", help="Show recent control/notify/heartbeat/ipc events")
    ev_p.add_argument("--project", default=None, help="Filter by project name")
    ev_p.add_argument("--type", dest="event_type", default=None, help="Filter by event_type")
    ev_p.add_argument("--limit", type=int, default=20, help="Max events to return")

    run_p = sub.add_parser("runs", help="Show recent scheduled task execution runs")
    run_p.add_argument("--project", default=None, help="Filter by project name")
    run_p.add_argument("--limit", type=int, default=20, help="Max runs to return")

    dig_p = sub.add_parser("digest", help="Show aggregated system digest summary")
    dig_p.add_argument("--hours", type=float, default=24.0, help="Trailing time window in hours (default: 24)")

    msg_p = sub.add_parser("messages", help="Show canonical shared chat messages for a project")
    msg_p.add_argument("--project", required=True, help="Project name")
    msg_p.add_argument("--limit", type=int, default=20, help="Max messages to return")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for inspecting the control plane database."""
    parser = _build_cli_parser()
    args = parser.parse_args(argv)
    db = ControlPlaneDB(args.db)

    if args.command == "list":
        data: Any = db.list_projects()
    elif args.command == "events":
        data = db.list_events(project=args.project, event_type=args.event_type, limit=args.limit)
    elif args.command == "runs":
        data = db.list_schedule_runs(project=args.project, limit=args.limit)
    elif args.command == "digest":
        data = db.build_digest_data(window_hours=args.hours)
    elif args.command == "messages":
        data = db.list_messages(project=args.project, limit=args.limit)
    else:
        parser.print_help()
        return 1

    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        if args.command == "list":
            if not data:
                print("No projects registered.")
            for p in data:
                print(
                    f"- {p['name']} [{p['status']} | {p['comm_mode']}] "
                    f"state={p['last_state']} path={p['path']}"
                    + (f" summary={p['last_summary']}" if p["last_summary"] else "")
                )
        elif args.command == "events":
            if not data:
                print("No events recorded.")
            for e in data:
                ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["timestamp"]))
                print(
                    f"[{ts_str}] {e['event_type']} {e['source_project']} -> {e['target']} "
                    f"({e['level']}, delivered={e['delivered']}): {e['title']} {e['summary']}".strip()
                )
        elif args.command == "runs":
            if not data:
                print("No scheduled runs recorded.")
            for r in data:
                ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["started_at"]))
                print(
                    f"[{ts_str}] {r['project']} {r['task_id']} ({r['kind']} {r['schedule']}) "
                    f"-> {r['status']} ({r['duration_ms']}ms)"
                )
        elif args.command == "digest":
            c = data["counts"]
            print(
                f"Projects: {c['total']} total ({c['active']} active, {c['paused']} paused, {c['stopped']} stopped) | "
                f"Runs ({args.hours}h): {c['runs_total']} ({c['runs_success']} ok, {c['runs_error']} err)"
            )
            for p in data["projects"]:
                print(f"  - {p['name']}: {p['status']} / {p['last_state']} — {p['last_summary'] or '(no summary)'}")
        elif args.command == "messages":
            if not data:
                print("No messages recorded.")
            for m in data:
                ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m["created_at"]))
                print(f"[{ts_str}] ({m['source']}) {m['role']}: {m['content'][:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
