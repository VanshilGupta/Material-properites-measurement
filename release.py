"""Build the Windows GUI release with PyInstaller.

Run from any directory with::

    python release.py

Each build gets its own directory under ``dist``, starting at ``v1.1.1``.
By default the third version number increases. Use ``-2`` or ``-1`` to
increase the second or first number, respectively. Lower numbers reset to 1.
The directory also records the build result, timings and source commits.
Use ``--onedir`` for a folder-based build or ``--console`` to keep a console
window open for troubleshooting.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path


ROOT = Path(__file__).resolve().parent
APP_NAME = "HTSE-I"
ENTRY_POINT = ROOT / "run_gui.py"
BUILD_NOTES = "build_notes.txt"
VERSION_PATTERN = re.compile(r"v([1-9]\d*)\.([1-9]\d*)\.([1-9]\d*)")
BuildVersion = tuple[int, int, int]
RecordedBuild = tuple[BuildVersion, Path]


def _versioned_builds(dist_dir: Path) -> list[RecordedBuild]:
    builds = []
    for path in dist_dir.iterdir():
        match = VERSION_PATTERN.fullmatch(path.name)
        if path.is_dir() and match:
            builds.append((tuple(map(int, match.groups())), path))
    return sorted(builds, reverse=True)


def _next_version(previous: BuildVersion | None, bump: int) -> BuildVersion:
    if previous is None:
        return (1, 1, 1)
    major, minor, patch = previous
    if bump == 1:
        return (major + 1, 1, 1)
    if bump == 2:
        return (major, minor + 1, 1)
    return (major, minor, patch + 1)


def _reserve_build_folder(dist_dir: Path, bump: int) -> tuple[Path, list[RecordedBuild]]:
    """Allocate a fresh version directory without replacing existing builds."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    while True:
        builds = _versioned_builds(dist_dir)
        version = _next_version(builds[0][0] if builds else None, bump)
        release_folder = dist_dir / ("v" + ".".join(map(str, version)))
        try:
            release_folder.mkdir()
        except FileExistsError:
            # Another build may have reserved the same version in the meantime.
            if not release_folder.is_dir():
                raise
            continue
        return release_folder, builds


def _last_successful_build(builds: list[RecordedBuild]) -> tuple[str | None, str | None]:
    for _, folder in builds:
        try:
            notes = (folder / BUILD_NOTES).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if "Status: SUCCESSFUL" not in notes.splitlines():
            continue
        commit = re.search(r"^Source commit: ([0-9a-f]{40,64})$", notes, re.MULTILINE)
        if commit:
            return folder.name, commit.group(1)
        return folder.name, None
    return None, None


def _git(*arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments], cwd=ROOT, check=True, capture_output=True,
        encoding="utf-8", errors="replace",
    ).stdout.strip()


def _commit_details(builds: list[RecordedBuild]) -> tuple[str, str, str, str, str]:
    previous_version, previous_commit = _last_successful_build(builds)
    baseline = previous_version or "None (first recorded release)"
    commit = "Unavailable"
    dirty = "Unknown"
    messages = "Git history unavailable."
    warning = ""
    try:
        commit = _git("rev-parse", "HEAD")
        dirty = "Yes" if _git("status", "--porcelain", "--untracked-files=normal") else "No"
        history_range = commit
        if previous_commit:
            try:
                _git("cat-file", "-e", f"{previous_commit}^{{commit}}")
            except subprocess.CalledProcessError:
                warning = "Previous build commit is unavailable; showing all current history."
            else:
                history_range = f"{previous_commit}..{commit}"
        elif previous_version:
            warning = "Previous build has no recorded commit; showing all current history."
        messages = _git("log", "--reverse", "--format=%h %s%n%b", history_range)
        if not messages:
            messages = "No new commits since the last successful build."
    except (OSError, subprocess.CalledProcessError) as exc:
        warning = f"Could not collect Git history: {exc}"
    return commit, dirty, baseline, messages, warning


def _write_build_notes(folder: Path, *, status: str, started_at: datetime,
                       duration: float, options, source_commit: str, dirty: str,
                       baseline: str, messages: str, warning: str,
                       executable: Path, exit_code: int, detail: str) -> None:
    finished_at = datetime.now().astimezone()
    minutes, seconds = divmod(duration, 60)
    hours, minutes = divmod(int(minutes), 60)
    elapsed = f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"
    lines = [
        f"{APP_NAME} release {folder.name}",
        "=" * 60,
        f"Version: {folder.name}",
        f"Status: {status}",
        f"Started: {started_at.isoformat(timespec='seconds')}",
        f"Finished: {finished_at.isoformat(timespec='seconds')}",
        f"Duration (HH:MM:SS): {elapsed}",
        f"Exit code: {exit_code}",
        f"Build type: {'onedir' if options.onedir else 'onefile'}",
        f"Console: {'Enabled' if options.console else 'Disabled'}",
        f"Executable: {executable.relative_to(folder)}",
        f"Result: {detail}",
        "",
        "Git history",
        "-" * 60,
        f"Source commit: {source_commit}",
        f"Uncommitted changes or untracked files: {dirty}",
        f"Last successful build: {baseline}",
    ]
    if warning:
        lines.append(f"Git note: {warning}")
    lines.extend(["", "Commit messages since the last successful build:", messages, ""])
    (folder / BUILD_NOTES).write_text("\n".join(lines), encoding="utf-8")


def _data_arg(source: Path, destination: str) -> str:
    """Format a PyInstaller data-file argument for the current platform."""
    if not source.is_file():
        raise FileNotFoundError(f"Required release file not found: {source}")
    return f"{source}{os.pathsep}{destination}"


def build(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the HTSE-I Windows app.")
    versions = parser.add_mutually_exclusive_group()
    versions.add_argument("-1", dest="bump", action="store_const", const=1,
                          help="Bump the first number and reset the other numbers to 1.")
    versions.add_argument("-2", dest="bump", action="store_const", const=2,
                          help="Bump the second number and reset the third number to 1.")
    parser.set_defaults(bump=3)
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
    options = parser.parse_args(argv)
    started_at = datetime.now().astimezone()
    start_time = time.monotonic()
    dist_dir, builds = _reserve_build_folder(ROOT / "dist", options.bump)
    commit, dirty, baseline, messages, warning = (
        "Unavailable", "Unknown", "Unknown", "Git history unavailable.", ""
    )
    release_dir = dist_dir / APP_NAME if options.onedir else dist_dir
    executable = release_dir / f"{APP_NAME}.exe"
    exit_code = 1
    detail = "Build did not finish."

    print(f"Building {APP_NAME} {dist_dir.name} ...")
    try:
        commit, dirty, baseline, messages, warning = _commit_details(builds)
        exit_code, detail = _build_executable(options, dist_dir, release_dir, executable)
    except KeyboardInterrupt:
        exit_code = 130
        detail = "Build interrupted."
    except Exception as exc:
        exit_code = 1
        detail = f"{type(exc).__name__}: {exc}"
    finally:
        status = "SUCCESSFUL" if exit_code == 0 else "UNSUCCESSFUL"
        _write_build_notes(
            dist_dir, status=status, started_at=started_at,
            duration=time.monotonic() - start_time, options=options,
            source_commit=commit, dirty=dirty, baseline=baseline,
            messages=messages, warning=warning, executable=executable,
            exit_code=exit_code, detail=detail,
        )
    print(f"{status}: {detail}")
    print(f"Build notes: {dist_dir / BUILD_NOTES}")
    return exit_code


def _build_executable(options, dist_dir: Path, release_dir: Path,
                      executable: Path) -> tuple[int, str]:
    # Keep the safe settings template in the version folder, even if the
    # build fails. Local settings.ini may contain machine-specific credentials.
    example_settings = ROOT / "settings.example.ini"
    shutil.copy2(example_settings, dist_dir / "settings.example.ini")
    shutil.copy2(example_settings, dist_dir / "settings.ini")

    if sys.platform != "win32":
        return 2, "Build the .exe on Windows; PyInstaller does not cross-compile."

    if find_spec("PyInstaller") is None:
        return 2, ("PyInstaller is not installed for this Python interpreter. "
                   f'Install it with: "{sys.executable}" -m pip install pyinstaller')

    if not ENTRY_POINT.is_file():
        return 2, f"GUI entry point not found: {ENTRY_POINT}"

    work_dir = ROOT / "build" / "pyinstaller" / dist_dir.name
    spec_dir = ROOT / "build" / dist_dir.name
    spec_dir.mkdir(parents=True, exist_ok=True)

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

    # Keep the complete compiler output alongside the notes and mirror it to
    # the console so a failed build can be diagnosed later.
    with (dist_dir / "build.log").open("w", encoding="utf-8") as log:
        with subprocess.Popen(
            command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
        ) as process:
            try:
                for line in process.stdout:
                    log.write(line)
                    print(line, end="", flush=True)
                returncode = process.wait()
            except KeyboardInterrupt:
                process.terminate()
                process.wait()
                raise
    if returncode != 0:
        return returncode, f"PyInstaller failed with exit code {returncode}. See build.log."

    if not executable.is_file():
        return 1, f"Build finished, but executable was not found: {executable}"

    if options.onedir:
        shutil.copy2(example_settings, release_dir / "settings.example.ini")
        shutil.copy2(example_settings, release_dir / "settings.ini")

    print(f"\nRelease ready: {executable}")
    print(
        "Before connecting instruments, edit settings.ini beside the executable."
    )
    print("The source settings.ini is not included in the release.")
    return 0, f"Executable created at {executable.relative_to(dist_dir)}."


if __name__ == "__main__":
    raise SystemExit(build())
