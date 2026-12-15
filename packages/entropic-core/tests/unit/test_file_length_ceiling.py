"""The member's own file-length ceiling (plan ruling R17): no source file is longer than it.

This file is byte-identical in every member's ``tests/unit`` folder, and the root's
``tests/architecture/test_file_length_ceiling.py`` reads ``CEILING`` from it; the number is stated
here once and nowhere else. ``tests/repo/test_member_roots.py`` pins the seven copies equal, and
pins that the directory this check reads is that member's source root in the member table, by
running the check and reading back what it recorded.

The ceiling only ratchets down. The root test holds it equal to the longest source file across
every member, so a tree that shrinks lowers the number in all seven copies in one change. A member
holds the upper bound only: an equality here would be red in every member that holds only a package
marker.

The member's source directory is read from its own ``pyproject.toml`` (the setuptools
``package-dir`` the member already declares), so the check names no folder, finds nothing by the
depth of this file and needs nothing above the member: it holds when the member is copied out
alone. A line is a newline, plus one for a last line with none (``wc -l``, which gives the same
figure for the longest file in the workspace).

The only imports beyond the standard library are ``pytest``, for the fixtures the member
``conftest.py`` provides.
"""

from __future__ import annotations

import tomllib
from collections.abc import Callable
from pathlib import Path

import pytest

CEILING = 1280


def source_directory(member_root: Path) -> Path:
    """The member's source directory, as its own project file declares it."""
    project = tomllib.loads((member_root / "pyproject.toml").read_text(encoding="utf-8"))
    declared = project["tool"]["setuptools"]["package-dir"][""]
    directory = member_root / declared
    if not directory.is_dir():
        message = f"the declared source directory {directory} does not exist"
        raise RuntimeError(message)
    return directory


def source_files(directory: Path) -> list[Path]:
    """Every Python file under the directory, sorted."""
    return sorted(directory.rglob("*.py"))


def line_count(path: Path) -> int:
    data = path.read_bytes()
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def too_long(files: list[Path], ceiling: int) -> dict[str, int]:
    """``{path: lines}`` for each file longer than the ceiling."""
    return {str(path): line_count(path) for path in files if line_count(path) > ceiling}


def test_no_source_file_is_longer_than_the_ceiling(
    member_root: Path, record_property: Callable[[str, object], None]
) -> None:
    directory = source_directory(member_root)
    files = source_files(directory)
    record_property("source_directory", str(directory))
    record_property("files_read", str(len(files)))
    assert too_long(files, CEILING) == {}


def test_a_file_padded_past_the_ceiling_is_found(tmp_path: Path) -> None:
    padded = tmp_path / "sample.py"
    padded.write_text("x = 1\n" * (CEILING + 1), encoding="utf-8")
    assert too_long([padded], CEILING) == {str(padded): CEILING + 1}


def test_a_file_at_the_ceiling_is_not_found(tmp_path: Path) -> None:
    exact = tmp_path / "sample.py"
    exact.write_text("x = 1\n" * CEILING, encoding="utf-8")
    assert too_long([exact], CEILING) == {}


def test_a_last_line_with_no_newline_counts_and_an_empty_file_is_empty(tmp_path: Path) -> None:
    unterminated = tmp_path / "unterminated.py"
    unterminated.write_text("x = 1\ny = 2", encoding="utf-8")
    empty = tmp_path / "empty.py"
    empty.write_text("", encoding="utf-8")
    assert line_count(unterminated) == 2
    assert line_count(empty) == 0


def test_a_missing_source_directory_is_refused_by_name(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.setuptools]\npackage-dir = { "" = "gone" }\n', encoding="utf-8"
    )
    with pytest.raises(RuntimeError, match="does not exist"):
        source_directory(tmp_path)
