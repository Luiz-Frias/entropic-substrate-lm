"""Each empty member passes its own gate from its own directory, with no environment activated.

A member is a project of its own under one lockfile, so "does it pass" has to be asked where
it lives: with the working directory set to the member and ``VIRTUAL_ENV`` unset, its tests, its
dependency check and its type check each run against that member's own files and settings.
The interpreter is this session's (``sys.executable``), never ``uv`` and never a bare name
(tests/repo/test_subprocess_env_hygiene.py).

Every verdict below also says how many files the tool actually read. A tool pointed at a source
root with nothing in it prints "0 errors" and "Success" all the same: MEASURED 2026-12-08,
basedpyright 1.39.9 printed ``0 errors, 0 warnings, 0 notes`` and deptry 0.25.1 printed
``Scanning 0 file... Success!`` on a source root holding only a README. For that member (a member
that holds no module yet, ``EMPTY_SOURCE``) those two verdicts vouch for nothing, and the test says
so by asserting the zero; its tests are what exercise it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
MEMBERS = [member for member in member_table.MEMBERS if member.name != "residue"]
TIMEOUT_SECONDS = 300


def _member_dir(member: member_table.Member) -> Path:
    return REPO_ROOT / member_table.member_dir(member)


def _python_files(member: member_table.Member) -> int:
    source = REPO_ROOT / member.source_root
    return sum(1 for path in source.rglob("*.py") if "__pycache__" not in path.parts)


def _run(member: member_table.Member, *argv: str) -> subprocess.CompletedProcess[str]:
    # No VIRTUAL_ENV and a PATH of system directories only. The path is the stage's own
    # (``suite_stages.source_paths``: every member's source root under THIS tree). MEASURED
    # 2026-12-09 in a post-commit export of the staged tree: without it the child found the
    # checkout's members through the interpreter's editable path files, and the import-root
    # test, rightly, failed on code the export did not hold.
    path = os.pathsep.join(str(root) for root in stages.source_paths(REPO_ROOT))
    env = {"HOME": os.environ.get("HOME", "/"), "PATH": "/usr/bin:/bin", "PYTHONPATH": path}
    return subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [sys.executable, *argv],
        cwd=_member_dir(member),
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )


def test_one_member_holds_no_module_and_only_one() -> None:
    """The names of the empty ones are derived, so a member that stays empty by accident shows."""
    empty = [member.name for member in MEMBERS if _python_files(member) == 0]
    assert empty == ["entropic-core"]


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_its_tests_pass_under_the_roots_configuration(member: member_table.Member) -> None:
    done = _run(member, "-m", "pytest", "-p", "no:cacheprovider", Path(member.tests_root).name)
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    # The root's configuration governs from a member's directory: no table of its own moves it.
    assert f"rootdir: {REPO_ROOT}" in done.stdout
    assert "configfile: pyproject.toml" in done.stdout
    passed = re.search(r"(\d+) passed", done.stdout)
    assert passed is not None and int(passed.group(1)) >= 2


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_its_dependency_check_passes_and_names_what_it_read(member: member_table.Member) -> None:
    done = _run(member, "-m", "deptry", Path(member.source_root).name, "--no-ansi")
    report = done.stdout + done.stderr
    assert done.returncode == 0, report[-2000:]
    read = re.search(r"Scanning (\d+) file", report)
    assert read is not None, report[-500:]
    assert int(read.group(1)) == _python_files(member)


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_its_type_check_is_strict_clean_and_names_what_it_read(member: member_table.Member) -> None:
    done = _run(member, "-m", "basedpyright", "--outputjson")
    assert done.stdout.strip(), done.stderr[-1500:]
    summary = json.loads(done.stdout)["summary"]
    assert summary["errorCount"] == 0, done.stdout[-2000:]
    assert summary["filesAnalyzed"] == _python_files(member)
