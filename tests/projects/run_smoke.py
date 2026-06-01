"""Standalone runner for the projects test suite.

Use this when pytest isn't available in the environment (offline installer,
fresh dev venv, ...).  It loads ``conftest.py`` first to install stdlib stubs
for the heavier optional dependencies, then walks ``test_projects.py`` and
calls every ``test_*`` function with a fresh ``tmp_path``.

Run with::

    python tests/projects/run_smoke.py

Exit code 0 = all green, 1 = at least one failure.
"""

from __future__ import annotations

import inspect
import shutil
import sys
import tempfile
import traceback
from pathlib import Path


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
sys.path.insert(0, str(REPO_ROOT))


# Install stubs (loguru, json_repair, openai) BEFORE importing project modules.
import conftest  # noqa: F401,E402  (registers stubs by side-effect)


# Minimal stand-ins for the two pytest pieces our tests touch.
class _PytestRaisesCtx:
    def __init__(self, exc_type):
        self.exc_type = exc_type
        self.value = None

    def __enter__(self):
        return self

    def __exit__(self, etype, evalue, tb):
        if etype is None:
            raise AssertionError(f"DID NOT RAISE {self.exc_type.__name__}")
        if not issubclass(etype, self.exc_type):
            return False
        self.value = evalue
        return True


class _PytestShim:
    @staticmethod
    def raises(exc_type):
        return _PytestRaisesCtx(exc_type)


sys.modules["pytest"] = _PytestShim()  # type: ignore[assignment]


# Now import the test module.
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("test_projects", HERE / "test_projects.py")
assert spec and spec.loader
test_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(test_mod)


def _run() -> int:
    fns = [
        (name, obj)
        for name, obj in inspect.getmembers(test_mod, inspect.isfunction)
        if name.startswith("test_")
    ]
    width = max(len(n) for n, _ in fns)
    passed: list[str] = []
    failed: list[tuple[str, str]] = []
    for name, fn in fns:
        tmp = Path(tempfile.mkdtemp(prefix=f"{name}_"))
        try:
            sig = inspect.signature(fn)
            kwargs = {"tmp_path": tmp} if "tmp_path" in sig.parameters else {}
            fn(**kwargs)
        except Exception:
            failed.append((name, traceback.format_exc()))
            print(f"  FAIL  {name.ljust(width)}")
        else:
            passed.append(name)
            print(f"  ok    {name.ljust(width)}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    print()
    print(f"Passed: {len(passed)} / {len(fns)}")
    if failed:
        print(f"Failed: {len(failed)}")
        for name, tb in failed:
            print(f"\n--- {name} ---")
            print(tb)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(_run())
