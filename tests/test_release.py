"""Test version allocation and build notes without invoking PyInstaller."""

from pathlib import Path

import pytest

import release


@pytest.mark.parametrize("bump, expected", [(3, (1, 3, 10)), (2, (1, 4, 1)), (1, (2, 1, 1))])
def test_version_bumps(bump, expected):
    assert release._next_version((1, 3, 9), bump) == expected


def test_version_order_and_first_build(tmp_path):
    first, _ = release._reserve_build_folder(tmp_path, 3)
    assert first.name == "v1.1.1"
    (tmp_path / "v1.1.9").mkdir()
    (tmp_path / "v1.1.10").mkdir()
    (tmp_path / "versions").mkdir()
    second, _ = release._reserve_build_folder(tmp_path, 3)
    assert second.name == "v1.1.11"
    third, _ = release._reserve_build_folder(tmp_path, 2)
    assert third.name == "v1.2.1"
    assert first.is_dir()


def test_success_failure_and_commit_baseline(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "ENTRY_POINT", tmp_path / "run_gui.py")
    (tmp_path / "settings.example.ini").write_text("[mode]\nremote = false\n", encoding="utf-8")
    (tmp_path / "settings.ini").write_text("private credentials", encoding="utf-8")
    commits = iter(["a" * 40, "b" * 40, "c" * 40])
    head = ""
    ranges = []

    def fake_git(*args):
        nonlocal head
        if args[0] == "rev-parse":
            head = next(commits)
            return head
        if args[0] == "log":
            ranges.append(args[-1])
            return "commit message"
        return ""

    monkeypatch.setattr(release, "_git", fake_git)

    def fake_build(options, dist_dir, release_dir, executable):
        if dist_dir.name == "v1.1.2":
            return 5, "Compilation failed"
        release_dir.mkdir(exist_ok=True)
        executable.write_bytes(b"exe")
        return 0, "Executable created"

    monkeypatch.setattr(release, "_build_executable", fake_build)

    assert release.build([]) == 0
    assert release.build([]) == 5
    assert release.build(["-2"]) == 0
    notes = lambda version: (tmp_path / "dist" / version / release.BUILD_NOTES).read_text(encoding="utf-8")
    assert "Status: SUCCESSFUL" in notes("v1.1.1")
    assert "Status: UNSUCCESSFUL" in notes("v1.1.2")
    assert "Compilation failed" in notes("v1.1.2")
    assert "Last successful build: v1.1.1" in notes("v1.2.1")
    assert "Duration (HH:MM:SS):" in notes("v1.2.1")
    assert "commit message" in notes("v1.2.1")
    assert ranges == ["a" * 40, "a" * 40 + ".." + "b" * 40, "a" * 40 + ".." + "c" * 40]


def test_missing_pyinstaller_still_records_failed_build(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "ROOT", tmp_path)
    monkeypatch.setattr(release, "find_spec", lambda _: None)
    monkeypatch.setattr(release, "_commit_details", lambda _: ("Unavailable", "Unknown", "None", "", ""))
    (tmp_path / "settings.example.ini").write_text("[mode]\nremote = false\n", encoding="utf-8")
    (tmp_path / "settings.ini").write_text("private credentials", encoding="utf-8")
    assert release.build([]) == 2
    folder = tmp_path / "dist" / "v1.1.1"
    assert (folder / "settings.ini").read_text(encoding="utf-8") == (tmp_path / "settings.example.ini").read_text(encoding="utf-8")
    assert "Status: UNSUCCESSFUL" in (folder / release.BUILD_NOTES).read_text(encoding="utf-8")
