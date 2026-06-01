"""Project registry persisted to ``workspace/projects.json``.

The store owns the *list of projects* and the *session-to-project mapping*
contract; the actual ``project_id`` is written to ``session.metadata`` by the
``SessionManager`` so that JSONL files remain the single source of truth for
per-conversation state.

Design notes
------------
* The file is a plain JSON document with shape::

      {
          "version": 1,
          "projects": [
              {"id": "...", "name": "...", "root": "...", "created_at": "..."}
          ]
      }

* All mutations go through this class -- no other module should touch the file.
* The store is *not* async; it is cheap enough to call from request handlers
  and avoids leaking aiohttp/asyncio concerns into the data layer.
* IDs are short hex strings so they fit nicely in URLs.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger


_FILE_NAME = "projects.json"
_SCHEMA_VERSION = 1


@dataclass
class Project:
    """A named pointer to an external directory."""

    id: str
    name: str
    root: str  # absolute, POSIX-style string (kept as str to round-trip JSON cleanly)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    @staticmethod
    def new(name: str, root: str | Path) -> "Project":
        root_path = Path(root).expanduser().resolve()
        return Project(
            id=uuid.uuid4().hex[:12],
            name=name.strip() or root_path.name,
            root=str(root_path),
        )

    @property
    def root_path(self) -> Path:
        return Path(self.root)

    def to_public_dict(self) -> dict[str, Any]:
        """Dict shape returned by HTTP APIs."""
        return {
            "id": self.id,
            "name": self.name,
            "root": self.root,
            "created_at": self.created_at,
            "exists": self.root_path.exists(),
        }


class ProjectStore:
    """Thread-safe registry over ``<workspace>/projects.json``.

    Read-heavy: state is held in memory and reloaded only on construction.
    Writes serialise the whole document (it's tiny -- a handful of entries).
    """

    def __init__(self, workspace: Path) -> None:
        self._workspace = workspace
        self._path = workspace / _FILE_NAME
        self._lock = threading.RLock()
        self._projects: dict[str, Project] = {}
        self._load()

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception as e:  # pragma: no cover - corrupt file edge case
            logger.warning("Failed to read {}: {}", self._path, e)
            return

        for raw in data.get("projects", []):
            try:
                proj = Project(
                    id=raw["id"],
                    name=raw["name"],
                    root=raw["root"],
                    created_at=raw.get("created_at", datetime.now().isoformat()),
                )
                self._projects[proj.id] = proj
            except KeyError:
                continue

    def _flush(self) -> None:
        payload = {
            "version": _SCHEMA_VERSION,
            "projects": [asdict(p) for p in self._projects.values()],
        }
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #

    def list(self) -> list[Project]:
        with self._lock:
            return sorted(self._projects.values(), key=lambda p: p.created_at, reverse=True)

    def get(self, project_id: str) -> Project | None:
        with self._lock:
            return self._projects.get(project_id)

    def require(self, project_id: str) -> Project:
        proj = self.get(project_id)
        if proj is None:
            raise KeyError(f"Unknown project: {project_id}")
        return proj

    # ------------------------------------------------------------------ #
    # Mutations
    # ------------------------------------------------------------------ #

    def create(self, name: str, root: str | Path) -> Project:
        root_path = Path(root).expanduser().resolve()
        if not root_path.exists() or not root_path.is_dir():
            raise ValueError(f"Project root must be an existing directory: {root_path}")

        with self._lock:
            # De-dupe by absolute root: same folder -> return existing entry.
            for proj in self._projects.values():
                if Path(proj.root) == root_path:
                    return proj
            proj = Project.new(name=name, root=root_path)
            self._projects[proj.id] = proj
            self._flush()
            logger.info("Registered project '{}' -> {}", proj.name, proj.root)
            return proj

    def rename(self, project_id: str, name: str) -> Project:
        with self._lock:
            proj = self.require(project_id)
            proj.name = name.strip() or proj.name
            self._flush()
            return proj

    def delete(self, project_id: str) -> bool:
        """Unregister a project. Does NOT touch the project's directory."""
        with self._lock:
            if project_id not in self._projects:
                return False
            del self._projects[project_id]
            self._flush()
            return True
