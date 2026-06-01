"""Filesystem helpers bounded to a single project root.

All user-supplied paths must pass through :func:`safe_join` before they touch
the disk.  ``safe_join`` collapses ``..`` segments and verifies that the final
absolute path is still inside the project root, so the HTTP layer cannot be
tricked into reading ``C:\\Windows\\System32\\...``.

Returned listings are intentionally *shallow*: one directory level at a time.
This keeps responses small even for monorepos with ``node_modules`` and lets
the UI lazy-load.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# Files/dirs we never expose through the API by default. The agent's own exec
# tool can still touch them; this is purely a UI affordance against accidental
# clicks.
_DEFAULT_HIDDEN = {
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".idea",
    ".vscode",
    ".DS_Store",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}

# Refuse to read files larger than this through the HTTP file endpoint.  The
# editor isn't meant for blobs; use exec/grep instead.
_MAX_READ_BYTES = 2_000_000


class ProjectPathError(Exception):
    """Raised when a requested path escapes the project root."""


def safe_join(root: Path, rel: str | None) -> Path:
    """Resolve ``rel`` against ``root`` and ensure the result stays inside.

    ``rel`` of ``None`` or ``""`` resolves to the root itself.
    """
    root_resolved = root.resolve()
    candidate = (root_resolved / (rel or "")).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        raise ProjectPathError(f"Path escapes project root: {rel!r}")
    return candidate


def list_dir(root: Path, rel: str | None, show_hidden: bool = False) -> list[dict[str, Any]]:
    """List immediate children of ``root/rel``.

    Each entry is ``{"name", "path", "type", "size"}`` where ``path`` is the
    POSIX-style path relative to ``root``.
    """
    target = safe_join(root, rel)
    if not target.exists():
        raise FileNotFoundError(rel)
    if not target.is_dir():
        raise NotADirectoryError(rel)

    entries: list[dict[str, Any]] = []
    for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if not show_hidden and child.name in _DEFAULT_HIDDEN:
            continue
        rel_path = child.resolve().relative_to(root.resolve()).as_posix()
        is_dir = child.is_dir()
        entries.append(
            {
                "name": child.name,
                "path": rel_path,
                "type": "dir" if is_dir else "file",
                "size": None if is_dir else child.stat().st_size,
            }
        )
    return entries


def read_file(root: Path, rel: str) -> str:
    target = safe_join(root, rel)
    if not target.is_file():
        raise FileNotFoundError(rel)
    if target.stat().st_size > _MAX_READ_BYTES:
        raise ValueError(
            f"File too large for editor ({target.stat().st_size} bytes); "
            "use the exec tool to inspect it."
        )
    return target.read_text(encoding="utf-8", errors="replace")


def write_file(root: Path, rel: str, content: str) -> None:
    target = safe_join(root, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------------------
# Text search
# ---------------------------------------------------------------------------

# Skip these subtrees entirely during recursive walks; matches the hidden set
# above but split out so caller can extend it.
_SKIP_DIRS = frozenset(_DEFAULT_HIDDEN)

# Don't try to grep through binary blobs.
_BINARY_EXT = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".webp",
    ".pdf", ".zip", ".tar", ".gz", ".7z", ".rar",
    ".exe", ".dll", ".so", ".dylib", ".bin", ".class", ".pyc",
    ".mp3", ".mp4", ".mov", ".wav", ".ogg",
    ".woff", ".woff2", ".ttf", ".eot",
})

_MAX_RESULTS = 200
_MAX_FILE_BYTES = 1_000_000  # 1 MB; skip larger files


def search_text(
    root: Path,
    pattern: str,
    *,
    case_sensitive: bool = False,
    max_results: int = _MAX_RESULTS,
) -> list[dict[str, Any]]:
    """Plain-substring search across the project tree.

    Returns a list of ``{"path", "line", "preview"}`` hits.  Designed to be
    fast and predictable rather than feature-complete -- no regex by default,
    no .gitignore parsing.  For anything richer the agent's exec tool can
    still shell out to ripgrep/findstr.
    """
    if not pattern:
        return []

    root_resolved = root.resolve()
    needle = pattern if case_sensitive else pattern.lower()
    hits: list[dict[str, Any]] = []

    for current, dirnames, filenames in _walk(root_resolved):
        # Prune in-place so os.walk doesn't descend.
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        for fname in filenames:
            if Path(fname).suffix.lower() in _BINARY_EXT:
                continue
            fpath = current / fname
            try:
                if fpath.stat().st_size > _MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            try:
                with fpath.open("r", encoding="utf-8", errors="ignore") as fh:
                    for lineno, line in enumerate(fh, 1):
                        hay = line if case_sensitive else line.lower()
                        if needle in hay:
                            rel = fpath.relative_to(root_resolved).as_posix()
                            hits.append({
                                "path": rel,
                                "line": lineno,
                                "preview": line.rstrip("\n")[:200],
                            })
                            if len(hits) >= max_results:
                                return hits
            except OSError:
                continue
    return hits


def _walk(root: Path):
    """Generator wrapper around ``os.walk`` returning ``Path`` triples."""
    import os
    for dirpath, dirnames, filenames in os.walk(root):
        yield Path(dirpath), dirnames, filenames
