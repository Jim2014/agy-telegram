"""Service port discovery, live TCP probing, and URL formatting for managed projects."""

from __future__ import annotations

import argparse
import json
import re
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional


SERVICE_FILE_CANDIDATES: tuple[str, ...] = (
    ".agy-service.json",
    ".agents/service.json",
)

SCAN_FILE_CANDIDATES: tuple[str, ...] = (
    "restart.sh",
    "start.sh",
    "run.sh",
    ".env",
    "package.json",
)

_PORT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?:--port|-p)\s*[=\s]?\s*(\d{4,5})\b"),
    re.compile(r"(?:APP_PORT|WEB_PORT|SERVER_PORT|PORT)\s*=\s*[\"']?(\d{4,5})[\"']?"),
    re.compile(r"0\.0\.0\.0:(\d{4,5})\b"),
    re.compile(r"127\.0\.0\.1:(\d{4,5})\b"),
    re.compile(r"localhost:(\d{4,5})\b"),
    re.compile(r"\bport\s*=\s*(\d{4,5})\b"),
)


def normalize_service_path(raw_path: str) -> str:
    """Normalize a service URL path so it always starts with '/'."""
    cleaned = (raw_path or "").strip()
    if not cleaned:
        return "/"
    return cleaned if cleaned.startswith("/") else f"/{cleaned}"


def is_port_listening(port: int, host: str = "127.0.0.1", timeout: float = 0.15) -> bool:
    """Return True if a local TCP service is accepting connections on port."""
    try:
        p = int(port)
    except (TypeError, ValueError):
        return False
    if p <= 0 or p > 65535:
        return False
    try:
        with socket.create_connection((host, p), timeout=max(0.05, float(timeout))):
            return True
    except OSError:
        return False


def read_project_service_file(project_path: str) -> Optional[Dict[str, Any]]:
    """Read an optional .agy-service.json or .agents/service.json descriptor."""
    raw = (project_path or "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser()
    if not root.is_dir():
        return None
    for rel in SERVICE_FILE_CANDIDATES:
        cand = root / rel
        if not cand.is_file():
            continue
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        try:
            port = int(data.get("port") or 0)
        except (TypeError, ValueError):
            port = 0
        if 1 <= port <= 65535:
            return {
                "port": port,
                "path": normalize_service_path(str(data.get("path") or "/")),
                "desc": str(data.get("desc") or data.get("description") or "").strip()[:160],
                "source": rel,
            }
    return None


def discover_project_service(project_path: str, exclude_ports: Optional[set[int]] = None) -> Optional[Dict[str, Any]]:
    """Discover a project's web port from service descriptor or common startup scripts."""
    from_file = read_project_service_file(project_path)
    if from_file:
        return from_file

    raw = (project_path or "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser()
    if not root.is_dir():
        return None

    excluded = set(exclude_ports or set())
    for fname in SCAN_FILE_CANDIDATES:
        fpath = root / fname
        if not fpath.is_file():
            continue
        try:
            text = fpath.read_text(encoding="utf-8", errors="ignore")[:32768]
        except OSError:
            continue
        for pat in _PORT_PATTERNS:
            for m in pat.finditer(text):
                try:
                    port = int(m.group(1))
                except (TypeError, ValueError):
                    continue
                if 1024 <= port <= 65535 and port not in excluded:
                    return {
                        "port": port,
                        "path": "/",
                        "desc": "",
                        "source": fname,
                    }
    return None


def build_service_urls(
    port: int,
    path: str = "/",
    lan_ip: str = "",
    tailscale_ip: Optional[str] = None,
) -> Dict[str, Optional[str]]:
    """Build LAN and optional Tailscale HTTP URLs for a project service."""
    norm_path = normalize_service_path(path)
    lan_url = f"http://{lan_ip}:{int(port)}{norm_path}" if lan_ip else None
    ts_url = f"http://{tailscale_ip}:{int(port)}{norm_path}" if tailscale_ip else None
    return {"lan_url": lan_url, "tailscale_url": ts_url}


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for testing service port discovery and probing."""
    parser = argparse.ArgumentParser(description="Discover and probe project web service ports")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_disc = sub.add_parser("discover", help="Discover service port in a project directory")
    p_disc.add_argument("path", help="Project directory path")

    p_probe = sub.add_parser("probe", help="Check if a local TCP port is listening")
    p_probe.add_argument("port", type=int, help="TCP port number")

    args = parser.parse_args(argv)
    if args.cmd == "discover":
        info = discover_project_service(args.path)
        if info:
            info["alive"] = is_port_listening(info["port"])
        print(json.dumps({"ok": True, "service": info}, indent=2, ensure_ascii=False))
        return 0
    alive = is_port_listening(args.port)
    print(json.dumps({"ok": True, "port": args.port, "alive": alive}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
