"""Project layer: bind conversations to external code folders (Cursor-like).

A *project* is a named pointer to an absolute directory on disk.  Conversations
may opt-in to belong to a project by setting ``session.metadata['project_id']``;
when they do, the agent's working directory and file-tool root switch to the
project's ``root`` instead of the global workspace.

This package is intentionally self-contained:

* :mod:`store`    -- pure data layer over ``workspace/projects.json``.
* :mod:`resolver` -- single source of truth for "where should this session work?".
* :mod:`fs`       -- safe filesystem helpers bounded to a project root.
* :mod:`api`      -- aiohttp route registration; the only network-facing piece.

The rest of the codebase only needs ``resolver.resolve_cwd`` and (optionally)
``ProjectStore`` -- everything else hangs off these two.
"""

from nekoclaw.projects.store import Project, ProjectStore
from nekoclaw.projects.resolver import ProjectResolver

__all__ = ["Project", "ProjectStore", "ProjectResolver"]
