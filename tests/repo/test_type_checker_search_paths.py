"""The type checker finds one member's code from another's, with no environment beside it.

``[tool.basedpyright] extraPaths`` names one entry per member source root, and
``tests/repo/test_scope_patterns.py`` pins that list against the member table. That pin is
structural. This is the behaviour it protects, measured on a scratch project outside this
checkout: the repository's own ``[tool.basedpyright]`` table is copied verbatim (its ``include``
and its ``extraPaths``), a provider module is planted under one member's source root and a
consumer under another's, and the checker reports the cross-member type error. The same project
with ``extraPaths`` removed does not report it: the checker never saw the provider, so the error
goes unreported. That second arm is what shows the first one is the setting's doing.

The conditions are the ones a bare directory gives: no ``VIRTUAL_ENV``, a ``PATH`` of system
directories, and the working directory a scratch project with no ``.venv`` and no installed member
beside it. The provider's module name and symbol exist under no real source root, and sit at the
top level of the source root on purpose: a name inside a real package would be shadowed by that
package when ``PYTHONPATH`` carries the stage's source paths (MEASURED 2026-12-09, basedpyright
1.39.9: with the provider under ``entropic_kernel/`` and the stage paths set, the positive arm
reported 0 errors). Both arms are asserted with ``PYTHONPATH`` empty and with the stage's paths.
"""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
PROVIDER = "planted_provider_zq"
CONSUMER = "planted_consumer_zq"
SYMBOL = "provide_zq"
TIMEOUT_SECONDS = 300
MEMBERS = [member for member in member_table.MEMBERS if member.name != "residue"]


def _live_table() -> dict[str, object]:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return project["tool"]["basedpyright"]


def _toml(table: Mapping[str, object]) -> str:
    """The table as TOML. Only the value kinds the live table holds are accepted."""
    lines = ["[tool.basedpyright]"]
    for key, value in table.items():
        assert isinstance(value, str | bool | list), (key, type(value))
        assert not isinstance(value, list) or all(isinstance(item, str) for item in value), key
        lines.append(f"{key} = {json.dumps(value)}")
    return "\n".join(lines) + "\n"


def _scratch(root: Path, table: Mapping[str, object]) -> tuple[Path, Path]:
    """A project holding ``table`` and a provider and a consumer under two members' source roots."""
    include = table["include"]
    assert isinstance(include, list)
    for entry in include:
        (root / str(entry)).mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(_toml(table), encoding="utf-8")
    provider_root = root / MEMBERS[0].source_root
    consumer_root = root / MEMBERS[1].source_root
    (provider_root / f"{PROVIDER}.py").write_text(f"def {SYMBOL}() -> int:\n    return 1\n")
    consumer = consumer_root / f"{CONSUMER}.py"
    consumer.write_text(f"from {PROVIDER} import {SYMBOL}\n\nVALUE: str = {SYMBOL}()\n")
    return provider_root / f"{PROVIDER}.py", consumer


def _check(root: Path, python_path: str) -> dict[str, object]:
    env = {"HOME": os.environ.get("HOME", "/"), "PATH": "/usr/bin:/bin", "PYTHONPATH": python_path}
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [sys.executable, "-m", "basedpyright", "--outputjson"],
        cwd=root,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )
    assert done.stdout.strip(), done.stderr[-1500:]
    return json.loads(done.stdout)


def _findings(report: dict[str, object], root: Path) -> list[tuple[str, str, int]]:
    diagnostics = report["generalDiagnostics"]
    assert isinstance(diagnostics, list)
    return [
        (
            item["rule"],
            Path(item["file"]).resolve().relative_to(root.resolve()).as_posix(),
            item["range"]["start"]["line"],
        )
        for item in diagnostics
    ]


def _stage_paths() -> str:
    return os.pathsep.join(str(path) for path in stages.source_paths(REPO_ROOT))


def test_the_planted_names_exist_under_no_real_source_root() -> None:
    names = {path.stem for path in repo_paths.python_files(repo_paths.source_roots())}
    assert not {PROVIDER, CONSUMER} & names


def test_the_copied_table_is_the_live_one_and_holds_every_members_source_root() -> None:
    table = _live_table()
    assert table["extraPaths"] == list(member_table.source_roots())
    include = table["include"]
    assert isinstance(include, list)
    assert all(entry in include for entry in member_table.source_roots())


@pytest.mark.parametrize("python_path", ["", "stage"], ids=["empty-pythonpath", "stage-pythonpath"])
def test_the_repos_search_paths_make_a_cross_member_type_error_visible(
    tmp_path: Path, python_path: str
) -> None:
    _provider, consumer = _scratch(tmp_path, _live_table())
    report = _check(tmp_path, _stage_paths() if python_path else "")
    summary = report["summary"]
    assert isinstance(summary, dict)
    assert summary["filesAnalyzed"] == 2, "both planted files are read"
    expected = (consumer.relative_to(tmp_path).as_posix(), 2)
    assert _findings(report, tmp_path) == [("reportAssignmentType", *expected)]


@pytest.mark.parametrize("python_path", ["", "stage"], ids=["empty-pythonpath", "stage-pythonpath"])
def test_without_extra_paths_the_same_error_goes_unreported_and_this_is_the_settings_doing(
    tmp_path: Path, python_path: str
) -> None:
    """The arm that gives the one above its meaning: remove only ``extraPaths`` and the checker,
    which now cannot see the provider, reports nothing. A checker that found the provider some
    other way would report the error here too, and the test would be red."""
    table = {key: value for key, value in _live_table().items() if key != "extraPaths"}
    assert "extraPaths" not in table
    _scratch(tmp_path, table)
    report = _check(tmp_path, _stage_paths() if python_path else "")
    summary = report["summary"]
    assert isinstance(summary, dict)
    assert summary["filesAnalyzed"] == 2, "both planted files are still read"
    assert _findings(report, tmp_path) == []
