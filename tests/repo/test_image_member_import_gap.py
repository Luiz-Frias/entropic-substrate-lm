"""A placeholder for the gap that stays open: members the image copies but cannot import.

The training image copies ``packages/`` so that the project install parses the workspace table
and so that the source attestation covers everything the image holds (plan row D38). It does
not install any member, and ``PYTHONPATH`` names the residue's ``src`` alone. MEASURED
2026-12-09 [M] (conductor): after the real install, the residue's modules resolve and the two
liftable roots and the cli member do not. Nothing imports a member today, so nothing is wrong
yet. The day a member's source root holds a module with code, an image built from this
``Containerfile`` would hold it and fail to import it on the pod.

This test goes red at that moment, by name, and says which ticket owns the choice. Choosing
between installing the members and extending ``PYTHONPATH`` belongs to the horizon that moves
the first module (FOR-1899, horizon M4); it is not made here.

"A module with code" is read by AST. An inert package marker is exactly: an optional module
docstring, ``from __future__ import ...``, and ``__all__`` bound to an empty list or tuple.
Anything else is code, and so is a file that does not parse. A member is covered when its
source root is on ``PYTHONPATH`` as the image lays it out, or an install ``RUN`` names the
member's directory explicitly; any form the reader cannot read counts as not covered.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import PurePosixPath

import member_table
import pytest

import image_context as ctx
import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
OWNER = "FOR-1899"


def image_root(image: ctx.ImageFile, path: str, tracked: Sequence[str]) -> str | None:
    """Where the image puts context path ``path``, or ``None`` when no context COPY reaches it."""
    copies = ctx.covering_copies(image, path)
    return ctx.landing(copies[-1], path, tracked) if copies else None


def uncovered_with_code(
    image: ctx.ImageFile,
    members: Sequence[member_table.Member],
    tracked: Sequence[str],
    read: Callable[[str], str],
) -> list[str]:
    """One message per member whose source root holds code the image can neither install nor reach."""
    installed = {
        target for run in image.runs for target in ctx.install_targets(run.command, image.workdir)
    }
    on_path = set(ctx.pythonpath_entries(image))
    problems: list[str] = []
    for member in members:
        root = image_root(image, member.source_root, tracked)
        member_dir = str(PurePosixPath(member.source_root).parent)
        # Where the image puts the member's directory; one no COPY reaches keeps its
        # workdir-relative spelling.
        directory = image_root(image, member_dir, tracked) or str(
            PurePosixPath(image.workdir) / member_dir
        )
        if (root is not None and root in on_path) or directory in installed:
            continue
        code = [
            name
            for name in tracked
            if name.endswith(".py")
            and ctx.is_under(name, member.source_root)
            and ctx.has_code(read(name))
        ]
        if code:
            problems.append(
                f"member {member.name!r} holds code ({code[0]}) but the Containerfile neither "
                f"installs {directory!r} nor puts its source root on PYTHONPATH. Remedy, owned "
                f"by {OWNER} (horizon M4): install the member in the image, or extend PYTHONPATH "
                "with its source root"
            )
    return problems


def _read(name: str) -> str:
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def _image_text() -> str:
    return (REPO_ROOT / "Containerfile").read_text(encoding="utf-8")


def test_no_member_holds_code_the_image_cannot_import() -> None:
    image = ctx.parse_containerfile(_image_text())
    problems = uncovered_with_code(image, member_table.MEMBERS, ctx.tracked_files(REPO_ROOT), _read)
    assert problems == [], "\n".join(problems)


def test_the_committed_package_markers_are_inert_and_the_residue_is_reached() -> None:
    """Non-vacuous: the markers exist, hold no code, and the residue is the code that is covered."""
    tracked = ctx.tracked_files(REPO_ROOT)
    image = ctx.parse_containerfile(_image_text())
    markers = [
        name
        for member in member_table.MEMBERS
        if member.source_root != "src"
        for name in tracked
        if name.endswith(".py") and ctx.is_under(name, member.source_root)
    ]
    assert len(markers) >= 6
    assert [name for name in markers if ctx.has_code(_read(name))] == []
    residue = member_table.MEMBERS[0]
    assert image_root(image, residue.source_root, tracked) in ctx.pythonpath_entries(image)
    assert any(
        ctx.has_code(_read(name))
        for name in tracked
        if name.startswith("src/") and name.endswith(".py")
    )


# --- the placeholder has teeth: each shape on a synthetic image ---------------------------------

_BASE = """\
FROM base
WORKDIR /app
COPY pyproject.toml ./
COPY src/ ./src/
COPY packages/ ./packages/
RUN /bin/uv pip install --system --no-deps .
ENV PYTHONPATH=/app/src
"""
_KERNEL = member_table.Member(
    name="entropic-kernel",
    source_root="packages/entropic-kernel/src",
    import_roots=("entropic_kernel",),
    tests_root="packages/entropic-kernel/tests",
    kinds=("unit",),
)
_FILE = "packages/entropic-kernel/src/entropic_kernel/__init__.py"
_TRACKED = ("pyproject.toml", "src/entropic_substrate/a.py", _FILE)


def _problems(source: str, image_text: str = _BASE) -> list[str]:
    return uncovered_with_code(
        ctx.parse_containerfile(image_text), (_KERNEL,), _TRACKED, lambda _name: source
    )


_COMMITTED_MARKER = (
    '"""A member."""\n\nfrom __future__ import annotations\n\n__all__: list[str] = []\n'
)


@pytest.mark.parametrize(
    "source",
    [
        "",
        '"""Only a docstring."""\n',
        _COMMITTED_MARKER,
        "__all__ = ()\n",
        "from __future__ import annotations\n__all__ = []\n",
    ],
)
def test_an_inert_marker_stays_green(source: str) -> None:
    assert _problems(source) == []


@pytest.mark.parametrize(
    "source",
    [
        _COMMITTED_MARKER + "\n\ndef planted() -> int:\n    return 1\n",
        _COMMITTED_MARKER + "VALUE = 1\n",
        '__all__ = ["name"]\n',
        "import os\n",
        "from os import path\n",
        "from . import sibling\n",
        "def broken(:\n",
        '"""Doc."""\n"""A second string is code."""\n',
        "__all__ += []\n",
    ],
)
def test_anything_beyond_an_inert_marker_is_code_and_goes_red_by_name(source: str) -> None:
    problems = _problems(source)
    assert len(problems) == 1
    assert "entropic-kernel" in problems[0] and OWNER in problems[0]
    assert "install the member" in problems[0] and "extend PYTHONPATH" in problems[0]


def test_code_is_fine_once_the_member_is_installed_or_its_source_root_is_on_the_path() -> None:
    code = "def f() -> None: ...\n"
    installed = _BASE.replace(
        "RUN /bin/uv pip install --system --no-deps .",
        "RUN /bin/uv pip install --system --no-deps . ./packages/entropic-kernel",
    )
    on_path = _BASE.replace(
        "PYTHONPATH=/app/src", "PYTHONPATH=/app/src:/app/packages/entropic-kernel/src"
    )
    assert _problems(code, installed) == []
    assert _problems(code, on_path) == []
    assert len(_problems(code)) == 1


def test_the_install_directory_follows_where_the_image_copies_the_member() -> None:
    """A relocated ``COPY`` moves the member's directory, so the install must name the new spot."""
    code = "def f() -> None: ...\n"
    relocated = _BASE.replace("COPY packages/ ./packages/", "COPY packages/ ./vendor/")
    at_new_spot = relocated.replace(
        "RUN /bin/uv pip install --system --no-deps .",
        "RUN /bin/uv pip install --system --no-deps . ./vendor/entropic-kernel",
    )
    at_old_spot = at_new_spot.replace("./vendor/entropic-kernel", "./packages/entropic-kernel")
    assert _problems(code, at_new_spot) == []
    problems = _problems(code, at_old_spot)
    assert len(problems) == 1
    assert "/app/vendor/entropic-kernel" in problems[0]


def test_a_source_root_the_image_never_copies_is_judged_by_its_code() -> None:
    uncopied = _BASE.replace("COPY packages/ ./packages/\n", "")
    assert len(_problems("def f() -> None: ...\n", uncopied)) == 1
    assert _problems(_COMMITTED_MARKER, uncopied) == []


def test_a_path_entry_for_another_root_does_not_cover_the_member() -> None:
    elsewhere = _BASE.replace("PYTHONPATH=/app/src", "PYTHONPATH=/app/packages/other/src")
    assert len(_problems("def f() -> None: ...\n", elsewhere)) == 1
