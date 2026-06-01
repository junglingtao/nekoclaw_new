"""Single entry point for "where should this session work?".

Any code that needs the effective working directory for a conversation should
call :meth:`ProjectResolver.resolve_cwd`.  The resolver is intentionally a thin
function-object so that future rules (per-project agent profile, monorepo
subdir, etc.) can be added without touching call sites.

Resolution order
----------------
1. The session has ``metadata['project_id']`` pointing to a known project whose
   ``root`` exists on disk  -> return that root.
2. Otherwise                                                       -> workspace.

The resolver never raises: a missing/stale project_id silently falls back to
the workspace so old sessions keep working.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from nekoclaw.projects.store import Project, ProjectStore
from nekoclaw.session.manager import Session, SessionManager


class ProjectResolver:
    def __init__(self, workspace: Path, store: ProjectStore, sessions: SessionManager) -> None:
        self._workspace = workspace
        self._store = store
        self._sessions = sessions

    @property
    def workspace(self) -> Path:
        return self._workspace

    # ------------------------------------------------------------------ #
    # Lookups
    # ------------------------------------------------------------------ #

    def project_for_session(self, session_key: str) -> Project | None:
        session = self._sessions.get_or_create(session_key)
        return self._project_for_metadata(session.metadata)

    def project_for_metadata(self, metadata: dict | None) -> Project | None:
        return self._project_for_metadata(metadata or {})

    def _project_for_metadata(self, metadata: dict) -> Project | None:
        pid = metadata.get("project_id") if metadata else None
        if not pid:
            return None
        proj = self._store.get(pid)
        if proj is None:
            return None
        if not proj.root_path.exists():
            logger.warning("Project {} root missing on disk: {}", pid, proj.root)
            return None
        return proj

    def resolve_cwd(self, session_key: str) -> Path:
        """Return the directory the agent should treat as its cwd."""
        proj = self.project_for_session(session_key)
        return proj.root_path if proj else self._workspace

    def allowed_roots(self, session_key: str) -> list[Path]:
        """Return the directories that the safety guard should treat as allowed.

        Always includes the workspace so global memory/skills/etc. remain
        reachable; adds the project root when one is bound.
        """
        roots = [self._workspace]
        proj = self.project_for_session(session_key)
        if proj is not None:
            roots.append(proj.root_path)
        return roots

    # ------------------------------------------------------------------ #
    # Binding (used by HTTP API)
    # ------------------------------------------------------------------ #

    def bind(self, session_key: str, project_id: str | None) -> Project | None:
        """Attach (or detach when ``project_id`` is None) a project to a session.

        Persists the change via :class:`SessionManager.save`.
        """
        session = self._sessions.get_or_create(session_key)
        if project_id is None:
            session.metadata.pop("project_id", None)
            self._sessions.save(session)
            return None

        proj = self._store.require(project_id)
        session.metadata["project_id"] = proj.id
        self._sessions.save(session)
        return proj
