"""entropic-core: a portion of the shared namespace that holds no importable name yet.

Horizon M4 moves the residue's ``core`` package here whole. Until then the residue's
``core/__init__.py`` makes ``core`` a regular package, and a regular package's first
directory wins whole, so this member must hold nothing under ``core/``. The type
checker and the dependency check read zero Python files of this member; these
tests are what exercises it. That ``entropic_substrate.core`` resolves to the residue is a
claim about the workspace, so it is pinned in ``tests/repo/test_member_roots.py``; a member
copied out alone has no residue to resolve to, by design.
"""

from __future__ import annotations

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


def test_the_member_root_is_this_member(
    member_root: Path, record_property: Callable[[str, object], None]
) -> None:
    """Asked from the member's own directory, with no environment and no workspace above it."""
    record_property("member_root", str(member_root))
    assert member_root.name == "entropic-core"
    assert (member_root / "pyproject.toml").is_file()
