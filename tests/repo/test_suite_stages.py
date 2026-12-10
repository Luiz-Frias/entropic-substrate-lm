"""Teeth for ``scripts/suite_stages.py``: which tests each stage runs, and the
record that lets a non-blocking stage still gate a push.

The layout rule is: the folder says what KIND a test is, a marker says what it
COSTS. Stages select by folder path and filter by marker. The hazards pinned
here are a folder no stage ever runs, a post-commit result nobody reads, and a
record store that grows without bound.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

TREE_A = "a" * 40
TREE_B = "b" * 40
TREE_C = "c" * 40


def folders_with_tests(
    root: Path = repo_paths.REPO_ROOT,
    members: Sequence[member_table.Member] = member_table.MEMBERS,
) -> set[str]:
    """The folders directly below a tests root that hold a test file, as repo-relative paths.

    By path and never by bare name: every member declares a ``unit`` folder, so a comparison by
    name is satisfied by one member's folder for any other member's.
    """
    found: set[str] = set()
    for tests in repo_paths.tests_roots(root=root, members=members):
        relative = tests.relative_to(root).as_posix()
        for path in tests.rglob("test_*.py"):
            parts = path.relative_to(tests).parts
            if len(parts) > 1:
                found.add(f"{relative}/{parts[0]}")
    return found


def unrun_folders(
    root: Path = repo_paths.REPO_ROOT,
    members: Sequence[member_table.Member] = member_table.MEMBERS,
) -> set[str]:
    """The test folders no stage runs in full and that are not left to the full tier, by path."""
    full = {
        path
        for stage in stages.stage_table(members=members).values()
        if stage.marker is None or "slow" not in stage.marker
        for path in stage.paths
    }
    full_tier_only = set(member_table.tier_paths(*stages.FULL_TIER_ONLY, members=members))
    return folders_with_tests(root, members) - full - full_tier_only


def test_no_test_file_sits_directly_under_tests() -> None:
    held = [p for root in repo_paths.tests_roots() for p in root.glob("test_*.py")]
    assert sorted(p.name for p in held) == []


def test_every_test_folder_is_run_in_full_by_some_stage() -> None:
    assert unrun_folders() == set()


def test_a_unit_folder_under_a_second_member_that_no_stage_runs_is_found_by_path(
    tmp_path: Path,
) -> None:
    """A member declaring no kind is run by no stage, yet its ``unit`` folder shares a name with
    the residue's, which is run: a comparison by bare name passes, one by path does not."""
    residue = member_table.MEMBERS[0]
    quiet = member_table.Member(
        "quiet", "packages/quiet/src", ("quiet",), "packages/quiet/tests", ()
    )
    for member in (residue, quiet):
        planted = tmp_path / member.tests_root / "unit" / "test_sample.py"
        planted.parent.mkdir(parents=True)
        planted.write_text("def test_sample() -> None: ...\n", encoding="utf-8")
    members = (residue, quiet)
    assert unrun_folders(tmp_path, members) == {f"{quiet.tests_root}/unit"}
    # The comparison this replaced: bare names on both sides, blind to the quiet member.
    run = {
        Path(path).name
        for stage in stages.stage_table(members=members).values()
        for path in stage.paths
    }
    assert {Path(folder).name for folder in folders_with_tests(tmp_path, members)} - run == set()


def test_folders_left_to_the_full_tier_are_named_and_exist() -> None:
    assert set(stages.FULL_TIER_ONLY) == {"live"}
    assert set(member_table.tier_paths(*stages.FULL_TIER_ONLY)) <= folders_with_tests()


def test_every_stage_path_exists() -> None:
    missing = [
        path
        for stage in stages.STAGES.values()
        for path in stage.paths
        if not (repo_paths.REPO_ROOT / path).is_dir()
    ]
    assert missing == []


def test_the_commit_stage_is_the_fast_unit_folder_only() -> None:
    stage = stages.STAGES["pre-commit"]
    # The residue's unit tier, then each member's: exact, so a missing root and an extra one fail.
    assert stage.paths == (
        "tests/unit",
        *(f"{member.tests_root}/unit" for member in member_table.MEMBERS[1:]),
    )
    assert stage.marker == "not slow"


def test_the_push_stage_runs_unit_e2e_and_identity_including_slow() -> None:
    stage = stages.STAGES["pre-push"]
    assert stage.paths == (
        "tests/unit",
        "tests/e2e",
        "tests/identity",
        *(f"{member.tests_root}/unit" for member in member_table.MEMBERS[1:]),
    )
    assert stage.marker is None
    # The identity tier is reached by the stages that run every kind and by the push stage, and
    # by no other: the door test never ran at post-commit or post-ship, and git waits on the
    # post-commit stage. The commit stage reaches it only through unit_scope.
    for gate in ("check", "check-fast"):
        assert "tests/identity" in stages.STAGES[gate].paths
    for other in ("pre-commit", "post-commit", "post-ship"):
        assert "tests/identity" not in stages.STAGES[other].paths


def test_what_post_commit_runs_fast_post_ship_runs_in_full_or_push_does() -> None:
    fast = set(stages.STAGES["post-commit"].paths)
    later = set(stages.STAGES["post-ship"].paths) | set(stages.STAGES["pre-push"].paths)
    assert fast <= later
    assert stages.STAGES["post-commit"].marker == "not slow"
    assert stages.STAGES["post-ship"].marker is None


def test_pytest_argv_keeps_the_parallel_flags_the_suite_is_measured_under() -> None:
    argv = stages.pytest_argv(stages.STAGES["pre-commit"])
    assert argv[:1] == ["tests/unit"]
    assert argv[argv.index("-m") + 1] == "not slow"
    assert argv[argv.index("-n") + 1] == "auto"
    assert argv[argv.index("--dist") + 1] == "loadfile"
    assert "-m" not in stages.pytest_argv(stages.STAGES["pre-push"])


def test_a_record_round_trips_and_is_keyed_by_tree(tmp_path: Path) -> None:
    stages.write_record(
        tmp_path, stages.Record(tree=TREE_A, stage="post-commit", passed=True, summary="3 passed")
    )
    assert stages.read_record(tmp_path, TREE_A) == stages.Record(
        TREE_A, "post-commit", True, "3 passed"
    )
    assert stages.read_record(tmp_path, TREE_B) is None


@pytest.mark.parametrize(
    "body",
    [
        "",
        "{",
        "[]",
        '{"tree": "x"}',
        json.dumps({"tree": TREE_B, "stage": "s", "passed": "yes", "summary": ""}),
    ],
)
def test_an_unreadable_or_mismatched_record_counts_as_absent_never_as_a_pass(
    tmp_path: Path, body: str
) -> None:
    (tmp_path / f"{TREE_A}.json").write_text(body)
    assert stages.read_record(tmp_path, TREE_A) is None


def test_verify_accepts_a_passing_record_without_rerunning(tmp_path: Path) -> None:
    stages.write_record(tmp_path, stages.Record(TREE_A, "post-commit", True, "ok"))
    calls: list[str] = []
    assert stages.verify(tmp_path, TREE_A, rerun=lambda: calls.append("ran") or True) is True
    assert calls == []


def test_verify_refuses_a_failing_record_without_rerunning(tmp_path: Path) -> None:
    stages.write_record(tmp_path, stages.Record(TREE_A, "post-commit", False, "1 failed"))
    calls: list[str] = []
    assert stages.verify(tmp_path, TREE_A, rerun=lambda: calls.append("ran") or True) is False
    assert calls == []


@pytest.mark.parametrize("outcome", [True, False])
def test_verify_runs_the_stage_itself_when_no_record_exists(tmp_path: Path, outcome: bool) -> None:
    calls: list[str] = []

    def rerun() -> bool:
        calls.append("ran")
        return outcome

    assert stages.verify(tmp_path, TREE_A, rerun=rerun) is outcome
    assert calls == ["ran"]


def test_prune_keeps_only_records_for_live_trees_and_caps_the_rest(tmp_path: Path) -> None:
    for tree in (TREE_A, TREE_B, TREE_C):
        stages.write_record(tmp_path, stages.Record(tree, "post-commit", True, "ok"))
    (tmp_path / "stray.txt").write_text("not a record")
    removed = stages.prune(tmp_path, keep={TREE_B})
    assert removed == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"{TREE_B}.json", "stray.txt"]


def test_prune_on_a_missing_store_is_a_no_op(tmp_path: Path) -> None:
    assert stages.prune(tmp_path / "absent", keep=set()) == 0


def _pointer(root: Path, rel: str, body: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(body)


def test_export_links_dvc_data_only_where_the_pointer_matches_the_commit(tmp_path: Path) -> None:
    live, export = tmp_path / "live", tmp_path / "export"
    for root in (live, export):
        _pointer(root, "results/same.jsonl.dvc", "md5: 111\n")
        _pointer(root, "results/absent.jsonl.dvc", "md5: 333\n")
    _pointer(live, "results/drifted.jsonl.dvc", "md5: 222-live\n")
    _pointer(export, "results/drifted.jsonl.dvc", "md5: 222-commit\n")
    (live / "results" / "same.jsonl").write_text("payload")
    (live / "results" / "drifted.jsonl").write_text("other payload")

    linked = stages.link_dvc_data(live, export)

    assert linked == ["results/same.jsonl"]
    assert (export / "results" / "same.jsonl").read_text() == "payload"
    assert (export / "results" / "same.jsonl").is_symlink()
    assert not (export / "results" / "drifted.jsonl").exists(), (
        "data for a different pointer must not be linked"
    )
    assert not (export / "results" / "absent.jsonl").exists()


# --- the commit stage is scoped to the folders a commit touches -------------
#
# tests/unit mirrors src/entropic_substrate, so a staged path names the unit
# folder that covers it. Everything the scope leaves out still runs, in full,
# at pre-push.


def _scope(*changed: str) -> tuple[str, ...]:
    return stages.unit_scope(changed, root=repo_paths.REPO_ROOT)


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ("src/entropic_substrate/core/sentence/x.py", ("tests/unit/core/sentence",)),
        ("src/entropic_substrate/ladder/run/worker/x.py", ("tests/unit/ladder/run",)),
        ("tests/unit/ladder/capture/reader/test_x.py", ("tests/unit/ladder/capture",)),
        # a module directly under a top package covers that whole package
        ("src/entropic_substrate/kernel/unlisted.py", ("tests/unit/kernel",)),
        ("tests/unit/kernel/test_x.py", ("tests/unit/kernel",)),
    ],
)
def test_a_mirrored_path_scopes_to_its_unit_folder(changed: str, expected: tuple[str, ...]) -> None:
    assert _scope(changed) == expected


@pytest.mark.parametrize(
    "changed",
    [
        "src/entropic_substrate/__init__.py",
        "tests/conftest.py",
        "tests/support/repo_paths.py",
        "tests/fixtures/anything.json",
        "pyproject.toml",
        "uv.lock",
        "some/path/nobody/classified.py",
    ],
)
def test_a_shared_or_unclassified_path_widens_to_the_whole_unit_folder(changed: str) -> None:
    assert _scope("src/entropic_substrate/core/sentence/x.py", changed) == stages.FULL_UNIT


@pytest.mark.parametrize(
    "changed",
    ["docs/architecture.md", "README.md", "scripts/x.py", "tests/repo/test_x.py", "justfile"],
)
def test_a_path_named_as_deferred_adds_nothing_to_the_commit_stage(changed: str) -> None:
    assert _scope(changed) == ()
    assert _scope(changed, "src/entropic_substrate/core/geometry/x.py") == (
        "tests/unit/core/geometry",
    )


def test_a_package_with_no_mirror_folder_widens_rather_than_running_nothing() -> None:
    assert _scope("src/entropic_substrate/core/brand_new/x.py") == ("tests/unit/core",)
    assert _scope("src/entropic_substrate/brand_new/sub/x.py") == stages.FULL_UNIT


def test_scopes_are_sorted_and_never_nested() -> None:
    assert _scope(
        "src/entropic_substrate/kernel/runtime/x.py",
        "src/entropic_substrate/kernel/unlisted.py",
        "src/entropic_substrate/core/latent/x.py",
    ) == ("tests/unit/core/latent", "tests/unit/kernel")


def test_every_deferred_folder_is_one_a_later_stage_runs_or_holds_no_tests() -> None:
    later = {path for name in ("post-commit", "pre-push") for path in stages.STAGES[name].paths}
    unowned = [
        prefix
        for prefix in stages.DEFERRED_PREFIXES
        if prefix.startswith("tests/")
        and prefix.rstrip("/") not in later
        and prefix.rstrip("/").removeprefix("tests/") not in stages.FULL_TIER_ONLY
    ]
    assert unowned == []


def test_the_scoped_stage_keeps_the_fast_marker_and_parallel_flags() -> None:
    stage = stages.scoped_commit_stage(("tests/unit/core/latent",))
    assert stage == stages.Stage(("tests/unit/core/latent",), "not slow")
    assert stages.scoped_commit_stage(()) is None


# --- review round 1 (PR 439) ------------------------------------------------


def _g(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    done = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, env=env
    )
    return done.stdout.strip()


def _tmp_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _g(repo, "init", "-q", "-b", "main")
    _g(repo, "config", "user.email", "t@example.invalid")
    _g(repo, "config", "user.name", "t")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-q", "-m", "base")
    return repo


def _branch(repo: Path, name: str, onto: str) -> str:
    _g(repo, "checkout", "-q", "-b", name, onto)
    (repo / f"{name}.txt").write_text(name, encoding="utf-8")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-q", "-m", name)
    return _g(repo, "rev-parse", "HEAD")


def test_staged_paths_come_from_the_index_git_hands_the_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # `git commit -a` and `git commit --only` give the hook a TEMPORARY index
    # through GIT_INDEX_FILE; the ordinary index shows nothing staged.
    repo = _tmp_repo(tmp_path)
    (repo / "a.txt").write_text("changed\n", encoding="utf-8")
    alt = tmp_path / "alt-index"
    shutil.copy(repo / ".git" / "index", alt)
    _g(repo, "add", "a.txt", env={**os.environ, "GIT_INDEX_FILE": str(alt)})
    assert _g(repo, "diff", "--cached", "--name-only") == ""  # control: default index is clean
    monkeypatch.setenv("GIT_INDEX_FILE", str(alt))
    assert stages._staged(repo) == ["a.txt"]


def test_pushed_commits_are_read_from_the_hook_input_not_from_head(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    one = _branch(repo, "one", "main")
    other = _branch(repo, "other", "main")
    zero = "0" * 40
    lines = [f"refs/heads/one {one} refs/heads/one {zero}", f"(delete) {zero} refs/heads/x {one}"]
    assert _g(repo, "rev-parse", "HEAD") == other
    _g(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert stages.pushed_commits(repo, stdin_lines=lines, to_ref=None) == [one]
    assert stages.pushed_commits(repo, stdin_lines=[], to_ref=one) == [one]
    assert stages.pushed_commits(repo, stdin_lines=[], to_ref=None) == [other]


def test_a_stack_push_also_names_every_unpushed_branch_on_the_same_line(tmp_path: Path) -> None:
    # The hook runner hands over ONE ref; `gt submit --stack` pushes the line.
    repo = _tmp_repo(tmp_path)
    bottom = _branch(repo, "bottom", "main")
    top = _branch(repo, "top", "bottom")
    _branch(repo, "sibling", "main")
    _g(repo, "update-ref", "refs/remotes/origin/main", "main")
    assert stages.pushed_commits(repo, stdin_lines=[], to_ref=bottom) == [bottom, top]
    _g(repo, "update-ref", "refs/remotes/origin/top", top)  # the whole line is published
    assert stages.pushed_commits(repo, stdin_lines=[], to_ref=bottom) == []


def test_the_push_gate_refuses_when_any_pushed_tree_has_a_failed_record(tmp_path: Path) -> None:
    store = tmp_path / "store"
    stages.write_record(store, stages.Record("a" * 40, "post-commit", True, "ok"))
    stages.write_record(store, stages.Record("b" * 40, "post-commit", False, "1 failed"))
    reran: list[str] = []

    def rerun(tree: str) -> bool:
        reran.append(tree)
        return True

    assert stages.verify_all(store, ["a" * 40, "b" * 40], rerun=rerun) == ["b" * 40]
    assert stages.verify_all(store, ["a" * 40, "c" * 40], rerun=rerun) == []
    assert reran == ["c" * 40]


def test_an_export_records_the_tree_of_the_commit_it_was_given(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    one = _branch(repo, "one", "main")
    _branch(repo, "other", "main")
    seen: list[Path] = []

    def fake(
        stage: stages.Stage, *, cwd: Path, sources: tuple[Path, ...], interpreter: Path
    ) -> tuple[bool, str]:
        seen.append(cwd)
        assert (cwd / "one.txt").is_file() and not (cwd / "other.txt").exists()
        return True, "ok"

    record = stages.run_in_export(repo, "post-commit", commit=one, run=fake)
    assert record.tree == _g(repo, "rev-parse", f"{one}^{{tree}}")
    assert seen and not seen[0].exists()  # the export is gone afterwards


# --- found by the first real push through the new gate (2026-11-21) ---------
#
# The push listed four branches; the gate exported the BOTTOM one, a commit
# already on the remote whose layout predates tests/unit, and pytest found
# nothing to run. Two rules follow.


def test_a_commit_the_remote_already_has_is_not_verified_again(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    bottom = _branch(repo, "bottom", "main")
    top = _branch(repo, "top", "bottom")
    _g(repo, "update-ref", "refs/remotes/origin/main", "main")
    _g(repo, "update-ref", "refs/remotes/origin/bottom", bottom)
    zero = "0" * 40
    lines = [
        f"refs/heads/bottom {bottom} refs/heads/bottom {bottom}",
        f"refs/heads/top {top} refs/heads/top {zero}",
    ]
    assert stages.pushed_commits(repo, stdin_lines=lines, to_ref=None) == [top]
    assert stages.pushed_commits(repo, stdin_lines=[], to_ref=bottom) == [top]
    _g(repo, "update-ref", "refs/remotes/origin/top", top)
    assert stages.pushed_commits(repo, stdin_lines=lines, to_ref=None) == []


def test_a_commit_older_than_the_stage_table_is_named_not_judged_by_it(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    before = _g(repo, "rev-parse", "HEAD")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "suite_stages.py").write_text("# table\n", encoding="utf-8")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-q", "-m", "table arrives")
    after = _g(repo, "rev-parse", "HEAD")
    assert stages.split_by_gate(repo, [before, after]) == ([after], [before])


def test_a_non_ascii_staged_path_is_read_unquoted(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    (repo / "é.txt").write_text("x\n", encoding="utf-8")
    _g(repo, "add", "-A")
    assert stages._staged(repo) == ["é.txt"]


# --- review round 3 (PR 439) ------------------------------------------------


def test_a_suite_lock_refusal_is_not_recorded_as_a_failed_tree(tmp_path: Path) -> None:
    # Another session holding the host suite lock makes pytest exit 75 before
    # collection. That says nothing about the tree; a failed record would
    # refuse it at every later push, reword included.
    repo = _tmp_repo(tmp_path)
    tree = _g(repo, "rev-parse", "HEAD^{tree}")

    def locked(
        stage: stages.Stage, *, cwd: Path, sources: tuple[Path, ...], interpreter: Path
    ) -> tuple[bool | None, str]:
        return None, "suite lock held"

    record = stages.run_in_export(repo, "post-commit", run=locked)
    assert record.passed is False
    assert stages.read_record(stages._store(repo), tree) is None


def test_the_lock_exit_code_maps_to_not_judged_and_any_other_failure_to_failed() -> None:
    assert stages.outcome(0) is True
    assert stages.outcome(1) is False
    assert stages.outcome(stages.EX_TEMPFAIL) is None
    assert stages.EX_TEMPFAIL == 75


def test_a_staged_path_keeps_its_leading_whitespace(tmp_path: Path) -> None:
    repo = _tmp_repo(tmp_path)
    (repo / " odd.txt").write_text("x\n", encoding="utf-8")
    _g(repo, "add", "-A")
    assert stages._staged(repo) == [" odd.txt"]


# --- the commit stage runs the identity door whenever a reader input changes -
#
# MEASURED 2026-12-03 (review round 2, real hook entry at 597d4f86): one byte of
# the checkpoint-only member ladder/run/runner.py, staged, ran
# tests/unit/ladder/run only and exited 0 while the door test was red on that tree.
# unit_scope followed the folder mirror, and the door test lives in a folder no
# member path mirrors. The tripwire is the COMMIT hook, so a reader identity input
# now adds the door test's folder. The member set is derived from the manifests of
# the tree the stage runs on, never written a second time here.

_DOOR = stages.identity_door_folder()
_SIX_IDENTITY_MODULES = (
    "src/entropic_substrate/composition/reader_members.py",
    "src/entropic_substrate/core/reader_members.py",
    "src/entropic_substrate/kernel/reader_members.py",
    "src/entropic_substrate/ladder/reader_members.py",
    "src/entropic_substrate/kernel/identity/reader_manifest.py",
    "src/entropic_substrate/composition/reader_root.py",
)


def _live_members() -> tuple[str, ...]:
    """The member files by the manifests' own API, independently of the scope rule."""
    from entropic_substrate.composition.reader_root import MANIFESTS

    return tuple(
        (manifest.directory / row.path).relative_to(repo_paths.REPO_ROOT).as_posix()
        for manifest in MANIFESTS
        for row in manifest.members
    )


def _selects_door(*changed: str) -> bool:
    return any(_DOOR == folder or _DOOR.startswith(folder + "/") for folder in _scope(*changed))


_IDENTITY_INPUTS = stages.reader_identity_inputs(root=repo_paths.REPO_ROOT)


def test_the_door_folder_holds_the_door_test() -> None:
    door = repo_paths.REPO_ROOT / _DOOR / "test_identity_epoch.py"
    # Composed, so that this file does not contain the text it looks for.
    pin = "def test_the_manifest_digest" + "_is_pinned"
    assert pin in door.read_text(encoding="utf-8")
    # Two values that are NOT read from suite_stages: the folder spelled out, and the folder of
    # the one test file that defines the pin. Pointing the derivation at any other existing
    # folder would keep every per-input tooth below green, because they compare against _DOOR.
    holders = sorted(
        path.parent.relative_to(repo_paths.REPO_ROOT).as_posix()
        for path in repo_paths.python_files(repo_paths.tests_roots())
        if path.name.startswith("test_") and pin in path.read_text(encoding="utf-8")
    )
    assert holders == ["tests/identity"]
    assert _DOOR == "tests/identity"
    # One name, derived, and refused when the table cannot give exactly one: never a pick, and
    # never at import (this module imported suite_stages with the live table).
    declares = member_table.Member("a", "a/src", ("a",), "a/tests", ("unit", "identity"))
    also = member_table.Member("b", "b/src", ("b",), "b/tests", ("unit", "identity"))
    none = member_table.Member("c", "c/src", ("c",), "c/tests", ("unit",))
    assert stages.identity_door_folder(members=(none, declares)) == "a/tests/identity"
    with pytest.raises(ValueError, match="no member declares the identity tier"):
        stages.identity_door_folder(members=(none,))
    with pytest.raises(ValueError, match="more than one member declares the identity tier"):
        stages.identity_door_folder(members=(declares, also))


def test_the_identity_inputs_are_the_live_members_plus_the_six_identity_modules() -> None:
    members = _live_members()
    assert len(members) > 50
    assert set(_IDENTITY_INPUTS) == {*members, *_SIX_IDENTITY_MODULES}
    assert list(_IDENTITY_INPUTS) == sorted(_IDENTITY_INPUTS)


@pytest.mark.parametrize("changed", _IDENTITY_INPUTS)
def test_a_reader_identity_input_alone_selects_the_door_test_folder(changed: str) -> None:
    assert _selects_door(changed), (
        f"{changed} is a reader identity input; its commit-stage scope {_scope(changed)} "
        f"must reach {_DOOR}"
    )


def test_a_member_in_a_far_folder_adds_the_door_folder_to_its_own() -> None:
    assert _scope("src/entropic_substrate/kernel/artifacts.py") == (
        _DOOR,
        "tests/unit/kernel",
    )
    # An edit inside the door folder selects the door and does not widen: the folder is a
    # deferred tier folder, so without this rule it would select nothing.
    assert _scope(f"{_DOOR}/test_identity_epoch.py") == (_DOOR,)
    assert _scope(f"{_DOOR}/test_identity_epoch.py", "docs/architecture.md") == (_DOOR,)
    assert _scope(
        f"{_DOOR}/test_identity_epoch.py", "src/entropic_substrate/core/geometry/x.py"
    ) == (_DOOR, "tests/unit/core/geometry")


@pytest.mark.parametrize(
    "changed",
    [
        # a recorded exclusion: its guard is the import review, not the door
        "src/entropic_substrate/ladder/run/worker_log_events.py",
        "src/entropic_substrate/kernel/runtime/logging.py",
        # a non-member that is not even an exclusion
        "src/entropic_substrate/core/geometry/x.py",
    ],
)
def test_a_module_that_is_not_a_reader_identity_input_does_not_select_the_door(
    changed: str,
) -> None:
    assert changed not in _IDENTITY_INPUTS
    assert not _selects_door(changed)


# MEASURED 2026-12-03 (review round 3, real hook entry at a61cf37b): staging one byte of the
# member kernel/lifecycle.py PLUS an edit of scripts/suite_stages.py that disabled the
# identity rule selected no door folder and exited 0 on a tree whose pin was stale, because
# the hook executes the edited script and scripts/ is a deferred root. A selector that runs
# itself cannot fully guard itself (an edit that drops BOTH rules still passes); pre-push and
# this file's own tests are the backstop. What this rule closes is the accidental regression:
# an edit to the gate script now selects the door folder through a check that does not read
# the identity set, so disabling the identity rule alone no longer hides a stale pin.
_GATE_SCRIPTS = ("scripts/suite_stages.py", "scripts/member_table.py")


@pytest.mark.parametrize("changed", _GATE_SCRIPTS)
def test_an_edit_of_the_gate_script_selects_the_door_test_folder(changed: str) -> None:
    assert _selects_door(changed), (
        f"{changed} decides which tests the commit stage runs; its commit-stage scope "
        f"{_scope(changed)} must reach {_DOOR}"
    )


def test_the_gate_script_rule_names_exactly_the_two_scripts_that_pick_the_scope() -> None:
    assert stages.IDENTITY_GATE_SCRIPTS == _GATE_SCRIPTS


def test_a_deferred_path_still_selects_nothing() -> None:
    assert _scope("scripts/x.py") == ()
    assert _scope("docs/architecture.md") == ()


def test_the_unmirrored_widening_is_unchanged() -> None:
    assert _scope("src/entropic_substrate/brand_new/sub/x.py") == stages.FULL_UNIT
    # A set with no identity path that widens is still exactly the whole unit tier.
    assert _scope("uv.lock") == stages.FULL_UNIT
    assert _scope("scripts/x.py", "uv.lock") == stages.FULL_UNIT
    # MEASURED 2026-12-03 (design gate of the identity-tier slice, in-memory simulation): once
    # the door folder sat outside tests/unit, unit_scope returned the widened unit tier early,
    # so a reader identity input or a gate script that came with any widening path selected no
    # door folder, in either order. The landing commit of the move itself stages both gate
    # scripts and .secrets.baseline, which widens. The identity rule survives widening.
    for paths in (
        ("src/entropic_substrate/kernel/artifacts.py", "pyproject.toml"),
        ("pyproject.toml", "src/entropic_substrate/kernel/artifacts.py"),
        ("scripts/member_table.py", "uv.lock"),
        ("uv.lock", "scripts/suite_stages.py"),
        ("scripts/suite_stages.py", "scripts/member_table.py", ".secrets.baseline"),
    ):
        scope = _scope(*paths)
        # The documented order, not a sort: the door folder first, then the unit tier of every
        # member in member order. A sort only agrees with it while there is one member.
        assert scope == (_DOOR, *stages.FULL_UNIT), paths


def _manifest_tree(root: Path, *, members: tuple[str, ...], exclusions: tuple[str, ...]) -> None:
    layer = root / "src" / "entropic_substrate" / "kernel"
    layer.mkdir(parents=True)
    rows = "".join(f'        MemberRow("{path}", BOTH_FAMILIES),\n' for path in members)
    gone = "".join(
        f'        ExclusionRow("{path}", "logging", "why", names=()),\n' for path in exclusions
    )
    (layer / "reader_members.py").write_text(
        "from pathlib import Path\n"
        "MANIFEST = LayerManifest(\n"
        '    layer="kernel",\n'
        "    directory=Path(__file__).parent,\n"
        f"    members=(\n{rows}    ),\n"
        f"    exclusions=(\n{gone}    ),\n"
        ")\n",
        encoding="utf-8",
    )
    (root / "tests" / "unit" / "kernel").mkdir(parents=True)
    (root / _DOOR).mkdir(parents=True, exist_ok=True)


def test_members_are_read_as_data_and_exclusions_do_not_count(tmp_path: Path) -> None:
    _manifest_tree(tmp_path, members=("a.py", "sub/b.py"), exclusions=("runtime/c.py",))
    assert set(stages.reader_identity_inputs(root=tmp_path)) == {
        "src/entropic_substrate/kernel/reader_members.py",
        "src/entropic_substrate/kernel/a.py",
        "src/entropic_substrate/kernel/sub/b.py",
    }
    on_member = stages.unit_scope(["src/entropic_substrate/kernel/sub/b.py"], root=tmp_path)
    assert _DOOR in on_member
    on_exclusion = stages.unit_scope(["src/entropic_substrate/kernel/runtime/c.py"], root=tmp_path)
    assert _DOOR not in on_exclusion


def test_a_tree_with_no_manifest_adds_nothing_and_raises_nothing(tmp_path: Path) -> None:
    (tmp_path / "tests" / "unit" / "kernel").mkdir(parents=True)
    assert stages.reader_identity_inputs(root=tmp_path) == ()
    assert stages.unit_scope(["src/entropic_substrate/kernel/artifacts.py"], root=tmp_path) == (
        "tests/unit/kernel",
    )


def test_a_manifest_that_declares_no_members_fails_loudly(tmp_path: Path) -> None:
    layer = tmp_path / "src" / "entropic_substrate" / "kernel"
    layer.mkdir(parents=True)
    (layer / "reader_members.py").write_text("MANIFEST = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"reader_members\.py"):
        stages.reader_identity_inputs(root=tmp_path)


# --- the door's own imports select the door folder -------------------------
#
# MEASURED at the parent (FOR-1819): a staged edit of core/observation/byte_codec.py mirrored to
# tests/unit/core/observation, which then held the door file, so the frozen codec digests ran at
# commit. Once the door moved to tests/identity, that mirror no longer reached the pins, and the
# commit stage went green on a one-byte flip of schema_version. The door's direct first-party
# imports are read from the door's own test files, so every codec it pins selects the door.

_DOOR_SOURCES = stages.door_import_sources(root=repo_paths.REPO_ROOT)


def test_the_door_imports_include_the_two_codecs_whose_digests_it_pins() -> None:
    assert "src/entropic_substrate/core/observation/byte_codec.py" in _DOOR_SOURCES
    assert "src/entropic_substrate/core/observation/permuted_byte_codec.py" in _DOOR_SOURCES


@pytest.mark.parametrize("changed", _DOOR_SOURCES)
def test_a_one_byte_edit_of_a_door_import_selects_the_door_test_folder(changed: str) -> None:
    assert _selects_door(changed), (
        f"{changed} is imported by the door test; its commit-stage scope {_scope(changed)} "
        f"must reach {_DOOR}"
    )


def test_a_door_import_keeps_its_mirror_folder_beside_the_door(tmp_path: Path) -> None:
    source = "src/entropic_substrate/core/observation/byte_codec.py"
    (tmp_path / source).parent.mkdir(parents=True)
    (tmp_path / source).write_text("x = 1\n", encoding="utf-8")
    door = tmp_path / "tests" / "identity"
    door.mkdir(parents=True)
    (door / "test_pin.py").write_text(
        "from entropic_substrate.core.observation.byte_codec import ByteObservationCodec\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "unit" / "core" / "observation").mkdir(parents=True)
    assert stages.door_import_sources(root=tmp_path) == (source,)
    assert stages.unit_scope([source], root=tmp_path) == (
        "tests/identity",
        "tests/unit/core/observation",
    )


def test_a_door_import_written_as_from_package_import_module_resolves_to_the_module(
    tmp_path: Path,
) -> None:
    # ``from package import module`` names the module in the alias, not in the dotted prefix.
    source = "src/entropic_substrate/core/observation/byte_codec.py"
    (tmp_path / source).parent.mkdir(parents=True)
    (tmp_path / source).write_text("x = 1\n", encoding="utf-8")
    door = tmp_path / "tests" / "identity"
    door.mkdir(parents=True)
    (door / "test_pin.py").write_text(
        "from entropic_substrate.core.observation import byte_codec\n", encoding="utf-8"
    )
    assert stages.door_import_sources(root=tmp_path) == (source,)


def test_the_door_imports_are_read_from_every_python_file_under_the_door_folder(
    tmp_path: Path,
) -> None:
    # A conftest or a nested test file pins what it imports just as a top-level test does.
    shared = "src/entropic_substrate/core/observation/contracts.py"
    nested = "src/entropic_substrate/core/observation/byte_codec.py"
    for source in (shared, nested):
        (tmp_path / source).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / source).write_text("x = 1\n", encoding="utf-8")
    door = tmp_path / "tests" / "identity"
    (door / "deeper").mkdir(parents=True)
    (door / "conftest.py").write_text(
        "import entropic_substrate.core.observation.contracts\n", encoding="utf-8"
    )
    (door / "deeper" / "test_nested.py").write_text(
        "from entropic_substrate.core.observation.byte_codec import x\n", encoding="utf-8"
    )
    assert stages.door_import_sources(root=tmp_path) == (nested, shared)


def test_an_identity_input_selects_no_door_folder_in_a_tree_that_has_none(
    tmp_path: Path,
) -> None:
    # An exported commit older than the door has manifests but no door folder; naming a folder
    # that is not there would make pytest fail on the path instead of running the mirror.
    _manifest_tree(tmp_path, members=("a.py",), exclusions=())
    member = "src/entropic_substrate/kernel/a.py"
    assert _DOOR in stages.unit_scope([member], root=tmp_path)
    (tmp_path / _DOOR).rmdir()
    assert stages.unit_scope([member], root=tmp_path) == ("tests/unit/kernel",)


def test_a_table_without_exactly_one_identity_tier_stops_the_commit_scope() -> None:
    residue = member_table.MEMBERS[0]
    none_declared = replace(residue, kinds=tuple(k for k in residue.kinds if k != "identity"))
    with pytest.raises(ValueError, match="no member declares the identity tier"):
        stages.unit_scope(["uv.lock"], root=repo_paths.REPO_ROOT, members=(none_declared,))
    second = replace(
        residue,
        name="second",
        source_root="packages/second/src",
        import_roots=("second_package",),
        tests_root="packages/second/tests",
    )
    with pytest.raises(ValueError, match="more than one member declares the identity tier"):
        stages.unit_scope(["uv.lock"], root=repo_paths.REPO_ROOT, members=(residue, second))


def test_no_script_names_the_identity_folder_by_a_literal() -> None:
    # The folder is derived from the member table in one function. A second spelling in a
    # script would keep working after the tier moved and select a folder that is gone.
    scripts = sorted((repo_paths.REPO_ROOT / "scripts").glob("*.py"))
    assert len(scripts) > 10, "the glob found too few scripts to mean anything"
    naming = [
        script.name
        for script in scripts
        if "/".join(("tests", "identity")) in script.read_text(encoding="utf-8")
    ]
    assert naming == []


def test_a_staged_deletion_of_a_file_the_door_imports_still_selects_the_door(
    tmp_path: Path,
) -> None:
    # The commit stage reads the working tree, where a staged deletion is already gone. A
    # selection that asked "does the imported file exist" dropped the very path being deleted.
    # MEASURED 2026-12-04 (CodeRabbit on pull request 484): deleting core/observation/
    # byte_codec.py selected its mirror folder and not the door, whose test imports it.
    source = "src/entropic_substrate/core/observation/byte_codec.py"
    door = tmp_path / "tests" / "identity"
    door.mkdir(parents=True)
    (door / "test_pin.py").write_text(
        "from entropic_substrate.core.observation.byte_codec import ByteObservationCodec\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "unit" / "core" / "observation").mkdir(parents=True)
    assert not (tmp_path / source).exists()
    assert stages.door_import_sources(root=tmp_path) == ()
    assert source in stages.door_import_candidates(root=tmp_path)
    assert stages.unit_scope([source], root=tmp_path) == (
        "tests/identity",
        "tests/unit/core/observation",
    )
