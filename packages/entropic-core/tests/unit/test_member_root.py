"""entropic-core: a portion of the shared namespace that holds no importable name yet.

Horizon M4 moves the residue's ``core`` package here whole. Until then the residue's
``core/__init__.py`` makes ``core`` a regular package, and a regular package's first
directory wins whole, so this member must hold nothing under ``core/``. The type
checker and the dependency check read zero Python files of this member; these
tests are what exercises it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import entropic_substrate

MEMBER = Path(__file__).resolve().parents[2]
PORTION = MEMBER / "src" / "entropic_substrate"
RESIDUE_SOURCE = MEMBER.parents[1] / "src"


def test_its_portion_is_listed_by_the_shared_namespace() -> None:
    portions = [Path(entry).resolve() for entry in entropic_substrate.__path__]
    assert PORTION in portions


def test_the_portion_holds_no_importable_name() -> None:
    held = sorted(path.name for path in PORTION.iterdir())
    assert held == ["README.md"], "the portion holds only the marker that states the deferral"
    assert not list(PORTION.rglob("*.py"))
    assert not list((MEMBER / "src").glob("*.py"))


def test_core_resolves_to_the_residue_not_to_this_member() -> None:
    spec = importlib.util.find_spec("entropic_substrate.core")
    assert spec is not None
    assert spec.origin is not None
    origin = Path(spec.origin).resolve()
    assert origin == (RESIDUE_SOURCE / "entropic_substrate" / "core" / "__init__.py").resolve()
    assert not origin.is_relative_to(MEMBER)
