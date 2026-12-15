"""A name that carries a series token is never added outside a series' own member.

Plan row D33 and ruling R27 made every file outside a series' own member series-neutral, and
until this test the rule bound only in review: slice 2a broke it twice, both times in a stage
that was fixing something else. The repo's own collector (``tests/support/name_collector.py``,
the one definition of what a series token is) runs over every member's tests root, ``scripts``
and ``tools``, and its rows are held to an exact-match baseline of the names that existed when
the rule began to bind:

* a name the tree defines that the baseline does not hold fails, naming file and name;
* a baseline row whose name is gone fails, so the baseline only shrinks;
* a file under a series' own member is outside the rule, read from the member table;
* the committed baseline equals a fresh generation at the tip, and the command that regenerates
  it can remove a stale row but never add a name: the rows it writes are the committed rows the
  tree still holds. A generator that rewrote the whole file would turn a new name into a
  baseline row and leave this test green (MEASURED 2026-12-03, FOR-1820).

The collector sees names a module DEFINES: functions, classes (CamelCase read by its words),
parameters, stored names, import aliases, ``except ... as`` names, ``match`` captures, PEP 695
type parameters and aliases, and the base name of a scanned file that carries a series prefix (a
file-name row, whose name is the file's own base name). It does not see a string or a parametrize
id; those are checked by reading the diff.

The baseline holds the names that existed at the parent tip, 23 of which were first read when the
collector learned CamelCase classes, aliases and type parameters (FOR-1905 review finding): they
were granted by one hand edit that is visible in the row count and that no regenerator can repeat.
"""

from __future__ import annotations

import os
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
from pathlib import Path

import member_table
import pytest

import name_collector as collector
import repo_paths

BASELINE = Path(__file__).resolve().with_name("series_neutral_names_baseline.txt")
SERIES_MEMBERS = ("entropic-series-e", "entropic-series-d", "entropic-series-h")
PLANTED = "d1_planted"
PLANTED_FILE = "d1_planted_file.py"
PLANTED_SOURCE = f"def {PLANTED}() -> None:\n    return None\n"
TIMEOUT_SECONDS = 300


def regenerate_command() -> str:
    """The command that removes stale baseline rows, runnable from the repository root."""
    script = Path(collector.__file__).resolve().relative_to(repo_paths.REPO_ROOT).as_posix()
    baseline = BASELINE.relative_to(repo_paths.REPO_ROOT).as_posix()
    return f"env PYTHONPATH=scripts uv run python {script} {baseline}"


def judge(
    baseline: set[collector.Row], fresh: set[collector.Row]
) -> tuple[list[collector.Row], list[collector.Row]]:
    """``(names the tree gained, baseline rows the tree lost)``, each sorted."""
    return sorted(fresh - baseline), sorted(baseline - fresh)


def _member(name: str) -> member_table.Member:
    return next(member for member in member_table.MEMBERS if member.name == name)


def _plant(root: Path, relative: str) -> Path:
    planted = root / relative
    planted.parent.mkdir(parents=True, exist_ok=True)
    planted.write_text(PLANTED_SOURCE, encoding="utf-8")
    return planted


# --- the tree against the baseline -----------------------------------------------------------


def _committed() -> set[collector.Row]:
    return collector.parse(BASELINE.read_text(encoding="utf-8"))


# The stated row count. A hand edit that adds a row must also edit this number, so growth is a
# visible change in review; the regenerator can only lower it, and this pin then moves with it.
# 628 rows at the first commit; 651 once the collector read classes by their words, import aliases,
# captures and type parameters, the 23 added being names that already stood in the tree.
BASELINE_ROW_COUNT = 651


def test_the_baseline_row_count_is_stated_and_only_shrinks() -> None:
    assert len(_committed()) == BASELINE_ROW_COUNT, (
        f"the baseline holds {len(_committed())} rows, the test states {BASELINE_ROW_COUNT}; "
        "a row was added or removed by hand, which the regenerator never does"
    )


def test_the_scan_reads_every_member_and_is_never_empty() -> None:
    read, rows = collector.collect(repo_paths.REPO_ROOT)
    assert read, "a scan that read no file proves nothing"
    assert rows, "a tree whose scan finds no row at all is a vacuous scan"
    for member in member_table.MEMBERS[1:]:
        held = f"{member.tests_root}/conftest.py"
        assert held in read, f"the scan did not read {held}"
    assert any(file.startswith("scripts/") for file in read)
    assert any(file.startswith("tools/") for file in read)


def test_no_name_outside_the_baseline_carries_a_series_token() -> None:
    _, fresh = collector.collect(repo_paths.REPO_ROOT)
    gained, _ = judge(_committed(), fresh)
    assert gained == [], (
        "a name that carries a series token was added outside a series' own member; use a "
        "series-neutral name (candidate, sample, planted, subject). The baseline never takes "
        "a new name. The command that regenerates the baseline only removes stale rows, so "
        f"running it ({regenerate_command()}) does not clear this:\n"
        + "\n".join(f"  {file}: {name}" for file, name in gained)
    )


def test_no_baseline_row_names_something_that_is_gone() -> None:
    _, fresh = collector.collect(repo_paths.REPO_ROOT)
    _, lost = judge(_committed(), fresh)
    assert lost == [], (
        "the baseline holds rows whose name no longer exists; it only shrinks. Remove them with\n"
        f"  {regenerate_command()}\n" + "\n".join(f"  {file}: {name}" for file, name in lost)
    )


def test_the_committed_baseline_equals_a_fresh_generation_at_the_tip() -> None:
    text = BASELINE.read_text(encoding="utf-8")
    _, fresh = collector.collect(repo_paths.REPO_ROOT)
    assert text == collector.render(collector.regenerated(collector.parse(text), fresh)), (
        f"the baseline is not what the tree generates; run\n  {regenerate_command()}"
    )
    assert text.endswith("\n")
    assert "\n\n" not in text
    assert all(line == line.rstrip() for line in text.splitlines())


# --- the exemption is the member table's, and exactly three members -------------------------


def test_exactly_the_three_series_members_are_outside_the_rule() -> None:
    held = tuple(
        member.name for member in member_table.MEMBERS if member_table.is_series_member(member)
    )
    assert held == SERIES_MEMBERS


def test_a_file_under_a_series_member_is_outside_the_rule(tmp_path: Path) -> None:
    for name in SERIES_MEMBERS:
        _plant(tmp_path, f"{_member(name).tests_root}/unit/sample.py")
    _, rows = collector.collect(tmp_path)
    assert rows == set()


# --- each arm of the rule goes red, in a scratch tree ---------------------------------------


@pytest.mark.parametrize(
    "where",
    ["residue_tests", "member_tests", "scripts", "tools"],
)
def test_a_series_token_name_planted_in_each_scanned_root_is_found_by_file_and_name(
    tmp_path: Path, where: str
) -> None:
    relative = {
        "residue_tests": f"{member_table.MEMBERS[0].tests_root}/unit/sample.py",
        "member_tests": f"{_member('entropic-kernel').tests_root}/unit/sample.py",
        "scripts": "scripts/sample.py",
        "tools": "tools/sample.py",
    }[where]
    _plant(tmp_path, relative)
    _, fresh = collector.collect(tmp_path)
    gained, lost = judge(set(), fresh)
    assert gained == [(relative, PLANTED)]
    assert lost == []


@pytest.mark.parametrize("where", ["residue_tests", "member_tests", "scripts", "tools"])
def test_a_series_token_file_name_planted_in_each_scanned_root_is_found(
    tmp_path: Path, where: str
) -> None:
    """A file named with a token is a row even when it defines no token identifier."""
    folder = {
        "residue_tests": f"{member_table.MEMBERS[0].tests_root}/unit",
        "member_tests": f"{_member('entropic-kernel').tests_root}/unit",
        "scripts": "scripts",
        "tools": "tools",
    }[where]
    relative = f"{folder}/{PLANTED_FILE}"
    target = tmp_path / relative
    target.parent.mkdir(parents=True)
    target.write_text("VALUE = 1\n", encoding="utf-8")
    _, fresh = collector.collect(tmp_path)
    gained, lost = judge(set(), fresh)
    assert gained == [(relative, PLANTED_FILE)]
    assert lost == []


# Each kind of definition the collector reads beyond functions, parameters and stored names:
# the source that defines one token-carrying name, and that name.
WIDENED_DEFINITIONS = {
    "camel_class": ("class D1Planted:\n    pass\n", "D1Planted"),
    "camel_class_word": ("class ProbeRunner:\n    pass\n", "ProbeRunner"),
    "camel_class_suffix": ("class TestAggregateH:\n    pass\n", "TestAggregateH"),
    "import_alias": ("import os as d1_os\n", "d1_os"),
    "from_import_alias": ("from os import path as h_path\n", "h_path"),
    "except_capture": ("try:\n    pass\nexcept ValueError as d1_err:\n    pass\n", "d1_err"),
    "match_capture": ("match 1:\n    case int() as h_value:\n        pass\n", "h_value"),
    "match_star": ("match [1]:\n    case [*h_rest]:\n        pass\n", "h_rest"),
    "match_mapping_rest": ("match {}:\n    case {**d_rest}:\n        pass\n", "d_rest"),
    "type_parameter": ("def sample[E](value: E) -> E:\n    return value\n", "E"),
    "type_alias": ("type H1Alias = int\n", "H1Alias"),
}

NEUTRAL_DEFINITIONS = (
    "class Handler:\n    pass\n",
    "class HTTPError(Exception):\n    pass\n",
    "class DataLoader:\n    pass\n",
    "import os as operating\n",
    "try:\n    pass\nexcept ValueError as failure:\n    pass\n",
    "def sample[T](value: T) -> T:\n    return value\n",
    "type Alias = int\n",
)


@pytest.mark.parametrize("kind", sorted(WIDENED_DEFINITIONS))
def test_a_series_token_definition_of_each_kind_is_found_by_file_and_name(
    tmp_path: Path, kind: str
) -> None:
    """Classes are read by their words (CamelCase is split), and aliases, captures and type
    parameters are definitions too: a name the old reader could not see was a way around the rule.
    """
    source, name = WIDENED_DEFINITIONS[kind]
    target = tmp_path / "scripts" / "sample.py"
    target.parent.mkdir(parents=True)
    target.write_text(source, encoding="utf-8")
    _, fresh = collector.collect(tmp_path)
    assert judge(set(), fresh) == ([("scripts/sample.py", name)], [])


@pytest.mark.parametrize("source", NEUTRAL_DEFINITIONS)
def test_a_series_neutral_definition_of_each_kind_is_left_alone(source: str) -> None:
    assert collector.defined_series_identifiers(source) == []


def test_a_series_token_file_name_under_a_series_member_is_outside_the_rule(
    tmp_path: Path,
) -> None:
    for name in SERIES_MEMBERS:
        target = tmp_path / _member(name).tests_root / "unit" / PLANTED_FILE
        target.parent.mkdir(parents=True)
        target.write_text("VALUE = 1\n", encoding="utf-8")
    _, rows = collector.collect(tmp_path)
    assert rows == set()


def test_a_baseline_row_whose_name_is_gone_is_found(tmp_path: Path) -> None:
    _plant(tmp_path, "scripts/sample.py")
    _, fresh = collector.collect(tmp_path)
    stale = ("scripts/sample.py", "d2_gone")
    gained, lost = judge({*fresh, stale}, fresh)
    assert gained == []
    assert lost == [stale]


def test_a_baseline_row_the_tree_still_holds_is_not_stale(tmp_path: Path) -> None:
    _plant(tmp_path, "scripts/sample.py")
    _, fresh = collector.collect(tmp_path)
    assert judge(fresh, fresh) == ([], [])


def test_a_file_that_will_not_parse_is_an_error_naming_it_and_never_skipped(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "scripts" / "sample.py"
    broken.parent.mkdir(parents=True)
    broken.write_text("def broken(:\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"scripts/sample\.py: cannot be read"):
        collector.collect(tmp_path)


def test_a_file_that_will_not_decode_is_an_error_naming_it_and_never_skipped(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "tools" / "sample.py"
    broken.parent.mkdir(parents=True)
    broken.write_bytes(b"\xff\xfe = 1\n")
    with pytest.raises(ValueError, match=r"tools/sample\.py: cannot be read"):
        collector.collect(tmp_path)


# --- regeneration can remove a stale row and can never add a name ---------------------------


def test_regeneration_keeps_only_the_committed_rows_the_tree_still_holds() -> None:
    kept = ("scripts/sample.py", "d1_kept")
    gone = ("scripts/sample.py", "d1_gone")
    gained = ("scripts/sample.py", "d1_gained")
    assert collector.regenerated({kept, gone}, {kept, gained}) == {kept}


def test_regeneration_leaves_a_tree_that_gained_a_name_red(tmp_path: Path) -> None:
    _plant(tmp_path, "scripts/sample.py")
    baseline = tmp_path / "baseline.txt"
    baseline.write_text(collector.render({("scripts/sample.py", "d2_gone")}), encoding="utf-8")
    kept, before, new = collector.rewrite(baseline, tmp_path)
    assert (kept, before, new) == (0, 1, [("scripts/sample.py", PLANTED)])
    _, fresh = collector.collect(tmp_path)
    gained, lost = judge(collector.parse(baseline.read_text(encoding="utf-8")), fresh)
    assert gained == [("scripts/sample.py", PLANTED)]
    assert lost == []


def test_the_printed_command_runs_from_the_repository_root_and_removes_a_stale_row(
    tmp_path: Path,
) -> None:
    """The command as printed, with this interpreter, on a copy of the baseline plus one stale row.

    It writes only the copy. The working directory is the repository root and the environment is
    bare, so nothing but what the command itself sets up can have made it work.
    """
    stale = ("scripts/sample.py", "d9_stale")
    copy = tmp_path / "baseline.txt"
    copy.write_text(collector.render({*_committed(), stale}), encoding="utf-8")
    script = Path(collector.__file__).resolve().relative_to(repo_paths.REPO_ROOT).as_posix()
    assert regenerate_command().split()[-2] == script
    environment = {
        "HOME": os.environ.get("HOME", "/"),
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": os.pathsep.join(["scripts", repo_paths.source_path()]),
    }
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [sys.executable, script, str(copy)],
        cwd=repo_paths.REPO_ROOT,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )
    # Exit 1 means the tree holds a name the baseline lacks, which the other tests report.
    assert done.returncode in (0, 1), done.stdout[-1500:] + done.stderr[-1500:]
    assert "kept" in done.stdout, done.stdout[-1500:] + done.stderr[-1500:]
    assert collector.parse(copy.read_text(encoding="utf-8")) == _committed()
