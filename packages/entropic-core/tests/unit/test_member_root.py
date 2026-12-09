"""entropic-core: a portion of the shared namespace that holds no importable name yet.

Horizon M4 moves the residue's ``core`` package here whole. Until then the residue's
``core/__init__.py`` makes ``core`` a regular package, and a regular package's first
directory wins whole, so this member must hold nothing under ``core/``. The type
checker and the dependency check read zero Python files of this member; these
tests are what exercises it.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path

import entropic_substrate


def _portion(member_root: Path) -> Path:
    """This member's one directory on the shared namespace's path."""
    held = [
        directory
        for directory in (Path(entry).resolve() for entry in entropic_substrate.__path__)
        if directory.is_relative_to(member_root)
    ]
    assert len(held) == 1, held
    return held[0]


def test_its_portion_is_listed_by_the_shared_namespace(member_root: Path) -> None:
    assert _portion(member_root).is_dir()


def test_the_portion_holds_no_importable_name(member_root: Path) -> None:
    portion = _portion(member_root)
    held = sorted(path.name for path in portion.iterdir())
    assert held == ["README.md"], "the portion holds only the marker that states the deferral"
    assert not list(portion.rglob("*.py"))
    assert not list(portion.parent.glob("*.py"))


def test_core_resolves_to_the_residue_not_to_this_member(
    member_root: Path, workspace_root: Path
) -> None:
    spec = importlib.util.find_spec("entropic_substrate.core")
    assert spec is not None
    assert spec.origin is not None
    origin = Path(spec.origin).resolve()
    # The residue is the part of the workspace that is no member under ``packages``.
    inside = origin.relative_to(workspace_root)
    assert inside.parts[0] != "packages"
    assert inside.parts[-3:] == ("entropic_substrate", "core", "__init__.py")
    assert not origin.is_relative_to(member_root)


def test_the_two_roots_are_this_member_and_the_workspace(
    member_root: Path, workspace_root: Path, record_property: Callable[[str, object], None]
) -> None:
    """Asked from the member's own directory, with no environment, never from a depth."""
    record_property("member_root", str(member_root))
    record_property("workspace_root", str(workspace_root))
    assert member_root.relative_to(workspace_root).as_posix() == "packages/entropic-core"
    assert (member_root / "pyproject.toml").is_file()
    assert (workspace_root / "pyproject.toml").is_file()
