"""Filesystem directory browser and search helpers for Web UI project setup."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


IGNORED_DIR_NAMES: Set[str] = {
    "node_modules",
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".tox",
    ".venv",
    "venv",
    ".Trash",
    "Library",
    ".cache",
    ".npm",
    ".yarn",
    ".pnpm-store",
    "dist",
    "build",
    "target",
}

SKIP_PATH_FRAGMENTS: tuple[str, ...] = (
    "/Library/",
    "/.Trash/",
    "/node_modules/",
    "/.git/",
    "/__pycache__/",
    "/.venv/",
    "/venv/",
    "/System/",
    "/Applications/",
    "/private/",
)


def _normalize_registered_paths(
    registered_paths: Optional[Iterable[str]],
) -> Tuple[Set[str], Set[Tuple[int, int]]]:
    """Resolve registered project paths and their (st_dev, st_ino) identities."""
    paths_out: Set[str] = set()
    inodes_out: Set[Tuple[int, int]] = set()
    if not registered_paths:
        return paths_out, inodes_out
    for raw in registered_paths:
        val = (raw or "").strip()
        if not val:
            continue
        try:
            resolved = Path(val).expanduser().resolve()
            paths_out.add(str(resolved))
            st = os.stat(resolved)
            inodes_out.add((st.st_dev, st.st_ino))
        except Exception:
            paths_out.add(val)
    return paths_out, inodes_out


def _is_registered_dir(
    path: Path,
    registered_paths: Set[str],
    registered_inodes: Set[Tuple[int, int]],
) -> bool:
    """Return True if path matches any registered project by path or filesystem identity."""
    if str(path) in registered_paths:
        return True
    if registered_inodes:
        try:
            st = os.stat(path)
            if (st.st_dev, st.st_ino) in registered_inodes:
                return True
        except OSError:
            pass
    return False


def _is_git_dir(path: Path) -> bool:
    """Return True if the directory looks like a Git repository."""
    try:
        return (path / ".git").exists()
    except OSError:
        return False


def _should_skip_dir(name: str, query: str = "", include_hidden: bool = False) -> bool:
    """Return True when a directory name should be excluded from listings."""
    if not name or name in IGNORED_DIR_NAMES:
        return True
    allow_hidden = include_hidden or query.startswith(".")
    if name.startswith(".") and not allow_hidden:
        return True
    return False


def _dir_entry(
    path: Path,
    registered_matcher: Tuple[Set[str], Set[Tuple[int, int]]],
    base_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Build a serializable directory metadata dictionary."""
    resolved_str = str(path)
    reg_paths, reg_inodes = registered_matcher
    entry: Dict[str, Any] = {
        "name": path.name or resolved_str,
        "path": resolved_str,
        "parent": str(path.parent),
        "is_git": _is_git_dir(path),
        "is_registered": _is_registered_dir(path, reg_paths, reg_inodes),
    }
    if base_root is not None:
        try:
            entry["rel_path"] = str(path.relative_to(base_root))
        except ValueError:
            entry["rel_path"] = resolved_str
    return entry


def normalize_root_list(
    raw_roots: Optional[Iterable[str]],
    default_candidates: Optional[Iterable[str]] = None,
) -> List[str]:
    """Deduplicate, expand, and filter root presets to existing directories."""
    seen: Set[str] = set()
    roots: List[str] = []
    for source in (raw_roots or (), default_candidates or ()):
        for raw in source:
            val = (raw or "").strip()
            if not val:
                continue
            try:
                resolved = Path(val).expanduser().resolve()
            except Exception:
                continue
            if not resolved.is_dir():
                continue
            s = str(resolved)
            if s not in seen:
                seen.add(s)
                roots.append(s)
        if roots and source is raw_roots:
            # Keep user-configured roots even if default_candidates exist;
            # only fall back to default_candidates when raw_roots yielded nothing.
            break
    if not roots:
        home = str(Path.home().resolve())
        if Path(home).is_dir():
            roots.append(home)
    return roots


def list_directories(
    path: str = "",
    registered_paths: Optional[Iterable[str]] = None,
    query: str = "",
    include_hidden: bool = False,
    limit: int = 200,
) -> Dict[str, Any]:
    """List immediate subdirectories of a directory, optionally filtered by query."""
    raw = (path or "").strip()
    try:
        target = Path(raw).expanduser().resolve() if raw else Path.home().resolve()
    except Exception as exc:
        return {"ok": False, "error": f"Invalid path: {exc}"}

    if not target.exists():
        return {"ok": False, "error": f"Directory does not exist: {target}"}
    if not target.is_dir():
        return {"ok": False, "error": f"Not a directory: {target}"}

    q_clean = (query or "").strip()
    q_low = q_clean.lower()
    registered_set = _normalize_registered_paths(registered_paths)

    dirs: List[Dict[str, Any]] = []
    truncated = False
    try:
        with os.scandir(target) as it:
            entries = sorted(it, key=lambda e: e.name.lower())
    except PermissionError:
        return {"ok": False, "error": f"Permission denied: {target}"}
    except OSError as exc:
        return {"ok": False, "error": f"Failed to read directory: {exc}"}

    for item in entries:
        if _should_skip_dir(item.name, q_clean, include_hidden=include_hidden):
            continue
        if q_low and q_low not in item.name.lower():
            continue
        try:
            if not item.is_dir(follow_symlinks=True):
                continue
        except OSError:
            continue
        dirs.append(_dir_entry(Path(item.path).resolve(), registered_set))
        if len(dirs) >= max(1, limit):
            truncated = True
            break

    parent_str = str(target.parent) if target.parent != target else ""
    return {
        "ok": True,
        "path": str(target),
        "parent": parent_str,
        "dirs": dirs,
        "truncated": truncated,
    }


def search_directories_in_root(
    root_path: str,
    query: str,
    registered_paths: Optional[Iterable[str]] = None,
    max_depth: int = 3,
    limit: int = 80,
    include_hidden: bool = False,
) -> Dict[str, Any]:
    """Search for directories matching query within root_path up to max_depth."""
    q_clean = (query or "").strip()
    if not q_clean:
        return list_directories(
            path=root_path,
            registered_paths=registered_paths,
            include_hidden=include_hidden,
            limit=limit,
        )

    raw = (root_path or "").strip()
    try:
        root = Path(raw).expanduser().resolve() if raw else Path.home().resolve()
    except Exception as exc:
        return {"ok": False, "error": f"Invalid root path: {exc}"}
    if not root.is_dir():
        return {"ok": False, "error": f"Root directory does not exist: {root}"}

    q_low = q_clean.lower()
    registered_set = _normalize_registered_paths(registered_paths)
    results: List[Dict[str, Any]] = []
    truncated = False

    # Breadth-first traversal so shallower matches appear first.
    queue: List[tuple[Path, int]] = [(root, 0)]
    while queue:
        current, depth = queue.pop(0)
        if depth >= max(1, max_depth):
            continue
        try:
            with os.scandir(current) as it:
                children = sorted(it, key=lambda e: e.name.lower())
        except OSError:
            continue

        for item in children:
            if _should_skip_dir(item.name, q_clean, include_hidden=include_hidden):
                continue
            try:
                if not item.is_dir(follow_symlinks=False):
                    continue
            except OSError:
                continue

            child_path = Path(item.path)
            if q_low in item.name.lower():
                results.append(_dir_entry(child_path, registered_set, base_root=root))
                if len(results) >= max(1, limit):
                    truncated = True
                    break
            if depth + 1 < max(1, max_depth):
                queue.append((child_path, depth + 1))

        if truncated:
            break

    return {
        "ok": True,
        "scope": "root",
        "path": str(root),
        "query": q_clean,
        "dirs": results,
        "truncated": truncated,
    }


def _sanitize_spotlight_query(query: str) -> str:
    """Strip characters that could break Spotlight predicate syntax."""
    cleaned = "".join(ch for ch in query if ch.isprintable() and ch not in {'"', "'", "\\", "\n", "\r"})
    return cleaned.strip()


def search_directories_global(
    query: str,
    registered_paths: Optional[Iterable[str]] = None,
    limit: int = 60,
    fallback_root: Optional[str] = None,
    timeout_seconds: float = 4.0,
) -> Dict[str, Any]:
    """Search for matching folder names across the machine (Spotlight on macOS, walk fallback)."""
    q_clean = (query or "").strip()
    if not q_clean:
        return {"ok": False, "error": "Search query cannot be empty"}

    registered_set = _normalize_registered_paths(registered_paths)
    mdfind_bin = shutil.which("mdfind") if sys.platform == "darwin" else None

    if mdfind_bin:
        safe_q = _sanitize_spotlight_query(q_clean)
        if not safe_q:
            return {"ok": False, "error": "Search query contains no searchable characters"}
        predicate = f"kMDItemContentType == 'public.folder' && kMDItemFSName == '*{safe_q}*'c"
        try:
            proc = subprocess.run(
                [mdfind_bin, predicate],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            if proc.returncode == 0:
                results: List[Dict[str, Any]] = []
                seen: Set[str] = set()
                truncated = False
                allow_hidden = q_clean.startswith(".")
                for line in proc.stdout.splitlines():
                    p_str = line.strip()
                    if not p_str or p_str in seen:
                        continue
                    if any(frag in p_str for frag in SKIP_PATH_FRAGMENTS):
                        continue
                    p = Path(p_str)
                    if not allow_hidden and any(part.startswith(".") for part in p.parts):
                        continue
                    if _should_skip_dir(p.name, q_clean, include_hidden=allow_hidden):
                        continue
                    if not p.is_dir():
                        continue
                    seen.add(p_str)
                    results.append(_dir_entry(p, registered_set))
                    if len(results) >= max(1, limit):
                        truncated = True
                        break

                results.sort(key=lambda d: (0 if d["is_registered"] else 1, 0 if d["is_git"] else 1, d["name"].lower()))
                return {
                    "ok": True,
                    "scope": "global",
                    "engine": "spotlight",
                    "query": q_clean,
                    "dirs": results,
                    "truncated": truncated,
                }
        except (subprocess.SubprocessError, OSError):
            pass

    # Fallback: walk from home (or provided fallback_root) up to depth 3.
    walk_res = search_directories_in_root(
        root_path=fallback_root or str(Path.home()),
        query=q_clean,
        registered_paths=registered_paths,
        max_depth=3,
        limit=limit,
    )
    if walk_res.get("ok"):
        walk_res["scope"] = "global"
        walk_res["engine"] = "walk"
    return walk_res


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for testing directory browsing and search directly."""
    parser = argparse.ArgumentParser(description="Browse and search workspace directories")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List immediate subdirectories")
    p_list.add_argument("path", nargs="?", default="", help="Directory path")
    p_list.add_argument("-q", "--query", default="", help="Filter substring")

    p_root = sub.add_parser("search-root", help="Search directories inside a root")
    p_root.add_argument("root", help="Root directory path")
    p_root.add_argument("query", help="Folder name query")
    p_root.add_argument("--depth", type=int, default=3, help="Max traversal depth")

    p_global = sub.add_parser("search-global", help="Search directories across the machine")
    p_global.add_argument("query", help="Folder name query")
    p_global.add_argument("--limit", type=int, default=30, help="Max results")

    args = parser.parse_args(argv)
    if args.cmd == "list":
        out = list_directories(path=args.path, query=args.query)
    elif args.cmd == "search-root":
        out = search_directories_in_root(root_path=args.root, query=args.query, max_depth=args.depth)
    else:
        out = search_directories_global(query=args.query, limit=args.limit)

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
