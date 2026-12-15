"""The stage table travels with the tree it judges.

A stage that runs in a throwaway export of a commit used to be handed the
table of the checkout that ran the hook. That is the wrong table whenever the
two layouts differ: a stack that moves tests into a member folder is pushed
from its tip, so every older commit in the push was collected with the tip's
folders, found nothing or errored, and failed closed. The reverse is worse: a
tip table that still names an old folder judges a commit whose tests have
moved by a folder that is now empty of them.

``export_run`` now asks the exported commit for its own table by running the
export's copy of ``scripts/suite_stages.py table``. These tests build small
repositories whose commits carry DIFFERENT tables and read which table the
run was handed.
"""

from __future__ import annotations

import json
import subprocess  # nosec B404 -- fixed git argv in a temporary repository
import sys
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

FOREIGN_TABLE = {
    "schema": "suite-stage-table-v1",
    "source_roots": ["packages/kernel/src"],
    "stages": {
        "post-commit": {"paths": ["packages/kernel/tests/repo"], "marker": "not slow"},
        "pre-push": {"paths": ["packages/kernel/tests/unit"], "marker": None},
    },
}
Seen = list[tuple[stages.Stage, Path, tuple[Path, ...]]]


def _g(repo: Path, *args: str) -> str:
    done = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _g(repo, "init", "-q", "-b", "main")
    _g(repo, "config", "user.email", "t@example.invalid")
    _g(repo, "config", "user.name", "t")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-q", "-m", "base")
    return repo


def _commit_script(repo: Path, body: str, message: str) -> str:
    (repo / "scripts").mkdir(exist_ok=True)
    (repo / "scripts" / "suite_stages.py").write_text(body, encoding="utf-8")
    _g(repo, "add", "-A")
    _g(repo, "commit", "-q", "-m", message)
    return _g(repo, "rev-parse", "HEAD")


def _table_script(document: object) -> str:
    """A stage script that knows ``table`` and prints ``document`` for it."""
    return (
        "import argparse, json\n"
        "parser = argparse.ArgumentParser()\n"
        "parser.add_argument('command', choices=['table', 'run'])\n"
        "parser.parse_args()\n"
        f"print(json.dumps({document!r}))\n"
    )


def _recorder(seen: Seen) -> object:
    def run(
        stage: stages.Stage, *, cwd: Path, sources: tuple[Path, ...], interpreter: Path
    ) -> tuple[bool | None, str]:
        seen.append((stage, cwd, tuple(sources)))
        return True, "ok"

    return run


def test_this_trees_table_command_prints_exactly_its_own_stage_table() -> None:
    done = subprocess.run(  # nosec B603 -- this interpreter, the repo's own stage script
        [sys.executable, str(repo_paths.REPO_ROOT / "scripts" / "suite_stages.py"), "table"],
        cwd=repo_paths.REPO_ROOT.parent,  # not inside the repository: the command needs no git
        check=True,
        capture_output=True,
        text=True,
    )
    document = json.loads(done.stdout)
    assert document == stages.table_document()
    assert document["schema"] == stages.TABLE_SCHEMA
    roots = tuple(member.source_root for member in member_table.MEMBERS)
    assert document["source_roots"] == list(roots)
    assert roots[0] == "src" and len(roots) == len(set(roots)) >= 8
    for name, stage in stages.STAGES.items():
        assert stages.decode_table(done.stdout, name) == stages.ExportTable(
            stage, roots, travelled=True
        )


def test_an_export_is_judged_by_the_table_of_the_commit_it_exports(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    commit = _commit_script(repo, _table_script(FOREIGN_TABLE), "a commit with its own layout")
    seen: Seen = []

    verdict = stages.export_run(repo, "post-commit", commit, run=_recorder(seen))

    assert verdict == (True, "ok")
    ((stage, cwd, sources),) = seen
    assert stage == stages.Stage(("packages/kernel/tests/repo",), "not slow")
    assert stage != stages.STAGES["post-commit"], "control: the two tables really differ"
    assert sources == (cwd / "packages" / "kernel" / "src",)


def test_each_commit_of_a_stack_that_changes_the_layout_gets_its_own_table(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    old_layout = {
        **FOREIGN_TABLE,
        "stages": {"pre-push": {"paths": ["tests/unit"], "marker": None}},
        "source_roots": ["src"],
    }
    before = _commit_script(repo, _table_script(old_layout), "before the move")
    after = _commit_script(repo, _table_script(FOREIGN_TABLE), "after the move")
    seen: Seen = []

    for commit in (before, after):
        stages.export_run(repo, "pre-push", commit, run=_recorder(seen))

    assert [stage.paths for stage, _cwd, _sources in seen] == [
        ("tests/unit",),
        ("packages/kernel/tests/unit",),
    ]


@pytest.mark.parametrize(
    "script",
    [
        pytest.param(None, id="no-stage-script-at-all"),
        pytest.param(
            "import argparse\n"
            "parser = argparse.ArgumentParser()\n"
            "parser.add_argument('command', choices=['run', 'pre-commit'])\n"
            "parser.parse_args()\n",
            id="a-script-from-before-the-table-command",
        ),
    ],
)
def test_a_commit_older_than_the_travelling_table_is_judged_by_this_checkout_and_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], script: str | None
) -> None:
    repo = _repo(tmp_path)
    commit = (
        _g(repo, "rev-parse", "HEAD")
        if script is None
        else _commit_script(repo, script, "an older stage script")
    )
    seen: Seen = []

    assert stages.export_run(repo, "post-commit", commit, run=_recorder(seen)) == (True, "ok")

    ((stage, cwd, sources),) = seen
    assert stage == stages.STAGES["post-commit"]
    assert sources == tuple(cwd / member.source_root for member in member_table.MEMBERS)
    assert f"{commit[:12]} predates the travelling stage table" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("script", "reason"),
    [
        pytest.param(
            "raise SystemExit('boom')\n",
            "the commit's stage table failed to load (exit 1): boom",
            id="the-table-command-crashes",
        ),
        pytest.param(
            _table_script("not a table"),
            "stage table has unexpected keys: str",
            id="not-an-object",
        ),
        pytest.param(
            _table_script({**FOREIGN_TABLE, "extra": 1}),
            "stage table has unexpected keys: ['extra', 'schema', 'source_roots', 'stages']",
            id="an-unknown-key",
        ),
        pytest.param(
            _table_script({**FOREIGN_TABLE, "schema": "suite-stage-table-v2"}),
            "stage table schema is 'suite-stage-table-v2', this reader knows 'suite-stage-table-v1'",
            id="a-schema-this-reader-does-not-know",
        ),
        pytest.param(
            _table_script({**FOREIGN_TABLE, "stages": {}}),
            "stage table does not define the stage 'post-commit'",
            id="the-stage-is-missing",
        ),
        pytest.param(
            _table_script(
                {**FOREIGN_TABLE, "stages": {"post-commit": {"paths": [], "marker": None}}}
            ),
            "stage 'post-commit' selects no folder",
            id="a-stage-that-selects-nothing",
        ),
        pytest.param(
            _table_script(
                {**FOREIGN_TABLE, "stages": {"post-commit": {"paths": ["a"], "marker": 3}}}
            ),
            "stage 'post-commit' marker is neither a string nor null",
            id="a-marker-of-the-wrong-type",
        ),
        pytest.param(
            _table_script({**FOREIGN_TABLE, "source_roots": "src"}),
            "source_roots is not a list of non-empty strings: 'src'",
            id="source-roots-not-a-list",
        ),
    ],
)
def test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing(
    tmp_path: Path, script: str, reason: str
) -> None:
    """A broken table is that commit's defect: refused by name, never judged by another table."""
    repo = _repo(tmp_path)
    commit = _commit_script(repo, script, "a commit with a broken table")
    seen: Seen = []

    passed, summary = stages.export_run(repo, "post-commit", commit, run=_recorder(seen))

    assert passed is False
    assert summary == f"post-commit not run for {commit[:12]}: {reason}"
    assert seen == []


def test_a_broken_table_is_recorded_as_a_failed_tree(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    commit = _commit_script(repo, "raise SystemExit('boom')\n", "a commit with a broken table")
    tree = _g(repo, "rev-parse", f"{commit}^{{tree}}")

    record = stages.run_in_export(repo, "post-commit", commit=commit, run=_recorder([]))

    assert record.passed is False
    assert stages.read_record(stages._store(repo), tree) == record
