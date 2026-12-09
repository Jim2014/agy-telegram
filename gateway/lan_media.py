"""Read-only, token-scoped same-LAN HTTP media server with HTTP Range support."""

from __future__ import annotations

import argparse
from collections import OrderedDict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, urlparse

logger = logging.getLogger(__name__)

_EXTRA_MIME_TYPES: Dict[str, str] = {
    ".html": "text/html",
    ".htm": "text/html",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".bmp": "image/bmp",
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".stl": "model/stl",
    ".obj": "text/plain",
    ".3mf": "model/3mf",
    ".usdz": "model/vnd.usdz+zip",
    ".pdf": "application/pdf",
    ".zip": "application/zip",
    ".diff": "text/x-diff",
    ".patch": "text/x-diff",
    ".json": "application/json",
    ".md": "text/plain",
    ".txt": "text/plain",
    ".log": "text/plain",
    ".csv": "text/csv",
}

_MEDIA_PATH_RE = re.compile(r"^/m/([0-9a-f]{32})/[^/]+$")
_TOKEN_HEX_RE = re.compile(r"^[0-9a-f]{32}$")
_RANGE_HEADER_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def detect_lan_ip() -> str:
    """Detect the host's primary non-loopback IPv4 LAN address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.5)
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def detect_tailscale_ip(timeout: float = 1.5) -> Optional[str]:
    """Detect the host's Tailscale IPv4 address via the local tailscale CLI, or None."""
    ts_bin = shutil.which("tailscale")
    if not ts_bin:
        mac_app_bin = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
        if os.path.isfile(mac_app_bin) and os.access(mac_app_bin, os.X_OK):
            ts_bin = mac_app_bin
    if not ts_bin:
        return None
    try:
        proc = subprocess.run(
            [ts_bin, "ip", "-4"],
            capture_output=True,
            text=True,
            timeout=max(0.2, float(timeout)),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    for line in (proc.stdout or "").splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        try:
            socket.inet_aton(candidate)
            return candidate
        except OSError:
            continue
    return None


def resolve_gateway_network_info(
    control_plane: Any = None,
    public_host: str = "",
    bind_host: str = "",
) -> Dict[str, Any]:
    """Resolve the gateway's active host mode ('lan' or 'tailscale') and reachable IP."""
    override = ""
    if control_plane is not None and hasattr(control_plane, "get_setting"):
        val = str(control_plane.get_setting("web_ui_host_mode", "") or "").strip().lower()
        if val in ("lan", "tailscale"):
            override = val

    pub = _normalize_public_host(public_host)
    if override:
        mode = override
    elif pub.lower() == "tailscale":
        mode = "tailscale"
    else:
        mode = "lan"

    lan_ip = detect_lan_ip()
    ts_ip = detect_tailscale_ip() or ""

    if mode == "tailscale":
        host = ts_ip or lan_ip
    elif pub and pub.lower() not in ("tailscale", "lan", "auto"):
        host = pub
    elif (bind_host or "").strip().lower() in ("127.0.0.1", "localhost"):
        host = "127.0.0.1"
    else:
        host = lan_ip

    return {
        "mode": mode,
        "host": host,
        "lan_ip": lan_ip,
        "tailscale_ip": ts_ip or None,
    }


def _normalize_public_host(raw: str) -> str:
    """Strip optional http(s):// prefix, paths, and whitespace from a public host setting."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    for prefix in ("https://", "http://"):
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix):]
            break
    cleaned = cleaned.split("/", 1)[0].strip()
    return cleaned


def guess_media_mime_type(file_path: Path | str) -> str:
    """Return an accurate MIME type for HTML reports, media, 3D models, and code/text."""
    ext = Path(str(file_path)).suffix.lower()
    if ext in _EXTRA_MIME_TYPES:
        return _EXTRA_MIME_TYPES[ext]
    guessed, _ = mimetypes.guess_type(str(file_path))
    return guessed or "application/octet-stream"


def build_external_lan_url(
    target_path: Path,
    base_url: str,
    root_dir: str = "",
) -> Optional[str]:
    """Build a direct URL under an external file-share server if target_path sits within root_dir."""
    raw_base = (base_url or "").strip().rstrip("/")
    if not raw_base:
        return None
    if "{lan_ip}" in raw_base:
        raw_base = raw_base.replace("{lan_ip}", detect_lan_ip())
    if "{tailscale_ip}" in raw_base:
        raw_base = raw_base.replace("{tailscale_ip}", detect_tailscale_ip() or detect_lan_ip())

    try:
        resolved_target = Path(target_path).expanduser().resolve()
        if root_dir:
            resolved_root = Path(root_dir).expanduser().resolve()
            rel_posix = resolved_target.relative_to(resolved_root).as_posix()
        else:
            rel_posix = resolved_target.name
    except (OSError, ValueError):
        return None

    encoded_rel = "/".join(quote(part, safe="") for part in rel_posix.split("/") if part)
    return f"{raw_base}/{encoded_rel}"


def _parse_single_byte_range(range_header: str, file_size: int) -> Optional[Tuple[int, int]]:
    """Parse an HTTP single byte-range header against `file_size`. Returns None if unsatisfiable."""
    if file_size <= 0:
        return None
    match = _RANGE_HEADER_RE.match(range_header.strip())
    if not match:
        return None
    start_str, end_str = match.groups()
    if not start_str and not end_str:
        return None

    if not start_str:
        # Suffix range: bytes=-N
        suffix_len = int(end_str)
        if suffix_len <= 0:
            return None
        start = max(0, file_size - suffix_len)
        return start, file_size - 1

    start = int(start_str)
    end = int(end_str) if end_str else file_size - 1
    if start >= file_size or end < start:
        return None
    return start, min(end, file_size - 1)


class _QuietThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer with clean socket reuse and daemon worker threads."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: Tuple[str, int], handler_cls, owner: "LanMediaServer") -> None:
        self.owner = owner
        super().__init__(server_address, handler_cls)


class _CapabilityMediaHandler(BaseHTTPRequestHandler):
    """Read-only HTTP handler serving only registered capability tokens with Range support."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        logger.debug("LanMedia HTTP: " + format, *args)

    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Range, Content-Type")
        self.send_header("Access-Control-Expose-Headers", "Content-Range, Accept-Ranges, Content-Length")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self) -> None:
        self._serve_media(send_body=False)

    def do_GET(self) -> None:
        self._serve_media(send_body=True)

    def _send_common_media_headers(
        self,
        mime: str,
        is_download: bool,
        target_name: str,
    ) -> None:
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Range, Accept-Ranges, Content-Length")
        self.send_header("Cache-Control", "private, max-age=300")
        if is_download:
            ascii_name = (
                target_name.encode("ascii", "ignore")
                .decode("ascii")
                .replace('"', "")
                .replace("\\", "")
                .strip()
                or "download"
            )
            utf8_name = quote(target_name, safe="")
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
            )

    def _serve_media(self, send_body: bool) -> None:
        parsed_url = urlparse(self.path)
        m = _MEDIA_PATH_RE.match(parsed_url.path)
        if not m:
            self._send_plain(HTTPStatus.NOT_FOUND, b"Not found")
            return

        query_params = parse_qs(parsed_url.query)
        is_download = query_params.get("download", [""])[0].strip().lower() in ("1", "true", "yes")

        token = m.group(1)
        owner: LanMediaServer = self.server.owner  # type: ignore[attr-defined]
        target = owner.lookup_token(token)
        if target is None or not target.is_file():
            self._send_plain(HTTPStatus.NOT_FOUND, b"Not found")
            return

        try:
            file_size = target.stat().st_size
        except OSError:
            self._send_plain(HTTPStatus.NOT_FOUND, b"Unavailable")
            return

        mime = guess_media_mime_type(target)
        range_hdr = self.headers.get("Range")
        if range_hdr:
            parsed_range = _parse_single_byte_range(range_hdr, file_size)
            if parsed_range is None:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            start, end = parsed_range
            chunk_len = end - start + 1
            self.send_response(HTTPStatus.PARTIAL_CONTENT)
            self._send_common_media_headers(mime, is_download, target.name)
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.send_header("Content-Length", str(chunk_len))
            self.end_headers()
            if send_body:
                self._stream_file_range(target, start, chunk_len)
            return

        self.send_response(HTTPStatus.OK)
        self._send_common_media_headers(mime, is_download, target.name)
        self.send_header("Content-Length", str(file_size))
        self.end_headers()
        if send_body and file_size > 0:
            self._stream_file_range(target, 0, file_size)

    def _send_plain(self, status: HTTPStatus, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except OSError:
                pass

    def _stream_file_range(self, target: Path, start: int, remaining: int) -> None:
        buf_size = 64 * 1024
        try:
            with open(target, "rb") as f:
                if start > 0:
                    f.seek(start)
                while remaining > 0:
                    data = f.read(min(buf_size, remaining))
                    if not data:
                        break
                    self.wfile.write(data)
                    remaining -= len(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            # Client aborted/seeked mid-stream (normal for mobile video players)
            pass


class LanMediaServer:
    """Bounded LRU token-scoped HTTP server for same-network HTML media playback."""

    def __init__(
        self,
        bind_host: str = "0.0.0.0",
        port: int = 8766,
        max_entries: int = 256,
        store_file: Optional[Path | str] = None,
        public_host: str = "",
    ) -> None:
        self.bind_host = bind_host or "0.0.0.0"
        self.port = int(port)
        self.max_entries = max(1, int(max_entries))
        self.store_file: Optional[Path] = Path(store_file).expanduser() if store_file else None
        self.public_host = _normalize_public_host(public_host)
        self._lock = threading.Lock()
        self._tokens: OrderedDict[str, Path] = OrderedDict()
        self._path_to_token: Dict[str, str] = {}
        self._server: Optional[_QuietThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        if self.store_file is not None:
            self._load_store()

    def _load_store(self) -> None:
        """Load persisted token -> file mappings, pruning invalid or deleted files."""
        if self.store_file is None or not self.store_file.is_file():
            return
        try:
            raw = json.loads(self.store_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Failed to load LAN media token store %s: %s", self.store_file, exc)
            return

        entries: List[dict] = []
        if isinstance(raw, dict) and isinstance(raw.get("tokens"), list):
            entries = [e for e in raw["tokens"] if isinstance(e, dict)]

        pruned = False
        loaded: OrderedDict[str, Path] = OrderedDict()
        path_map: Dict[str, str] = {}
        for item in entries:
            tok = item.get("token")
            path_str = item.get("path")
            if not isinstance(tok, str) or not _TOKEN_HEX_RE.match(tok):
                pruned = True
                continue
            if not isinstance(path_str, str) or not path_str.strip():
                pruned = True
                continue
            try:
                resolved = Path(path_str).expanduser().resolve()
            except OSError:
                pruned = True
                continue
            if not resolved.is_file():
                pruned = True
                continue
            key = str(resolved)
            # Deduplicate repeated path entries by keeping the latest token
            old_tok = path_map.get(key)
            if old_tok and old_tok in loaded:
                del loaded[old_tok]
                pruned = True
            if tok in loaded:
                del loaded[tok]
            loaded[tok] = resolved
            path_map[key] = tok

        while len(loaded) > self.max_entries:
            old_tok, old_path = loaded.popitem(last=False)
            path_map.pop(str(old_path), None)
            pruned = True

        with self._lock:
            self._tokens = loaded
            self._path_to_token = path_map
            if pruned:
                self._save_store_locked()

    def _save_store_locked(self) -> None:
        """Persist current token mappings atomically with restrictive permissions (caller holds lock)."""
        if self.store_file is None:
            return
        payload = {
            "version": 1,
            "tokens": [
                {"token": tok, "path": str(path)}
                for tok, path in self._tokens.items()
            ],
        }
        tmp_path: Optional[Path] = None
        try:
            self.store_file.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self.store_file.parent),
                prefix=".lan_media_tokens_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                tmp_path = Path(tmp.name)
                json.dump(payload, tmp, ensure_ascii=False, indent=2)
            os.chmod(tmp_path, 0o600)
            os.replace(tmp_path, self.store_file)
        except OSError as exc:
            logger.warning("Failed to save LAN media token store %s: %s", self.store_file, exc)
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    @property
    def is_running(self) -> bool:
        return self._server is not None and self._thread is not None and self._thread.is_alive()

    def start(self) -> int:
        """Start the background LAN HTTP media server and return the bound TCP port."""
        if self.is_running and self._server is not None:
            return int(self._server.server_address[1])

        srv = _QuietThreadingHTTPServer(
            (self.bind_host, self.port),
            _CapabilityMediaHandler,
            owner=self,
        )
        self._server = srv
        self.port = int(srv.server_address[1])
        self._thread = threading.Thread(
            target=srv.serve_forever,
            name="agy-lan-media",
            daemon=True,
        )
        self._thread.start()
        return self.port

    def stop(self) -> None:
        """Shut down the LAN HTTP server cleanly."""
        srv = self._server
        thr = self._thread
        self._server = None
        self._thread = None
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            try:
                srv.server_close()
            except Exception:
                pass
        if thr is not None and thr.is_alive():
            thr.join(timeout=2.0)

    def lookup_token(self, token: str) -> Optional[Path]:
        """Resolve a capability token to its registered local file Path (or None)."""
        with self._lock:
            target = self._tokens.get(token)
            if target is not None:
                self._tokens.move_to_end(token)
            return target

    def resolve_public_host(self) -> str:
        """Resolve the host/IP embedded into generated media URLs."""
        if self.public_host:
            if self.public_host.lower() == "tailscale":
                return detect_tailscale_ip() or detect_lan_ip()
            return self.public_host
        if self.bind_host in ("127.0.0.1", "localhost"):
            return "127.0.0.1"
        return detect_lan_ip()

    def register_file(self, file_path: Path | str) -> Optional[str]:
        """Register an existing file and return its same-LAN streaming URL."""
        if not self.is_running:
            return None
        try:
            resolved = Path(file_path).expanduser().resolve()
        except OSError:
            return None
        if not resolved.is_file():
            return None

        key = str(resolved)
        with self._lock:
            token = self._path_to_token.get(key)
            if token and token in self._tokens:
                self._tokens.move_to_end(token)
            else:
                token = secrets.token_hex(16)
                self._tokens[token] = resolved
                self._path_to_token[key] = token
                while len(self._tokens) > self.max_entries:
                    old_tok, old_path = self._tokens.popitem(last=False)
                    self._path_to_token.pop(str(old_path), None)
            self._save_store_locked()

        host_ip = self.resolve_public_host()
        return f"http://{host_ip}:{self.port}/m/{token}/{quote(resolved.name, safe='')}"


def _run_self_test() -> int:
    import urllib.error
    import urllib.request

    with tempfile.TemporaryDirectory() as td:
        sample = Path(td) / "clip.mp4"
        sample.write_bytes(b"0123456789ABCDEF")
        store_path = Path(td) / "tokens.json"
        srv = LanMediaServer(bind_host="127.0.0.1", port=0, store_file=store_path)
        port = srv.start()
        try:
            url = srv.register_file(sample)
            assert url and f":{port}/m/" in url
            with urllib.request.urlopen(url, timeout=5) as resp:
                assert resp.status == 200
                assert resp.read() == b"0123456789ABCDEF"
                assert resp.headers.get("Accept-Ranges") == "bytes"
                assert resp.headers.get("Content-Type") == "video/mp4"

            with urllib.request.urlopen(f"{url}?download=1", timeout=5) as resp:
                assert resp.status == 200
                assert "attachment;" in (resp.headers.get("Content-Disposition") or "")

            req = urllib.request.Request(url, headers={"Range": "bytes=4-9"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                assert resp.status == 206
                assert resp.headers.get("Content-Range") == "bytes 4-9/16"
                assert resp.read() == b"456789"

            bad_url = f"http://127.0.0.1:{port}/m/{'0' * 32}/missing.mp4"
            try:
                urllib.request.urlopen(bad_url, timeout=5)
                raise AssertionError("Expected 404 for unknown token")
            except urllib.error.HTTPError as e:
                assert e.code == 404
        finally:
            srv.stop()

        # Verify persisted token works after restart
        token_part = url.split("/m/")[1].split("/")[0]
        srv2 = LanMediaServer(bind_host="127.0.0.1", port=0, store_file=store_path)
        assert srv2.lookup_token(token_part) == sample.resolve()
    print("LanMediaServer self-test passed!")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Same-LAN token-scoped HTTP media server")
    parser.add_argument("--self-test", action="store_true", help="Run built-in Range & security self-test")
    args = parser.parse_args()
    if args.self_test:
        sys.exit(_run_self_test())
    print(f"Detected LAN IP: {detect_lan_ip()}")
