"""Bootstrap the bundled Python environment used by the exec tool.

On Windows we ship a standalone Python build under ``resources/packpy/win64``
together with offline wheels for the dependencies the ``exec`` tool needs.
This module ensures the venv exists, has the required packages installed, and
prepends its ``Scripts/`` directory to ``PATH`` so child processes pick up the
bundled interpreter.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from rich.console import Console

console = Console()


def _repo_root() -> Path:
    """Return the source tree root when running from the unpacked project.

    This module lives at ``nekoclaw/startup/python_env.py``, so the project
    root is two parents up.
    """
    return Path(__file__).resolve().parents[2]


def _find_packaged_python(packpy_dir: Path) -> Path | None:
    """Find the standalone python.exe bundled for the offline venv install."""
    runtime_dir = packpy_dir / "python-build-standalone"
    if not runtime_dir.exists():
        return None

    for path in runtime_dir.rglob("python.exe"):
        lowered_parts = {part.lower() for part in path.parts}
        if "venv" in lowered_parts or ".venv" in lowered_parts or ".venvs" in lowered_parts:
            continue
        return path
    return None


def _venv_is_healthy(dev_python: Path) -> bool:
    """Return True if the dev venv python can run basic imports (not path-broken)."""
    try:
        result = subprocess.run(
            [str(dev_python), "-c", "import socket, importlib.metadata; print('ok')"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0 and result.stdout.strip() == "ok"
    except Exception:
        return False


def _run_checked(command: list[str], *, cwd: Path | None = None, error: str) -> None:
    """Run an install command, streaming output to the current terminal."""
    try:
        subprocess.run(command, cwd=cwd, check=True)
    except FileNotFoundError as exc:
        console.print(f"[red]出错喵: {error}: {exc}[/red]")
        sys.exit(1)
    except subprocess.CalledProcessError as exc:
        console.print(f"[red]出错喵: {error} (退出码 {exc.returncode})[/red]")
        sys.exit(exc.returncode or 1)


def _requirement_package_names(requirements: Path) -> list[str]:
    """Extract distribution names from a simple requirements.txt file."""
    names: list[str] = []
    for raw_line in requirements.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        for marker in ("==", ">=", "<=", "~=", "!=", ">", "<", "[", ";"):
            line = line.split(marker, 1)[0]
        name = line.strip()
        if name:
            names.append(name)
    return names


def _missing_venv_packages(python: Path, requirements: Path) -> list[str]:
    """Return requirement package names not installed in the target venv."""
    packages = _requirement_package_names(requirements)
    if not packages:
        return []

    code = (
        "import importlib.metadata as metadata, sys\n"
        "missing = []\n"
        "for package in sys.argv[1:]:\n"
        "    try:\n"
        "        metadata.distribution(package)\n"
        "    except metadata.PackageNotFoundError:\n"
        "        missing.append(package)\n"
        "print('\\n'.join(missing))\n"
    )
    try:
        result = subprocess.run(
            [str(python), "-c", code, *packages],
            check=True,
            capture_output=True,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        console.print(f"[yellow]检查 exec 工具依赖失败了喵（不影响核心功能）: {exc}[/yellow]")
        return []

    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _install_exec_tool_dependencies(
    dev_python: Path,
    packpy_dir: Path,
    requirements: Path,
    wheels_dir: Path,
) -> None:
    """Install exec-tool dependencies from the bundled offline wheel cache."""
    console.print("  [dim]→[/dim] 正在从离线 wheels 安装 exec 工具的依赖喵～")
    _run_checked(
        [
            str(dev_python),
            "-m",
            "pip",
            "install",
            "--no-index",
            "--find-links",
            str(wheels_dir),
            "-r",
            str(requirements),
        ],
        cwd=packpy_dir,
        error="exec 工具依赖安装失败",
    )


def ensure_exec_tool_python_venv() -> None:
    """Ensure the packaged Python venv exists and is first on PATH for exec."""
    if sys.platform != "win32":
        console.print(
            "[dim]exec 工具的 win64 venv 只在 Windows 上需要，本喵自动跳过啦～[/dim]"
        )
        return

    console.rule("[dim]· 检查 exec 工具的 Python venv 喵 ·[/dim]")

    packpy_dir = _repo_root() / "resources" / "packpy" / "win64"
    dev_venv = packpy_dir / ".venvs" / "dev"
    dev_python = dev_venv / "Scripts" / "python.exe"
    scripts_dir = dev_venv / "Scripts"
    requirements = packpy_dir / "requirements.txt"
    wheels_dir = packpy_dir / "wheels"

    console.print(f"  [dim]目标位置喵:[/dim] {dev_venv}")
    if dev_python.exists() and _venv_is_healthy(dev_python):
        console.print("  [green]✓[/green] exec 工具 venv 已经存在喵～")
        if not requirements.exists() or not wheels_dir.exists():
            console.print("  [yellow]exec 工具离线资源缺失，跳过依赖检查喵～[/yellow]")
            return

        console.print("  [dim]→[/dim] 检查 exec 工具的依赖喵～")
        try:
            missing_packages = _missing_venv_packages(dev_python, requirements)
        except Exception:
            console.print("  [yellow]检查 exec 工具依赖失败，跳过喵～[/yellow]")
            return
        if missing_packages:
            console.print(
                "[yellow]exec 工具还缺少这些包喵: "
                f"{', '.join(missing_packages)}[/yellow]"
            )
            try:
                _install_exec_tool_dependencies(dev_python, packpy_dir, requirements, wheels_dir)
            except Exception as exc:
                console.print(
                    f"  [yellow]exec 工具依赖安装失败（不影响核心功能）: {exc}[/yellow]"
                )
                return
        else:
            console.print("  [green]✓[/green] exec 工具依赖齐全喵～")
    else:
        # venv missing or broken (e.g. project was moved) — recreate it
        if dev_python.exists():
            console.print("  [yellow]exec 工具 venv 路径已变更，重建中喵～[/yellow]")
            import shutil
            shutil.rmtree(str(dev_venv), ignore_errors=True)

        packaged_python = _find_packaged_python(packpy_dir)

        if packaged_python is None:
            console.print(
                "[yellow]找不到捆绑的 python.exe（不影响核心功能），跳过 exec 工具 venv 创建喵～[/yellow]"
            )
            return
        if not requirements.exists() or not wheels_dir.exists():
            console.print(
                "[yellow]离线资源缺失（不影响核心功能），跳过 exec 工具 venv 创建喵～[/yellow]"
            )
            return

        console.print(f"  [dim]→[/dim] 用 {packaged_python} 创建 venv 喵～")
        try:
            subprocess.run(
                [str(packaged_python), "-m", "venv", "--without-pip", str(dev_venv)],
                check=True,
            )
            # Install pip from offline wheels if available
            if wheels_dir.exists() and requirements.exists():
                console.print("  [dim]→[/dim] 正在从离线 wheels 安装 exec 工具的依赖喵～")
                subprocess.run(
                    [
                        str(dev_python),
                        "-m",
                        "pip",
                        "install",
                        "--no-index",
                        "--find-links",
                        str(wheels_dir),
                        "pip",
                        "setuptools",
                        "wheel",
                    ],
                    cwd=packpy_dir,
                    check=True,
                )
                _install_exec_tool_dependencies(dev_python, packpy_dir, requirements, wheels_dir)
            console.print("  [green]✓[/green] exec 工具 venv 已经造好啦喵～")
        except subprocess.CalledProcessError as exc:
            console.print(
                f"  [yellow]exec 工具 venv 创建失败（不影响核心功能）: {exc}[/yellow]"
            )
            import shutil
            shutil.rmtree(str(dev_venv), ignore_errors=True)
            return

    console.print("  [dim]→[/dim] 把源码软链到 exec 工具 venv 中喵～")
    try:
        site_packages = subprocess.check_output(
            [
                str(dev_python),
                "-c",
                "import sysconfig; print(sysconfig.get_paths()['purelib'])",
            ],
            text=True,
        ).strip()
    except Exception:
        console.print("  [yellow]无法读取 exec 工具 site-packages，跳过软链喵～[/yellow]")
        return

    if not site_packages:
        return

    pth_file = Path(site_packages) / "nekoclaw.pth"
    try:
        pth_file.write_text(str(_repo_root()), encoding="utf-8")
    except Exception:
        pass

    scripts_path = str(scripts_dir)
    current_path = os.environ.get("PATH", "")
    current_parts = [part for part in current_path.split(os.pathsep) if part]
    if scripts_path.casefold() not in {part.casefold() for part in current_parts}:
        os.environ["PATH"] = scripts_path + os.pathsep + current_path
    os.environ["VIRTUAL_ENV"] = str(dev_venv)
    os.environ.pop("PYTHONHOME", None)

    console.print(f"  [green]✓[/green] exec 工具 Python 已就绪喵: {dev_python} (已设置环境变量并继承至 EXEC Tool)")
    console.rule("[dim]· venv 检查完毕喵 ·[/dim]")
