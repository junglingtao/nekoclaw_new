"""Best-effort checks for shell command execution.

The checker has two orthogonal guards:

* ``deny_patterns`` / ``allow_patterns`` -- textual command-level rules.
* ``restrict_to_workspace`` + ``allowed_roots`` -- path containment.  When
  ``restrict_to_workspace`` is ``True`` we refuse path traversal markers
  (``..``) and any absolute path that resolves outside the allow-listed roots.
  ``allowed_roots`` defaults to ``[cwd]`` so existing callers keep their
  previous behaviour; the project layer extends this to
  ``[workspace, project_root]`` so the agent can touch both global state
  (memory/skills) and project files while staying out of e.g. ``C:/Windows``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

_DEFAULT_DENY_PATTERNS = [
    r"\brm\s+-[rf]{1,2}\b",
    r"\bdel\s+/[fq]\b",
    r"\brmdir\s+/s\b",
    r"(?:^|[;&|]\s*)format\b",
    r"\b(mkfs|diskpart)\b",
    r"\bdd\s+if=",
    r">\s*/dev/sd",
    r"\b(shutdown|reboot|poweroff)\b",
    r":\(\)\s*\{.*\};\s*:",
]


def _extract_absolute_paths(command: str) -> list[str]:
    win_paths = re.findall(r"[A-Za-z]:\\[^\s\"'|><;]+", command)
    posix_paths = re.findall(r"(?:^|[\s|>])(/[^\s\"'>]+)", command)
    return win_paths + posix_paths


def _is_within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def check(
    command: str,
    cwd: str,
    *,
    deny_patterns: list[str] | None = None,
    allow_patterns: list[str] | None = None,
    restrict_to_workspace: bool = False,
    allowed_roots: Iterable[str | Path] | None = None,
) -> str | None:
    """Return an error message if the command should be blocked, else None."""
    cmd = command.strip()
    lower = cmd.lower()
    denies = deny_patterns if deny_patterns is not None else list(_DEFAULT_DENY_PATTERNS)

    for pattern in denies:
        if re.search(pattern, lower):
            return "Error: Command blocked by safety guard (dangerous pattern detected)"

    allows = allow_patterns or []
    if allows and not any(re.search(p, lower) for p in allows):
        return "Error: Command blocked by safety guard (not in allowlist)"

    if restrict_to_workspace:
        if "..\\" in cmd or "../" in cmd:
            return "Error: Command blocked by safety guard (path traversal detected)"

        roots: list[Path] = []
        if allowed_roots is not None:
            for r in allowed_roots:
                try:
                    roots.append(Path(r).resolve())
                except Exception:
                    continue
        if not roots:
            try:
                roots = [Path(cwd).resolve()]
            except Exception:
                roots = []

        for raw in _extract_absolute_paths(cmd):
            try:
                p = Path(raw.strip()).resolve()
            except Exception:
                continue
            if not p.is_absolute():
                continue
            if not any(_is_within(p, root) for root in roots):
                return "Error: Command blocked by safety guard (path outside allowed roots)"
    return None
