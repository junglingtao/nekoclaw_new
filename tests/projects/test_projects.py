"""Smoke tests for the project layer.

These tests do not require aiohttp / loguru runtime side effects: the only
network-facing module (``projects.api``) is exercised indirectly through the
store + resolver, keeping the suite cheap.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from nekoclaw.projects.fs import (
    ProjectPathError,
    list_dir,
    read_file,
    safe_join,
    search_text,
    write_file,
)
from nekoclaw.projects.resolver import ProjectResolver
from nekoclaw.projects.store import ProjectStore
from nekoclaw.session.manager import SessionManager


# --------------------------------------------------------------------------- #
# Store
# --------------------------------------------------------------------------- #


def test_store_round_trip(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    target = tmp_path / "code"
    target.mkdir()

    store = ProjectStore(workspace)
    assert store.list() == []

    proj = store.create("demo", target)
    assert proj.name == "demo"
    assert Path(proj.root) == target.resolve()
    assert (workspace / "projects.json").exists()

    # Same root -> idempotent
    again = store.create("other-name", target)
    assert again.id == proj.id

    # Survives reload from disk
    store2 = ProjectStore(workspace)
    assert [p.id for p in store2.list()] == [proj.id]

    # Rename + delete
    renamed = store2.rename(proj.id, "demo-renamed")
    assert renamed.name == "demo-renamed"
    assert store2.delete(proj.id) is True
    assert store2.list() == []


def test_store_rejects_missing_root(tmp_path: Path):
    store = ProjectStore(tmp_path)
    with pytest.raises(ValueError):
        store.create("nope", tmp_path / "does-not-exist")


# --------------------------------------------------------------------------- #
# Resolver
# --------------------------------------------------------------------------- #


def test_resolver_falls_back_to_workspace(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    sessions = SessionManager(workspace)
    store = ProjectStore(workspace)
    resolver = ProjectResolver(workspace, store, sessions)

    # Unbound session -> workspace cwd, single allowed root.
    assert resolver.resolve_cwd("nekochat:abc") == workspace
    assert resolver.allowed_roots("nekochat:abc") == [workspace]


def test_resolver_binds_and_resolves_project(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    code = tmp_path / "code"
    code.mkdir()

    sessions = SessionManager(workspace)
    store = ProjectStore(workspace)
    resolver = ProjectResolver(workspace, store, sessions)

    proj = store.create("p", code)
    bound = resolver.bind("nekochat:abc", proj.id)
    assert bound is not None and bound.id == proj.id

    # cwd jumps to project root
    assert resolver.resolve_cwd("nekochat:abc") == code.resolve()
    # workspace + project root both allowed
    roots = resolver.allowed_roots("nekochat:abc")
    assert workspace in roots
    assert code.resolve() in roots

    # Detach
    resolver.bind("nekochat:abc", None)
    assert resolver.resolve_cwd("nekochat:abc") == workspace


def test_resolver_stale_project_id_falls_back(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    sessions = SessionManager(workspace)
    store = ProjectStore(workspace)
    resolver = ProjectResolver(workspace, store, sessions)

    # Inject a bogus project_id directly via the session metadata.
    session = sessions.get_or_create("nekochat:ghost")
    session.metadata["project_id"] = "does-not-exist"
    sessions.save(session)

    assert resolver.resolve_cwd("nekochat:ghost") == workspace


# --------------------------------------------------------------------------- #
# fs helpers
# --------------------------------------------------------------------------- #


def test_safe_join_blocks_traversal(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    safe_join(root, "a/b")  # ok
    with pytest.raises(ProjectPathError):
        safe_join(root, "../escape")


def test_list_dir_hides_noise(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "src").mkdir()
    (root / "src" / "a.py").write_text("hello", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("noise", encoding="utf-8")
    (root / "README.md").write_text("# hi", encoding="utf-8")

    top = list_dir(root, "")
    names = {e["name"] for e in top}
    assert "src" in names
    assert "README.md" in names
    assert "node_modules" not in names  # hidden by default


def test_read_write_round_trip(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    write_file(root, "sub/file.txt", "hello\nworld")
    assert read_file(root, "sub/file.txt") == "hello\nworld"


def test_search_text_finds_matches(tmp_path: Path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("import os\nprint('needle here')\n", encoding="utf-8")
    (root / "b.py").write_text("nothing relevant", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "c.py").write_text("needle in noise", encoding="utf-8")

    hits = search_text(root, "needle")
    paths = {h["path"] for h in hits}
    assert "a.py" in paths
    assert "node_modules/c.py" not in paths  # skipped


# --------------------------------------------------------------------------- #
# Exec checker -- multi-root behaviour
# --------------------------------------------------------------------------- #


def test_exec_checker_accepts_paths_in_extra_root(tmp_path: Path):
    from nekoclaw.security.exec_checker import check

    ws = tmp_path / "ws"
    ws.mkdir()
    proj = tmp_path / "proj"
    proj.mkdir()
    file_in_proj = proj / "main.py"
    file_in_proj.write_text("# hi", encoding="utf-8")

    # Without extra roots: project file outside cwd is blocked.
    err = check(
        f"python {file_in_proj}",
        cwd=str(ws),
        restrict_to_workspace=True,
    )
    assert err is not None

    # With the project root in allowed_roots: same command passes.
    err2 = check(
        f"python {file_in_proj}",
        cwd=str(ws),
        restrict_to_workspace=True,
        allowed_roots=[str(ws), str(proj)],
    )
    assert err2 is None
