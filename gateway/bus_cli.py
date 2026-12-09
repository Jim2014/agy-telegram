"""gateway/bus_cli.py — Pure-stdlib CLI client for the agy-telegram local bus.

Uses only Python standard library modules so any project environment can execute
it reliably without installing extra dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_SOCKET_PATH = str(Path(__file__).resolve().parent.parent / "runtime" / "bus.sock")


def resolve_default_socket() -> str:
    """Resolve the bus Unix domain socket path from AGY_BUS_SOCKET or default runtime path."""
    env_sock = os.getenv("AGY_BUS_SOCKET", "").strip()
    return env_sock or DEFAULT_SOCKET_PATH


def send_bus_request(
    socket_path: str | Path,
    payload: Dict[str, Any],
    timeout: float = 10.0,
) -> Dict[str, Any]:
    """Send a single JSON line request over the Unix domain socket and parse the JSON reply."""
    sock_str = str(Path(socket_path).expanduser())
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(max(0.5, float(timeout)))
    try:
        client.connect(sock_str)
        raw_out = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        client.sendall(raw_out)

        chunks: List[bytes] = []
        while True:
            data = client.recv(65536)
            if not data:
                break
            chunks.append(data)
            if b"\n" in data:
                break

        raw_in = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not raw_in:
            raise RuntimeError("Empty response received from agy-telegram bus server.")
        first_line = raw_in.splitlines()[0]
        parsed = json.loads(first_line)
        if not isinstance(parsed, dict):
            raise RuntimeError("Unexpected non-object JSON response from bus server.")
        return parsed
    finally:
        client.close()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agy-bus",
        description=(
            "agy-bus: Local Control Plane & Messaging Bus CLI for agy-telegram projects.\n"
            "Communicates over a local Unix domain socket (zero open network ports)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  agy-bus ping\n"
            "  agy-bus whoami\n"
            "  agy-bus heartbeat --state ok --summary \"Fetched 12 articles\"\n"
            "  agy-bus notify --level normal --title \"Build Done\" --message \"All tests passed\"\n"
            "  agy-bus notify --level alert --message \"Disk space below 5GB\"\n"
            "  agy-bus schedule list\n"
            "  agy-bus schedule add --every 30m --prompt \"Check unread items\" --kind heartbeat\n"
            "  agy-bus schedule pause <task_id>\n"
            "  agy-bus schedule delete <task_id>\n"
        ),
    )
    parser.add_argument(
        "--socket",
        default=resolve_default_socket(),
        help="Path to agy-telegram bus Unix socket (env: AGY_BUS_SOCKET)",
    )
    parser.add_argument(
        "--project",
        default="",
        help="Registered project name override (defaults to matching current working directory)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print raw JSON response",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Socket timeout in seconds (default: 10)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ping", help="Check whether the agy-telegram bus server is alive")
    sub.add_parser("whoami", help="Show the registered project record resolved for this caller")
    sub.add_parser("status", help="Show this project's control status, schedules, and recent runs")

    hb_p = sub.add_parser(
        "heartbeat",
        help="Report live state and summary to the agy-telegram Control Plane",
        description="Update this project's live state and status summary in control_plane.db.",
    )
    hb_p.add_argument(
        "--state",
        default="ok",
        choices=["idle", "running", "ok", "warning", "error"],
        help="Current project state (default: ok)",
    )
    hb_p.add_argument(
        "--summary",
        required=True,
        help="Concise summary of current activity or health status",
    )

    nt_p = sub.add_parser(
        "notify",
        help="Send a notification message to the user via Telegram",
        description="Push a silent, normal, or alert notification through the gateway.",
    )
    nt_p.add_argument(
        "--message",
        required=True,
        help="Notification message body",
    )
    nt_p.add_argument(
        "--title",
        default="",
        help="Optional short notification title",
    )
    nt_p.add_argument(
        "--level",
        default="normal",
        choices=["silent", "normal", "alert"],
        help="Delivery level: silent (DB only), normal, or alert (urgent) (default: normal)",
    )

    sub.add_parser(
        "host",
        help="Query the gateway's active network mode (lan/tailscale) and reachable host IP",
        description="Return the gateway's current LAN/Tailscale mode and reachable IPv4 host.",
    )

    svc_p = sub.add_parser(
        "service",
        help="Register this project's local web service port and short description",
        description="Store this project's web port/path/description in the gateway Control Plane.",
    )
    svc_p.add_argument("--port", type=int, required=True, help="Listening TCP port (0 to clear)")
    svc_p.add_argument("--path", default="/", help="URL path suffix (default: /)")
    svc_p.add_argument("--desc", default="", help="Short 1-line app description")

    sch_p = sub.add_parser(
        "schedule",
        help="Manage this project's own scheduled cron/heartbeat tasks",
        description="List, add, pause, resume, or delete scheduled tasks owned by this project.",
    )
    sch_sub = sch_p.add_subparsers(dest="schedule_cmd", required=True)

    sch_sub.add_parser("list", help="List scheduled tasks owned by this project")

    sch_add = sch_sub.add_parser(
        "add",
        help="Register a new scheduled task for this project",
        description="Create a recurring interval (e.g. '15m', '6h') or 5-field POSIX cron schedule.",
    )
    sch_add.add_argument(
        "--every",
        required=True,
        help="Interval ('5m', '1h', '1d') or 5-field cron expression ('0 9 * * *')",
    )
    sch_add.add_argument(
        "--prompt",
        required=True,
        help="Instruction prompt executed when the schedule fires",
    )
    sch_add.add_argument(
        "--kind",
        default="cron",
        choices=["cron", "heartbeat"],
        help="Task kind: cron (always reports) or heartbeat (suppresses HEARTBEAT_OK) (default: cron)",
    )

    sch_pause = sch_sub.add_parser("pause", help="Pause one of this project's scheduled tasks")
    sch_pause.add_argument("task_id", help="Task ID to pause")

    sch_resume = sch_sub.add_parser("resume", help="Resume one of this project's scheduled tasks")
    sch_resume.add_argument("task_id", help="Task ID to resume")

    sch_del = sch_sub.add_parser("delete", help="Delete one of this project's scheduled tasks")
    sch_del.add_argument("task_id", help="Task ID to delete")

    return parser


def _build_request_payload(args: argparse.Namespace) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "cwd": os.getcwd(),
    }
    if args.project:
        payload["project"] = args.project.strip()

    if args.command == "ping":
        payload["action"] = "ping"
    elif args.command == "host":
        payload["action"] = "host"
    elif args.command == "service":
        payload["action"] = "service"
        payload["port"] = args.port
        payload["path"] = args.path
        payload["desc"] = args.desc
    elif args.command == "whoami":
        payload["action"] = "whoami"
    elif args.command == "status":
        payload["action"] = "status"
    elif args.command == "heartbeat":
        payload["action"] = "heartbeat"
        payload["state"] = args.state
        payload["summary"] = args.summary
    elif args.command == "notify":
        payload["action"] = "notify"
        payload["level"] = args.level
        payload["title"] = args.title
        payload["message"] = args.message
    elif args.command == "schedule":
        if args.schedule_cmd == "list":
            payload["action"] = "schedule_list"
        elif args.schedule_cmd == "add":
            payload["action"] = "schedule_add"
            payload["schedule"] = args.every
            payload["prompt"] = args.prompt
            payload["kind"] = args.kind
        elif args.schedule_cmd == "pause":
            payload["action"] = "schedule_pause"
            payload["task_id"] = args.task_id
        elif args.schedule_cmd == "resume":
            payload["action"] = "schedule_resume"
            payload["task_id"] = args.task_id
        elif args.schedule_cmd == "delete":
            payload["action"] = "schedule_delete"
            payload["task_id"] = args.task_id
    return payload


def _format_human_output(command: str, subcmd: Optional[str], resp: Dict[str, Any]) -> str:
    if command == "ping":
        return f"OK (agy-bus v{resp.get('version', '1.0')}, projects={resp.get('projects_count', 0)})"

    if command == "host":
        return (
            f"Mode: {resp.get('mode', 'lan')} | Host: {resp.get('host', '')} | "
            f"LAN: {resp.get('lan_ip', '')} | Tailscale: {resp.get('tailscale_ip') or '(unavailable)'}"
        )

    if command == "service":
        return (
            f"Registered service for '{resp.get('project')}': "
            f"port={resp.get('service_port')} path={resp.get('service_path')} "
            f"desc={resp.get('service_desc') or '(none)'}"
        )

    if command == "whoami":
        p = resp.get("project", {})
        return (
            f"Project: {p.get('name')} | Status: {p.get('status')} | Mode: {p.get('comm_mode')} | "
            f"State: {p.get('last_state')} | Path: {p.get('path')}"
        )

    if command == "heartbeat":
        return (
            f"Heartbeat recorded for '{resp.get('project')}' "
            f"(state={resp.get('state')}, control_status={resp.get('control_status')})."
        )

    if command == "notify":
        if resp.get("delivered"):
            return f"Notification delivered to Telegram from '{resp.get('project')}' (level={resp.get('level')})."
        return f"Notification logged silently in Control Plane for '{resp.get('project')}'."

    if command == "status":
        p = resp.get("project", {})
        schedules = resp.get("schedules", [])
        runs = resp.get("recent_runs", [])
        lines = [
            f"Project: {p.get('name')} [{p.get('status')} | {p.get('comm_mode')}]",
            f"State: {p.get('last_state')} | Summary: {p.get('last_summary') or '(none)'}",
            f"Schedules ({len(schedules)}):",
        ]
        for t in schedules:
            flag = "enabled" if t.get("enabled") else "paused"
            lines.append(f"  - {t.get('task_id')} [{t.get('kind')} | {flag}] {t.get('schedule')} :: {t.get('prompt')}")
        if runs:
            lines.append(f"Recent runs ({len(runs)}):")
            for r in runs:
                ts_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(r.get("started_at", 0))))
                lines.append(f"  - [{ts_str}] {r.get('task_id')} -> {r.get('status')} ({r.get('duration_ms')}ms)")
        return "\n".join(lines)

    if command == "schedule":
        if subcmd == "list":
            tasks = resp.get("tasks", [])
            if not tasks:
                return f"No scheduled tasks for project '{resp.get('project')}'."
            lines = [f"Scheduled tasks for '{resp.get('project')}' ({len(tasks)}):"]
            for t in tasks:
                flag = "enabled" if t.get("enabled") else "paused"
                lines.append(
                    f"  - {t.get('task_id')} [{t.get('kind')} | {flag}] "
                    f"schedule={t.get('schedule')} runs={t.get('run_count', 0)} :: {t.get('prompt')}"
                )
            return "\n".join(lines)
        if subcmd == "delete":
            return f"Deleted scheduled task '{resp.get('deleted')}' for project '{resp.get('project')}'."
        t = resp.get("task") or {}
        return (
            f"Schedule {subcmd} OK: id={t.get('task_id')} kind={t.get('kind')} "
            f"schedule={t.get('schedule')} enabled={t.get('enabled')}"
        )

    return json.dumps(resp, ensure_ascii=False)


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for agy-bus."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    payload = _build_request_payload(args)

    try:
        resp = send_bus_request(args.socket, payload, timeout=args.timeout)
    except (FileNotFoundError, ConnectionRefusedError, TimeoutError, OSError) as e:
        err_obj = {
            "ok": False,
            "error": f"Cannot reach agy-telegram bus socket at '{args.socket}': {e}. Ensure agy-telegram gateway is running.",
        }
        if args.json:
            print(json.dumps(err_obj, ensure_ascii=False))
        else:
            print(f"Error: {err_obj['error']}", file=sys.stderr)
        return 2
    except Exception as e:
        err_obj = {"ok": False, "error": str(e)}
        if args.json:
            print(json.dumps(err_obj, ensure_ascii=False))
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(resp, indent=2, ensure_ascii=False))
        return 0 if resp.get("ok") else 1

    if not resp.get("ok"):
        print(f"Error: {resp.get('error', 'Unknown bus error')}", file=sys.stderr)
        return 1

    subcmd = getattr(args, "schedule_cmd", None)
    print(_format_human_output(args.command, subcmd, resp))
    return 0


if __name__ == "__main__":
    sys.exit(main())
