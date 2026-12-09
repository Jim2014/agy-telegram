"""Unit tests for gateway.lan_media token-scoped HTTP Range media server."""

import urllib.error
import urllib.request
from unittest.mock import patch

from gateway.lan_media import (
    LanMediaServer,
    build_external_lan_url,
    detect_tailscale_ip,
    guess_media_mime_type,
)


def test_lan_media_server_range_head_and_security(tmp_path):
    clip = tmp_path / "demo_clip.mp4"
    clip.write_bytes(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    unregistered = tmp_path / "secret.txt"
    unregistered.write_text("do-not-serve", encoding="utf-8")

    srv = LanMediaServer(bind_host="127.0.0.1", port=0)
    assert srv.register_file(clip) is None  # Server not started yet

    port = srv.start()
    try:
        assert srv.is_running is True
        url = srv.register_file(clip)
        assert url is not None
        assert url.startswith(f"http://127.0.0.1:{port}/m/")
        assert url.endswith("/demo_clip.mp4")

        # 1. Full GET returns 200 + Accept-Ranges + video/mp4
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("Content-Type") == "video/mp4"
            assert resp.headers.get("Accept-Ranges") == "bytes"
            assert resp.read() == b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

        # 2. Byte Range request returns 206 Partial Content with exact slice
        req_range = urllib.request.Request(url, headers={"Range": "bytes=10-15"})
        with urllib.request.urlopen(req_range, timeout=5) as resp:
            assert resp.status == 206
            assert resp.headers.get("Content-Range") == "bytes 10-15/36"
            assert resp.headers.get("Content-Length") == "6"
            assert resp.read() == b"ABCDEF"

        # 3. Unsatisfiable range returns 416
        req_oob = urllib.request.Request(url, headers={"Range": "bytes=999-1005"})
        try:
            urllib.request.urlopen(req_oob, timeout=5)
            raise AssertionError("Expected HTTP 416")
        except urllib.error.HTTPError as e:
            assert e.code == 416

        # 4. HEAD request returns headers with empty body
        req_head = urllib.request.Request(url, method="HEAD")
        with urllib.request.urlopen(req_head, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("Content-Length") == "36"
            assert resp.read() == b""

        # 5. Unknown tokens and arbitrary paths are rejected with 404
        for bad_url in (
            f"http://127.0.0.1:{port}/secret.txt",
            f"http://127.0.0.1:{port}/m/{'a' * 32}/demo_clip.mp4",
            f"http://127.0.0.1:{port}/m/short/demo_clip.mp4",
        ):
            try:
                urllib.request.urlopen(bad_url, timeout=5)
                raise AssertionError(f"Expected 404 for {bad_url}")
            except urllib.error.HTTPError as e:
                assert e.code == 404
    finally:
        srv.stop()
        assert srv.is_running is False


def test_lan_media_server_lru_eviction(tmp_path):
    f1 = tmp_path / "f1.mp4"
    f2 = tmp_path / "f2.mp4"
    f3 = tmp_path / "f3.mp4"
    for f in (f1, f2, f3):
        f.write_bytes(b"data")

    srv = LanMediaServer(bind_host="127.0.0.1", port=0, max_entries=2)
    srv.start()
    try:
        u1 = srv.register_file(f1)
        u2 = srv.register_file(f2)
        assert srv.register_file(f1) == u1  # Same path reuses existing token and refreshes LRU
        u3 = srv.register_file(f3)
        assert u2 and u3
        # f2 was oldest after f1 refresh -> evicted when f3 added
        tok2 = u2.split("/m/")[1].split("/")[0]
        tok1 = u1.split("/m/")[1].split("/")[0]
        assert srv.lookup_token(tok2) is None
        assert srv.lookup_token(tok1) == f1.resolve()
    finally:
        srv.stop()


def test_build_external_lan_url_and_mime_types(tmp_path):
    root = tmp_path / "shared"
    vid = root / "3d-model" / "out" / "turntable video.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"mp4")

    url = build_external_lan_url(vid, base_url="http://192.168.1.50:9423/", root_dir=str(root))
    assert url == "http://192.168.1.50:9423/3d-model/out/turntable%20video.mp4"

    # Outside root returns None
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"x")
    assert build_external_lan_url(outside, base_url="http://192.168.1.50:9423", root_dir=str(root)) is None

    assert guess_media_mime_type("render.mp4") == "video/mp4"
    assert guess_media_mime_type("mesh.glb") == "model/gltf-binary"
    assert guess_media_mime_type("shot.png") == "image/png"
    assert guess_media_mime_type("patch.diff") == "text/x-diff"


def test_lan_media_server_persists_tokens_across_restart(tmp_path):
    store_file = tmp_path / "lan_media_tokens.json"
    kept = tmp_path / "kept.mp4"
    deleted = tmp_path / "deleted.mp4"
    kept.write_bytes(b"PERSISTED_VIDEO_BYTES")
    deleted.write_bytes(b"TEMP_VIDEO_BYTES")

    srv1 = LanMediaServer(bind_host="127.0.0.1", port=0, store_file=store_file)
    srv1.start()
    try:
        kept_url = srv1.register_file(kept)
        deleted_url = srv1.register_file(deleted)
        assert kept_url and deleted_url
    finally:
        srv1.stop()

    assert store_file.is_file()
    assert (store_file.stat().st_mode & 0o777) == 0o600
    kept_tok = kept_url.split("/m/")[1].split("/")[0]
    deleted_tok = deleted_url.split("/m/")[1].split("/")[0]

    # Simulate deleting one backing file before restart
    deleted.unlink()

    srv2 = LanMediaServer(bind_host="127.0.0.1", port=0, store_file=store_file)
    port2 = srv2.start()
    try:
        # Existing file still resolves cleanly via its original token; deleted file was pruned
        assert srv2.lookup_token(kept_tok) == kept.resolve()
        assert srv2.lookup_token(deleted_tok) is None

        # Registering the same file again reuses the persisted token
        kept_url2 = srv2.register_file(kept)
        assert kept_url2 is not None
        assert kept_url2.split("/m/")[1].split("/")[0] == kept_tok

        # Old token URL (updated to new port) serves bytes cleanly, plus ?download=1 & OPTIONS CORS
        restored_url = f"http://127.0.0.1:{port2}/m/{kept_tok}/kept.mp4"
        with urllib.request.urlopen(restored_url, timeout=5) as resp:
            assert resp.status == 200
            assert resp.read() == b"PERSISTED_VIDEO_BYTES"

        with urllib.request.urlopen(f"{restored_url}?download=1", timeout=5) as resp:
            assert resp.status == 200
            disp = resp.headers.get("Content-Disposition") or ""
            assert 'attachment; filename="kept.mp4"' in disp

        req_opt = urllib.request.Request(restored_url, method="OPTIONS")
        with urllib.request.urlopen(req_opt, timeout=5) as resp:
            assert resp.status == 204
            assert resp.headers.get("Access-Control-Allow-Origin") == "*"
    finally:
        srv2.stop()


def test_lan_media_public_host_and_tailscale(tmp_path):
    clip = tmp_path / "demo.mp4"
    clip.write_bytes(b"mp4")

    # 1. Explicit IP & MagicDNS host with scheme/path normalization
    srv_explicit = LanMediaServer(bind_host="0.0.0.0", port=0, public_host="http://host.example.ts.net/")
    srv_explicit.start()
    try:
        url = srv_explicit.register_file(clip)
        assert url is not None
        assert url.startswith(f"http://host.example.ts.net:{srv_explicit.port}/m/")
    finally:
        srv_explicit.stop()

    # 2. Tailscale auto-detection when available
    srv_ts = LanMediaServer(bind_host="0.0.0.0", port=0, public_host="tailscale")
    srv_ts.start()
    try:
        with patch("gateway.lan_media.detect_tailscale_ip", return_value="100.64.0.10"):
            url_ts = srv_ts.register_file(clip)
            assert url_ts is not None
            assert url_ts.startswith(f"http://100.64.0.10:{srv_ts.port}/m/")

        # Falls back cleanly to detect_lan_ip() when tailscale is unavailable
        with patch("gateway.lan_media.detect_tailscale_ip", return_value=None), patch(
            "gateway.lan_media.detect_lan_ip", return_value="192.168.1.10"
        ):
            url_fb = srv_ts.register_file(clip)
            assert url_fb is not None
            assert url_fb.startswith(f"http://192.168.1.10:{srv_ts.port}/m/")
    finally:
        srv_ts.stop()

    # 3. {tailscale_ip} placeholder in external URL builder
    root = tmp_path / "shared"
    vid = root / "clip.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"mp4")
    with patch("gateway.lan_media.detect_tailscale_ip", return_value="100.64.0.10"):
        ext_url = build_external_lan_url(vid, base_url="http://{tailscale_ip}:9423", root_dir=str(root))
        assert ext_url == "http://100.64.0.10:9423/clip.mp4"

    # 4. detect_tailscale_ip parses CLI output and rejects missing binary
    with patch("gateway.lan_media.shutil.which", return_value="/usr/local/bin/tailscale"), patch(
        "gateway.lan_media.subprocess.run"
    ) as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "100.64.0.10\n"
        assert detect_tailscale_ip() == "100.64.0.10"

    with patch("gateway.lan_media.shutil.which", return_value=None), patch(
        "gateway.lan_media.os.path.isfile", return_value=False
    ):
        assert detect_tailscale_ip() is None
