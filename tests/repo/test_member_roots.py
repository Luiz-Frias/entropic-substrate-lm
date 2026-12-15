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
  member, no ``VIRTUAL_ENV``, a ``PATH`` of system directories, the stage's source paths);
* the lift: a member directory copied out alone collects and passes its tests, because the
  member root never depends on a workspace; a test that asks for the workspace root there is
  refused by name, and under a workspace the same file answers both roots. "Alone" means the member
  and exactly the members its own project file names as dependencies (brief ruling 12), each
  supplied as a source root and nothing else. The child runs with the interpreter's site
  processing off (``-S``) and the installed packages on ``PYTHONPATH``, so the editable path
  files that would resolve every member of this checkout are never read: an import of a member the
  copy was not given is a ``ModuleNotFoundError``, not a pass through the leak.

The one import beyond the standard library is ``pytest``: a fixture cannot be declared without it.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import shutil
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
import sysconfig
import tomllib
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
ROOTS_TEST = "test_the_member_root_is_this_member"
ROOTS_ASKING_TEST = """
from collections.abc import Callable
from pathlib import Path


def test_roots_asked(
    member_root: Path, workspace_root: Path, record_property: Callable[[str, object], None]
) -> None:
    record_property("member_root", str(member_root))
    record_property("workspace_root", str(workspace_root))
"""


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


# --- the file-length ceiling check is one file too ------------------------------------------

CEILING_CHECK = "test_file_length_ceiling.py"
CEILING_TEST = "test_no_source_file_is_longer_than_the_ceiling"


def _ceiling_check(member: member_table.Member) -> Path:
    (folder,) = member_table.tier_paths("unit", members=[member])
    return REPO_ROOT / folder / CEILING_CHECK


def test_every_member_holds_one_ceiling_check_and_the_copies_are_byte_identical() -> None:
    paths = [_ceiling_check(member) for member in MEMBERS]
    assert len(paths) == len(MEMBERS) == 7
    assert all(path.is_file() for path in paths)
    assert _differing(paths) == []


def test_a_ceiling_check_copy_that_differs_by_one_byte_is_refused(tmp_path: Path) -> None:
    copies = []
    for index in range(3):
        copy = tmp_path / f"m{index}" / CEILING_CHECK
        copy.parent.mkdir()
        copy.write_bytes(_ceiling_check(MEMBERS[0]).read_bytes())
        copies.append(copy)
    assert _differing(copies) == []
    copies[1].write_bytes(copies[1].read_bytes() + b" ")
    assert _differing(copies) == [str(copies[1])]


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_the_ceiling_check_reads_exactly_the_members_source_root_in_the_table(
    member: member_table.Member, tmp_path: Path
) -> None:
    """The directory the check reads, said by the check itself from the member's own directory.

    A check that read the wrong directory, or an empty one, would pass its own assertion on
    nothing; so the root asks the check what it read and compares that with the table.
    """
    member_dir = REPO_ROOT / member_table.member_dir(member)
    check = _ceiling_check(member).relative_to(member_dir).as_posix()
    report = tmp_path / "r.xml"
    done = _run_child(cwd=member_dir, args=[check], report=report, env=_bare_env())
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    source = REPO_ROOT / member.source_root
    assert _properties(report, CEILING_TEST) == {
        "source_directory": str(source),
        "files_read": str(len(list(source.rglob("*.py")))),
    }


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
    module = _load(conftest)
    member_root = module.find_member_root(conftest.resolve().parent)
    assert member_root == REPO_ROOT / member_table.member_dir(member)
    assert member_root == repo_paths.member_root(conftest)
    assert module.find_workspace_root(conftest.resolve().parent) == REPO_ROOT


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
    module = _load(copy)
    member_root = module.find_member_root(copy.resolve().parent)
    assert member_root == tree / "packages" / "ghost"
    assert module.find_workspace_root(copy.resolve().parent) == tree
    assert member_root == repo_paths.member_root(copy, root=tree, members=(ghost,))


def test_the_workspace_search_raises_by_name_only_when_asked_and_none_is_declared(
    tmp_path: Path,
) -> None:
    _, copy = _ghost(tmp_path.resolve())  # no workspace root above it
    module = _load(copy)  # importing resolves nothing: a member loads with no workspace above
    assert module.find_member_root(copy.resolve().parent) == tmp_path.resolve() / "packages/ghost"
    with pytest.raises(RuntimeError, match=r"no pyproject\.toml declaring \[tool\.uv\.workspace\]"):
        module.find_workspace_root(copy.resolve().parent)


def test_the_member_root_search_raises_by_name_when_no_project_file_is_above(
    tmp_path: Path,
) -> None:
    module = _load(_conftest(MEMBERS[0]))
    with pytest.raises(RuntimeError, match=r"no pyproject\.toml at or above"):
        module.find_member_root(tmp_path.resolve() / "nowhere")


def test_a_project_file_that_does_not_parse_stops_the_walk_and_is_never_skipped(
    tmp_path: Path,
) -> None:
    tree = _workspace(tmp_path.resolve())
    _, copy = _ghost(tree)
    broken = tree / "packages" / "ghost" / "pyproject.toml"
    broken.write_text("this is = = not toml\n")
    with pytest.raises(RuntimeError, match=r"cannot read .*ghost.*pyproject\.toml"):
        _load(copy).find_workspace_root(copy.resolve().parent)
    # An unreadable file higher up stops it too: a skipped file could carry the walk out of
    # this workspace into another one (this checkout is nested under the main one).
    broken.write_text("[project]\nname = 'ghost'\n")
    (tree / "pyproject.toml").write_text("[tool.uv\n")
    with pytest.raises(RuntimeError, match=r"cannot read"):
        _load(copy).find_workspace_root(copy.resolve().parent)


def test_the_nearest_declaring_ancestor_is_the_workspace_even_under_another(tmp_path: Path) -> None:
    outer = _workspace(tmp_path.resolve())
    inner = outer / "nested"
    inner.mkdir()
    _workspace(inner)
    _, copy = _ghost(inner)
    assert _load(copy).find_workspace_root(copy.resolve().parent) == inner


# --- three regimes (a member root from each; the workspace root is asked for by the lift) ---


def _bare_env(source_paths: Sequence[Path] | None = None) -> dict[str, str]:
    roots = stages.source_paths(REPO_ROOT) if source_paths is None else source_paths
    path = os.pathsep.join(str(root) for root in roots)
    return {"HOME": os.environ.get("HOME", "/"), "PATH": "/usr/bin:/bin", "PYTHONPATH": path}


def _run_child(
    *, cwd: Path, args: Sequence[str], report: Path, env: dict[str, str], site_closed: bool = False
) -> subprocess.CompletedProcess[str]:
    interpreter = [sys.executable, "-S"] if site_closed else [sys.executable]
    return subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [
            *interpreter,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            f"--junitxml={report}",
            *args,
        ],
        cwd=cwd,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
    )


def _properties(report: Path, test: str) -> dict[str, str]:
    answers: dict[str, str] = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        if case.get("name") == test:
            answers = {p.get("name", ""): p.get("value", "") for p in case.iter("property")}
    return answers


def _child_answers(
    member: member_table.Member, *, cwd: Path, args: Sequence[str], report: Path
) -> dict[str, str]:
    done = _run_child(cwd=cwd, args=args, report=report, env=_bare_env())
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    answers = _properties(report, ROOTS_TEST)
    assert set(answers) == {"member_root"}, (member.name, answers)
    return answers


def _expect(member: member_table.Member, answers: dict[str, str]) -> None:
    assert Path(answers["member_root"]) == REPO_ROOT / member_table.member_dir(member)


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_run_whose_only_argument_is_one_members_unit_folder_gets_the_member_root(
    member: member_table.Member, tmp_path: Path
) -> None:
    unit = f"{member.tests_root}/unit"
    answers = _child_answers(member, cwd=REPO_ROOT, args=[unit], report=tmp_path / "r.xml")
    _expect(member, answers)


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_the_bare_directory_run_gets_the_member_root_from_the_members_own_directory(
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


# --- the lift: a member directory copied out alone ------------------------------------------


def _lift(member: member_table.Member, destination: Path) -> Path:
    """Copy one member's directory to ``destination``; return the copy and nothing else of it."""
    copy = destination / Path(member_table.member_dir(member)).name
    shutil.copytree(
        REPO_ROOT / member_table.member_dir(member),
        copy,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
    )
    return copy


def _inside(member: member_table.Member, copy: Path, row_path: str) -> Path:
    """A path the member table gives as a repo path, taken inside a lifted copy of the member."""
    return copy / Path(row_path).relative_to(member_table.member_dir(member))


def _requirement_name(requirement: str) -> str:
    """The normalized (PEP 503) project name a requirement string starts with."""
    found = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", requirement.strip())
    assert found is not None, requirement
    return re.sub(r"[-_.]+", "-", found.group()).lower()


def _declared_dependencies(member: member_table.Member) -> list[member_table.Member]:
    """The table members the member's own project file names as dependencies, directly."""
    project_file = REPO_ROOT / member_table.member_dir(member) / "pyproject.toml"
    project = tomllib.loads(project_file.read_text(encoding="utf-8"))
    named = {_requirement_name(item) for item in project["project"]["dependencies"]}
    return [other for other in member_table.MEMBERS if other is not member and other.name in named]


def _lift_alone(member: member_table.Member, destination: Path) -> tuple[Path, list[Path]]:
    """The lifted member and the source roots a lone child gets: its own, then its dependencies'."""
    copy = _lift(member, destination)
    roots = [_inside(member, copy, member.source_root)]
    for dependency in _declared_dependencies(member):
        lifted = _lift(dependency, destination)
        roots.append(_inside(dependency, lifted, dependency.source_root))
    return copy, roots


def _lone_env(roots: Sequence[Path]) -> dict[str, str]:
    """The roots, then the installed packages as plain path entries (no path file is read)."""
    installed = [sysconfig.get_paths()["purelib"], sysconfig.get_paths()["platlib"]]
    path = os.pathsep.join([*(str(root) for root in roots), *dict.fromkeys(installed)])
    return {"HOME": os.environ.get("HOME", "/"), "PATH": "/usr/bin:/bin", "PYTHONPATH": path}


def _plant_roots_test(member: member_table.Member, copy: Path) -> Path:
    planted = _inside(member, copy, member.tests_root) / member.kinds[0] / "test_roots_asked.py"
    planted.write_text(ROOTS_ASKING_TEST, encoding="utf-8")
    return planted.relative_to(copy)


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_member_copied_out_alone_collects_and_passes_its_tests(
    member: member_table.Member, tmp_path: Path
) -> None:
    """The member root never depends on a workspace: with none above it the member's tests
    still collect and pass (the parent tip of this lane is the control that already did)."""
    copy, roots = _lift_alone(member, tmp_path.resolve())
    report = tmp_path / "r.xml"
    tests = _inside(member, copy, member.tests_root).relative_to(copy)
    done = _run_child(
        cwd=copy, args=[str(tests)], report=report, env=_lone_env(roots), site_closed=True
    )
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    assert list(ET.parse(report).getroot().iter("testcase")), "the lone copy collected nothing"
    assert _properties(report, ROOTS_TEST) == {"member_root": str(copy)}


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_test_that_asks_a_lone_member_for_the_workspace_root_is_refused_by_name(
    member: member_table.Member, tmp_path: Path
) -> None:
    copy, roots = _lift_alone(member, tmp_path.resolve())
    planted = _plant_roots_test(member, copy)
    done = _run_child(
        cwd=copy,
        args=[str(planted)],
        report=tmp_path / "r.xml",
        env=_lone_env(roots),
        site_closed=True,
    )
    assert done.returncode != 0
    assert "no pyproject.toml declaring [tool.uv.workspace]" in done.stdout


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_the_same_member_under_a_workspace_answers_both_roots(
    member: member_table.Member, tmp_path: Path
) -> None:
    tree = _workspace(tmp_path.resolve())
    copy, roots = _lift_alone(member, tree / "packages")
    planted = _plant_roots_test(member, copy)
    report = tmp_path / "r.xml"
    done = _run_child(
        cwd=copy, args=[str(planted)], report=report, env=_lone_env(roots), site_closed=True
    )
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    assert _properties(report, "test_roots_asked") == {
        "member_root": str(copy),
        "workspace_root": str(tree),
    }


# --- the lone arm supplies exactly the declared members, and nothing else resolves ------------


def test_the_lone_arm_supplies_a_members_declared_dependencies_and_nothing_else(
    tmp_path: Path,
) -> None:
    by_name = {member.name: member for member in MEMBERS}
    expected = {member.name: [] for member in MEMBERS}
    expected["entropic-platform"] = ["entropic-kernel"]
    declared = {
        member.name: [dependency.name for dependency in _declared_dependencies(member)]
        for member in MEMBERS
    }
    assert declared == expected
    platform_copy, roots = _lift_alone(by_name["entropic-platform"], tmp_path.resolve())
    assert [root.relative_to(tmp_path.resolve()).parts[0] for root in roots] == [
        "entropic-platform",
        "entropic-kernel",
    ]
    assert roots[0] == _inside(
        by_name["entropic-platform"], platform_copy, by_name["entropic-platform"].source_root
    )
    assert all(root.is_dir() for root in roots)


@pytest.mark.parametrize(
    ("requirement", "name"),
    [
        ("entropic-kernel", "entropic-kernel"),
        ("Entropic_Kernel>=1.0", "entropic-kernel"),
        ("entropic.kernel[extra]; python_version>'3'", "entropic-kernel"),
        ("entropic-kernel-extra", "entropic-kernel-extra"),
    ],
)
def test_a_dependency_names_a_member_by_its_normalized_name_exactly(
    requirement: str, name: str
) -> None:
    assert _requirement_name(requirement) == name


CONTROL_TEST = """
import importlib.util


def test_resolution() -> None:
    declared = {declared!r}
    undeclared = {undeclared!r}
    assert declared and all(importlib.util.find_spec(name) is not None for name in declared)
    resolved = [name for name in undeclared if importlib.util.find_spec(name) is not None]
    assert resolved == []
"""


def _roots_of(members: Sequence[member_table.Member]) -> set[str]:
    return {root for member in members for root in member.import_roots}


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_in_the_lone_arm_an_undeclared_members_import_root_does_not_resolve(
    member: member_table.Member, tmp_path: Path
) -> None:
    """The control inside the child: the roots it was given resolve, every other one does not."""
    copy, roots = _lift_alone(member, tmp_path.resolve())
    supplied = [member, *_declared_dependencies(member)]
    declared = sorted(_roots_of(supplied))
    undeclared = sorted(_roots_of(member_table.MEMBERS) - set(declared))
    assert undeclared, "a lone arm with nothing undeclared proves nothing"
    # In this session, which has every member, each name resolves: the closure is the child's.
    assert all(importlib.util.find_spec(name) is not None for name in [*declared, *undeclared])
    planted = _inside(member, copy, member.tests_root) / member.kinds[0] / "test_resolution.py"
    planted.write_text(CONTROL_TEST.format(declared=declared, undeclared=undeclared))
    done = _run_child(
        cwd=copy,
        args=[str(planted.relative_to(copy))],
        report=tmp_path / "r.xml",
        env=_lone_env(roots),
        site_closed=True,
    )
    assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]


def _plant_import(member: member_table.Member, copy: Path, statement: str) -> Path:
    planted = _inside(member, copy, member.tests_root) / member.kinds[0] / "test_planted_import.py"
    planted.write_text(f"{statement}\n\n\ndef test_imports() -> None:\n    assert True\n")
    return planted.relative_to(copy)


# (the member whose tests import it, what they import, whether the lone arm supplies it)
PLANTED_IMPORTS = [
    ("entropic-platform", "import entropic_substrate.kernel.identity.reader_manifest", False),
    ("entropic-platform", "import entropic_kernel", True),
    ("entropic-kernel", "import entropic_platform", False),
    ("entropic-kernel", "import entropic_substrate.kernel.identity.reader_manifest", False),
    ("entropic-core", "import entropic_kernel", False),
    ("entropic-core", "import entropic_platform", False),
]


@pytest.mark.parametrize(
    ("owner", "statement", "supplied"),
    PLANTED_IMPORTS,
    ids=[f"{owner}-{statement.split()[-1]}" for owner, statement, _ in PLANTED_IMPORTS],
)
def test_a_test_that_imports_an_undeclared_member_fails_alone_and_a_declared_one_passes(
    owner: str, statement: str, supplied: bool, tmp_path: Path
) -> None:
    member = next(member for member in MEMBERS if member.name == owner)
    imported = statement.removeprefix("import ")
    assert importlib.util.find_spec(imported) is not None, "it must resolve in this session"
    copy, roots = _lift_alone(member, tmp_path.resolve())
    planted = _plant_import(member, copy, statement)
    done = _run_child(
        cwd=copy,
        args=[str(planted)],
        report=tmp_path / "r.xml",
        env=_lone_env(roots),
        site_closed=True,
    )
    if supplied:
        assert done.returncode == 0, done.stdout[-2500:] + done.stderr[-1000:]
    else:
        assert done.returncode != 0
        assert "ModuleNotFoundError" in done.stdout


def test_core_resolves_to_the_residue_not_to_the_core_member() -> None:
    """The residue-resolution assertion of the core member, in the one place a workspace is
    above it: a member copied out alone has no residue to resolve to, by design."""
    core = next(member for member in MEMBERS if member.name == "entropic-core")
    residue = next(member for member in member_table.MEMBERS if member.name == "residue")
    spec = importlib.util.find_spec("entropic_substrate.core")
    assert spec is not None
    assert spec.origin is not None
    origin = Path(spec.origin).resolve()
    expected = REPO_ROOT / residue.source_root / "entropic_substrate" / "core" / "__init__.py"
    assert origin == expected.resolve()
    assert not origin.is_relative_to(REPO_ROOT / member_table.member_dir(core))
