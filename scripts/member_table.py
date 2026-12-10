#!/usr/bin/env python3
"""Where each workspace member keeps its source and its tests: the one table.

The stage driver (``suite_stages.py``), the ship scope guard
(``ship_scope.py``), the dead-code report (``dead_code_report.py``) and the
logger smoke's registry test all need to know the layout. Each used to spell
it out for itself. The platform refactor turns one package into a workspace
of members; a script with its own literal would then select, guard or report
on a layout that is gone, and nothing would turn red. They derive from
``MEMBERS`` instead, so a new member is one row here.

A row is a PROMISE about the tree, not a discovery of it: ``kinds`` names the
tier folders the member has, and ``tests/repo/test_member_table.py`` fails when
a declared folder is missing or an undeclared one appears. Nothing here reads
the filesystem, so the table means the same thing in a checkout, in the
throwaway export a stage runs in, and in a test that hands it a member that
does not exist yet.

Standard library only: the kernel member will import nothing else, and this
module is read by scripts that run before the project environment is trusted.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

# The closed vocabulary of test kinds. The folder says what KIND a test is; a
# marker says what it COSTS (scripts/suite_stages.py). ``identity`` holds the tests
# that pin the identity of the reader across layers, so no member's unit tier mirrors
# them; the hook stage that runs it on a changed identity input is in suite_stages.py.
KINDS: tuple[str, ...] = (
    "unit",
    "repo",
    "integration",
    "architecture",
    "e2e",
    "fault",
    "live",
    "identity",
)
# Folders under a tests root that hold no tests of their own.
NON_TEST_DIRS: tuple[str, ...] = ("support", "fixtures")
# The members that are a series' own. Plan row D33 and ruling R27: every file outside one of
# these is series-neutral, and a file inside one is outside the naming rule. The one statement
# of it; no test reads a path or a name to decide it.
SERIES_MEMBERS: frozenset[str] = frozenset(
    {"entropic-series-e", "entropic-series-d", "entropic-series-h"}
)


@dataclass(frozen=True, slots=True)
class Member:
    """One workspace member: a source root, its import roots, a tests root."""

    name: str
    source_root: str
    import_roots: tuple[str, ...]
    tests_root: str
    kinds: tuple[str, ...]


MEMBERS: tuple[Member, ...] = (
    # Everything not yet landed in a member of its own. Its module count only
    # falls, and the row is deleted when the refactor closes (plan horizon M12).
    Member(
        name="residue",
        source_root="src",
        import_roots=("entropic_substrate",),
        tests_root="tests",
        kinds=("unit", "repo", "integration", "architecture", "e2e", "fault", "live", "identity"),
    ),
    # The two liftable roots (R14): each is its own import root, and neither imports
    # the residue's namespace.
    Member(
        name="entropic-kernel",
        source_root="packages/entropic-kernel/src",
        import_roots=("entropic_kernel",),
        tests_root="packages/entropic-kernel/tests",
        kinds=("unit",),
    ),
    Member(
        name="entropic-platform",
        source_root="packages/entropic-platform/src",
        import_roots=("entropic_platform",),
        tests_root="packages/entropic-platform/tests",
        kinds=("unit",),
    ),
    # Five members hold a portion of the shared PEP 420 namespace ``entropic_substrate``
    # beside the residue. Each declares the ``unit`` kind only: the ``identity`` kind
    # stays with the residue (``suite_stages.identity_door_folder`` refuses a second).
    Member(
        name="entropic-core",
        source_root="packages/entropic-core/src",
        import_roots=("entropic_substrate",),
        tests_root="packages/entropic-core/tests",
        kinds=("unit",),
    ),
    Member(
        name="entropic-series-e",
        source_root="packages/entropic-series-e/src",
        import_roots=("entropic_substrate",),
        tests_root="packages/entropic-series-e/tests",
        kinds=("unit",),
    ),
    Member(
        name="entropic-series-d",
        source_root="packages/entropic-series-d/src",
        import_roots=("entropic_substrate",),
        tests_root="packages/entropic-series-d/tests",
        kinds=("unit",),
    ),
    Member(
        name="entropic-series-h",
        source_root="packages/entropic-series-h/src",
        import_roots=("entropic_substrate",),
        tests_root="packages/entropic-series-h/tests",
        kinds=("unit",),
    ),
    Member(
        name="entropic-cli",
        source_root="packages/entropic-cli/src",
        import_roots=("entropic_substrate",),
        tests_root="packages/entropic-cli/tests",
        kinds=("unit",),
    ),
)


def is_series_member(member: Member) -> bool:
    """Whether the member is a series' own, so the series-neutral naming rule does not bind it."""
    return member.name in SERIES_MEMBERS


def tier_paths(*kinds: str, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """The tier folders of the given kinds, by member, then in the order asked for.

    A member contributes only the kinds it declares. A kind outside the
    vocabulary is refused: dropping it would quietly select nothing.
    """
    for kind in kinds:
        if kind not in KINDS:
            message = f"unknown test kind: {kind!r}"
            raise ValueError(message)
    return tuple(
        f"{member.tests_root}/{kind}"
        for member in members
        for kind in kinds
        if kind in member.kinds
    )


def package_dirs(*, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """Every importable package directory, ``<source root>/<import root>``."""
    return tuple(
        f"{member.source_root}/{root}" for member in members for root in member.import_roots
    )


def mirrors(*, members: Sequence[Member] = MEMBERS) -> tuple[tuple[str, str], ...]:
    """``(package directory, unit folder)`` pairs: a unit tier mirrors its package."""
    return tuple(
        (f"{member.source_root}/{root}", f"{member.tests_root}/unit")
        for member in members
        if "unit" in member.kinds
        for root in member.import_roots
    )


def module_files(dotted: str, *, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """The two files a dotted first-party module name can be: module, then package.

    Empty for a name under no member's import root. The caller checks which
    one exists; this stays a pure function of the table.
    """
    top = dotted.split(".", 1)[0]
    relative = dotted.replace(".", "/")
    return tuple(
        path
        for member in members
        if top in member.import_roots
        for path in (
            f"{member.source_root}/{relative}.py",
            f"{member.source_root}/{relative}/__init__.py",
        )
    )


def member_dir(member: Member) -> str:
    """The member's directory, relative to the workspace root: the parent of its source root.

    The one statement of the rule. The residue's source root is ``src``, so its directory is
    ``'.'``; join it with ``PurePosixPath`` (``'.'`` joined with ``pyproject.toml`` is
    ``pyproject.toml``), never by string concatenation.
    """
    return PurePosixPath(member.source_root).parent.as_posix()


def source_roots(*, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """Every member's source root, in table order: what a scan of all first-party source reads."""
    return tuple(member.source_root for member in members)


def tests_roots(*, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """Every member's tests root, in table order: what a scan of all tests reads."""
    return tuple(member.tests_root for member in members)


def package_candidates(dotted: str, *, members: Sequence[Member] = MEMBERS) -> tuple[str, ...]:
    """Where a dotted first-party package can be: one directory per member holding its import root.

    A name whose first segment is no member's import root is refused by name; returning
    nothing would let a scan of a package that moved read no file and pass. The shared namespace
    has a portion in several members, so there can be several candidates. The caller checks which
    exist (this stays a pure function of the table, as ``module_files`` does).
    """
    top = dotted.split(".", 1)[0]
    relative = dotted.replace(".", "/")
    found = tuple(
        f"{member.source_root}/{relative}" for member in members if top in member.import_roots
    )
    if not found:
        message = f"no member holds the import root {top!r} (asked for {dotted!r})"
        raise ValueError(message)
    return found


def owner_of(relative: str, *, members: Sequence[Member] = MEMBERS) -> Member:
    """The member a workspace-relative path belongs to: the deepest member directory above it.

    The residue's directory is ``'.'``, a prefix of every path, so it answers only when no other
    member's directory is above the path (a first match would answer it for every path).
    """
    path = PurePosixPath(relative)
    if not relative or path.is_absolute() or ".." in path.parts:
        message = f"owner_of needs a clean workspace-relative path, got {relative!r}"
        raise ValueError(message)
    best: Member | None = None
    best_depth = -1
    for member in members:
        directory = PurePosixPath(member_dir(member))
        inside = directory == PurePosixPath(".") or directory in (path, *path.parents)
        depth = 0 if directory == PurePosixPath(".") else len(directory.parts)
        if inside and depth > best_depth:
            best, best_depth = member, depth
    if best is None:
        message = f"no member directory holds {relative!r}"
        raise ValueError(message)
    return best
