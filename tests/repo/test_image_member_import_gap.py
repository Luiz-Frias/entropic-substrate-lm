"""An image built from this ``Containerfile`` can import every member; the pinned image is another half.

The training image copies ``packages/`` so that the project install parses the workspace table
and so that the source attestation covers everything the image holds (plan row D38). It installs
no member. Under the operator's ruling of 2026-12-10 (plan row D40, "Yes, that one line") the
``PYTHONPATH`` line names the residue's ``src`` and then every member's source root, in the member
table's order, each as the image lays it out. So an image BUILT FROM THIS FILE holds each member's
code and can import it. MEASURED 2026-12-09 [M] (conductor) before the line: after the real
install, the residue's modules resolved and the two liftable roots and the cli member did not.

What this file pins, for every row of the member table, in any state of the member's code (a root
that holds only a README is a row too, and the day it gains a module the image already reaches it):

* the member's source root, as the image lays it out, is a ``PYTHONPATH`` entry (coverage counts
  entries of that line only; an install ``RUN`` is not coverage here);
* the line is exactly the residue's root then each member's, in table order, with nothing else.

It also keeps the older guard: no member holds code the image can neither install nor reach.

What it does NOT prove: the pinned image. The image named in ``docs/deploy-h100.md`` was built on
2026-10-28, before the line, and its baked environment reads ``PYTHONPATH=/app/src`` [M, ``podman
image inspect``, nothing run]. No test here builds, pulls or runs an image, and under the freeze
(rulings R12 and R25) the pinned one is not rebuilt. That half, whether the logger-smoke recipe may
carry the path under the freeze, is owned by FOR-1899 at horizon M4's design gate.

"A module with code" is read by AST. An inert package marker is exactly: an optional module
docstring, ``from __future__ import ...``, and ``__all__`` bound to an empty list or tuple.
Anything else is code, and so is a file that does not parse.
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
        member_dir = member_table.member_dir(member)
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


def members_off_the_path(
    image: ctx.ImageFile,
    members: Sequence[member_table.Member],
    tracked: Sequence[str],
) -> list[str]:
    """One message per member whose source root, as the image lays it out, is not a path entry."""
    on_path = ctx.pythonpath_entries(image)
    problems: list[str] = []
    for member in members:
        root = image_root(image, member.source_root, tracked)
        if root is not None and root in on_path:
            continue
        where = (
            "no COPY of the Containerfile reaches it"
            if root is None
            else f"the image lays it out at {root!r}"
        )
        problems.append(
            f"member {member.name!r} source root {member.source_root!r}: {where}, and it is not "
            f"on PYTHONPATH {list(on_path)}. Extend the PYTHONPATH line with the member's root "
            f"(the pinned image is a separate half, owned by {OWNER})"
        )
    return problems


def expected_path(
    image: ctx.ImageFile,
    members: Sequence[member_table.Member],
    tracked: Sequence[str],
) -> list[str]:
    """The path entries the table asks for: each row's root as the image lays it out, in order."""
    return [image_root(image, member.source_root, tracked) or "<not copied>" for member in members]


def _read(name: str) -> str:
    return (REPO_ROOT / name).read_text(encoding="utf-8")


def _image_text() -> str:
    return (REPO_ROOT / "Containerfile").read_text(encoding="utf-8")


def test_no_member_holds_code_the_image_cannot_import() -> None:
    image = ctx.parse_containerfile(_image_text())
    problems = uncovered_with_code(image, member_table.MEMBERS, ctx.tracked_files(REPO_ROOT), _read)
    assert problems == [], "\n".join(problems)


def test_the_committed_package_markers_are_inert_and_the_residue_is_reached() -> None:
    """Non-vacuous: the markers exist, hold no code, and the residue is the code that is covered.

    Narrowed from every ``.py`` under a member root to the package ``__init__.py`` markers: the two
    liftable roots now hold modules with code (their own tests and the broader guard above judge
    those). At the parent tip the files this read were exactly six such markers, so it still reads
    all of them.
    """
    tracked = ctx.tracked_files(REPO_ROOT)
    image = ctx.parse_containerfile(_image_text())
    markers = [
        name
        for member in member_table.MEMBERS
        if member.source_root != "src"
        for name in tracked
        if name.endswith("/__init__.py") and ctx.is_under(name, member.source_root)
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


# --- the standing test: every member's source root is on the path the file declares --------------

_PARENT_TIP_PATH = "ENV PYTHONPATH=/app/src\n"
_RESIDUE = member_table.MEMBERS[0]
_OTHERS = [member for member in member_table.MEMBERS if member is not _RESIDUE]


def _declared() -> tuple[str, ctx.ImageFile]:
    text = _image_text()
    return text, ctx.parse_containerfile(text)


def _line(image: ctx.ImageFile) -> str:
    assert image.pythonpath is not None
    return f"ENV PYTHONPATH={image.pythonpath}\n"


def _with_path(entries: Sequence[str]) -> ctx.ImageFile:
    text, image = _declared()
    assert text.count(_line(image)) == 1
    return ctx.parse_containerfile(
        text.replace(_line(image), f"ENV PYTHONPATH={':'.join(entries)}\n")
    )


def test_every_member_source_root_is_on_the_path_the_containerfile_declares() -> None:
    _, image = _declared()
    tracked = ctx.tracked_files(REPO_ROOT)
    assert members_off_the_path(image, member_table.MEMBERS, tracked) == []


def test_the_declared_path_is_the_residue_then_each_member_in_table_order_and_nothing_else() -> (
    None
):
    _, image = _declared()
    tracked = ctx.tracked_files(REPO_ROOT)
    expected = expected_path(image, member_table.MEMBERS, tracked)
    assert len(expected) == len(member_table.MEMBERS) == 8
    assert "<not copied>" not in expected
    assert expected[0] == "/app/src"
    assert list(ctx.pythonpath_entries(image)) == expected


def test_the_row_that_holds_no_code_is_a_row_too() -> None:
    """A member whose root holds a README only (the core member) is judged like any other."""
    tracked = ctx.tracked_files(REPO_ROOT)
    codeless = [
        member
        for member in _OTHERS
        if not any(
            name.endswith(".py") and ctx.is_under(name, member.source_root) for name in tracked
        )
    ]
    assert [member.name for member in codeless] == ["entropic-core"]
    _, image = _declared()
    entries = [entry for entry in ctx.pythonpath_entries(image) if "entropic-core" not in entry]
    problems = members_off_the_path(_with_path(entries), member_table.MEMBERS, tracked)
    assert len(problems) == 1 and "entropic-core" in problems[0]


@pytest.mark.parametrize("member", _OTHERS, ids=lambda member: member.name)
def test_one_member_root_removed_from_the_line_is_red_naming_that_member(
    member: member_table.Member,
) -> None:
    tracked = ctx.tracked_files(REPO_ROOT)
    _, image = _declared()
    landing = image_root(image, member.source_root, tracked)
    entries = [entry for entry in ctx.pythonpath_entries(image) if entry != landing]
    assert len(entries) == len(member_table.MEMBERS) - 1
    problems = members_off_the_path(_with_path(entries), member_table.MEMBERS, tracked)
    assert len(problems) == 1
    assert f"member {member.name!r}" in problems[0] and OWNER in problems[0]


def test_the_line_as_it_was_at_the_parent_tip_is_red_naming_every_member_but_the_residue() -> None:
    text, image = _declared()
    parent = ctx.parse_containerfile(text.replace(_line(image), _PARENT_TIP_PATH))
    assert ctx.pythonpath_entries(parent) == ("/app/src",)
    problems = members_off_the_path(parent, member_table.MEMBERS, ctx.tracked_files(REPO_ROOT))
    named = [
        member.name for member in _OTHERS if any(f"member {member.name!r}" in p for p in problems)
    ]
    assert named == [member.name for member in _OTHERS]
    assert len(problems) == len(_OTHERS) == 7
    assert not any(f"member {_RESIDUE.name!r}" in problem for problem in problems)


def test_a_root_the_image_lays_out_elsewhere_does_not_cover_the_member() -> None:
    tracked = ctx.tracked_files(REPO_ROOT)
    text, _ = _declared()
    relocated = ctx.parse_containerfile(
        text.replace("COPY packages/ ./packages/", "COPY packages/ ./vendor/")
    )
    problems = members_off_the_path(relocated, member_table.MEMBERS, tracked)
    assert len(problems) == len(_OTHERS)
    assert all("/app/vendor/" in problem for problem in problems)


def test_a_reordered_path_is_not_the_declared_one() -> None:
    tracked = ctx.tracked_files(REPO_ROOT)
    _, image = _declared()
    expected = expected_path(image, member_table.MEMBERS, tracked)
    swapped = [expected[0], *reversed(expected[1:])]
    assert list(ctx.pythonpath_entries(_with_path(swapped))) != expected


def test_the_docstring_says_what_it_does_not_prove_and_who_owns_that_half() -> None:
    doc = __doc__ or ""
    assert "does NOT prove" in doc
    assert "pinned image" in doc
    assert OWNER in doc
