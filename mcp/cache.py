"""
cache.py — GitHub fetch with 24-hour local cache.

Resolution order:
  1. SKILLS_ROOT set → read directly from local path, no cache
  2. Cache hit (mtime < TTL) → serve from ~/.cache/databricks-pwaf-mcp/
  3. Cache miss / expired → fetch from GitHub raw, write to cache
"""

import os
import time
import pathlib
import urllib.request
import urllib.error
from typing import Optional

from config import (
    SKILLS_ROOT,
    CACHE_DIR,
    CACHE_TTL_SECONDS,
    GITHUB_RAW_BASE,
)


def _cache_path(repo_relative_path: str) -> pathlib.Path:
    """Map a repo-relative path to a cache file path."""
    return CACHE_DIR / repo_relative_path.replace("/", os.sep)


def _is_fresh(path: pathlib.Path) -> bool:
    """Return True if the cached file exists and is within the TTL."""
    if not path.exists():
        return False
    age = time.time() - path.stat().st_mtime
    return age < CACHE_TTL_SECONDS


def _fetch_github(repo_relative_path: str) -> str:
    """Fetch a file from GitHub raw content."""
    url = f"{GITHUB_RAW_BASE}/{repo_relative_path}"
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise FileNotFoundError(
            f"GitHub fetch failed for '{repo_relative_path}': HTTP {e.code}"
        ) from e
    except Exception as e:
        raise RuntimeError(
            f"GitHub fetch failed for '{repo_relative_path}': {e}"
        ) from e


def read_file(repo_relative_path: str) -> str:
    """
    Read a repo file, resolving via SKILLS_ROOT → cache → GitHub in that order.

    Args:
        repo_relative_path: Path relative to repo root, e.g. "skills/go-sdk/SKILL.md"

    Returns:
        File contents as a string.

    Raises:
        FileNotFoundError: If the file cannot be found locally or on GitHub.
    """
    # 1. Local dev override
    if SKILLS_ROOT is not None:
        local = SKILLS_ROOT / repo_relative_path
        if local.exists():
            return local.read_text(encoding="utf-8")
        raise FileNotFoundError(
            f"SKILLS_ROOT is set but '{repo_relative_path}' not found at {local}"
        )

    # 2. Cache hit
    cached = _cache_path(repo_relative_path)
    if _is_fresh(cached):
        return cached.read_text(encoding="utf-8")

    # 3. GitHub fetch + cache write
    content = _fetch_github(repo_relative_path)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(content, encoding="utf-8")
    return content


def list_files(repo_relative_dir: str) -> list[str]:
    """
    List files in a repo directory.

    When SKILLS_ROOT is set, lists the local directory.
    Otherwise, this is best-effort: returns cached files for the directory
    (no GitHub directory listing API is used — only pre-known paths work).

    Returns:
        List of repo-relative file paths found.
    """
    if SKILLS_ROOT is not None:
        local_dir = SKILLS_ROOT / repo_relative_dir
        if not local_dir.exists():
            return []
        _SKIP = {".DS_Store", ".git", ".gitignore", ".gitkeep"}
        return [
            f"{repo_relative_dir}/{f.name}"
            for f in sorted(local_dir.iterdir())
            if f.is_file() and f.name not in _SKIP
        ]

    # From cache: look for any cached files under this directory prefix
    cache_subdir = _cache_path(repo_relative_dir)
    if not cache_subdir.exists():
        return []
    _SKIP = {".DS_Store", ".git", ".gitignore", ".gitkeep"}
    return [
        repo_relative_dir + "/" + f.name
        for f in sorted(cache_subdir.iterdir())
        if f.is_file() and f.name not in _SKIP
    ]


def refresh_all(connector_names: list[str], paths_fn) -> dict[str, str]:
    """
    Force-refresh all skill/rule/prompt files from GitHub.

    Args:
        connector_names: List of connector short-names.
        paths_fn: Callable(connector) → list of repo-relative paths to fetch.

    Returns:
        Dict mapping path → "refreshed" | "error: <msg>"
    """
    results = {}
    for connector in connector_names:
        for path in paths_fn(connector):
            try:
                content = _fetch_github(path)
                cached = _cache_path(path)
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(content, encoding="utf-8")
                results[path] = "refreshed"
            except Exception as e:
                results[path] = f"error: {e}"
    return results


def cache_stats() -> dict:
    """Return summary stats about the local cache."""
    if not CACHE_DIR.exists():
        return {"cache_dir": str(CACHE_DIR), "files": 0, "size_bytes": 0}
    files = list(CACHE_DIR.rglob("*"))
    file_list = [f for f in files if f.is_file()]
    total_bytes = sum(f.stat().st_size for f in file_list)
    oldest = min((f.stat().st_mtime for f in file_list), default=None)
    return {
        "cache_dir": str(CACHE_DIR),
        "files": len(file_list),
        "size_bytes": total_bytes,
        "oldest_mtime": oldest,
    }
