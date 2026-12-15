"""Build the Windows GUI release with PyInstaller.

Run from any directory with::

    python release.py

By default this creates a single-windowed executable at ``dist/HTSE-I.exe``.
Use ``--onedir`` for a folder-based build or ``--console`` to keep a console
window open for troubleshooting. Machine-specific ``settings.ini`` is never
copied into the release; the example template is placed beside the executable.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_NAME = "HTSE-I"
ENTRY_POINT = ROOT / "run_gui.py"


def _data_arg(source: Path, destination: str) -> str:
    """Format a PyInstaller data-file argument for the current platform."""
    if not source.is_file():
        raise FileNotFoundError(f"Required release file not found: {source}")
    return f"{source}{os.pathsep}{destination}"


def build() -> int:
    parser = argparse.ArgumentParser(description="Build the HTSE-I Windows app.")
    parser.add_argument(
        "--onedir",
        action="store_true",
        help="Create a folder containing the executable and its dependencies.",
    )
    parser.add_argument(
        "--console",
        action="store_true",
        help="Keep a console window open for troubleshooting.",
    )
    options = parser.parse_args()

    if sys.platform != "win32":
        print("Build the .exe on Windows; PyInstaller does not cross-compile.")
        return 2

    if find_spec("PyInstaller") is None:
        print("PyInstaller is not installed for this Python interpreter.")
        print(f'Install it with: "{sys.executable}" -m pip install pyinstaller')
        return 2

    if not ENTRY_POINT.is_file():
        print(f"GUI entry point not found: {ENTRY_POINT}")
        return 2

    dist_dir = ROOT / "dist"
    work_dir = ROOT / "build" / "pyinstaller"
    spec_dir = ROOT / "build"

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir" if options.onedir else "--onefile",
        "--console" if options.console else "--windowed",
        "--name",
        APP_NAME,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
        "--paths",
        str(ROOT),
        "--add-data",
        _data_arg(ROOT / "assets" / "logo.png", "assets"),
        "--add-data",
        _data_arg(ROOT / "gui" / "assets" / "check.svg", "gui/assets"),
        "--collect-submodules",
        "pyvisa_py",
        "--collect-submodules",
        "serial.tools",
        "--copy-metadata",
        "PyVISA",
        "--copy-metadata",
        "pyvisa-py",
        str(ENTRY_POINT),
    ]

    print(f"Building {APP_NAME} from {ENTRY_POINT} …")
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        print(f"PyInstaller failed with exit code {result.returncode}.")
        return result.returncode

    release_dir = dist_dir / APP_NAME if options.onedir else dist_dir
    executable = release_dir / f"{APP_NAME}.exe"
    if not executable.is_file():
        print(f"Build finished, but executable was not found: {executable}")
        return 1

    example_settings = ROOT / "settings.example.ini"
    if example_settings.is_file():
        shutil.copy2(example_settings, release_dir / example_settings.name)

    print(f"\nRelease ready: {executable}")
    print(
        "Before connecting instruments, copy settings.example.ini to "
        "settings.ini beside the executable and edit the instrument settings."
    )
    print("The source settings.ini is not included in the release.")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
