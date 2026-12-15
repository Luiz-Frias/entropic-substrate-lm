#!/usr/bin/env python3
"""Which tests each stage runs, and the record that lets a late stage gate a push.

The folder says what KIND a test is; a marker says what it COSTS. A stage is
a set of folders plus an optional marker filter:

    pre-commit   tests/unit, fast, SCOPED to the        blocks the commit
                 folders the staged paths mirror,
                 plus the identity tier on an identity input
    post-commit  repo integration architecture e2e      cannot block (git ignores
                 fault, fast                            its exit), so it writes a
                                                        RECORD keyed by tree
    pre-push     tests/unit e2e identity, including     blocks the push, and reads
                 slow                                   the record of EVERY
                                                        pushed commit's tree
    post-ship    repo integration architecture fault,   after `gt submit`
                 including slow
    check        every tier, minus tests that NEED a    `just test`, `just check`
                 resource the hermetic gate lacks        and CI: the same table
                 (`not integration`), slow included
    check-fast   the same, minus slow                   `just test-fast`

There is no kind marker. Until 2026-11-28 every hermetic test carried
``pytest.mark.unit`` and the gates selected with ``-m unit``; the folder says
that now, and a test file moved to a new folder cannot lose a marker it never
needed. Two markers remain and neither says what kind a test is: ``slow`` is
what a test COSTS, ``integration`` is what it NEEDS (a DVC payload or the live
MLflow stack; the full gate runs those).

Usage:

    python scripts/suite_stages.py run pre-commit   # the whole stage
    python scripts/suite_stages.py run check -- -n logical   # extra pytest arguments
    python scripts/suite_stages.py pre-commit       # the hook: staged scope
    python scripts/suite_stages.py post-commit
    python scripts/suite_stages.py pre-push
    python scripts/suite_stages.py table            # this tree's table, as JSON

The folders come from ``scripts/member_table.py``, and the table TRAVELS with
the tree: a commit exported for a stage is judged by the table of that commit,
read by running the export's own copy of this script (``table``). A stack that
spans a layout change is then judged commit by commit, each by its own layout,
instead of every commit by the layout of whichever checkout ran the hook.

The post-commit stage runs against a throwaway ``git worktree`` of the commit
in a temp directory, never the live tree, which may already hold the next
edit. Records live under the git common directory, so they are never tracked;
they are keyed by TREE so a reword or restack keeps its result, and pre-push
prunes every record whose tree no branch points at any more.
"""

from __future__ import annotations

import argparse
import ast
import importlib.machinery
import json
import os
import shutil
import site
import subprocess  # nosec B404 -- fixed git and pytest argv, no shell
import sys
import sysconfig
import tempfile
import venv
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import member_table
from member_table import Member

RECORD_DIR_NAME = "suite-records"
TREE_HEX = 40
# The kind no local stage runs, for any member: it needs the live MLflow stack,
# which only the full gate (scripts/run_container_test.sh) brings up.
FULL_TIER_ONLY = ("live",)
# The need marker: a test that reads a DVC payload or talks to the live stack.
# The hermetic gate deselects it by name; nothing else may be deselected there.
HERMETIC = "not integration"
# The stages a git hook or the post step runs, as opposed to the gate stages
# (`check`, `check-fast`) that a recipe or CI runs over every tier.
HOOK_STAGES = ("pre-commit", "post-commit", "pre-push", "post-ship")
# tests/suite_lock.py exits pytest with this (sysexits EX_TEMPFAIL) when another
# session holds the host suite lock. It is "try again", not a verdict on the tree.
EX_TEMPFAIL = 75
PARALLEL = ("-q", "--maxfail=1", "--disable-warnings", "-n", "auto", "--dist", "loadfile")


@dataclass(frozen=True)
class Stage:
    """Folders to collect and an optional marker expression to filter by."""

    paths: tuple[str, ...]
    marker: str | None


@dataclass(frozen=True)
class Record:
    """The outcome of one stage for one tree."""

    tree: str
    stage: str
    passed: bool
    summary: str


def stage_table(*, members: Sequence[Member] = member_table.MEMBERS) -> dict[str, Stage]:
    """Each stage as KINDS of test, resolved to the tier folders of ``members``.

    The folders come from scripts/member_table.py, never from a literal here:
    a member added there is selected by every stage that runs its kinds.
    tests/repo/test_member_table.py proves that with a member that does not
    exist yet, because a re-hardcoded table passes every pin on today's layout.
    """

    def tiers(*kinds: str) -> tuple[str, ...]:
        return member_table.tier_paths(*kinds, members=members)

    return {
        "pre-commit": Stage(tiers("unit"), "not slow"),
        "post-commit": Stage(
            tiers("repo", "integration", "architecture", "e2e", "fault"), "not slow"
        ),
        "pre-push": Stage(tiers("unit", "e2e", "identity"), None),
        "post-ship": Stage(tiers("repo", "integration", "architecture", "fault"), None),
        "check": Stage(tiers(*member_table.KINDS), HERMETIC),
        "check-fast": Stage(tiers(*member_table.KINDS), f"{HERMETIC} and not slow"),
    }


STAGES: dict[str, Stage] = stage_table()

TABLE_SCHEMA = "suite-stage-table-v1"


def table_document(*, members: Sequence[Member] = member_table.MEMBERS) -> dict[str, object]:
    """This tree's stage table as plain data: what ``table`` prints."""
    return {
        "schema": TABLE_SCHEMA,
        "source_roots": [member.source_root for member in members],
        "stages": {
            name: {"paths": list(stage.paths), "marker": stage.marker}
            for name, stage in stage_table(members=members).items()
        },
    }


class StageTableError(RuntimeError):
    """A commit's own stage table could not be read, or does not define the stage."""


@dataclass(frozen=True)
class ExportTable:
    """One stage as an exported commit defines it, and where its source lives.

    ``travelled`` is False when the commit predates the travelling table: it
    carries no ``table`` command, so the checkout that ran the hook judged it
    with its own table. That is the behaviour every commit had before, named.
    """

    stage: Stage
    source_roots: tuple[str, ...]
    travelled: bool


def _strings(value: object, *, what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        message = f"{what} is not a list of non-empty strings: {value!r}"
        raise StageTableError(message)
    return tuple(value)


def decode_table(text: str, stage_name: str) -> ExportTable:
    """Decode ``table`` output strictly; anything unexpected is refused, never guessed."""
    try:
        loaded = json.loads(text)
    except ValueError as error:
        message = f"stage table is not JSON: {error}"
        raise StageTableError(message) from error
    if not isinstance(loaded, dict) or set(loaded) != {"schema", "source_roots", "stages"}:
        message = f"stage table has unexpected keys: {sorted(loaded) if isinstance(loaded, dict) else type(loaded).__name__}"
        raise StageTableError(message)
    if loaded["schema"] != TABLE_SCHEMA:
        message = f"stage table schema is {loaded['schema']!r}, this reader knows {TABLE_SCHEMA!r}"
        raise StageTableError(message)
    stages = loaded["stages"]
    if not isinstance(stages, dict) or stage_name not in stages:
        message = f"stage table does not define the stage {stage_name!r}"
        raise StageTableError(message)
    entry = stages[stage_name]
    if not isinstance(entry, dict) or set(entry) != {"paths", "marker"}:
        message = f"stage {stage_name!r} has unexpected keys"
        raise StageTableError(message)
    marker = entry["marker"]
    if marker is not None and not isinstance(marker, str):
        message = f"stage {stage_name!r} marker is neither a string nor null"
        raise StageTableError(message)
    paths = _strings(entry["paths"], what=f"stage {stage_name!r} paths")
    if not paths:
        message = f"stage {stage_name!r} selects no folder"
        raise StageTableError(message)
    return ExportTable(
        Stage(paths, marker), _strings(loaded["source_roots"], what="source_roots"), travelled=True
    )


TABLE_COMMAND = "table"
ARGPARSE_USAGE_EXIT = 2


def export_table(export: Path, stage_name: str) -> ExportTable:
    """The stage as the exported commit's OWN table defines it.

    Runs the export's copy of this script. A commit with no such script, or
    whose script does not know ``table`` (argparse refuses the choice with
    exit 2), predates the travelling table and is judged by this checkout's
    table. Any other failure is the commit's own table failing to load, which
    is a defect of that commit and raises.
    """
    script = export / "scripts" / "suite_stages.py"
    here = ExportTable(
        STAGES[stage_name],
        tuple(member.source_root for member in member_table.MEMBERS),
        travelled=False,
    )
    if not script.is_file():
        return here
    done = subprocess.run(  # nosec B603 -- this interpreter, the export's own stage script
        [sys.executable, str(script), TABLE_COMMAND],
        cwd=export,
        env=_clean_env(),
        check=False,
        capture_output=True,
        text=True,
    )
    if done.returncode == ARGPARSE_USAGE_EXIT and "invalid choice" in done.stderr:
        return here
    if done.returncode != 0:
        tail = (done.stderr.strip().splitlines() or ["no output"])[-1]
        message = f"the commit's stage table failed to load (exit {done.returncode}): {tail}"
        raise StageTableError(message)
    return decode_table(done.stdout, stage_name)


# --- the commit stage is scoped by path ------------------------------------
#
# MEASURED 2026-11-21, 8 GB host, 9,537 fast unit tests: six xdist settings
# (4, 6, 8 workers x loadfile, worksteal) spanned 193.0 to 219.0 s with the
# current one fastest, so worker count is not the lever; tests/unit/ladder/run
# holds 816 of the 1,122 summed test-seconds. tests/unit mirrors
# src/entropic_substrate, so the commit stage runs only the folders the staged
# paths name. What it leaves out is NOT moved to post-commit (git waits for
# that hook, so the wall time would come straight back); it runs, in full and
# blocking, at pre-push.
# The mirrored pairs are member_table.mirrors(): each member's package and the
# unit tier that mirrors it. FULL_UNIT is the unit tier of every member.
FULL_UNIT = member_table.tier_paths("unit")
SCOPE_DEPTH = 2
# Paths that add nothing to the commit stage: a later stage owns them, or no
# fast unit test is expected to depend on them. Anything not named here and
# not under a mirrored root WIDENS to every unit folder, so a new top-level
# path is tested in full until someone classifies it.
DEFERRED_ROOTS = (
    "docs/",
    "scripts/",
    "tools/",
    "notebooks/",
    "references/",
    ".github/",
)
DEFERRED_NAMES = frozenset({"justfile", ".pre-commit-config.yaml", "LICENSE", ".gitignore"})


def deferred_prefixes(*, members: Sequence[Member] = member_table.MEMBERS) -> tuple[str, ...]:
    """The fixed roots, then every member's tier folder that is not a unit tier."""
    later = tuple(kind for kind in member_table.KINDS if kind != "unit")
    return (
        *DEFERRED_ROOTS,
        *(f"{path}/" for path in member_table.tier_paths(*later, members=members)),
    )


DEFERRED_PREFIXES = deferred_prefixes()


def _is_deferred(path: str, *, prefixes: tuple[str, ...]) -> bool:
    return path in DEFERRED_NAMES or path.endswith(".md") or path.startswith(prefixes)


def _mirror(path: str, *, root: Path, members: Sequence[Member]) -> str | None:
    """The deepest existing unit folder covering ``path``, or None to widen."""
    for package, unit in member_table.mirrors(members=members):
        for base in (package, unit):
            if not path.startswith(base + "/"):
                continue
            folders = path[len(base) + 1 :].split("/")[:-1][:SCOPE_DEPTH]
            while folders and not (root / unit / "/".join(folders)).is_dir():
                folders.pop()
            return f"{unit}/{'/'.join(folders)}" if folders else None
    return None


# --- a reader identity input also runs the identity door --------------------
#
# MEASURED 2026-12-03 (review round 2, real hook entry at 597d4f86): staging one
# byte of the checkpoint-only member ladder/run/runner.py selected
# tests/unit/ladder/run alone and exited 0, while the door test was red on that
# tree; 57 of 57 member files, three of the four manifests, the kernel value
# module and the root never selected the folder the door test lives in. The
# door test is the tripwire for a changed reader identity, so the COMMIT stage
# must run it. The rule only ever ADDS this folder.
# 2026-12-03 (FOR-1819): the door test left tests/unit for a tier kind of its own, so its folder
# is no longer a literal here; identity_door_folder derives it from the member table.


def identity_door_folder(*, members: Sequence[Member] = member_table.MEMBERS) -> str:
    """The folder the door test lives in: the one member's ``identity`` tier, derived.

    Named nowhere else. Exactly one member must declare the kind; a table that declares it on
    none or on several is refused here by name. ``unit_scope`` asks for the folder for every
    non-empty change set, so such a table stops the commit stage on ANY staged path: a hook
    that cannot find the door must not pass quietly. It never picks one of several (a second
    member that copied the residue kinds would silently own the door) and it never raises at
    import, so every script and test that imports this module still loads for any table.
    """
    folders = member_table.tier_paths("identity", members=members)
    if len(folders) != 1:
        message = (
            "no member declares the identity tier; the door test's folder cannot be derived"
            if not folders
            else f"more than one member declares the identity tier ({', '.join(folders)}); "
            "the door test's folder is ambiguous"
        )
        raise ValueError(message)
    return folders[0]


def door_import_candidates(
    *, root: Path, members: Sequence[Member] = member_table.MEMBERS
) -> tuple[str, ...]:
    """Every path a door import COULD be, whether or not a file is there, sorted.

    The commit scope selects on these, not on ``door_import_sources``. The hook reads the
    working tree, where a staged deletion is already gone: asking "does the imported file
    exist" would drop exactly the path being deleted. MEASURED 2026-12-04 (CodeRabbit on pull
    request 484): a staged deletion of core/observation/byte_codec.py selected its mirror
    folder and not the door, whose test imports it. A candidate that never was a file (the
    spelling of a class or a constant as a module) can never be a changed path, so it selects
    nothing.

    Read as data, never imported: every Python file under the door folder is parsed, nested
    folders and a ``conftest.py`` included, and every import statement is resolved through
    the member table to the two files a dotted name can be.
    """
    door = identity_door_folder(members=members)
    found: set[str] = set()
    for test in sorted((root / door).rglob("*.py")):
        tree = ast.parse(test.read_text(encoding="utf-8"), filename=str(test))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
            else:
                continue
            for dotted in names:
                found.update(member_table.module_files(dotted, members=members))
    return tuple(sorted(found))


def door_import_sources(
    *, root: Path, members: Sequence[Member] = member_table.MEMBERS
) -> tuple[str, ...]:
    """The first-party source files the door folder imports directly, sorted.

    The candidates above that exist as files under ``root``. A name that is no file (a class,
    a constant, a name under no import root) adds nothing. The door pins what these files
    build, so an edit of one selects the door.
    """
    return tuple(
        path
        for path in door_import_candidates(root=root, members=members)
        if (root / path).is_file()
    )


# The two scripts that decide which folders the commit stage runs. The hook executes the
# EDITED copy, so an edit that stopped the identity rule below from firing would hide a stale
# pin. MEASURED 2026-12-03 (review round 3, real hook entry at a61cf37b): one byte of a member
# plus such an edit selected no door folder and exited 0. An edit of either script therefore
# selects the door folder through its own check, which does not read the identity set. A
# selector that runs itself cannot fully guard itself: an edit that drops both checks still
# passes here, and pre-push plus tests/repo/test_suite_stages.py remain the backstop.
IDENTITY_GATE_SCRIPTS = ("scripts/suite_stages.py", "scripts/member_table.py")
# The spec files the identity door pins the digest of (plan row D1). A staged edit of one is a
# changed pin: it selects the door like a reader identity input, whatever else is staged. Each is
# an exact repo-relative path, never a pattern. The modules that decide the digest select the
# door through the door's own imports (door_import_candidates), not through this list.
IDENTITY_SPEC_FILES = ("platform.toml",)
# The manifest module every layer that declares members names, beside its package root.
READER_MANIFEST_MODULE = "reader_members.py"
# The identity modules that are not a layer's manifest: the value module and the root.
IDENTITY_MODULES = ("kernel/identity/reader_manifest.py", "composition/reader_root.py")


def _declared_members(manifest: Path) -> tuple[str, ...]:
    """The member paths a manifest declares, relative to its own directory, read as data.

    Nothing is imported: the manifest is parsed, never executed, so neither a member
    nor torch is touched. A manifest that declares no ``members=`` rows is refused by
    name, because reading it as empty would silently drop the whole layer.
    """
    tree = ast.parse(manifest.read_text(encoding="utf-8"), filename=str(manifest))
    rows: list[str] = []
    found = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for keyword in node.keywords:
            if keyword.arg != "members":
                continue
            found = True
            for inner in ast.walk(keyword.value):
                if (
                    isinstance(inner, ast.Call)
                    and isinstance(inner.func, ast.Name)
                    and inner.func.id == "MemberRow"
                    and inner.args
                    and isinstance(inner.args[0], ast.Constant)
                    and isinstance(inner.args[0].value, str)
                ):
                    rows.append(inner.args[0].value)
    if not found or not rows:
        message = f"{manifest.name}: no members= rows found; the identity scope cannot be derived"
        raise ValueError(message)
    return tuple(rows)


def reader_identity_inputs(
    *, root: Path, members: Sequence[Member] = member_table.MEMBERS
) -> tuple[str, ...]:
    """Every repo-relative path whose bytes move the reader identity, sorted.

    The member files are DERIVED from the manifests of the tree under ``root`` (never
    written a second time here), plus each manifest module and the two identity
    modules. A tree with no manifest modules, such as a commit older than the door,
    yields ().
    """
    inputs: set[str] = set()
    for package in member_table.package_dirs(members=members):
        base = root / package
        for manifest in sorted(base.glob(f"*/{READER_MANIFEST_MODULE}")):
            inputs.add(manifest.relative_to(root).as_posix())
            inputs.update(
                (manifest.parent / row).relative_to(root).as_posix()
                for row in _declared_members(manifest)
            )
        inputs.update(
            f"{package}/{module}" for module in IDENTITY_MODULES if (base / module).is_file()
        )
    return tuple(sorted(inputs))


def unit_scope(
    changed: Iterable[str], *, root: Path, members: Sequence[Member] = member_table.MEMBERS
) -> tuple[str, ...]:
    """The folders a change set names: sorted, never nested, () for none.

    A path no mirror covers widens to the unit tier of EVERY member, not only
    its own: a member's package is imported by the members above it. A reader
    identity input, an edit of either gate script, a pinned spec file
    (``IDENTITY_SPEC_FILES``) and an edit inside the door's
    own folder add the identity door's folder, whatever else the set holds, in
    any order and including a path that widens: the door folder sits outside
    every unit tier, so the widened tier does not hold it. A widened set is the
    door folder first, then the unit tier of every member in member order; a
    widened set with no such path is exactly that unit tier. The door's own direct
    imports (door_import_candidates, so a staged deletion counts) select it too: their
    digests are the door's pins.
    """
    prefixes = deferred_prefixes(members=members)
    door_prefixes = tuple(
        f"{tier}/" for tier in member_table.tier_paths("identity", members=members)
    )
    chosen: set[str] = set()
    doors: set[str] = set()
    identity: frozenset[str] | None = None
    imported: frozenset[str] | None = None
    widen = False
    for path in changed:
        if identity is None:
            identity = frozenset(reader_identity_inputs(root=root, members=members))
        if imported is None:
            imported = frozenset(door_import_candidates(root=root, members=members))
        if (
            path in identity
            or path in imported
            or path in IDENTITY_GATE_SCRIPTS
            or path in IDENTITY_SPEC_FILES
            or path.startswith(door_prefixes)
        ):
            door = identity_door_folder(members=members)
            if (root / door).is_dir():
                doors.add(door)
        if _is_deferred(path, prefixes=prefixes):
            continue
        folder = _mirror(path, root=root, members=members)
        if folder is None:
            widen = True
        else:
            chosen.add(folder)
    if widen:
        return (*sorted(doors), *member_table.tier_paths("unit", members=members))
    chosen |= doors
    return tuple(
        sorted(
            folder
            for folder in chosen
            if not any(folder.startswith(other + "/") for other in chosen)
        )
    )


def scoped_commit_stage(scope: tuple[str, ...]) -> Stage | None:
    """The commit stage narrowed to ``scope``; None when there is nothing to run."""
    return Stage(scope, STAGES["pre-commit"].marker) if scope else None


def pytest_argv(stage: Stage) -> list[str]:
    """The pytest arguments for a stage, parallel flags included."""
    marker = ["-m", stage.marker] if stage.marker else []
    return [*stage.paths, *marker, *PARALLEL]


def _record_path(store: Path, tree: str) -> Path:
    return store / f"{tree}.json"


def write_record(store: Path, record: Record) -> None:
    store.mkdir(parents=True, exist_ok=True)
    _record_path(store, record.tree).write_text(
        json.dumps(asdict(record), indent=2) + "\n", encoding="utf-8"
    )


def read_record(store: Path, tree: str) -> Record | None:
    """The record for ``tree``; anything unreadable or mismatched is absent."""
    try:
        loaded = json.loads(_record_path(store, tree).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(loaded, dict) or set(loaded) != {"tree", "stage", "passed", "summary"}:
        return None
    if loaded["tree"] != tree or not isinstance(loaded["passed"], bool):
        return None
    if not isinstance(loaded["stage"], str) or not isinstance(loaded["summary"], str):
        return None
    return Record(tree, loaded["stage"], loaded["passed"], loaded["summary"])


def verify(store: Path, tree: str, *, rerun: Callable[[], bool]) -> bool:
    """A recorded pass admits, a recorded failure refuses, no record runs the stage now."""
    record = read_record(store, tree)
    if record is None:
        return rerun()
    return record.passed


def prune(store: Path, *, keep: set[str]) -> int:
    """Delete every record whose tree is not in ``keep``; return how many."""
    if not store.is_dir():
        return 0
    removed = 0
    for path in store.glob("*.json"):
        if len(path.stem) == TREE_HEX and path.stem not in keep:
            path.unlink()
            removed += 1
    return removed


def _clean_env() -> dict[str, str]:
    # A hook runs with GIT_DIR / GIT_INDEX_FILE pointing at the caller's
    # repository; a child git or pytest must not inherit them.
    return {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def outcome(returncode: int) -> bool | None:
    """True passed, False failed, None not judged (here: the suite lock was held).

    ``export_run`` gives None for one more cause, a stage interpreter that could not be built.
    """
    if returncode == EX_TEMPFAIL:
        return None
    return returncode == 0


def _git(repo: Path, *args: str, keep_index: bool = False, raw: bool = False) -> str:
    env = _clean_env()
    if keep_index and "GIT_INDEX_FILE" in os.environ:
        env["GIT_INDEX_FILE"] = os.environ["GIT_INDEX_FILE"]
    done = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv
        ["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    )
    return done.stdout if raw else done.stdout.strip()


def _git_ok(repo: Path, *args: str) -> bool:
    done = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv
        ["git", *args], cwd=repo, env=_clean_env(), check=False, capture_output=True
    )
    return done.returncode == 0


def _store(repo: Path) -> Path:
    return (repo / _git(repo, "rev-parse", "--git-common-dir")).resolve() / RECORD_DIR_NAME


def _staged(repo: Path) -> list[str]:
    # --no-renames lists both sides of a move, so the folder a file LEFT is
    # tested as well as the one it arrived in.
    # keep_index: `git commit -a` and `git commit --only` hand the hook a
    # TEMPORARY index through GIT_INDEX_FILE; the ordinary index would show
    # nothing staged and the stage would skip every unit test.
    # -z: unquoted names, so a non-ASCII path still maps to its folder.
    listing = _git(
        repo, "diff", "--cached", "--name-only", "--no-renames", "-z", keep_index=True, raw=True
    )
    return [name for name in listing.split("\0") if name]


ZERO_OID = "0" * TREE_HEX
PUSH_FIELDS = 4


def pushed_commits(repo: Path, *, stdin_lines: Sequence[str], to_ref: str | None) -> list[str]:
    """The commits a push carries, most direct source first.

    git gives a pre-push hook one ``<local ref> <local oid> <remote ref>
    <remote oid>`` line per ref. A hook runner may consume that and pass ONE
    ref on (``PRE_COMMIT_TO_REF``); a stacked push carries the whole line, so
    in that case every local branch on the same line of history that still
    holds commits no remote has is added. With neither, the commit is HEAD.

    MEASURED 2026-11-21, prek 0.4.12, `git push origin one two` with two
    unrelated branches: the hook got an EMPTY stdin and PRE_COMMIT_TO_REF for
    the first branch only. So a second, unrelated branch in one push is NOT
    seen here; a stacked push (one line of history) is. CI is the backstop.
    """
    listed = [
        fields[1]
        for fields in (line.split() for line in stdin_lines)
        if len(fields) == PUSH_FIELDS and fields[1] != ZERO_OID
    ]

    def unpublished(commit: str) -> bool:
        return bool(_git(repo, "rev-list", "-1", commit, "--not", "--remotes"))

    # MEASURED 2026-11-21: a stacked push lists every branch, including ones
    # the remote already has; a commit with nothing unpublished carries no
    # new code and is not verified again.
    if listed:
        return [commit for commit in dict.fromkeys(listed) if unpublished(commit)]
    if not to_ref:
        return [_git(repo, "rev-parse", "HEAD")]
    primary = _git(repo, "rev-parse", f"{to_ref}^{{commit}}")
    commits = [primary] if unpublished(primary) else []
    for head in _git(repo, "for-each-ref", "--format=%(objectname)", "refs/heads").split():
        if head in commits or head == primary or not unpublished(head):
            continue
        if _git_ok(repo, "merge-base", "--is-ancestor", head, primary) or _git_ok(
            repo, "merge-base", "--is-ancestor", primary, head
        ):
            commits.append(head)
    return commits


def split_by_gate(repo: Path, commits: Sequence[str]) -> tuple[list[str], list[str]]:
    """Commits this table can judge, and commits older than the table itself.

    The stage table names folders. A commit from before the table existed
    has a different layout, so running the table against it tests nothing
    (MEASURED 2026-11-21: `9 warnings in 8.97s`, no test collected). Such a
    commit is NAMED and left to CI; every commit descended from the one that
    added this file is judged.
    """
    judged: list[str] = []
    older: list[str] = []
    for commit in commits:
        has_table = _git_ok(repo, "cat-file", "-e", f"{commit}:scripts/suite_stages.py")
        (judged if has_table else older).append(commit)
    return judged, older


def verify_all(store: Path, trees: Iterable[str], *, rerun: Callable[[str], bool]) -> list[str]:
    """The trees that may NOT be pushed: a failed record, or a failed run now."""
    return [
        tree
        for tree in dict.fromkeys(trees)
        if not verify(store, tree, rerun=lambda tree=tree: rerun(tree))
    ]


def _live_trees(repo: Path) -> set[str]:
    heads = _git(repo, "for-each-ref", "--format=%(objectname)^{tree}", "refs/heads").split()
    return {_git(repo, "rev-parse", ref) for ref in [*heads, "HEAD^{tree}"]}


def source_paths(root: Path, source_roots: Sequence[str] | None = None) -> tuple[Path, ...]:
    """Every member's source root under ``root`` (this checkout's table by default)."""
    roots = (
        tuple(member.source_root for member in member_table.MEMBERS)
        if source_roots is None
        else tuple(source_roots)
    )
    return tuple(root / source for source in roots)


def run_stage(
    stage: Stage, *, cwd: Path, sources: Sequence[Path], interpreter: Path | None = None
) -> tuple[bool | None, str]:
    """Run one stage's tests in ``cwd`` against the packages under ``sources``.

    ``interpreter`` is the export's own (``build_stage_interpreter``); None is this
    interpreter, which is right only when ``cwd`` is the checkout that interpreter's
    environment names (the live stage: see the paragraph above ``StageEnvironmentError``).
    """
    env = _clean_env()
    env["PYTHONPATH"] = os.pathsep.join(str(source) for source in sources)
    done = subprocess.run(  # nosec B603 -- the stage's interpreter, fixed pytest argv
        [
            str(interpreter) if interpreter is not None else sys.executable,
            "-m",
            "pytest",
            *pytest_argv(stage),
            "-p",
            "no:cacheprovider",
        ],
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    summary = lines[-1] if lines else f"pytest exit {done.returncode}, no output"
    if done.returncode:
        sys.stderr.write(done.stdout[-6000:] + done.stderr[-2000:])
    verdict = outcome(done.returncode)
    if verdict is None:
        summary = "not judged: another session holds the suite lock (exit 75), try again"
    return verdict, summary


def stream_stage(
    stage: Stage, *, cwd: Path, sources: Sequence[Path], extra: Sequence[str] = ()
) -> int:
    """Run one stage with its output on the terminal; return pytest's own exit code.

    For a person or CI watching a ten-minute run. ``extra`` goes after the
    stage's own arguments, so a later ``-n logical`` replaces ``-n auto``.
    The exit code is not folded: 75 still means the suite lock was held.
    """
    env = _clean_env()
    env["PYTHONPATH"] = os.pathsep.join(str(source) for source in sources)
    done = subprocess.run(  # nosec B603 -- this interpreter, stage argv plus the caller's pytest flags
        [sys.executable, "-m", "pytest", *pytest_argv(stage), *extra],
        cwd=cwd,
        env=env,
        check=False,
    )
    return done.returncode


def link_dvc_data(repo: Path, export: Path) -> list[str]:
    """Symlink DVC-tracked data into the export where its pointer is unchanged.

    DVC data is gitignored, so a fresh worktree has the ``*.dvc`` pointers and
    none of the payloads. A payload in the live checkout belongs to the LIVE
    pointer; it is linked only when the commit's pointer is byte-identical,
    so the export never reads data the commit does not name.
    """
    linked: list[str] = []
    for pointer in sorted(export.rglob("*.dvc")):
        relative = pointer.relative_to(export)
        payload = relative.with_suffix("")
        live_pointer, source, target = repo / relative, repo / payload, export / payload
        if not live_pointer.is_file() or not source.exists() or target.exists():
            continue
        if live_pointer.read_bytes() != pointer.read_bytes():
            continue
        target.symlink_to(source.resolve(), target_is_directory=source.is_dir())
        linked.append(payload.as_posix())
    return linked


# --- an export stage's children resolve owned code only from the export ----------------------
#
# A stage that tests a throwaway export of a commit used to start THIS interpreter. Its
# environment holds editable path entries that name the checkout (MEASURED 2026-12-10: eight
# ``__editable__.*.pth`` files, one per workspace member and one for the residue, each naming a
# source root inside the checkout). A new interpreter re-reads them, so a child a test started
# with ``sys.executable`` found an owned module that was ABSENT from the export in the checkout,
# and the stage vouched for code the commit does not hold. The pytest process was already
# protected (tests/import_isolation.py drops those entries, tests/suite_plugin.py refuses a
# session that loaded owned code from elsewhere); a child runs neither.
#
# THE MECHANISM. An export stage runs under an interpreter of its own, a virtual environment in
# the stage's scratch directory beside the export, on the same base interpreter and version as
# the one running this script. Its site directory holds:
#
# * one link per entry of the running interpreter's site directories (so every third-party
#   distribution, its metadata included, resolves as before: pytest finds its plugins by entry
#   point, and a ``-S`` child handed ``sysconfig`` purelib as a plain path entry still sees every
#   package);
# * NO path file of the running interpreter's. A path file is never carried by pattern: none is
#   carried, an ``__editable__*`` file of any form and a ``.egg-link`` least of all, so a future
#   editable form (a finder import hook) fails closed instead of riding in. Two start-up path
#   files of the checkout's environment stop running in a stage by that rule:
#   ``_pynvml_redirector.pth`` (``import _pynvml_redirector``) and ``distutils-precedence.pth``
#   (the setuptools ``distutils`` shim). MEASURED 2026-12-10 (FOR-1898): no file under tests or
#   packages/*/tests imports ``pynvml``, ``distutils`` or ``_distutils_hack``, and the post-commit
#   tiers (2896 passed) and the pre-push tiers (10068 passed, 2 skipped) of one commit both ran
#   green under this mechanism with the two files stopped.
# * ONE new path file whose plain lines are the export's own source roots, so any child started
#   from this interpreter, whatever environment a test hands it (a ``PYTHONPATH`` of its own, ``-E``,
#   ``-I``), finds owned code in the export and nowhere else. A root the export lacks (an older
#   commit) is left out; ``site`` would skip it anyway.
#
# The environment's ``bin`` holds a link to every entry of the running interpreter's ``bin`` that
# the venv did not create, so ``Path(sys.executable).parent`` still holds the console scripts a
# test starts from there.
#
# No start-up code is part of the mechanism: no ``sitecustomize``, no path-file import line, no
# hook carried on ``PYTHONPATH`` (``site`` prints and swallows an exception from any of them and
# carries on, which would turn a broken isolation into a passing stage). The interpreter is
# asked twice: once for its site directories, before anything is linked into them, and once after
# the build for its ``sys.path``. That second answer is judged HERE: it must be the
# interpreter of that environment on the same base and version, every existing source root must
# be on the path, and no other entry may hold an owned import root.
#
# FAILS CLOSED. A running interpreter whose own site directories hold an owned import root is
# refused by name (it would put every member beside a member that is supposed to be alone), and
# any other fault in the build or the answer raises ``StageEnvironmentError``. ``export_run``
# turns that into the verdict None, "not judged": the stage never runs with the running
# interpreter instead, and no record is written (a FAILED record, keyed by tree, would refuse the
# tree at every later push for a fault of this host, not of the commit).
#
# SCOPE, stated and not implied. The stage's environment keeps ``PYTHONPATH`` set to the
# export's source roots exactly as before, so a ``-S`` child (no ``site``, no path file) sees the
# export's roots through it and nothing else owned. NOT covered, each for its reason:
#
# * a tool started by name from ``PATH``: ``PATH`` and ``VIRTUAL_ENV`` are inherited unchanged
#   (under ``uv run`` they name the checkout's environment), so ``python`` by name is the
#   checkout's interpreter;
# * a console script started by path (``Path(sys.executable).parent / "gitlint"``): its shebang
#   names the interpreter of the environment it was installed in;
# * ``export_table``'s read of the export's table, which runs the export's standard-library-only
#   script with the running interpreter before this environment exists;
# * a child started from the base interpreter by another route (``sys._base_executable``).
#
# ONE SHIFT, named: ``sys.prefix`` and the site directory a test reads in an export stage are this
# environment's, not the checkout's. Three tests read them: test_image_install_resolution.py,
# test_member_projects.py, whose search for editable finder files finds none by construction in an
# export stage and keeps its reach in the live stage and in CI, and test_suite_plugin.py, whose
# control relies on an editable entry an export stage does not have (all under tests/repo). The
# live stage, ``run_stage(cwd=repo)``, is NOT on the mechanism: its second tree does not exist
# when its premise holds, namely that the environment's editable entries name the checkout the
# stage runs in. tests/repo/test_export_stage_children.py shows the two paths apart.
ENV_DIR_NAME = "env"
SOURCE_ROOTS_FILE = "export-source-roots.pth"
_NEVER_CARRIED_PREFIX = "__editable__"
_NEVER_CARRIED_SUFFIXES = (".pth", ".egg-link")
_NEVER_CARRIED_NAMES = frozenset({"__pycache__"})
_INTERPRETER_FACTS = (
    "import json, sys, sysconfig\n"
    "paths = sysconfig.get_paths()\n"
    "print(json.dumps({'prefix': sys.prefix, 'base_prefix': sys.base_prefix, "
    "'version': list(sys.version_info[:3]), 'path': sys.path, "
    "'purelib': paths['purelib'], 'platlib': paths['platlib']}))\n"
)


class StageEnvironmentError(RuntimeError):
    """The interpreter of an export stage could not be built, or did not verify."""


def _carried(name: str) -> bool:
    return not (
        name.startswith(_NEVER_CARRIED_PREFIX)
        or name.endswith(_NEVER_CARRIED_SUFFIXES)
        or name in _NEVER_CARRIED_NAMES
    )


def _top_level_names(directory: Path) -> set[str]:
    """The importable top-level names a source root holds: its packages and plain modules."""
    names: set[str] = set()
    for entry in directory.iterdir():
        if entry.is_dir() and entry.name != "__pycache__" and entry.name.isidentifier():
            names.add(entry.name)
        elif entry.suffix == ".py" and entry.stem.isidentifier():
            names.add(entry.stem)
    return names


def _owned_roots(sources: Sequence[Path]) -> frozenset[str]:
    """The import roots this tree owns: every member's, and whatever the export's roots hold."""
    names = {root for member in member_table.MEMBERS for root in member.import_roots}
    for source in sources:
        if source.is_dir():
            names |= _top_level_names(source)
    return frozenset(names)


def _owned_in(entry: str, owned: Iterable[str]) -> list[str]:
    """The owned names the import system finds in ``entry``, as it finds them."""
    return sorted(
        name
        for name in owned
        if importlib.machinery.PathFinder.find_spec(name, [entry]) is not None
    )


def _ask_interpreter(interpreter: Path) -> dict[str, object]:
    """``sys.path`` and friends as ``interpreter`` itself reports them, with no PYTHON* variable."""
    env = {key: value for key, value in _clean_env().items() if not key.startswith("PYTHON")}
    done = subprocess.run(  # nosec B603 -- the interpreter just built, fixed argv
        [str(interpreter), "-I", "-c", _INTERPRETER_FACTS],
        cwd=interpreter.parent,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    if done.returncode != 0:
        tail = (done.stderr.strip().splitlines() or ["no output"])[-1]
        message = f"the new interpreter did not answer (exit {done.returncode}): {tail}"
        raise StageEnvironmentError(message)
    try:
        facts = json.loads(done.stdout)
    except ValueError as error:
        message = f"the new interpreter's answer is not JSON: {error}"
        raise StageEnvironmentError(message) from error
    required = {"prefix", "base_prefix", "version", "path", "purelib", "platlib"}
    if not isinstance(facts, dict) or set(facts) != required:
        message = f"the new interpreter's answer has unexpected keys: {facts!r}"
        raise StageEnvironmentError(message)
    return facts


def _text(facts: dict[str, object], key: str) -> str:
    value = facts[key]
    if not isinstance(value, str):
        message = f"the new interpreter's {key} is not a string: {value!r}"
        raise StageEnvironmentError(message)
    return value


@dataclass(frozen=True)
class HostEnvironment:
    """The running interpreter's own environment, as the mechanism reads it.

    Every field is a directory of THIS interpreter (``sysconfig``, ``site`` and ``sys``), never
    a literal path, so the mechanism is the same on a checkout, in CI and inside an outer export
    stage whose interpreter is itself a per-export environment.
    """

    purelib: Path
    platlib: Path
    extra_sites: tuple[Path, ...]
    scripts: Path

    def site_directories(self) -> tuple[Path, ...]:
        return tuple(dict.fromkeys((self.purelib, self.platlib, *self.extra_sites)))


def running_environment() -> HostEnvironment:
    """This interpreter's site directories and the directory of its console scripts."""
    paths = sysconfig.get_paths()
    return HostEnvironment(
        purelib=Path(paths["purelib"]),
        platlib=Path(paths["platlib"]),
        extra_sites=tuple(Path(extra) for extra in site.getsitepackages()),
        scripts=Path(sys.executable).parent,
    )


def _host_site_pairs(
    host: HostEnvironment, purelib: Path, platlib: Path
) -> list[tuple[Path, Path]]:
    """The host's site directories, each with the directory of the new environment that gets it."""
    wanted = [
        (host.purelib, purelib),
        (host.platlib, platlib),
        *((extra, purelib) for extra in host.extra_sites),
    ]
    seen: set[Path] = set()
    pairs: list[tuple[Path, Path]] = []
    for directory, receiving in wanted:
        real = directory.resolve()
        if real in seen or not directory.is_dir():
            continue
        seen.add(real)
        pairs.append((directory, receiving))
    return pairs


def _link_entries(host: Path, receiving: Path) -> None:
    """One link per carried entry of ``host`` in ``receiving``; the first to name a link keeps it."""
    for entry in sorted(host.iterdir()):
        link = receiving / entry.name
        if not _carried(entry.name) or os.path.lexists(link) or not entry.exists():
            continue
        link.symlink_to(os.path.realpath(entry))


def build_stage_interpreter(
    env_dir: Path, sources: Sequence[Path], *, host: HostEnvironment | None = None
) -> Path:
    """An interpreter whose children find owned code only under ``sources``; see the block above.

    ``env_dir`` is created, and lives in the stage's scratch directory: whoever made that
    directory removes it, with ``shutil.rmtree``, which unlinks a link and never follows one.
    ``host`` is the running interpreter's environment unless a caller names another.
    Raises ``StageEnvironmentError``, never falls back to the running interpreter.
    """
    host = running_environment() if host is None else host
    owned = _owned_roots(sources)
    importlib.invalidate_caches()
    for directory in host.site_directories():
        found = _owned_in(str(directory), owned) if directory.is_dir() else []
        if found:
            message = (
                f"the running interpreter's site directory {directory} holds the owned import "
                f"root {', '.join(found)}; a child of the stage would reach it from outside "
                "the export, and it is neither linked, copied nor skipped"
            )
            raise StageEnvironmentError(message)
    try:
        venv.EnvBuilder(
            system_site_packages=False, clear=False, symlinks=True, with_pip=False
        ).create(env_dir)
        interpreter = env_dir / "bin" / "python"
        facts = _ask_interpreter(interpreter)
        purelib, platlib = Path(_text(facts, "purelib")), Path(_text(facts, "platlib"))
        for receiving in (purelib, platlib):
            if not receiving.resolve().is_relative_to(env_dir.resolve()):
                message = f"the new interpreter's site directory {receiving} is outside {env_dir}"
                raise StageEnvironmentError(message)
            receiving.mkdir(parents=True, exist_ok=True)
        for directory, receiving in _host_site_pairs(host, purelib, platlib):
            _link_entries(directory, receiving)
        _link_entries(host.scripts, interpreter.parent)
        existing = [source for source in sources if source.is_dir()]
        # Spelled as the system spells a directory (symlinks followed): a test that hands a child
        # its own PYTHONPATH names the roots the way repo_paths does, resolved, and a root on the
        # path under two spellings is two portions of the same namespace.
        lines = [str(source.resolve()) for source in existing]
        if any("\n" in line or "\r" in line for line in lines):
            message = "a source root's path holds a line break, which a path file cannot spell"
            raise StageEnvironmentError(message)
        (purelib / SOURCE_ROOTS_FILE).write_text(
            "".join(f"{line}\n" for line in lines), encoding="utf-8"
        )
        _verify_interpreter(interpreter, env_dir, existing, owned)
    except (OSError, subprocess.SubprocessError) as error:
        message = f"building the interpreter of the stage failed: {error}"
        raise StageEnvironmentError(message) from error
    return interpreter


def _verify_interpreter(
    interpreter: Path, env_dir: Path, existing: Sequence[Path], owned: frozenset[str]
) -> None:
    """Judge the new interpreter's own answer against what the mechanism promises."""
    facts = _ask_interpreter(interpreter)
    if Path(_text(facts, "prefix")).resolve() != env_dir.resolve():
        message = f"the new interpreter's prefix is {facts['prefix']!r}, not {str(env_dir)!r}"
        raise StageEnvironmentError(message)
    if Path(_text(facts, "base_prefix")).resolve() != Path(sys.base_prefix).resolve() or facts[
        "version"
    ] != list(sys.version_info[:3]):
        message = (
            f"the new interpreter is on base {facts['base_prefix']!r} version {facts['version']!r}, "
            f"the running one on {sys.base_prefix!r} version {list(sys.version_info[:3])!r}"
        )
        raise StageEnvironmentError(message)
    path = facts["path"]
    if not isinstance(path, list) or not all(isinstance(entry, str) for entry in path):
        message = f"the new interpreter's sys.path is not a list of strings: {path!r}"
        raise StageEnvironmentError(message)
    resolved = {Path(entry).resolve() for entry in path}
    for source in existing:
        if source.resolve() not in resolved:
            message = f"the export's source root {source} is not on the new interpreter's sys.path"
            raise StageEnvironmentError(message)
    inside = [source.resolve() for source in existing]
    for entry in path:
        directory = Path(entry).resolve()
        if directory in inside or directory.is_relative_to(env_dir.resolve()):
            continue
        found = _owned_in(str(directory), owned)
        if found:
            message = (
                f"the new interpreter's sys.path entry {entry!r} holds the owned import root "
                f"{', '.join(found)} from outside the export"
            )
            raise StageEnvironmentError(message)


def export_run(
    repo: Path,
    stage_name: str,
    commit: str,
    *,
    run: Callable[..., tuple[bool | None, str]] = run_stage,
) -> tuple[bool | None, str]:
    """Run a stage against a throwaway worktree of ``commit``, by that commit's table."""
    # Resolved: a temporary directory may be spelled through a link (macOS: /var is /private/var),
    # and the export's roots must be ONE spelling everywhere they appear. The stage's PYTHONPATH,
    # the stage interpreter's path file and the roots a test names through repo_paths (which
    # resolves) are then the same entries, and a root is never two portions of one namespace.
    scratch = Path(tempfile.mkdtemp(prefix="suite-export-")).resolve()
    export = scratch / "tree"
    try:
        _git(repo, "worktree", "add", "--detach", str(export), commit)
        try:
            table = export_table(export, stage_name)
        except StageTableError as error:
            return False, f"{stage_name} not run for {commit[:12]}: {error}"
        if not table.travelled:
            _say(
                f"{commit[:12]} predates the travelling stage table; "
                f"{stage_name} is judged by this checkout's table"
            )
        link_dvc_data(repo, export)
        sources = source_paths(export, table.source_roots)
        try:
            interpreter = build_stage_interpreter(scratch / ENV_DIR_NAME, sources)
        except StageEnvironmentError as error:
            # Not a verdict on the commit: no record is written (run_in_export), and the push
            # gate still refuses, with this cause in its line.
            return (
                None,
                f"not judged: the stage's interpreter could not be built for {commit[:12]}: {error}",
            )
        return run(table.stage, cwd=export, sources=sources, interpreter=interpreter)
    finally:
        subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv
            ["git", "worktree", "remove", "--force", str(export)],
            cwd=repo,
            env=_clean_env(),
            check=False,
            capture_output=True,
        )
        shutil.rmtree(scratch, ignore_errors=True)
        subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv
            ["git", "worktree", "prune"],
            cwd=repo,
            env=_clean_env(),
            check=False,
            capture_output=True,
        )


def run_in_export(
    repo: Path,
    stage_name: str,
    *,
    commit: str | None = None,
    run: Callable[..., tuple[bool | None, str]] = run_stage,
) -> Record:
    """Run a stage against a throwaway worktree of a commit and record the result."""
    # Resolved ONCE, and the tree derived from that commit: two reads of HEAD
    # could file commit B's result under commit A's tree if HEAD moved between.
    commit = _git(repo, "rev-parse", f"{commit or 'HEAD'}^{{commit}}")
    tree = _git(repo, "rev-parse", f"{commit}^{{tree}}")
    passed, summary = export_run(repo, stage_name, commit, run=run)
    record = Record(tree, stage_name, bool(passed), summary)
    # A stage that was not judged (the lock was held, or its interpreter could not
    # be built) is not a result: leave the record ABSENT so the next
    # post-commit or pre-push runs the stage, instead of a failed record that
    # would refuse this tree forever (records are keyed by tree, so even a
    # reword keeps it).
    if passed is not None:
        write_record(_store(repo), record)
    return record


def _hook_stdin() -> list[str]:
    stream = sys.stdin
    if stream is None or stream.closed or stream.isatty():
        return []
    try:
        return stream.read().splitlines()
    except OSError:
        return []


def push_gate(repo: Path, commits: Sequence[str], *, full_for: Sequence[str]) -> bool:
    """Admit a push only when every pushed commit passes on its OWN tree."""
    store = _store(repo)
    head = _git(repo, "rev-parse", "HEAD")
    clean = not _git(repo, "status", "--porcelain", "--untracked-files=no")
    tree_of = {commit: _git(repo, "rev-parse", f"{commit}^{{tree}}") for commit in commits}
    done: set[str] = set()
    for commit in full_for:
        if tree_of[commit] in done:
            continue
        done.add(tree_of[commit])
        if commit == head and clean:
            passed, summary = run_stage(STAGES["pre-push"], cwd=repo, sources=source_paths(repo))
        else:
            passed, summary = export_run(repo, "pre-push", commit)
        _say(f"pre-push unit + e2e + identity for {commit[:12]}: {summary}")
        if not passed:
            return False
    by_tree = {tree: commit for commit, tree in tree_of.items()}
    refused = verify_all(
        store,
        tree_of.values(),
        rerun=lambda tree: run_in_export(repo, "post-commit", commit=by_tree[tree]).passed,
    )
    for tree in dict.fromkeys(tree_of.values()):
        record = read_record(store, tree)
        verdict = "FAIL" if tree in refused else "PASS"
        _say(
            f"post-commit record for tree {tree[:12]}: {verdict}: {record.summary if record else 'absent'}"
        )
    if not refused:
        _say(f"pruned {prune(store, keep=_live_trees(repo))} stale record(s)")
    return not refused


def _say(message: str) -> None:
    print(f"suite-stages: {message}", file=sys.stderr)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("stage", choices=sorted(STAGES))
    run.add_argument("extra", nargs=argparse.REMAINDER, help="after `--`: extra pytest arguments")
    commands.add_parser("pre-commit")
    commands.add_parser("post-commit")
    commands.add_parser("pre-push")
    commands.add_parser(TABLE_COMMAND)
    args = parser.parse_args(argv)
    if args.command == TABLE_COMMAND:
        # No git here: the table is a property of this file's tree, wherever it sits.
        print(json.dumps(table_document(), indent=2))
        return 0
    repo = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel"))

    if args.command == "run":
        extra = [argument for argument in args.extra if argument != "--"]
        return stream_stage(STAGES[args.stage], cwd=repo, sources=source_paths(repo), extra=extra)

    if args.command == "pre-commit":
        scope = unit_scope(_staged(repo), root=repo)
        stage = scoped_commit_stage(scope)
        if stage is None:
            _say(
                "pre-commit: no staged path maps to a test folder; pre-push runs the tiers in full"
            )
            return 0
        passed, summary = run_stage(stage, cwd=repo, sources=source_paths(repo))
        _say(f"pre-commit [{' '.join(scope)}]: {summary}")
        return 0 if passed else 1

    if args.command == "post-commit":
        record = run_in_export(repo, "post-commit")
        recorded = read_record(_store(repo), record.tree) is not None
        verdict = (
            "PASS"
            if record.passed
            else "FAIL (the next push will refuse this tree)"
            if recorded
            else "NOT RECORDED (the next push will run it)"
        )
        _say(f"post-commit {verdict} for tree {record.tree[:12]}: {record.summary}")
        return 0

    to_ref = os.environ.get("PRE_COMMIT_TO_REF")
    lines = _hook_stdin()
    commits = pushed_commits(repo, stdin_lines=lines, to_ref=to_ref)
    head = _git(repo, "rev-parse", "HEAD")
    # The full unit + e2e + identity run goes to every commit the push NAMED, and to HEAD
    # when the push carries it; a branch added only because it shares the
    # stack line gets the record check (the full run for it is CI's).
    commits, older = split_by_gate(repo, commits)
    for commit in older:
        _say(f"pre-push: {commit[:12]} predates the stage table; left to CI, not judged here")
    if not commits:
        _say("pre-push: no unpublished commit to verify")
        return 0
    named = commits if lines or not to_ref else commits[:1]
    full_for = [*named, *([head] if head in commits and head not in named else [])]
    return 0 if push_gate(repo, commits, full_for=full_for) else 1


if __name__ == "__main__":
    raise SystemExit(main())
