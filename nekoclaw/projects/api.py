"""HTTP routes for the project layer.

The whole networking surface of the projects package lives here so the rest of
the codebase only sees ``register_routes(app, services)``.  Errors are
translated to JSON responses with a stable shape::

    {"error": "..."}

so the frontend can switch on the HTTP status code alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from aiohttp import web as aiohttp_web
from loguru import logger

from nekoclaw.projects import fs as project_fs
from nekoclaw.projects.resolver import ProjectResolver
from nekoclaw.projects.store import ProjectStore


def _bad(msg: str, status: int = 400) -> aiohttp_web.Response:
    return aiohttp_web.json_response({"error": msg}, status=status)


def _project_payload(store: ProjectStore, resolver: ProjectResolver) -> dict[str, Any]:
    return {"projects": [p.to_public_dict() for p in store.list()]}


def register_routes(
    app: aiohttp_web.Application,
    store: ProjectStore,
    resolver: ProjectResolver,
) -> None:
    """Attach all ``/api/projects/*`` and project-aware conversation routes."""

    # -------------------- project CRUD -------------------- #

    async def list_projects(_request: Any) -> Any:
        return aiohttp_web.json_response(_project_payload(store, resolver))

    async def create_project(request: Any) -> Any:
        try:
            data = await request.json()
        except Exception:
            return _bad("invalid JSON body")
        root = (data or {}).get("root")
        if not root:
            return _bad("'root' is required")
        name = (data or {}).get("name") or Path(root).name
        try:
            proj = store.create(name=name, root=root)
        except ValueError as e:
            return _bad(str(e))
        return aiohttp_web.json_response(proj.to_public_dict(), status=201)

    async def rename_project(request: Any) -> Any:
        pid = request.match_info["project_id"]
        try:
            data = await request.json()
        except Exception:
            return _bad("invalid JSON body")
        name = (data or {}).get("name", "").strip()
        if not name:
            return _bad("'name' is required")
        try:
            proj = store.rename(pid, name)
        except KeyError as e:
            return _bad(str(e), status=404)
        return aiohttp_web.json_response(proj.to_public_dict())

    async def delete_project(request: Any) -> Any:
        pid = request.match_info["project_id"]
        ok = store.delete(pid)
        if not ok:
            return _bad(f"Unknown project: {pid}", status=404)
        return aiohttp_web.json_response({"ok": True})

    # ---------------- session <-> project ----------------- #

    async def bind_session(request: Any) -> Any:
        cid = request.match_info["conversation_id"]
        try:
            data = await request.json()
        except Exception:
            return _bad("invalid JSON body")
        pid = (data or {}).get("project_id")  # None -> detach

        session_key = f"nekochat:{cid}"
        try:
            proj = resolver.bind(session_key, pid)
        except KeyError as e:
            return _bad(str(e), status=404)
        return aiohttp_web.json_response(
            {"project": proj.to_public_dict() if proj else None}
        )

    # ---------------- file operations --------------------- #

    def _project_or_404(pid: str):
        proj = store.get(pid)
        if proj is None:
            return None, _bad(f"Unknown project: {pid}", status=404)
        if not proj.root_path.exists():
            return None, _bad(f"Project root no longer exists: {proj.root}", status=410)
        return proj, None

    async def list_tree(request: Any) -> Any:
        pid = request.match_info["project_id"]
        proj, err = _project_or_404(pid)
        if err is not None:
            return err
        rel = request.rel_url.query.get("path", "")
        show_hidden = request.rel_url.query.get("hidden") in ("1", "true")
        try:
            entries = project_fs.list_dir(proj.root_path, rel, show_hidden=show_hidden)
        except FileNotFoundError:
            return _bad("path not found", status=404)
        except NotADirectoryError:
            return _bad("path is not a directory", status=400)
        except project_fs.ProjectPathError as e:
            return _bad(str(e), status=400)
        return aiohttp_web.json_response(
            {"project_id": pid, "path": rel, "entries": entries}
        )

    async def get_file(request: Any) -> Any:
        pid = request.match_info["project_id"]
        proj, err = _project_or_404(pid)
        if err is not None:
            return err
        rel = request.rel_url.query.get("path")
        if not rel:
            return _bad("'path' query is required")
        try:
            content = project_fs.read_file(proj.root_path, rel)
        except FileNotFoundError:
            return _bad("file not found", status=404)
        except ValueError as e:
            return _bad(str(e), status=413)
        except project_fs.ProjectPathError as e:
            return _bad(str(e), status=400)
        return aiohttp_web.json_response({"path": rel, "content": content})

    async def search_project(request: Any) -> Any:
        pid = request.match_info["project_id"]
        proj, err = _project_or_404(pid)
        if err is not None:
            return err
        try:
            data = await request.json()
        except Exception:
            return _bad("invalid JSON body")
        pattern = (data or {}).get("pattern", "")
        if not isinstance(pattern, str) or not pattern.strip():
            return _bad("'pattern' is required")
        case_sensitive = bool((data or {}).get("case_sensitive", False))
        try:
            max_results = int((data or {}).get("max_results", 200))
        except (TypeError, ValueError):
            max_results = 200
        max_results = max(1, min(max_results, 1000))
        hits = project_fs.search_text(
            proj.root_path,
            pattern,
            case_sensitive=case_sensitive,
            max_results=max_results,
        )
        return aiohttp_web.json_response(
            {"project_id": pid, "pattern": pattern, "hits": hits, "truncated": len(hits) >= max_results}
        )

    async def put_file(request: Any) -> Any:
        pid = request.match_info["project_id"]
        proj, err = _project_or_404(pid)
        if err is not None:
            return err
        rel = request.rel_url.query.get("path")
        if not rel:
            return _bad("'path' query is required")
        try:
            data = await request.json()
        except Exception:
            return _bad("invalid JSON body")
        content = (data or {}).get("content", "")
        if not isinstance(content, str):
            return _bad("'content' must be a string")
        try:
            project_fs.write_file(proj.root_path, rel, content)
        except project_fs.ProjectPathError as e:
            return _bad(str(e), status=400)
        logger.info("Wrote {} bytes to {}/{}", len(content), proj.root, rel)
        return aiohttp_web.json_response({"ok": True, "path": rel, "bytes": len(content)})

    # ---------------- routing ----------------------------- #

    router = app.router
    router.add_get("/api/projects", list_projects)
    router.add_post("/api/projects", create_project)
    router.add_patch("/api/projects/{project_id}", rename_project)
    router.add_delete("/api/projects/{project_id}", delete_project)

    router.add_post("/api/conversations/{conversation_id}/project", bind_session)

    router.add_get("/api/projects/{project_id}/tree", list_tree)
    router.add_get("/api/projects/{project_id}/file", get_file)
    router.add_put("/api/projects/{project_id}/file", put_file)
    router.add_post("/api/projects/{project_id}/search", search_project)
