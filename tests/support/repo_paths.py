"""The repository root, found by marker instead of by the caller's depth.

Test modules live at several depths under ``tests/``. Deriving the root as
``Path(__file__).resolve().parents[N]`` encodes each file's depth in the file,
so a move re-points it without any error. ``REPO_ROOT`` walks up from this
module to the first directory holding ``pyproject.toml``.

Two questions are answered without encoding a file's depth: the workspace root
(``REPO_ROOT``) and the root of the member a path belongs to (``member_root``).
Every root a guard scans comes from ``scripts/member_table.py`` through
``source_roots`` and ``tests_roots``, and a named first-party package is resolved
through the same table by ``package_dirs`` and ``package_files``.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from pathlib import Path, PurePosixPath

import member_table

MARKER = "pyproject.toml"


def find_root(start: Path) -> Path:
    """First directory at or above ``start`` that holds the project marker."""
    for candidate in (start, *start.parents):
        if (candidate / MARKER).is_file():
            return candidate
    message = f"no {MARKER} at or above {start}"
    raise RuntimeError(message)


REPO_ROOT = find_root(Path(__file__).resolve().parent)
TESTS_ROOT = REPO_ROOT / "tests"


def member_root(
    path: Path, *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> Path:
    """The directory of the member ``path`` belongs to, in the tree rooted at ``root``.

    A path under a member's source root or tests root answers that member's directory; a path
    under ``src`` or ``tests`` answers the workspace root (the residue is a member whose directory
    is the root). A path outside ``root`` is refused by name.
    """
    table = member_table.MEMBERS if members is None else members
    base = root.resolve()
    try:
        relative = path.resolve().relative_to(base)
    except ValueError:
        message = f"{path} is not under the workspace root {base}"
        raise ValueError(message) from None
    owner = member_table.owner_of(relative.as_posix(), members=table)
    return base / member_table.member_dir(owner)


def source_roots(
    *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> tuple[Path, ...]:
    """Every member's source root as a path under ``root``: what a scan of all source reads."""
    table = member_table.MEMBERS if members is None else members
    return tuple(root / relative for relative in member_table.source_roots(members=table))


def tests_roots(
    *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> tuple[Path, ...]:
    """Every member's tests root as a path under ``root``: what a scan of all tests reads."""
    table = member_table.MEMBERS if members is None else members
    return tuple(root / relative for relative in member_table.tests_roots(members=table))


def python_files(roots: Iterable[Path]) -> list[Path]:
    """Every ``*.py`` under the given roots, sorted. A root that is absent contributes nothing."""
    return sorted(path for directory in roots for path in directory.rglob("*.py"))


def package_dirs(
    dotted: str, *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> tuple[Path, ...]:
    """The existing directories that hold the dotted first-party package, whichever member.

    A name under no member's import root is refused by name (``member_table``). Of the
    candidates, none existing is a failure naming the package, so a package that moved cannot
    turn a scan of it vacuous. Several existing and any of them a regular package (an
    ``__init__.py``) is a failure naming every directory: a regular package's first directory
    wins whole, so a scan of one portion would miss the rest. Several existing with none holding
    ``__init__.py`` are the portions of one PEP 420 namespace, and all are returned.
    """
    table = member_table.MEMBERS if members is None else members
    candidates = [
        root / relative for relative in member_table.package_candidates(dotted, members=table)
    ]
    present = [directory for directory in candidates if directory.is_dir()]
    if not present:
        message = (
            f"package {dotted!r} exists under no member; looked in {[str(c) for c in candidates]}"
        )
        raise RuntimeError(message)
    if len(present) > 1 and any((directory / "__init__.py").is_file() for directory in present):
        message = (
            f"package {dotted!r} is split across regular directories {[str(d) for d in present]}"
        )
        raise RuntimeError(message)
    return tuple(present)


def package_files(
    dotted: str, *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> list[Path]:
    """Every ``*.py`` of the dotted package across its directories; at least one is required."""
    found = python_files(package_dirs(dotted, root=root, members=members))
    if not found:
        message = f"package {dotted!r} holds no Python file under {root}"
        raise RuntimeError(message)
    return found


def module_path(
    dotted: str, *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> Path:
    """The one file a dotted first-party module is: ``<name>.py`` or ``<name>/__init__.py``.

    Refused by name when the module exists in no member or in more than one (two files for
    one dotted name is a split the importer would resolve silently).
    """
    table = member_table.MEMBERS if members is None else members
    candidates = [root / relative for relative in member_table.module_files(dotted, members=table)]
    if not candidates:
        message = f"no member holds the import root of {dotted!r}"
        raise ValueError(message)
    present = [path for path in candidates if path.is_file()]
    if len(present) != 1:
        message = (
            f"module {dotted!r} is {len(present)} files, expected one: {[str(p) for p in present]}"
        )
        raise RuntimeError(message)
    return present[0]


def package_files_keyed(
    dotted: str, *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> dict[str, Path]:
    """``{key: file}`` over the dotted package; the key is the path below its import root.

    ``entropic_substrate.ladder.capture`` keys ``ladder/capture/capture.py``, whichever member's
    portion holds the file, so an exemption keyed by it means one file and never a name that a
    second member could also hold. A key two files produce is refused, and a package with no file
    is refused as ``package_files`` does.
    """
    prefix = dotted.split(".")[1:]
    keyed: dict[str, Path] = {}
    for directory in package_dirs(dotted, root=root, members=members):
        for path in python_files([directory]):
            key = PurePosixPath(*prefix, *path.relative_to(directory).parts).as_posix()
            if key in keyed:
                message = f"key {key!r} of {dotted!r} is produced by {keyed[key]} and {path}"
                raise RuntimeError(message)
            keyed[key] = path
    if not keyed:
        message = f"package {dotted!r} holds no Python file under {root}"
        raise RuntimeError(message)
    return keyed


def source_path(
    *, root: Path = REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> str:
    """Every member's source root joined as a ``PYTHONPATH``: the tree's own source for a child.

    The same roots, in the same order, as the stage driver's ``source_paths``.
    """
    return os.pathsep.join(str(path) for path in source_roots(root=root, members=members))
