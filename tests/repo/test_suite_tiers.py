"""Suite tiers: the folder says the kind, ``slow`` carves out the fast tier.

MEASURED 2026-11-21 at main 8c1f0c13 (``pytest -m unit -n auto --dist
loadfile``, 8 cores, one run): 10,961 unit tests, 2,335 summed
test-seconds, 392 s wall. ``tests/architecture/test_cold_import.py`` alone is 360 s (404
subprocess imports) and the 59 test functions with any case at or above 5 s
are another 633 s. Those carry ``slow``; ``just test-fast`` and the prek
pre-commit stage deselect them (fast tier: 10,489 tests, 194.5 s wall, same
regime, one run).

RETRACTED 2026-11-28 (plan row D23): "the gates select with ``-m unit``" and
"every unit module carries the ``unit`` marker". The kind marker is gone: the
folder says what kind a test is, and ``just test``, ``just check`` and CI run
the stage table's ``check`` stage (``scripts/suite_stages.py``): every tier
folder, minus tests marked ``integration``, which NEED a DVC payload or the
live stack. MEASURED 2026-11-28, one tree, by ``--collect-only``: the old
``-m unit`` set was 11,334 tests; ``check`` selects those same 11,334 plus the
one test in the tree that carried no marker at all,
``tests/e2e/test_logger_smoke.py::test_every_active_series_path_records_what_it_emits``,
which until now only the pre-push stage ran. ``-m integration`` is unchanged
at 49.

The hazards this file guards are the tier split eating the gate, and a gate
that selects by anything but the table: a ``slow`` test the FULL tier no
longer selects is a test nothing runs, and a recipe that spells its own
folders drifts from the table the first time a member is added.
"""

from __future__ import annotations

import ast
import re
import subprocess  # nosec B404 -- only the CompletedProcess type and a monkeypatched run
import tomllib
from pathlib import Path

import member_table
import pytest
import suite_stages as stages
import yaml

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
TESTS = REPO_ROOT / "tests"
SLOW = "slow"


def _recipe_body(name: str) -> str:
    text = (REPO_ROOT / "justfile").read_text()
    match = re.search(
        rf"^{re.escape(name)}(?![\w-])[^\n]*:[^\n]*\n((?:[ \t]+[^\n]*\n|\n)+)", text, re.M
    )
    assert match is not None, f"justfile has no recipe {name!r}"
    return match.group(1)


def _module_marks(tree: ast.Module) -> set[str]:
    marks: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets):
            continue
        marks |= {n.attr for n in ast.walk(node.value) if isinstance(n, ast.Attribute)}
    return marks - {"mark"}


def _files_using_slow() -> list[Path]:
    return sorted(
        p
        for p in repo_paths.python_files(repo_paths.tests_roots())
        if p.name.startswith("test_")
        and p.resolve() != Path(__file__).resolve()
        and f"pytest.mark.{SLOW}" in p.read_text()
    )


def _markers_used(path: Path) -> set[str]:
    """Every ``<x>.mark.<name>`` in the CODE of a file; prose that names one is not a use."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {
        node.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "mark"
    }


def _registered_markers() -> set[str]:
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    return {m.split(":", 1)[0].strip() for m in config["tool"]["pytest"]["ini_options"]["markers"]}


def test_the_only_registered_markers_are_the_cost_and_the_need_marker() -> None:
    """No kind marker. With ``--strict-markers`` an unregistered one fails collection,
    so this registration IS the guard that ``pytest.mark.unit`` stays gone."""
    assert _registered_markers() == {SLOW, "integration"}
    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    assert "--strict-markers" in config["tool"]["pytest"]["ini_options"]["addopts"]


def test_the_need_marker_lives_only_in_the_tiers_that_can_need_something() -> None:
    """A hermetic tier with an ``integration`` test would lose it from the hermetic gate."""
    hermetic = [
        tier
        for tier in member_table.tier_paths(*member_table.KINDS)
        if tier.rsplit("/", 1)[-1] not in ("integration", "live")
    ]
    assert hermetic, "no hermetic tier was examined"
    marked = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for tier in hermetic
        for path in (REPO_ROOT / tier).rglob("*.py")
        if "integration" in _markers_used(path)
    )
    assert marked == []


def test_the_hermetic_gate_runs_every_tier_and_deselects_only_the_need_marker() -> None:
    check, fast = stages.STAGES["check"], stages.STAGES["check-fast"]
    assert check.paths == member_table.tier_paths(*member_table.KINDS)
    assert check.marker == stages.HERMETIC == "not integration"
    assert fast.paths == check.paths
    assert fast.marker == "not integration and not slow"
    assert stages.pytest_argv(check)[-len(stages.PARALLEL) :] == list(stages.PARALLEL)


def _command(body: str) -> list[str]:
    """The one non-echo command line of a recipe body, split into words."""
    lines = [line.split() for line in body.splitlines() if line.strip() and "@echo" not in line]
    assert len(lines) == 1, lines
    return lines[0]


def test_the_test_recipes_run_gate_stages_of_the_table_and_spell_no_folder() -> None:
    assert (
        _command(_recipe_body("test")) == "uv run python scripts/suite_stages.py run check".split()
    )
    assert (
        _command(_recipe_body("test-fast"))
        == "uv run python scripts/suite_stages.py run check-fast".split()
    )


def test_full_gates_never_deselect_slow() -> None:
    assert SLOW not in (stages.STAGES["check"].marker or "")
    assert SLOW not in _recipe_body("test-all")
    assert "-m" not in _recipe_body("test-all").split(), (
        "test-all runs everything, live tier included"
    )


def test_ci_runs_the_same_gate_stage_and_only_adds_pytest_flags() -> None:
    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yaml").read_text())
    steps = [
        step["run"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "pytest" in step.get("run", "") or "suite_stages.py" in step.get("run", "")
    ]
    gate = [run for run in steps if "suite_stages.py" in run]
    assert len(gate) == 1, steps
    words = gate[0].split()
    head = "uv run --no-sync python scripts/suite_stages.py run check --".split()
    assert words[: len(head)] == head
    extra = words[len(head) :]
    assert "-m" not in extra and "-k" not in extra, "CI must not re-select; the table selects"
    assert not [word for word in extra if word.startswith("tests")], "CI must not name folders"
    assert [run for run in steps if " -m unit" in run] == []


def test_ci_type_checks_the_paths_the_project_table_names() -> None:
    """CI and the local recipe run the checker bare, so one include list selects for both.

    MEASURED 2026-12-09 at bdcdc9bb: CI ran ``basedpyright src scripts`` while the local recipe
    ran it bare, so ``[tool.basedpyright] include`` reached the workspace members locally and
    CI never read one. A path on either command line reopens that gap.
    """
    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yaml").read_text())
    ci = [
        step["run"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if "basedpyright" in step.get("run", "")
    ]
    assert ci == ["uv run --no-sync basedpyright"], ci
    local = [
        line.strip() for line in _recipe_body("typecheck").splitlines() if "basedpyright" in line
    ]
    assert local == ["uv run basedpyright"], local


def test_a_stage_run_passes_extra_pytest_arguments_after_the_stages_own(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``run check -- -n logical``: the later ``-n`` is the one pytest keeps."""
    seen: list[list[str]] = []

    def fake_run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(argv)
        assert kwargs["cwd"] == tmp_path
        return subprocess.CompletedProcess(argv, 75)

    monkeypatch.setattr(stages.subprocess, "run", fake_run)
    code = stages.stream_stage(
        stages.STAGES["check"], cwd=tmp_path, sources=[tmp_path / "src"], extra=["-n", "logical"]
    )
    assert code == 75, "the exit code is pytest's own: 75 still says the suite lock was held"
    (argv,) = seen
    assert argv[1:3] == ["-m", "pytest"]
    assert argv[3:] == [*stages.pytest_argv(stages.STAGES["check"]), "-n", "logical"]
    assert argv.index("auto") < argv.index("logical")


def test_check_gate_runs_the_full_unit_recipe() -> None:
    text = (REPO_ROOT / "justfile").read_text()
    match = re.search(r"^check:([^\n]*)$", text, re.M)
    assert match is not None
    prerequisites = match.group(1).split()
    assert "test" in prerequisites
    assert "test-fast" not in prerequisites


def _suite_hooks() -> dict[str, list[str]]:
    """stage -> args of the one hook that calls scripts/suite_stages.py there."""
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text())
    found: dict[str, list[str]] = {}
    for repo in config["repos"]:
        for hook in repo["hooks"]:
            args = [str(arg) for arg in hook.get("args", [])]
            if "scripts/suite_stages.py" not in args:
                continue
            for stage in hook["stages"]:
                assert stage not in found, f"two suite hooks at {stage}"
                found[stage] = args[args.index("scripts/suite_stages.py") + 1 :]
    return found


def test_each_hook_stage_calls_its_own_suite_stage() -> None:
    assert _suite_hooks() == {
        "pre-commit": ["pre-commit"],
        "post-commit": ["post-commit"],
        "pre-push": ["pre-push"],
    }


def test_no_hook_calls_pytest_directly_any_more() -> None:
    text = (REPO_ROOT / ".pre-commit-config.yaml").read_text()
    assert [line for line in text.splitlines() if '"pytest"' in line] == [], (
        "a hook that calls pytest itself bypasses the stage table in scripts/suite_stages.py"
    )


def test_the_post_commit_hook_type_is_installed_by_default() -> None:
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text())
    assert {"pre-commit", "post-commit", "pre-push"} <= set(config["default_install_hook_types"])


SUBMIT = "gt submit --stack --no-edit --no-interactive --always"


def test_slim_ship_it_guards_scope_then_submits_then_runs_the_post_step() -> None:
    body = _recipe_body("ship-it")
    assert "container-test" not in body
    assert "tests/suite_lock.py ship-it --" in body
    order = [body.index("scripts/ship_scope.py"), body.index(SUBMIT), body.index("just post-ship")]
    assert order == sorted(order), "scope guard, then submit, then the post step"


def test_full_ship_it_runs_check_and_the_live_gate_before_submitting() -> None:
    body = _recipe_body("ship-it-full")
    assert "tests/suite_lock.py ship-it-full --" in body
    order = [
        body.index("just check"),
        body.index("just container-test"),
        body.index(SUBMIT),
        body.index("just post-ship"),
    ]
    assert order == sorted(order)
    assert "ship_scope" not in body, (
        "the full recipe is where the guard sends you; it must not refuse"
    )


def test_the_post_step_runs_the_post_ship_stage_and_the_dead_code_report() -> None:
    body = _recipe_body("post-ship")
    assert "scripts/suite_stages.py run post-ship" in body
    assert "scripts/dead_code_report.py" in body


def test_cold_import_module_is_slow() -> None:
    tree = ast.parse((TESTS / "architecture" / "test_cold_import.py").read_text())
    assert SLOW in _module_marks(tree)


def test_slow_is_actually_used() -> None:
    assert len(_files_using_slow()) >= 2, "an unused tier marker makes every pin above vacuous"


def test_no_test_file_uses_a_kind_marker() -> None:
    """The sweep of 2026-11-28 removed 503 uses; strict markers keep a new one from collecting.
    This reads the files so the failure names them instead of being a collection error."""
    kinds = set(member_table.KINDS) - _registered_markers()
    assert "unit" in kinds
    named = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for tier in member_table.tier_paths(*member_table.KINDS)
        for path in (REPO_ROOT / tier).rglob("*.py")
        if _markers_used(path) & kinds
    )
    assert named == []
