"""A member's tests get the member root and the workspace root, whatever their depth or regime.

Every member's tests root holds one ``conftest.py`` that answers two questions by marker:
which directory is this member, and which directory is the workspace. The same two answers
exist a second time, in ``tests/support/repo_paths.py``, derived from the member table. Two
statements of one rule drift unless something compares them, so this file pins:

* the seven copies are byte-identical, import nothing first-party and hold nothing but the
  two fixtures (a member conftest that edited ``sys.path`` or loaded a plugin would act
  with none of the root's guards, because a member-only run loads no root conftest);
* the conftest and ``repo_paths`` agree for every table row and for a member that does not
  exist yet;
* the answers hold in the three regimes that reach a member test: a root run, a run whose
  only argument is one member's unit folder, and the bare-directory run (working directory the
  member, no ``VIRTUAL_ENV``, a ``PATH`` of system directories, the stage's source paths).

The one import beyond the standard library is ``pytest``: a fixture cannot be declared without it.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
import xml.etree.ElementTree as ET  # nosec B405 -- a file this test just had pytest write
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import member_table
import pytest
import suite_stages as stages

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
MEMBERS = [member for member in member_table.MEMBERS if member.name != "residue"]
ALLOWED_IMPORTS = frozenset({"__future__", "tomllib", "pathlib", "typing", "pytest"})
TIMEOUT_SECONDS = 300
ROOTS_TEST = "test_the_two_roots_are_this_member_and_the_workspace"


def _conftest(member: member_table.Member) -> Path:
    return REPO_ROOT / member.tests_root / "conftest.py"


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"conftest_under_test_{abs(hash(path))}", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the seven copies are one file ----------------------------------------------------------


def _differing(paths: Sequence[Path]) -> list[str]:
    reference = paths[0].read_bytes()
    return [str(path) for path in paths[1:] if path.read_bytes() != reference]


def test_every_member_holds_one_conftest_and_the_copies_are_byte_identical() -> None:
    paths = [_conftest(member) for member in MEMBERS]
    assert len(paths) == len(MEMBERS) == 7
    assert all(path.is_file() for path in paths)
    assert _differing(paths) == []


def test_a_copy_that_differs_by_one_byte_is_refused(tmp_path: Path) -> None:
    copies = []
    for index in range(3):
        copy = tmp_path / f"m{index}" / "conftest.py"
        copy.parent.mkdir()
        copy.write_bytes(_conftest(MEMBERS[0]).read_bytes())
        copies.append(copy)
    assert _differing(copies) == []
    copies[2].write_bytes(copies[2].read_bytes() + b" ")
    assert _differing(copies) == [str(copies[2])]


# --- and holds only the two answers ---------------------------------------------------------


def _conftest_violations(source: str) -> list[str]:
    found: list[str] = []
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [f"import {a.name}" for a in node.names if a.name not in ALLOWED_IMPORTS]
        elif isinstance(node, ast.ImportFrom):
            top = (node.module or "").split(".", 1)[0]
            if node.level or top not in ALLOWED_IMPORTS:
                found.append(f"from {'.' * node.level}{node.module} import ...")
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.name.startswith("pytest_"):
                found.append(f"hook {node.name}")
            for decorator in node.decorator_list:
                text = ast.unparse(decorator)
                if "autouse" in text:
                    found.append(f"autouse fixture {node.name}")
        elif isinstance(node, ast.Name | ast.Attribute):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name == "pytest_plugins":
                found.append(f"reference to {name}")
    if "parents[" in source or ".parent.parent" in source:
        found.append("derives a root from its depth")
    return found


def test_the_member_conftest_imports_nothing_first_party_and_holds_only_two_fixtures() -> None:
    for member in MEMBERS:
        source = _conftest(member).read_text(encoding="utf-8")
        assert _conftest_violations(source) == [], member.name
        tree = ast.parse(source)
        fixtures = sorted(
            node.name
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and any("fixture" in ast.unparse(decorator) for decorator in node.decorator_list)
        )
        assert fixtures == ["member_root", "workspace_root"], member.name


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        ("import member_table\n", "import member_table"),
        ("from repo_paths import REPO_ROOT\n", "from repo_paths import ..."),
        ("import sys\n", "import sys"),
        ("pytest_plugins = ['suite_plugin']\n", "reference to pytest_plugins"),
        ("def pytest_configure(config):\n    pass\n", "hook pytest_configure"),
        (
            "@pytest.fixture(autouse=True)\ndef reach():\n    pass\n",
            "autouse fixture reach",
        ),
        ("X = Path('a').resolve().parents[1]\n", "derives a root from its depth"),
    ],
)
def test_a_conftest_that_reaches_beyond_its_two_answers_is_refused(
    mutation: str, expected: str
) -> None:
    clean = _conftest(MEMBERS[0]).read_text(encoding="utf-8")
    assert _conftest_violations(clean) == []
    assert expected in _conftest_violations(clean + "\n" + mutation)


def test_no_file_under_a_members_tests_root_spells_the_depth_pattern_anywhere() -> None:
    held = [
        path.relative_to(REPO_ROOT).as_posix()
        for member in MEMBERS
        for path in (REPO_ROOT / member.tests_root).rglob("*.py")
        if "parents[" in path.read_text(encoding="utf-8")
    ]
    assert held == []


# --- the conftest and repo_paths are one statement -------------------------------------------


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_the_conftest_and_repo_paths_agree_for_every_member(member: member_table.Member) -> None:
    conftest = _conftest(member)
    member_root, workspace_root = _load(conftest).find_roots(conftest.resolve().parent)
    assert member_root == REPO_ROOT / member_table.member_dir(member)
    assert member_root == repo_paths.member_root(conftest)
    assert workspace_root == REPO_ROOT


def _workspace(tmp: Path) -> Path:
    (tmp / "pyproject.toml").write_text("[tool.uv.workspace]\nmembers = ['packages/*']\n")
    return tmp


def _ghost(tmp: Path, name: str = "ghost") -> tuple[member_table.Member, Path]:
    ghost = member_table.Member(
        name, f"packages/{name}/src", (name,), f"packages/{name}/tests", ("unit",)
    )
    tests = tmp / ghost.tests_root
    tests.mkdir(parents=True)
    (tmp / "packages" / name / "pyproject.toml").write_text(f"[project]\nname = '{name}'\n")
    copy = tests / "conftest.py"
    copy.write_bytes(_conftest(MEMBERS[0]).read_bytes())
    return ghost, copy


def test_the_conftest_and_repo_paths_agree_for_a_member_that_does_not_exist_yet(
    tmp_path: Path,
) -> None:
    tree = _workspace(tmp_path.resolve())
    ghost, copy = _ghost(tree)
    member_root, workspace_root = _load(copy).find_roots(copy.resolve().parent)
    assert member_root == tree / "packages" / "ghost"
    assert workspace_root == tree
    assert member_root == repo_paths.member_root(copy, root=tree, members=(ghost,))


def test_the_workspace_search_raises_by_name_when_no_ancestor_declares_one(tmp_path: Path) -> None:
    _, copy = _ghost(tmp_path.resolve())  # no workspace root above it
    with pytest.raises(RuntimeError, match=r"no pyproject\.toml declaring \[tool\.uv\.workspace\]"):
        _load(copy).find_roots(copy.resolve().parent)


def test_a_project_file_that_does_not_parse_stops_the_walk_and_is_never_skipped(
    tmp_path: Path,
) -> None:
    tree = _workspace(tmp_path.resolve())
    _, copy = _ghost(tree)
    broken = tree / "packages" / "ghost" / "pyproject.toml"
    broken.write_text("this is = = not toml\n")
    with pytest.raises(RuntimeError, match=r"cannot read .*ghost.*pyproject\.toml"):
        _load(copy).find_roots(copy.resolve().parent)
    # An unreadable file higher up stops it too: a skipped file could carry the walk out of
    # this workspace into another one (this checkout is nested under the main one).
    broken.write_text("[project]\nname = 'ghost'\n")
    (tree / "pyproject.toml").write_text("[tool.uv\n")
    with pytest.raises(RuntimeError, match=r"cannot read"):
        _load(copy).find_roots(copy.resolve().parent)


def test_the_nearest_declaring_ancestor_is_the_workspace_even_under_another(tmp_path: Path) -> None:
    outer = _workspace(tmp_path.resolve())
    inner = outer / "nested"
    inner.mkdir()
    _workspace(inner)
    _, copy = _ghost(inner)
    assert _load(copy).find_roots(copy.resolve().parent)[1] == inner


# --- three regimes ---------------------------------------------------------------------------


def _bare_env() -> dict[str, str]:
    path = os.pathsep.join(str(root) for root in stages.source_paths(REPO_ROOT))
    return {"HOME": os.environ.get("HOME", "/"), "PATH": "/usr/bin:/bin", "PYTHONPATH": path}


def _child_answers(
    member: member_table.Member, *, cwd: Path, args: Sequence[str], report: Path
) -> dict[str, str]:
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", f"--junitxml={report}", *args],
        cwd=cwd,
        env=_bare_env(),
        check=False,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    answers: dict[str, str] = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        if case.get("name") == ROOTS_TEST:
            answers = {p.get("name", ""): p.get("value", "") for p in case.iter("property")}
    assert set(answers) == {"member_root", "workspace_root"}, (member.name, answers)
    return answers


def _expect(member: member_table.Member, answers: dict[str, str]) -> None:
    assert Path(answers["member_root"]) == REPO_ROOT / member_table.member_dir(member)
    assert Path(answers["workspace_root"]) == REPO_ROOT


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_run_whose_only_argument_is_one_members_unit_folder_gets_both_answers(
    member: member_table.Member, tmp_path: Path
) -> None:
    unit = f"{member.tests_root}/unit"
    answers = _child_answers(member, cwd=REPO_ROOT, args=[unit], report=tmp_path / "r.xml")
    _expect(member, answers)


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_the_bare_directory_run_gets_both_answers_from_the_members_own_directory(
    member: member_table.Member, tmp_path: Path
) -> None:
    member_dir = REPO_ROOT / member_table.member_dir(member)
    answers = _child_answers(
        member, cwd=member_dir, args=[Path(member.tests_root).name], report=tmp_path / "r.xml"
    )
    _expect(member, answers)


def test_the_root_run_in_this_tree_gets_both_answers_from_repo_paths() -> None:
    """Regime (a). It holds in the checkout and in the export a stage runs in, because both
    answers are measured from this tree's own marker files, never from the checkout's."""
    for member in MEMBERS:
        expected = REPO_ROOT / member_table.member_dir(member)
        assert repo_paths.member_root(REPO_ROOT / member.tests_root / "unit") == expected
    assert repo_paths.member_root(Path(__file__)) == REPO_ROOT
    assert repo_paths.REPO_ROOT == REPO_ROOT
