"""gateway/maintenance.py — Lightweight Size-Based Storage & Maintenance Manager.

Manages three independent storage pools without modifying any project source directory
or injecting extra prompt protocols:
1. Idle `agy` conversation files >= `agy_compact_max_mb` (via `agy conversations compact -y`).
2. Gateway SQLite UI chat history (`control_plane.db` `messages` table) capped at
   `db_messages_max_per_project` newest rows per project.
3. Temporary gateway caches under `runtime/{voice,documents,artifacts}` capped at
   `runtime_cache_max_mb` total (evicting oldest files first).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

CACHE_SUBDIRS = ("voice", "documents", "artifacts")

SETTING_KEY_ENABLED = "maintenance_enabled"
SETTING_KEY_COMPACT_MAX_MB = "agy_compact_max_mb"
SETTING_KEY_COMPACT_IDLE_SEC = "agy_compact_idle_seconds"
SETTING_KEY_DB_MAX_MSGS = "db_messages_max_per_project"
SETTING_KEY_CACHE_MAX_MB = "runtime_cache_max_mb"

_COMPACT_LINE_RE = re.compile(
    r"^\s*([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s+"
    r"([0-9]+(?:\.[0-9]+)?)\s*(B|KB|MB|GB)\s+(\S+)",
    re.IGNORECASE,
)

_UNIT_TO_MB = {
    "B": 1.0 / (1024.0 * 1024.0),
    "KB": 1.0 / 1024.0,
    "MB": 1.0,
    "GB": 1024.0,
}

ReleaseBridgeFn = Callable[[str], Awaitable[bool]]
ActiveConvIdsFn = Callable[[], Set[str]]


def parse_compact_dry_run_output(text: str) -> List[Dict[str, Any]]:
    """Parse `agy conversations compact --dry-run` output into structured entries."""
    items: List[Dict[str, Any]] = []
    for line in (text or "").splitlines():
        m = _COMPACT_LINE_RE.match(line)
        if not m:
            continue
        conv_id, size_str, unit, modified = m.groups()
        size_mb = float(size_str) * _UNIT_TO_MB.get(unit.upper(), 1.0)
        items.append(
            {
                "conversation_id": conv_id,
                "size_mb": round(size_mb, 2),
                "modified": modified,
            }
        )
    return items


def _scan_cache_files(runtime_dir: Path) -> Dict[str, Any]:
    """Scan runtime/{voice,documents,artifacts} regular files without deleting anything."""
    files: List[Tuple[float, int, str, Path]] = []
    breakdown: Dict[str, int] = {sub: 0 for sub in CACHE_SUBDIRS}
    total_bytes = 0
    for sub in CACHE_SUBDIRS:
        sub_path = runtime_dir / sub
        if not sub_path.is_dir():
            continue
        for p in sub_path.rglob("*"):
            try:
                if not p.is_file() or p.is_symlink():
                    continue
                st = p.stat()
            except OSError:
                continue
            size = int(st.st_size)
            breakdown[sub] += size
            total_bytes += size
            files.append((float(st.st_mtime), size, sub, p))
    files.sort(key=lambda item: item[0])  # oldest first
    return {
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024.0 * 1024.0), 2),
        "file_count": len(files),
        "breakdown_mb": {k: round(v / (1024.0 * 1024.0), 2) for k, v in breakdown.items()},
        "files": files,
    }


def prune_runtime_caches(
    runtime_dir: Path,
    max_mb: float,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Evict oldest files in runtime/{voice,documents,artifacts} until total <= max_mb."""
    cap_mb = float(max_mb or 0.0)
    scan = _scan_cache_files(runtime_dir)
    if cap_mb <= 0:
        return {
            "deleted_files": 0,
            "freed_mb": 0.0,
            "before_mb": scan["total_mb"],
            "after_mb": scan["total_mb"],
            "dry_run": bool(dry_run),
        }

    cap_bytes = int(cap_mb * 1024.0 * 1024.0)
    remaining = int(scan["total_bytes"])
    deleted_files = 0
    freed_bytes = 0

    for _mtime, size, _sub, path in scan["files"]:
        if remaining <= cap_bytes:
            break
        if not dry_run:
            try:
                path.unlink(missing_ok=True)
            except OSError as e:
                logger.debug("Failed deleting cache file %s: %s", path, e)
                continue
        remaining -= size
        freed_bytes += size
        deleted_files += 1

    return {
        "deleted_files": deleted_files,
        "freed_mb": round(freed_bytes / (1024.0 * 1024.0), 2),
        "before_mb": scan["total_mb"],
        "after_mb": round(max(0, remaining) / (1024.0 * 1024.0), 2),
        "dry_run": bool(dry_run),
    }


class MaintenanceManager:
    """Periodic background & on-demand storage maintenance controller."""

    def __init__(
        self,
        config: Any,
        control_plane: Any,
        runtime_dir: Optional[Path] = None,
        state_file: Optional[Path] = None,
        check_interval_seconds: int = 3600,
        release_bridge_by_conv: Optional[ReleaseBridgeFn] = None,
        get_busy_conv_ids: Optional[ActiveConvIdsFn] = None,
    ) -> None:
        self.config = config
        self.control_plane = control_plane
        self.runtime_dir = Path(runtime_dir or "runtime")
        self.state_file = Path(state_file) if state_file else (self.runtime_dir / "maintenance_state.json")
        self.check_interval_seconds = max(60, int(check_interval_seconds))
        self.release_bridge_by_conv = release_bridge_by_conv
        self.get_busy_conv_ids = get_busy_conv_ids
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._state: Dict[str, Any] = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        if not self.state_file.is_file():
            return {"compacted": {}, "last_run_at": None, "last_summary": {}}
        try:
            raw = json.loads(self.state_file.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw.setdefault("compacted", {})
                raw.setdefault("last_run_at", None)
                raw.setdefault("last_summary", {})
                return raw
        except Exception:
            pass
        return {"compacted": {}, "last_run_at": None, "last_summary": {}}

    def _save_state(self) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._state, indent=2), encoding="utf-8")
            tmp.replace(self.state_file)
        except Exception as e:
            logger.debug("Failed saving maintenance state: %s", e)

    def get_settings(self) -> Dict[str, Any]:
        """Return effective maintenance settings (SQLite overrides Config defaults)."""
        cp = self.control_plane
        raw_enabled = cp.get_setting(SETTING_KEY_ENABLED, "")
        if raw_enabled in ("true", "1", "yes"):
            enabled = True
        elif raw_enabled in ("false", "0", "no"):
            enabled = False
        else:
            enabled = bool(getattr(self.config, "auto_maintenance_enabled", True))

        def _get_int(key: str, default_attr: str, fallback: int) -> int:
            raw = cp.get_setting(key, "")
            if raw != "":
                try:
                    return max(0, int(raw))
                except ValueError:
                    pass
            return max(0, int(getattr(self.config, default_attr, fallback)))

        return {
            "enabled": enabled,
            "agy_compact_max_mb": _get_int(SETTING_KEY_COMPACT_MAX_MB, "agy_compact_max_mb", 20),
            "agy_compact_idle_seconds": _get_int(SETTING_KEY_COMPACT_IDLE_SEC, "agy_compact_idle_seconds", 1800),
            "db_messages_max_per_project": _get_int(SETTING_KEY_DB_MAX_MSGS, "db_messages_max_per_project", 500),
            "runtime_cache_max_mb": _get_int(SETTING_KEY_CACHE_MAX_MB, "runtime_cache_max_mb", 100),
        }

    def update_settings(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        """Persist validated maintenance setting overrides into ControlPlaneDB."""
        cp = self.control_plane
        if "enabled" in patch:
            cp.set_setting(SETTING_KEY_ENABLED, "true" if bool(patch["enabled"]) else "false")
        for key, setting_key in (
            ("agy_compact_max_mb", SETTING_KEY_COMPACT_MAX_MB),
            ("agy_compact_idle_seconds", SETTING_KEY_COMPACT_IDLE_SEC),
            ("db_messages_max_per_project", SETTING_KEY_DB_MAX_MSGS),
            ("runtime_cache_max_mb", SETTING_KEY_CACHE_MAX_MB),
        ):
            if key in patch and patch[key] is not None and str(patch[key]).strip() != "":
                try:
                    val = max(0, int(patch[key]))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid integer for '{key}': {patch[key]}") from exc
                cp.set_setting(setting_key, str(val))
        return self.get_settings()

    async def _run_agy_cmd(self, args: List[str], timeout: int = 60) -> Tuple[int, str, str]:
        agy_bin = self.config.get_resolved_agy_bin()
        proc = await asyncio.create_subprocess_exec(
            agy_bin,
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            return 124, "", f"Timed out running agy {' '.join(args)}"
        return (
            int(proc.returncode or 0),
            (stdout_b or b"").decode("utf-8", errors="replace").strip(),
            (stderr_b or b"").decode("utf-8", errors="replace").strip(),
        )

    async def scan_agy_conversations(self) -> Dict[str, Any]:
        """Inspect compactable idle `agy` conversations via `agy conversations compact --dry-run`."""
        try:
            rc, out, err = await self._run_agy_cmd(["conversations", "compact", "--dry-run"], timeout=30)
        except Exception as e:
            return {"ok": False, "error": str(e), "count": 0, "total_mb": 0.0, "items": []}
        combined = "\n".join(x for x in (out, err) if x)
        if rc != 0 and not out:
            return {"ok": False, "error": combined or f"exit {rc}", "count": 0, "total_mb": 0.0, "items": []}
        items = parse_compact_dry_run_output(combined)
        total_mb = round(sum(float(i["size_mb"]) for i in items), 2)
        return {"ok": True, "count": len(items), "total_mb": total_mb, "items": items}

    async def get_status(self) -> Dict[str, Any]:
        """Return current settings alongside live storage usage across all three pools."""
        agy_scan = await self.scan_agy_conversations()
        db_stats = self.control_plane.get_message_stats()
        cache_scan = _scan_cache_files(self.runtime_dir)
        return {
            "settings": self.get_settings(),
            "usage": {
                "agy_conversations": {
                    "ok": agy_scan["ok"],
                    "count": agy_scan["count"],
                    "total_mb": agy_scan["total_mb"],
                    "items": agy_scan["items"][:20],
                },
                "database": {
                    "total_messages": db_stats["total_messages"],
                    "size_mb": round(db_stats["db_size_bytes"] / (1024.0 * 1024.0), 2),
                    "per_project": db_stats["per_project"],
                },
                "runtime_cache": {
                    "total_mb": cache_scan["total_mb"],
                    "file_count": cache_scan["file_count"],
                    "breakdown_mb": cache_scan["breakdown_mb"],
                },
            },
            "last_run_at": self._state.get("last_run_at"),
            "last_summary": self._state.get("last_summary") or {},
        }

    async def run_once(self, dry_run: bool = False) -> Dict[str, Any]:
        """Execute (or preview) one maintenance pass across all three storage pools."""
        settings = self.get_settings()
        compact_max_mb = int(settings["agy_compact_max_mb"])
        db_max_msgs = int(settings["db_messages_max_per_project"])
        cache_max_mb = int(settings["runtime_cache_max_mb"])

        # 1. Idle `agy` conversation compaction (size-based + deduped by size/modified)
        agy_result: Dict[str, Any] = {
            "matched": 0,
            "compacted": 0,
            "skipped_busy": 0,
            "skipped_unchanged": 0,
            "errors": [],
            "ids": [],
            "dry_run": bool(dry_run),
        }
        if compact_max_mb > 0:
            scan = await self.scan_agy_conversations()
            if scan["ok"]:
                busy_ids = self.get_busy_conv_ids() if self.get_busy_conv_ids else set()
                compacted_map = self._state.setdefault("compacted", {})
                candidates = [i for i in scan["items"] if float(i["size_mb"]) >= float(compact_max_mb)]
                agy_result["matched"] = len(candidates)
                for item in candidates:
                    cid = str(item["conversation_id"])
                    if cid in busy_ids:
                        agy_result["skipped_busy"] += 1
                        continue
                    sig = f"{item['size_mb']}|{item['modified']}"
                    if compacted_map.get(cid) == sig:
                        agy_result["skipped_unchanged"] += 1
                        continue
                    agy_result["ids"].append(cid)
                    if dry_run:
                        agy_result["compacted"] += 1
                        continue
                    if self.release_bridge_by_conv is not None:
                        try:
                            await self.release_bridge_by_conv(cid)
                        except Exception as e:
                            logger.debug("release_bridge_by_conv(%s) skipped: %s", cid, e)
                    rc, out, err = await self._run_agy_cmd(["conversations", "compact", "-y", cid], timeout=60)
                    combined = "\n".join(x for x in (out, err) if x)
                    if rc == 0 and "open in another process" not in combined.lower():
                        agy_result["compacted"] += 1
                        compacted_map[cid] = sig
                    else:
                        agy_result["errors"].append(f"{cid[:8]}: {combined or f'exit {rc}'}")
            else:
                agy_result["errors"].append(str(scan.get("error") or "scan failed"))

        # 2. Gateway SQLite UI chat history pruning (per-project newest N)
        db_result = self.control_plane.prune_messages_per_project(db_max_msgs, dry_run=dry_run)

        # 3. Runtime temporary caches (`voice`, `documents`, `artifacts`)
        cache_result = prune_runtime_caches(self.runtime_dir, max_mb=float(cache_max_mb), dry_run=dry_run)

        summary = {
            "dry_run": bool(dry_run),
            "timestamp": time.time(),
            "agy": agy_result,
            "database": db_result,
            "runtime_cache": cache_result,
        }
        if not dry_run:
            self._state["last_run_at"] = summary["timestamp"]
            self._state["last_summary"] = summary
            self._save_state()
        return summary

    def start(self) -> None:
        """Start the periodic background maintenance loop."""
        if self._task is not None and not self._task.done():
            return
        self._running = True
        self._task = asyncio.create_task(self._loop(), name="agy-storage-maintenance")
        logger.info("Storage maintenance loop started (interval=%ss)", self.check_interval_seconds)

    async def stop(self) -> None:
        """Stop the background maintenance loop cleanly."""
        self._running = False
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None

    async def _loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(self.check_interval_seconds)
                if not self._running:
                    break
                if not self.get_settings()["enabled"]:
                    continue
                res = await self.run_once(dry_run=False)
                if (
                    res["agy"]["compacted"]
                    or res["database"]["deleted"]
                    or res["runtime_cache"]["deleted_files"]
                ):
                    logger.info(
                        "Maintenance pass: agy_compacted=%d db_pruned=%d cache_deleted=%d (freed %.2f MB)",
                        res["agy"]["compacted"],
                        res["database"]["deleted"],
                        res["runtime_cache"]["deleted_files"],
                        res["runtime_cache"]["freed_mb"],
                    )
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning("Storage maintenance loop error: %s", e)


def _main() -> None:
    from gateway.config import Config
    from gateway.control_plane import ControlPlaneDB

    parser = argparse.ArgumentParser(description="Inspect or run agy-telegram storage maintenance.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true", help="Show current settings and storage usage")
    group.add_argument("--dry-run", action="store_true", help="Preview what maintenance would compact/delete")
    group.add_argument("--run", action="store_true", help="Execute one maintenance pass now")
    args = parser.parse_args()

    cfg = Config.load()
    cp = ControlPlaneDB(cfg.control_plane_db)
    mgr = MaintenanceManager(config=cfg, control_plane=cp, runtime_dir=Path("runtime"))

    if args.run:
        out = asyncio.run(mgr.run_once(dry_run=False))
    elif args.dry_run:
        out = asyncio.run(mgr.run_once(dry_run=True))
    else:
        out = asyncio.run(mgr.get_status())
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    _main()
