"""entropic-series-d: its package resolves inside this member, under the shared namespace."""

from __future__ import annotations

from pathlib import Path

import entropic_substrate
import entropic_substrate.series.d as package

MEMBER = Path(__file__).resolve().parents[2]
PORTION = MEMBER / "src" / "entropic_substrate"


def test_the_package_resolves_inside_this_member() -> None:
    assert package.__file__ is not None
    assert Path(package.__file__).resolve() == PORTION / "series/d" / "__init__.py"


def test_the_public_surface_is_the_declared_all() -> None:
    assert package.__all__ == []


def test_this_members_portion_is_listed_by_the_shared_namespace() -> None:
    portions = [Path(entry).resolve() for entry in entropic_substrate.__path__]
    assert PORTION in portions
    assert not (PORTION / "__init__.py").exists(), "a namespace portion never holds __init__.py"
