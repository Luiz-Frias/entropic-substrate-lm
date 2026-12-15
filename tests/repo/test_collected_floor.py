"""The collected-test floor: a test that leaves every stage turns a gate red.

The stage table selects tests by folder. Every guard that existed before this
file checked the folders the table NAMES, so the failure the platform refactor
makes likely was invisible to all of them: move a test file to a folder no
stage names (a new member's tests root, a typo) and every stage still passes,
with the file run by nothing. A deleted or uncollected batch of tests is the
same silence at a smaller scale.

Three standing checks, all against what pytest REALLY collects (one
``--collect-only`` over every tier with a marker dump, about 11 s, MEASURED
2026-11-27 at 65ab8d1a: 11,272 tests) and against what git tracks:

* every tracked test file in the repository lies under a tier folder the
  member table declares, and every tier folder is run in full by some hook
  stage or is the named full-gate tier: nothing is selected by no stage;
* every tracked test file under a tier yields at least one collected test:
  a file pytest silently stops collecting is found by name;
* each tier, and each stage with its own marker filter applied, collects at
  least its ``FLOOR``: a stage's collected count cannot drop unseen.

The floor is a ratchet with one owner. It only rises, and the conductor raises
it to the measured counts at each horizon exit; a lane never edits it, which
is why it is a floor and not an equality (an equality would make every lane
that adds a test edit this hub file). A change that really removes tests
lowers the number here, in the same commit, where a reviewer sees it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess  # nosec B404 -- fixed git and pytest argv, no shell
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
TEST_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")

# Tests collected per tier folder, every marker included. MEASURED 2026-11-28
# at the commit that last edited this table; raised by the conductor at each
# horizon exit.
FLOOR_TIERS: Mapping[str, int] = {
    "tests/unit": 9600,
    "tests/repo": 647,
    "tests/integration": 467,
    "tests/architecture": 499,
    "tests/e2e": 67,
    "tests/fault": 80,
    "tests/live": 28,
    "tests/identity": 13,
    # The seven workspace members (2026-12-09, horizon M3 slice 1b): each holds the unit kind
    # only, three tests, MEASURED by `--collect-only` over the member's folder at the
    # commit that added them.
    "packages/entropic-kernel/tests/unit": 3,
    "packages/entropic-platform/tests/unit": 3,
    "packages/entropic-core/tests/unit": 3,
    "packages/entropic-series-e/tests/unit": 3,
    "packages/entropic-series-d/tests/unit": 3,
    "packages/entropic-series-h/tests/unit": 3,
    "packages/entropic-cli/tests/unit": 3,
}
# Tests each stage selects, with the stage's own marker filter applied.
FLOOR_STAGES: Mapping[str, int] = {
    "pre-commit": 9531,
    "post-commit": 1357,
    "pre-push": 9667,
    "post-ship": 1693,
    "check": 11339,
    "check-fast": 10867,
}

# Loaded into the child pytest with `-p`: one line per collected test, with its
# markers, so one collection answers every stage's marker filter.
DUMP_PLUGIN = """
import json
import os


def pytest_collection_modifyitems(session, config, items):
    with open(os.environ["FLOOR_DUMP"], "w", encoding="utf-8") as out:
        for item in items:
            marks = sorted({mark.name for mark in item.iter_markers()})
            out.write(json.dumps([item.nodeid, marks]) + "\\n")
"""


@dataclass(frozen=True)
class Collection:
    """What one ``--collect-only`` run found: each test's file and its markers."""

    items: tuple[tuple[str, frozenset[str]], ...]

    def count(self, paths: Iterable[str], excluded: frozenset[str] = frozenset()) -> int:
        prefixes = tuple(f"{path}/" for path in paths)
        return sum(
            1 for file, marks in self.items if file.startswith(prefixes) and not marks & excluded
        )

    def files(self) -> set[str]:
        return {file for file, _marks in self.items}


def excluded_markers(expression: str | None) -> frozenset[str]:
    """The markers a stage filter deselects. Only ``not a [and not b ...]`` is modelled.

    Anything else is refused: a filter this floor cannot evaluate would be
    counted as if it selected everything.
    """
    if expression is None:
        return frozenset()
    names: set[str] = set()
    for term in expression.split(" and "):
        words = term.split()
        if len(words) != 2 or words[0] != "not" or not words[1].isidentifier():
            message = f"a marker filter this floor does not model: {expression!r}"
            raise ValueError(message)
        names.add(words[1])
    return frozenset(names)


def tier_of(path: str, tiers: Sequence[str]) -> str | None:
    """The declared tier folder holding ``path``, or None."""
    return next((tier for tier in tiers if path.startswith(tier + "/")), None)


def orphans(tracked: Iterable[str], tiers: Sequence[str]) -> list[str]:
    """Tracked test files that sit under no declared tier folder: no stage selects them."""
    return sorted(
        path for path in tracked if TEST_FILE.search(path) and tier_of(path, tiers) is None
    )


def unselected(tiers: Sequence[str], table: Mapping[str, stages.Stage]) -> list[str]:
    """Tier folders no stage runs in full, the full-gate kind excepted."""
    in_full = {path for stage in table.values() if stage.marker is None for path in stage.paths}
    full_gate = {tier for tier in tiers if tier.rsplit("/", 1)[-1] in stages.FULL_TIER_ONLY}
    return sorted(set(tiers) - in_full - full_gate)


def below_floor(counts: Mapping[str, int], floor: Mapping[str, int]) -> list[str]:
    """One line per name whose collected count is under its floor, or has no floor."""
    lines: list[str] = []
    for name in sorted(set(counts) | set(floor)):
        have, want = counts.get(name, 0), floor.get(name)
        if want is None:
            lines.append(f"{name}: no floor recorded")
        elif have < want:
            lines.append(f"{name}: collected {have}, floor {want}")
    return lines


def _tracked() -> list[str]:
    listing = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [name for name in listing.split("\0") if name]


def child_environment() -> dict[str, str]:
    """The caller's environment minus what would steer the child's git or pytest.

    ``GIT_*``: a hook hands its own index and directory to its children.
    ``PYTEST_*``: ``PYTEST_ADDOPTS`` would add options to a collection whose
    output this file parses (a second ``-q`` replaces node ids with per-file
    counts), and the xdist worker variables would make the child think it is
    a worker of the session that spawned it.
    """
    return {
        key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "PYTEST_"))
    }


def _collect(tiers: Sequence[str], scratch: Path) -> Collection:
    """Really collect ``tiers`` in a child pytest; a collection error fails here, by name."""
    (scratch / "floor_dump.py").write_text(DUMP_PLUGIN, encoding="utf-8")
    dump = scratch / "collected.jsonl"
    env = child_environment()
    env["PYTHONPATH"] = os.pathsep.join(
        [str(scratch), *(str(path) for path in stages.source_paths(REPO_ROOT))]
    )
    env["FLOOR_DUMP"] = str(dump)
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed pytest argv
        [
            sys.executable,
            "-m",
            "pytest",
            *tiers,
            "--collect-only",
            "-q",
            "-p",
            "floor_dump",
            "-p",
            "no:cacheprovider",
        ],
        cwd=REPO_ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, f"collection failed:\n{done.stdout[-3000:]}{done.stderr[-1000:]}"
    rows = [json.loads(line) for line in dump.read_text(encoding="utf-8").splitlines()]
    return Collection(tuple((node.split("::", 1)[0], frozenset(marks)) for node, marks in rows))


TIERS = member_table.tier_paths(*member_table.KINDS)


@pytest.fixture(scope="module")
def collected(tmp_path_factory: pytest.TempPathFactory) -> Collection:
    return _collect(TIERS, tmp_path_factory.mktemp("floor"))


# --- nothing is selected by no stage ----------------------------------------


def test_every_tracked_test_file_lies_under_a_declared_tier() -> None:
    assert orphans(_tracked(), TIERS) == [], (
        "a test file under no tier folder of scripts/member_table.py is run by no stage"
    )


def test_every_declared_tier_is_run_in_full_by_some_stage_or_is_the_full_gate_tier() -> None:
    assert unselected(TIERS, stages.STAGES) == []


def test_a_moved_test_file_is_an_orphan_wherever_it_lands() -> None:
    tracked = [
        "tests/unit/kernel/test_codec.py",
        "packages/entropic-nonmember/tests/unit/test_codec.py",  # a member no row declares
        "tests/test_stray.py",  # directly under a tests root
        "tests/units/test_typo.py",
        "scripts/roundtrip_test.py",  # the other spelling pytest collects
        "tests/support/helpers.py",  # not a test file
        "tests/unit/kernel/conftest.py",
    ]
    assert orphans(tracked, TIERS) == [
        "packages/entropic-nonmember/tests/unit/test_codec.py",
        "scripts/roundtrip_test.py",
        "tests/test_stray.py",
        "tests/units/test_typo.py",
    ]


def test_a_tier_dropped_from_every_full_stage_is_named() -> None:
    table = dict(stages.STAGES)
    table["post-ship"] = stages.Stage(
        tuple(path for path in table["post-ship"].paths if path != "tests/fault"), None
    )
    assert unselected(TIERS, table) == ["tests/fault"]
    filtered = {name: stages.Stage(stage.paths, "not slow") for name, stage in table.items()}
    assert unselected(TIERS, filtered) == sorted(set(TIERS) - {"tests/live"}), (
        "a stage with a marker filter does not run its folders in full"
    )


# --- what pytest really collects ---------------------------------------------


def test_every_tracked_test_file_yields_at_least_one_collected_test(collected: Collection) -> None:
    tracked = {path for path in _tracked() if TEST_FILE.search(path) and tier_of(path, TIERS)}
    found = collected.files()
    assert sorted(tracked - found) == [], "tracked test files pytest collects nothing from"
    assert sorted(found - tracked) == [], (
        "collected test files git does not track: stage them, or remove the scratch file"
    )


def test_no_tier_collects_fewer_tests_than_its_floor(collected: Collection) -> None:
    assert below_floor({tier: collected.count([tier]) for tier in TIERS}, FLOOR_TIERS) == []
    assert set(FLOOR_TIERS) == set(TIERS), (
        "a declared tier without a floor, or a floor without a tier"
    )


def test_no_stage_selects_fewer_tests_than_its_floor(collected: Collection) -> None:
    """The contract as worded: a STAGE's collected count cannot drop."""
    counts = {
        name: collected.count(stage.paths, excluded_markers(stage.marker))
        for name, stage in stages.STAGES.items()
    }
    assert below_floor(counts, FLOOR_STAGES) == []
    assert set(FLOOR_STAGES) == set(stages.STAGES), (
        "a stage without a floor, or a floor without one"
    )


def test_the_hermetic_gate_leaves_out_only_tests_that_need_something(collected: Collection) -> None:
    """``check`` is every collected test minus the need marker: nothing else falls out of CI."""
    check = stages.STAGES["check"]
    everything = collected.count(TIERS)
    needy = sum(1 for _file, marks in collected.items if "integration" in marks)
    assert needy > 0, "no test carries the need marker, so this comparison shows nothing"
    assert collected.count(check.paths, excluded_markers(check.marker)) == everything - needy


# --- the helpers have teeth of their own -------------------------------------


def test_a_count_under_its_floor_or_without_one_is_reported() -> None:
    floor = {"tests/unit": 100, "tests/repo": 10}
    assert below_floor({"tests/unit": 100, "tests/repo": 12}, floor) == []
    assert below_floor({"tests/unit": 99}, floor) == [
        "tests/repo: collected 0, floor 10",
        "tests/unit: collected 99, floor 100",
    ]
    assert below_floor({"tests/unit": 100, "tests/repo": 10, "x/unit": 5}, floor) == [
        "x/unit: no floor recorded"
    ]


def test_a_stage_filter_is_applied_to_its_own_folders_only() -> None:
    found = Collection(
        (
            ("tests/unit/test_a.py", frozenset()),
            ("tests/unit/test_a.py", frozenset({"slow", "parametrize"})),
            ("tests/unit_extra/test_b.py", frozenset()),  # a sibling folder, not a child
            ("tests/integration/test_c.py", frozenset({"integration"})),
            ("tests/integration/test_c.py", frozenset()),
        )
    )
    assert found.count(["tests/unit"]) == 2
    assert found.count(["tests/unit"], frozenset({"slow"})) == 1
    assert found.count(["tests/unit", "tests/integration"], frozenset({"integration", "slow"})) == 2
    assert found.files() == {
        "tests/unit/test_a.py",
        "tests/unit_extra/test_b.py",
        "tests/integration/test_c.py",
    }


def test_only_conjunctions_of_negated_markers_are_modelled() -> None:
    assert excluded_markers(None) == frozenset()
    assert excluded_markers("not slow") == {"slow"}
    assert excluded_markers("not integration and not slow") == {"integration", "slow"}
    for unmodelled in ("slow", "not slow or not integration", "unit and not slow", "not (slow)"):
        with pytest.raises(ValueError, match="does not model"):
            excluded_markers(unmodelled)
    for name, stage in stages.STAGES.items():
        excluded_markers(stage.marker)  # every real stage filter is one this floor can evaluate
        assert name in FLOOR_STAGES


def test_the_child_collection_ignores_pytest_options_from_the_callers_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Found in review of pull request 461. ``PYTEST_ADDOPTS=-q`` in a developer's
    shell gave the child two quiet flags; pytest then prints per-file counts, not
    node ids, and an unchanged suite read as an empty one."""
    monkeypatch.setenv("PYTEST_ADDOPTS", "-q --co -k no_such_test_anywhere")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "no-such-index"))
    env = child_environment()
    assert "PYTEST_ADDOPTS" not in env
    assert not [name for name in env if name.startswith(("PYTEST_", "GIT_"))]
    assert env["PATH"] == os.environ["PATH"], "everything else is passed through"
    small = member_table.tier_paths("fault")
    found = _collect(small, tmp_path)
    assert found.count(small) >= FLOOR_TIERS[small[0]]
