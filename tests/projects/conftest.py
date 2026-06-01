"""Test-only shims that let the projects suite run without the full runtime
dependency graph (loguru, openai, json_repair, ...).

The projects package itself is pure stdlib + ``loguru``; it only pulls in the
heavier deps transitively through ``nekoclaw.session.manager ->
nekoclaw.providers``.  We replace just the unavailable third-party modules
with minimal stubs so the import chain succeeds.  Real test code still
exercises real ``store``/``resolver``/``fs`` logic.

If these dependencies are already installed in the environment the stubs are
silently skipped.
"""

from __future__ import annotations

import sys
import types


def _ensure(name: str, factory) -> None:
    """Install a stub module only if the real one isn't importable."""
    try:
        __import__(name)
    except Exception:
        sys.modules[name] = factory()


def _loguru() -> types.ModuleType:
    m = types.ModuleType("loguru")

    class _NullLogger:
        def __getattr__(self, _name: str):
            return lambda *_a, **_k: None

    m.logger = _NullLogger()
    return m


def _json_repair() -> types.ModuleType:
    m = types.ModuleType("json_repair")
    m.repair_json = lambda *_a, **_k: "{}"
    return m


def _openai() -> types.ModuleType:
    m = types.ModuleType("openai")
    m.AsyncOpenAI = type("AsyncOpenAI", (), {})
    m.OpenAI = type("OpenAI", (), {})
    return m


_ensure("loguru", _loguru)
_ensure("json_repair", _json_repair)
_ensure("openai", _openai)
