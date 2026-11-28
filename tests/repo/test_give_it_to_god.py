"""Teeth for ``just give-it-to-God``: publish READY, behind the gate the diff calls for.

Operator ruling R26 (2026-11-27, ``docs/plans/series-plugin-topology.plan.md``)
replaces ``just ship-it`` and ``just ship-it-full`` for the platform refactor
with one recipe that marks the pull requests ready. The live gate is the only
thing in this repository that runs the MLflow stack (house rule 1), so the one
recipe must still reach it: ``scripts/ship_scope.py`` decides, and its
needs-full exit runs ``just check``, ``just container-test`` and
``just logger-smoke-image`` before anything is submitted.

The script is run here for real, with ``uv``, ``just`` and ``gt`` replaced by
stubs on ``PATH`` that log their arguments. Reading the text for "gate before
submit" would pass a script that chains the gate with ``&&`` under ``set -e``:
bash does not exit on a failure inside an ``&&`` list, so a red live gate
would fall through to the submit. Only running it shows that.
"""

from __future__ import annotations

import os
import re
import subprocess  # nosec B404 -- fixed argv, stub tools on a private PATH
from pathlib import Path

import pytest
import ship_scope

import repo_paths

pytestmark = pytest.mark.unit

REPO_ROOT = repo_paths.REPO_ROOT
SCRIPT = REPO_ROOT / "scripts" / "give_it_to_god.sh"
SUBMIT = "gt submit --stack --publish --no-edit --no-interactive --always"
SCOPE = "uv run python scripts/ship_scope.py"
STATIC_GATE = "just fmt-check lint typecheck lint-imports"
FULL_GATE = ["just check", "just container-test", "just logger-smoke-image"]
POST = "just post-ship"
STUB_FAILURE = 9

STUB = """#!/bin/bash
name="$(basename "$0")"
echo "${name} $*" >> "${STUB_LOG}"
if [ "${name}" = "uv" ]; then exit "${STUB_SCOPE_EXIT}"; fi
if [ "${name} $*" = "${STUB_FAIL}" ]; then exit 9; fi
exit 0
"""


def _run(tmp_path: Path, *, scope_exit: int, fail: str = "") -> tuple[int, list[str]]:
    """Run the publish script with stub tools; return its exit code and the call log."""
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("uv", "just", "gt"):
        stub = tools / name
        stub.write_text(STUB, encoding="utf-8")
        stub.chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("", encoding="utf-8")
    done = subprocess.run(  # nosec B603 B607 -- bash from the system PATH, repo script, stub tools
        ["bash", str(SCRIPT)],
        cwd=tmp_path,
        env={
            "PATH": f"{tools}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "STUB_LOG": str(log),
            "STUB_SCOPE_EXIT": str(scope_exit),
            "STUB_FAIL": fail,
        },
        check=False,
        capture_output=True,
        text=True,
    )
    return done.returncode, log.read_text(encoding="utf-8").splitlines()


def test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready(
    tmp_path: Path,
) -> None:
    code, calls = _run(tmp_path, scope_exit=0)
    assert code == 0
    assert calls == [SCOPE, STATIC_GATE, SUBMIT, POST]


def test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, scope_exit=ship_scope.EXIT_NEEDS_FULL)
    assert code == 0
    assert calls == [SCOPE, *FULL_GATE, SUBMIT, POST]


@pytest.mark.parametrize("scope_exit", [1, ship_scope.EXIT_NOTHING_EXAMINED, 4, 128])
def test_any_other_scope_exit_publishes_nothing_and_is_the_exit_code(
    tmp_path: Path, scope_exit: int
) -> None:
    code, calls = _run(tmp_path, scope_exit=scope_exit)
    assert code == scope_exit
    assert calls == [SCOPE]


@pytest.mark.parametrize("step", FULL_GATE)
def test_a_red_step_of_the_full_gate_stops_before_the_submit(tmp_path: Path, step: str) -> None:
    code, calls = _run(tmp_path, scope_exit=ship_scope.EXIT_NEEDS_FULL, fail=step)
    assert code == STUB_FAILURE
    assert calls == [SCOPE, *FULL_GATE[: FULL_GATE.index(step) + 1]]


def test_a_red_static_gate_stops_before_the_submit(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, scope_exit=0, fail=STATIC_GATE)
    assert code == STUB_FAILURE
    assert calls == [SCOPE, STATIC_GATE]


def test_a_failed_submit_is_the_exit_code_and_skips_the_post_step(tmp_path: Path) -> None:
    code, calls = _run(tmp_path, scope_exit=0, fail=SUBMIT)
    assert code == STUB_FAILURE
    assert calls == [SCOPE, STATIC_GATE, SUBMIT]


def test_the_needs_full_arm_is_keyed_on_the_scope_guards_own_exit_code() -> None:
    """A renumbered ``EXIT_NEEDS_FULL`` must not turn the full gate into the fail arm."""
    arms = re.findall(r"^\s*(\d+)\)\s*$", SCRIPT.read_text(encoding="utf-8"), flags=re.MULTILINE)
    assert arms == ["0", str(ship_scope.EXIT_NEEDS_FULL)]


def test_the_recipe_holds_the_suite_lock_around_the_whole_script() -> None:
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    match = re.search(r"^give-it-to-God:.*\n((?:^[ \t]+.*\n?)*)", justfile, flags=re.MULTILINE)
    assert match is not None, "justfile no longer defines a give-it-to-God recipe"
    assert match.group(1).split() == [
        *"uv run python tests/suite_lock.py give-it-to-God --".split(),
        *"bash scripts/give_it_to_god.sh".split(),
    ]


def test_a_change_to_the_publish_gate_itself_takes_the_full_gate() -> None:
    assert ship_scope.requires_full(["scripts/give_it_to_god.sh"]) == ["scripts/give_it_to_god.sh"]
