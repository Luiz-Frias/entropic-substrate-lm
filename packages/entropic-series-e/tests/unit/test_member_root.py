"""entropic-series-e: its package resolves inside this member, under the shared namespace."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import entropic_substrate
import entropic_substrate.series.e as package


def _portion(member_root: Path) -> Path:
    """This member's one directory on the shared namespace's path."""
    held = [
        directory
        for directory in (Path(entry).resolve() for entry in entropic_substrate.__path__)
        if directory.is_relative_to(member_root)
    ]
    assert len(held) == 1, held
    return held[0]


def test_the_package_resolves_inside_this_member(member_root: Path) -> None:
    portion = _portion(member_root)
    assert package.__file__ is not None
    assert Path(package.__file__).resolve() == portion / "series/e" / "__init__.py"


def test_the_public_surface_is_the_declared_all() -> None:
    assert package.__all__ == []


def test_this_members_portion_is_listed_by_the_shared_namespace(member_root: Path) -> None:
    portion = _portion(member_root)
    assert not (portion / "__init__.py").exists(), "a namespace portion never holds __init__.py"


def test_the_two_roots_are_this_member_and_the_workspace(
    member_root: Path, workspace_root: Path, record_property: Callable[[str, object], None]
) -> None:
    """Asked from the member's own directory, with no environment, never from a depth."""
    record_property("member_root", str(member_root))
    record_property("workspace_root", str(workspace_root))
    assert member_root.relative_to(workspace_root).as_posix() == "packages/entropic-series-e"
    assert (member_root / "pyproject.toml").is_file()
    assert (workspace_root / "pyproject.toml").is_file()
