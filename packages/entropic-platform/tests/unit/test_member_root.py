"""entropic-platform: the import root resolves inside this member, and its surface is ``__all__``."""

from __future__ import annotations

from pathlib import Path

import entropic_platform

MEMBER = Path(__file__).resolve().parents[2]


def test_the_import_root_resolves_inside_this_member() -> None:
    assert entropic_platform.__file__ is not None
    assert (
        Path(entropic_platform.__file__).resolve()
        == MEMBER / "src" / "entropic_platform" / "__init__.py"
    )


def test_the_public_surface_is_the_declared_all() -> None:
    assert entropic_platform.__all__ == []


def test_a_liftable_root_is_a_regular_package() -> None:
    assert (MEMBER / "src" / "entropic_platform" / "__init__.py").is_file()
