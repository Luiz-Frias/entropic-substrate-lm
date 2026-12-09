"""entropic-platform: the import root resolves inside this member, and its surface is ``__all__``."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import entropic_platform


def test_the_import_root_resolves_inside_this_member(member_root: Path) -> None:
    assert entropic_platform.__file__ is not None
    origin = Path(entropic_platform.__file__).resolve()
    assert origin.is_relative_to(member_root)
    assert origin.name == "__init__.py"


def test_the_public_surface_is_the_declared_all() -> None:
    assert entropic_platform.__all__ == []


def test_a_liftable_root_is_a_regular_package() -> None:
    assert entropic_platform.__spec__ is not None
    assert entropic_platform.__spec__.submodule_search_locations is not None
    assert Path(entropic_platform.__file__ or "").name == "__init__.py"


def test_the_two_roots_are_this_member_and_the_workspace(
    member_root: Path, workspace_root: Path, record_property: Callable[[str, object], None]
) -> None:
    """Asked from the member's own directory, with no environment, never from a depth."""
    record_property("member_root", str(member_root))
    record_property("workspace_root", str(workspace_root))
    assert member_root.relative_to(workspace_root).as_posix() == "packages/entropic-platform"
    assert (member_root / "pyproject.toml").is_file()
    assert (workspace_root / "pyproject.toml").is_file()
