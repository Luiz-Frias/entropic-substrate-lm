"""The collected-test floor: a test that leaves every stage turns a gate red.

The stage table selects tests by folder. Every guard that existed before this
file checked the folders the table NAMES, so the failure the platform refactor
makes likely was invisible to all of them: move a test file to a folder no
stage names (a new member's tests root, a typo) and every stage still passes,
with the file run by nothing. A deleted or uncollected batch of tests is the
same silence at a smaller scale.

Three standing checks, all against what pytest REALLY collects (one
``--collect-only`` over every tier, about 11 s, MEASURED 2026-11-27 at
65ab8d1a: 11,272 tests) and against what git tracks:

* every tracked test file in the repository lies under a tier folder the
  member table declares, and every tier folder is run in full by some stage
  or is the named full-gate tier: nothing is selected by no stage;
* every tracked test file under a tier yields at least one collected test:
  a file pytest silently stops collecting is found by name;
* each tier collects at least ``FLOOR`` tests, in full and in the fast
  (``not slow``) subset, so each stage's collected count cannot drop below
  the sum of its tiers.

The floor is a ratchet with one owner. It only rises, and the conductor raises
it to the measured counts at each horizon exit; a lane never edits it, which
is why it is a floor and not an equality (an equality would make every lane
that adds a test edit this hub file). A change that really removes tests
lowers the number here, in the same commit, where a reviewer sees it.
"""

from __future__ import annotations

import os
import re
import subprocess  # nosec B404 -- fixed git and pytest argv, no shell
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import member_table
import pytest
import suite_stages as stages

import repo_paths

pytestmark = pytest.mark.unit

REPO_ROOT = repo_paths.REPO_ROOT
TEST_FILE = re.compile(r"(^|/)(test_[^/]*|[^/]*_test)\.py$")
FAST = "not slow"

# (all tests, fast tests) collected per tier folder. MEASURED 2026-11-27 at the
# commit that added this file; raised by the conductor at each horizon exit.
FLOOR: Mapping[str, tuple[int, int]] = {
    # LOWERED 2026-11-28 from (9606, 9537) by the D22 deletions, in their own commit:
    # 11 source paths that only tests constructed went, and their tests with them.
    "tests/unit": (9600, 9531),
    "tests/repo": (583, 582),
    "tests/integration": (467, 467),
    "tests/architecture": (450, 45),
    "tests/e2e": (67, 66),
    "tests/fault": (80, 74),
    "tests/live": (28, 28),
}


@dataclass(frozen=True)
class Collection:
    """What one ``--collect-only`` run selected: test count per file."""

    per_file: Mapping[str, int]

    def count(self, tier: str) -> int:
        return sum(count for path, count in self.per_file.items() if path.startswith(tier + "/"))

    def files(self, tier: str) -> set[str]:
        return {path for path in self.per_file if path.startswith(tier + "/")}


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


def below_floor(
    counts: Mapping[str, tuple[int, int]], floor: Mapping[str, tuple[int, int]]
) -> list[str]:
    """One line per tier whose collected count, full or fast, is under its floor."""
    lines: list[str] = []
    for tier in sorted(set(counts) | set(floor)):
        have, want = counts.get(tier, (0, 0)), floor.get(tier)
        if want is None:
            lines.append(f"{tier}: no floor recorded for a declared tier")
        elif have[0] < want[0] or have[1] < want[1]:
            lines.append(
                f"{tier}: collected {have[0]} ({have[1]} fast), floor {want[0]} ({want[1]} fast)"
            )
    return lines


def _tracked() -> list[str]:
    listing = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [name for name in listing.split("\0") if name]


def _collect(tiers: Sequence[str], *, marker: str | None) -> Collection:
    """Really collect ``tiers`` in a child pytest; a collection error fails here, by name."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["PYTHONPATH"] = os.pathsep.join(str(path) for path in stages.source_paths(REPO_ROOT))
    selection = ["-m", marker] if marker else []
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed pytest argv
        [
            sys.executable,
            "-m",
            "pytest",
            *tiers,
            *selection,
            "--collect-only",
            "-q",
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
    return Collection(
        Counter(line.split("::", 1)[0] for line in done.stdout.splitlines() if "::" in line)
    )


TIERS = member_table.tier_paths(*member_table.KINDS)


@pytest.fixture(scope="module")
def everything() -> Collection:
    return _collect(TIERS, marker=None)


@pytest.fixture(scope="module")
def fast() -> Collection:
    return _collect(TIERS, marker=FAST)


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
        "packages/entropic-kernel/tests/unit/test_codec.py",  # a member no row declares
        "tests/test_stray.py",  # directly under a tests root
        "tests/units/test_typo.py",
        "scripts/roundtrip_test.py",  # the other spelling pytest collects
        "tests/support/helpers.py",  # not a test file
        "tests/unit/kernel/conftest.py",
    ]
    assert orphans(tracked, TIERS) == [
        "packages/entropic-kernel/tests/unit/test_codec.py",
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
    fast_only = {name: stages.Stage(stage.paths, FAST) for name, stage in stages.STAGES.items()}
    assert unselected(TIERS, fast_only) == sorted(set(TIERS) - {"tests/live"}), (
        "a stage that deselects `slow` does not run its folders in full"
    )


# --- what pytest really collects ---------------------------------------------


def test_every_tracked_test_file_yields_at_least_one_collected_test(everything: Collection) -> None:
    tracked = {path for path in _tracked() if TEST_FILE.search(path) and tier_of(path, TIERS)}
    collected = set(everything.per_file)
    assert sorted(tracked - collected) == [], "tracked test files pytest collects nothing from"
    assert sorted(collected - tracked) == [], (
        "collected test files git does not track: stage them, or remove the scratch file"
    )


def test_no_tier_collects_fewer_tests_than_its_floor(
    everything: Collection, fast: Collection
) -> None:
    counts = {tier: (everything.count(tier), fast.count(tier)) for tier in TIERS}
    assert below_floor(counts, FLOOR) == []


def test_the_floor_names_exactly_the_declared_tiers() -> None:
    assert set(FLOOR) == set(TIERS)


def test_a_count_under_either_floor_is_reported_with_both_numbers() -> None:
    floor = {"tests/unit": (100, 90), "tests/repo": (10, 10)}
    assert below_floor({"tests/unit": (100, 90), "tests/repo": (10, 10)}, floor) == []
    assert below_floor({"tests/unit": (99, 90), "tests/repo": (10, 9)}, floor) == [
        "tests/repo: collected 10 (9 fast), floor 10 (10 fast)",
        "tests/unit: collected 99 (90 fast), floor 100 (90 fast)",
    ]
    assert below_floor({"tests/unit": (100, 90)}, floor) == [
        "tests/repo: collected 0 (0 fast), floor 10 (10 fast)"
    ]
    assert below_floor(
        {"tests/unit": (100, 90), "tests/repo": (10, 10), "x/unit": (5, 5)}, floor
    ) == ["x/unit: no floor recorded for a declared tier"]


def test_each_stage_collects_at_least_the_sum_of_its_tier_floors(
    everything: Collection, fast: Collection
) -> None:
    """The contract as worded: a STAGE's collected count cannot drop."""
    short: list[str] = []
    for name, stage in stages.STAGES.items():
        source, column = (everything, 0) if stage.marker is None else (fast, 1)
        assert stage.marker in (None, FAST), f"{name}: a marker this floor does not model"
        have = sum(source.count(path) for path in stage.paths)
        want = sum(FLOOR[path][column] for path in stage.paths)
        if have < want:
            short.append(f"{name}: collected {have}, floor {want}")
    assert short == []
