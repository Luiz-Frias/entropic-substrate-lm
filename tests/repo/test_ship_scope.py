"""Teeth for ``scripts/ship_scope.py``: slim ``just ship-it`` must refuse a
change that touches the live stack and point at ``just ship-it-full``.

The slim recipe no longer runs the container gate. The hazard is the one
house rule 1 records: dependency commit 81bd4dd turned the live MLflow gate
red under a green CI because nothing ran it. "Run the full gate when infra
changes" only holds if a machine decides what counts as infra.
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

import member_table
import pytest
import ship_scope


@pytest.mark.parametrize(
    "path",
    [
        "compose.yaml",
        "Containerfile",
        "Containerfile.caddy",
        "Caddyfile",
        ".dockerignore",
        ".containerignore",
        "pyproject.toml",
        "uv.lock",
        "scripts/run_container_test.sh",
        "scripts/derive_compose_project.sh",
        "src/entropic_substrate/ladder/capture/adapters/mlflow.py",
        "src/entropic_substrate/ladder/capture/reader/sinks.py",
        "tests/live/test_mlflow_live.py",
        "src/entropic_substrate/kernel/runtime/logging.py",
        "src/entropic_substrate/ladder/run/worker_log_events.py",
        "src/entropic_substrate/ladder/run/worker/h_probe_log_events.py",
        "src/entropic_substrate/ladder/run/worker/h_probe_host_log.py",
        "scripts/logger_smoke.py",
        # 2026-11-30: the guard itself, so a change to it never ships under the rule it
        # just narrowed
        "scripts/ship_scope.py",
    ],
)
def test_live_stack_paths_require_the_full_gate(path: str) -> None:
    assert ship_scope.requires_full([path]) == [path]


@pytest.mark.parametrize(
    "path",
    [
        "src/entropic_substrate/core/sentence/model.py",
        "tests/unit/core/sentence/test_sentence_model.py",
        "docs/architecture.md",
        "justfile",
        "scripts/suite_stages.py",
        "src/entropic_substrate/ladder/capture/reader/telemetry.py",
        "notes/compose.yaml.md",
    ],
)
def test_other_paths_do_not(path: str) -> None:
    assert ship_scope.requires_full([path]) == []


def test_one_infra_file_among_many_is_enough_and_is_named() -> None:
    changed = [
        "docs/a.md",
        "uv.lock",
        "src/entropic_substrate/core/sentence/model.py",
        "compose.yaml",
    ]
    assert ship_scope.requires_full(changed) == ["compose.yaml", "uv.lock"]


def test_an_empty_change_set_is_refused_not_passed() -> None:
    assert ship_scope.decide([]) == (2, "no changed files against the base: nothing examined")


def test_decide_names_the_files_and_the_recipe_to_run() -> None:
    code, message = ship_scope.decide(["uv.lock", "docs/a.md"])
    assert code == ship_scope.EXIT_NEEDS_FULL
    assert "uv.lock" in message
    assert "just ship-it-full" in message
    assert ship_scope.decide(["docs/a.md"])[0] == 0


# "Every pattern matches a tracked path" lives in tests/repo/test_scope_patterns.py
# since 2026-11-27, per pattern TEMPLATE across members: the expanded list would
# fail the day a second member exists that does not hold every guarded file.


# --- review round 1 (PR 439): the gate's own entry point, and renames -------


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return done.stdout.strip()


GATE_JUSTFILE = (
    "container-test:\n    bash gate.sh\n\nlogger-smoke-image:\n    podman run image smoke.py\n"
)


def _repo(tmp_path: Path, justfile: str = GATE_JUSTFILE) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "justfile").write_text(justfile + "\nother:\n    echo hi\n", encoding="utf-8")
    (repo / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    (repo / "notes.md").write_text("n\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "work")
    return repo


def _commit(repo: Path) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")


def test_a_change_to_the_container_test_recipe_requires_the_full_gate(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = (repo / "justfile").read_text(encoding="utf-8")
    (repo / "justfile").write_text(text.replace("bash gate.sh", "true"), encoding="utf-8")
    _commit(repo)
    code, message = ship_scope.decide(ship_scope.changed_files(repo, "main"))
    assert code == ship_scope.EXIT_NEEDS_FULL
    assert "container-test" in message


def test_a_change_to_the_logger_smoke_image_recipe_requires_the_full_gate(
    tmp_path: Path,
) -> None:
    """Carried finding 1 of slice 1a: the second gate recipe was not watched."""
    repo = _repo(tmp_path)
    text = (repo / "justfile").read_text(encoding="utf-8")
    (repo / "justfile").write_text(text.replace("podman run image", "podman run"), encoding="utf-8")
    _commit(repo)
    changed = ship_scope.changed_files(repo, "main")
    assert changed.count("justfile (logger-smoke-image recipe)") == 1
    assert "justfile (container-test recipe)" not in changed
    code, message = ship_scope.decide(changed)
    assert code == ship_scope.EXIT_NEEDS_FULL
    assert "logger-smoke-image" in message


def test_each_watched_recipe_is_reported_under_its_own_label(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = (repo / "justfile").read_text(encoding="utf-8")
    edited = text.replace("bash gate.sh", "true").replace("smoke.py", "smoke.py --all")
    (repo / "justfile").write_text(edited, encoding="utf-8")
    _commit(repo)
    changed = ship_scope.changed_files(repo, "main")
    assert [label for label in changed if label.startswith("justfile (")] == [
        "justfile (container-test recipe)",
        "justfile (logger-smoke-image recipe)",
    ]


def test_a_change_to_another_recipe_in_the_justfile_stays_slim(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    text = (repo / "justfile").read_text(encoding="utf-8")
    (repo / "justfile").write_text(text.replace("echo hi", "echo bye"), encoding="utf-8")
    _commit(repo)
    code, _ = ship_scope.decide(ship_scope.changed_files(repo, "main"))
    assert code == 0


def test_renaming_a_live_stack_file_away_is_still_seen(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "notes").mkdir()
    _git(repo, "mv", "compose.yaml", "notes/compose.yaml.md")
    _commit(repo)
    changed = ship_scope.changed_files(repo, "main")
    assert "compose.yaml" in changed
    assert ship_scope.decide(changed)[0] == ship_scope.EXIT_NEEDS_FULL


def test_the_recipe_reader_takes_the_header_and_indented_body_only() -> None:
    text = "a:\n    one\n\n# note\ncontainer-test dep: x\n    two\n    three\n\nb:\n    four\n"
    assert ship_scope.recipe_text(text, "container-test") == (
        "container-test dep: x\n    two\n    three"
    )
    assert ship_scope.recipe_text(text, "missing") == ""


def test_the_guarded_recipe_exists_in_this_repository() -> None:
    import repo_paths

    text = (repo_paths.REPO_ROOT / "justfile").read_text(encoding="utf-8")
    assert "run_container_test.sh" in ship_scope.recipe_text(text, "container-test")
    assert "logger_smoke.py" in ship_scope.recipe_text(text, "logger-smoke-image")


def test_the_watched_recipes_are_exactly_the_two_live_gates() -> None:
    assert ship_scope.GATE_RECIPES == ("container-test", "logger-smoke-image")


def test_every_member_row_project_file_requires_the_full_gate() -> None:
    """A member's dependency change takes the full gate, proven for every row of the table."""
    projects = {
        PurePosixPath(member_table.member_dir(member)).joinpath("pyproject.toml").as_posix()
        for member in member_table.MEMBERS
    }
    assert "pyproject.toml" in projects
    assert len(projects) == len(member_table.MEMBERS), "two rows share one project file"
    for project in sorted(projects):
        assert ship_scope.requires_full([project]) == [project], project
    assert ship_scope.requires_full(["packages/entropic-kernel/README.md"]) == []


def test_a_non_ascii_live_path_is_matched_not_quoted_away(tmp_path: Path) -> None:
    # git quotes such a path ("tests/live/test_\303\251.py") unless asked for
    # NUL-separated output, and the quoted form matches no pattern.
    repo = _repo(tmp_path)
    (repo / "tests" / "live").mkdir(parents=True)
    (repo / "tests" / "live" / "test_é.py").write_text("x = 1\n", encoding="utf-8")
    _commit(repo)
    changed = ship_scope.changed_files(repo, "main")
    assert "tests/live/test_é.py" in changed
    assert ship_scope.decide(changed)[0] == ship_scope.EXIT_NEEDS_FULL


def test_a_changed_path_keeps_its_leading_whitespace(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / " odd.txt").write_text("x\n", encoding="utf-8")
    _commit(repo)
    assert " odd.txt" in ship_scope.changed_files(repo, "main")


# --- operator ruling 2026-11-30: measure a stack against the trunk it is stacked on ----
#
# The base was a hard-coded `origin/main`. A stack on `refactor/platform-topology` was
# then judged by every file the trunk itself had landed since `main`: MEASURED at
# c9547010 against origin/main 521 files and exit 3, against the trunk 5 files and exit 0.
# A guard changes only in the safe direction: any failure to resolve the trunk falls back
# to `origin/main`, the wider diff, never to a narrower one.


def _stacked(tmp_path: Path) -> Path:
    """`main`, a `trunk` that changed a live file, and `work` on the trunk changing prose."""
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", "trunk", "main")
    (repo / "compose.yaml").write_text("services: {a: {}}\n", encoding="utf-8")
    _commit(repo)
    _git(repo, "branch", "-q", "-f", "work", "trunk")
    _git(repo, "checkout", "-q", "work")
    (repo / "notes.md").write_text("changed\n", encoding="utf-8")
    _commit(repo)
    _git(repo, "update-ref", "refs/remotes/origin/main", "main")
    _git(repo, "update-ref", "refs/remotes/origin/trunk", "trunk")
    return repo


def _never(_repo: Path) -> str | None:
    raise AssertionError("an explicit --base must not consult the trunk resolver")


def test_with_no_base_the_stack_is_measured_against_its_trunk_on_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _stacked(tmp_path)
    monkeypatch.setattr(ship_scope, "stack_trunk", lambda _repo: "trunk")
    monkeypatch.chdir(repo)
    assert ship_scope.default_base(repo)[0] == "refs/remotes/origin/trunk"
    assert ship_scope.main([]) == 0


def test_an_explicit_base_still_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _stacked(tmp_path)
    monkeypatch.setattr(ship_scope, "stack_trunk", _never)
    monkeypatch.chdir(repo)
    assert ship_scope.main(["--base", "origin/main"]) == ship_scope.EXIT_NEEDS_FULL
    assert ship_scope.main(["--base", "origin/trunk"]) == 0


@pytest.mark.parametrize("trunk", [None, "gone"])  # unresolved; resolved, no remote ref
def test_a_trunk_that_cannot_be_resolved_falls_back_to_the_wider_diff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trunk: str | None
) -> None:
    repo = _stacked(tmp_path)
    monkeypatch.setattr(ship_scope, "stack_trunk", lambda _repo: trunk)
    monkeypatch.chdir(repo)
    assert ship_scope.default_base(repo)[0] == ship_scope.FALLBACK_BASE == "origin/main"
    assert ship_scope.main([]) == ship_scope.EXIT_NEEDS_FULL  # never the narrower exit 0


def _answer(code: int, out: str) -> ship_scope.Runner:
    def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr="")

    return run


def _raises(error: BaseException) -> ship_scope.Runner:
    def run(_argv: list[str]) -> subprocess.CompletedProcess[str]:
        raise error

    return run


def test_the_trunk_is_read_from_graphite_exactly_as_printed(tmp_path: Path) -> None:
    """MEASURED 2026-11-30 on this stack: `gt trunk` printed `refactor/platform-topology\\n`."""
    printed = _answer(0, "refactor/platform-topology\n")
    assert ship_scope.stack_trunk(tmp_path, run=printed) == "refactor/platform-topology"


@pytest.mark.parametrize(
    "run",
    [
        _answer(1, "main\n"),  # gt refused: outside a repository, an untracked branch
        _answer(0, ""),
        _answer(0, "main\nrefactor/platform-topology\n"),
        _answer(0, "two words\n"),
        _answer(0, "--all\n"),
        _raises(FileNotFoundError("gt")),
        _raises(subprocess.TimeoutExpired(["gt", "trunk"], 30)),
    ],
)
def test_any_resolver_failure_is_no_trunk(tmp_path: Path, run: ship_scope.Runner) -> None:
    assert ship_scope.stack_trunk(tmp_path, run=run) is None


def test_a_local_name_shadowing_the_remote_trunk_is_never_the_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CodeRabbit on pull request 471: `origin/<trunk>` as a short name resolves a local tag
    or branch of that name before the remote-tracking ref. Here the remote trunk is still at
    `main`, a local tag `origin/trunk` points past the live change, and the short name
    would narrow the diff to prose and skip the full gate."""
    repo = _stacked(tmp_path)
    _git(repo, "update-ref", "refs/remotes/origin/trunk", "main")
    _git(repo, "tag", "origin/trunk", "trunk")
    monkeypatch.setattr(ship_scope, "stack_trunk", lambda _repo: "trunk")
    monkeypatch.chdir(repo)
    assert ship_scope.default_base(repo)[0] == "refs/remotes/origin/trunk"
    assert ship_scope.main([]) == ship_scope.EXIT_NEEDS_FULL
