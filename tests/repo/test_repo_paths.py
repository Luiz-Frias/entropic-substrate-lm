"""``repo_paths.REPO_ROOT`` is the one definition of the repository root for tests.

Before the tests/ tree was split into folders, 71 test modules derived the
root from their own depth (``Path(__file__).resolve().parents[1]``). That
encodes the directory layout in every file, so moving a file silently
re-points it. The root is now found by marker, not by depth.
"""

from __future__ import annotations

import ast
import os
import re
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths


def test_root_is_the_directory_holding_the_project_markers() -> None:
    root = repo_paths.REPO_ROOT
    assert (root / "pyproject.toml").is_file()
    assert all(path.is_dir() for path in repo_paths.source_roots())
    assert all(path.is_dir() for path in repo_paths.tests_roots())
    assert (repo_paths.TESTS_ROOT / "conftest.py").is_file()


def test_root_is_independent_of_the_calling_file_depth() -> None:
    here = Path(__file__).resolve()
    assert repo_paths.REPO_ROOT in here.parents
    assert here.parents[1] != repo_paths.REPO_ROOT, (
        "this file sits two levels down; depth-1 must not be the root"
    )


def test_find_root_refuses_a_tree_without_the_marker(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"pyproject\.toml"):
        repo_paths.find_root(tmp_path / "a" / "b")


# Exempt by exact repo-relative path, never by file name: seven member conftests and seven member
# tests share names with each other, and a name key would exempt every one of them.
_DEPTH_EXEMPT = frozenset({"tests/support/repo_paths.py", "tests/conftest.py"})
_OWN_RELATIVE = Path(__file__).resolve().relative_to(repo_paths.REPO_ROOT).as_posix()


def _depth_offenders(files: list[Path], *, root: Path) -> list[str]:
    own_file = re.compile(r"(?<![.\w])__file__")
    offenders: list[str] = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        if relative in _DEPTH_EXEMPT or relative == _OWN_RELATIVE:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Subscript | ast.Attribute | ast.Call):
                continue
            text = ast.unparse(node)
            if not own_file.search(text):
                continue
            if isinstance(node, ast.Call):
                # os.path.dirname applied twice or more over __file__ is the same depth
                # arithmetic spelled as a call chain; one dirname is the file's own directory.
                chained = ast.unparse(node.func).split(".")[-1] == "dirname" and (
                    len(re.findall(r"(?<![.\w])(?:[\w.]*\.)?dirname\(", text)) >= 2
                )
                if chained:
                    offenders.append(f"{relative}:{node.lineno}")
            elif (isinstance(node, ast.Subscript) and ".parents[" in text) or text.endswith(
                ".parent.parent"
            ):
                offenders.append(f"{relative}:{node.lineno}")
    return list(dict.fromkeys(offenders))


def test_no_test_module_derives_the_root_from_its_own_depth() -> None:
    files = repo_paths.python_files(repo_paths.tests_roots())
    assert any("packages/" in path.as_posix() for path in files), "member tests are not scanned"
    assert _depth_offenders(files, root=repo_paths.REPO_ROOT) == []


def test_a_member_test_that_derives_its_root_from_its_depth_is_refused(tmp_path: Path) -> None:
    planted = tmp_path / "packages" / "m" / "tests" / "unit" / "test_x.py"
    planted.parent.mkdir(parents=True)
    planted.write_text("from pathlib import Path\nM = Path(__file__).resolve().parents[2]\n")
    assert _depth_offenders([planted], root=tmp_path) == ["packages/m/tests/unit/test_x.py:2"]


@pytest.mark.parametrize(
    "spelling",
    [
        "os.path.dirname(os.path.dirname(__file__))",
        "os.path.dirname(os.path.dirname(os.path.abspath(__file__)))",
        "os.path.dirname(os.path.dirname(os.path.dirname(__file__)))",
        "dirname(dirname(__file__))",
    ],
)
def test_a_dirname_chain_over_the_files_own_path_is_refused(tmp_path: Path, spelling: str) -> None:
    planted = tmp_path / "packages" / "m" / "tests" / "unit" / "test_x.py"
    planted.parent.mkdir(parents=True)
    planted.write_text(f"import os\nfrom os.path import dirname\nM = {spelling}\n")
    assert _depth_offenders([planted], root=tmp_path) == ["packages/m/tests/unit/test_x.py:3"]


def test_a_single_dirname_over_the_file_is_its_own_directory_not_depth(tmp_path: Path) -> None:
    planted = tmp_path / "packages" / "m" / "tests" / "unit" / "test_x.py"
    planted.parent.mkdir(parents=True)
    planted.write_text("import os\nM = os.path.dirname(os.path.abspath(__file__))\n")
    assert _depth_offenders([planted], root=tmp_path) == []


def test_a_member_file_named_like_an_exempt_file_is_not_exempt(tmp_path: Path) -> None:
    for relative in ("packages/m/tests/conftest.py", "packages/m/tests/support/repo_paths.py"):
        planted = tmp_path / relative
        planted.parent.mkdir(parents=True)
        planted.write_text("from pathlib import Path\nM = Path(__file__).parent.parent\n")
        assert _depth_offenders([planted], root=tmp_path) == [f"{relative}:2"]


# --- the root of the member a path belongs to -----------------------------------------------


def test_the_member_root_of_a_path_under_each_members_roots_is_that_members_directory() -> None:
    for member in member_table.MEMBERS:
        expected = repo_paths.REPO_ROOT / member_table.member_dir(member)
        for root in (member.source_root, member.tests_root):
            candidate = repo_paths.REPO_ROOT / root / "deep" / "x.py"
            assert repo_paths.member_root(candidate) == expected, (member.name, root)
            assert repo_paths.member_root(repo_paths.REPO_ROOT / root) == expected


def test_the_member_root_of_a_residue_path_is_the_workspace_root() -> None:
    root = repo_paths.REPO_ROOT
    assert repo_paths.member_root(root / "src" / "entropic_substrate" / "x.py") == root
    assert repo_paths.member_root(root / "tests" / "repo" / "x.py") == root
    assert repo_paths.member_root(root / "scripts" / "x.py") == root
    assert repo_paths.member_root(Path(__file__)) == root
    assert repo_paths.member_root(root) == root


def test_the_residue_directory_is_never_the_answer_for_a_path_under_another_member() -> None:
    """The residue's ``'.'`` is a prefix of every path; a first-match lookup answers it for all."""
    kernel = member_table.Member("k", "packages/k/src", ("k",), "packages/k/tests", ("unit",))
    residue = member_table.MEMBERS[0]
    tree = repo_paths.REPO_ROOT
    for order in ((residue, kernel), (kernel, residue)):
        answer = repo_paths.member_root(tree / "packages/k/tests/unit/t.py", members=order)
        assert answer == tree / "packages" / "k", order
        assert repo_paths.member_root(tree / "tests/unit/t.py", members=order) == tree


def test_a_hypothetical_member_is_answered_through_the_members_argument(tmp_path: Path) -> None:
    ghost = member_table.Member("g", "packages/g/src", ("g",), "packages/g/tests", ("unit",))
    candidate = tmp_path / "packages" / "g" / "src" / "g" / "m.py"
    assert repo_paths.member_root(candidate, root=tmp_path, members=(ghost,)) == (
        tmp_path / "packages" / "g"
    )
    with pytest.raises(ValueError, match=r"no member directory"):
        repo_paths.member_root(candidate, root=tmp_path, members=())


def test_a_path_outside_the_workspace_has_no_member_root(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"not under the workspace root"):
        repo_paths.member_root(tmp_path / "x.py")


# --- the roots a guard scans come from the table ------------------------------------------


def test_the_scanned_roots_are_the_table_rows_under_the_workspace_root() -> None:
    assert repo_paths.source_roots() == tuple(
        repo_paths.REPO_ROOT / m.source_root for m in member_table.MEMBERS
    )
    assert repo_paths.tests_roots() == tuple(
        repo_paths.REPO_ROOT / m.tests_root for m in member_table.MEMBERS
    )
    assert repo_paths.TESTS_ROOT == repo_paths.tests_roots()[0]
    assert repo_paths.tests_roots(members=()) == ()


def test_a_file_planted_under_any_members_source_root_is_listed(tmp_path: Path) -> None:
    ghost = member_table.Member("g", "packages/g/src", ("g",), "packages/g/tests", ("unit",))
    members = (member_table.MEMBERS[0], ghost)
    for relative in ("src/entropic_substrate/a.py", "packages/g/src/g/b.py"):
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_text("X = 1\n")
    listed = repo_paths.python_files(repo_paths.source_roots(root=tmp_path, members=members))
    assert [path.relative_to(tmp_path).as_posix() for path in listed] == [
        "packages/g/src/g/b.py",
        "src/entropic_substrate/a.py",
    ]
    assert repo_paths.python_files([tmp_path / "absent"]) == []


# --- a named package is resolved through the table ----------------------------------------


def _members() -> tuple[member_table.Member, ...]:
    def row(name: str, root: str) -> member_table.Member:
        return member_table.Member(
            name, f"packages/{name}/src", (root,), f"packages/{name}/tests", ("unit",)
        )

    return (row("a", "shared"), row("b", "shared"), row("c", "solo"))


def _touch(root: Path, *relatives: str) -> None:
    for relative in relatives:
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text("X = 1\n")


def test_a_name_under_no_member_is_refused_by_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"'nowhere'"):
        repo_paths.package_dirs("nowhere.sub", root=tmp_path, members=_members())


def test_a_package_that_exists_nowhere_fails_naming_it(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"package 'solo\.gone' exists under no member"):
        repo_paths.package_dirs("solo.gone", root=tmp_path, members=_members())


def test_the_portions_of_a_namespace_are_all_returned(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/a/src/shared/x/m.py", "packages/b/src/shared/x/n.py")
    found = repo_paths.package_dirs("shared.x", root=tmp_path, members=_members())
    assert [path.relative_to(tmp_path).as_posix() for path in found] == [
        "packages/a/src/shared/x",
        "packages/b/src/shared/x",
    ]
    files = repo_paths.package_files("shared.x", root=tmp_path, members=_members())
    assert [path.name for path in files] == ["m.py", "n.py"]


def test_a_regular_package_split_across_two_members_is_refused_naming_both(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/a/src/shared/x/__init__.py", "packages/b/src/shared/x/n.py")
    with pytest.raises(RuntimeError, match=r"split across regular directories.*a/src.*b/src"):
        repo_paths.package_dirs("shared.x", root=tmp_path, members=_members())


def test_a_single_regular_package_resolves_to_its_one_directory(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/c/src/solo/__init__.py")
    assert repo_paths.package_dirs("solo", root=tmp_path, members=_members()) == (
        tmp_path / "packages/c/src/solo",
    )


def test_a_package_directory_emptied_of_python_files_is_refused(tmp_path: Path) -> None:
    (tmp_path / "packages/c/src/solo/sub").mkdir(parents=True)
    (tmp_path / "packages/c/src/solo/sub/notes.txt").write_text("not python\n")
    with pytest.raises(RuntimeError, match=r"package 'solo\.sub' holds no Python file"):
        repo_paths.package_files("solo.sub", root=tmp_path, members=_members())


def test_the_live_namespace_resolves_to_every_portion_and_the_residue_core_to_one() -> None:
    portions = repo_paths.package_dirs("entropic_substrate")
    assert len(portions) == sum(
        "entropic_substrate" in m.import_roots for m in member_table.MEMBERS
    )
    assert len(repo_paths.package_dirs("entropic_substrate.core")) == 1
    assert repo_paths.package_files("entropic_substrate.core")


def test_a_module_resolves_to_its_one_file_whichever_member_holds_it(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/c/src/solo/__init__.py", "packages/a/src/shared/leaf.py")
    assert repo_paths.module_path("solo", root=tmp_path, members=_members()) == (
        tmp_path / "packages/c/src/solo/__init__.py"
    )
    assert repo_paths.module_path("shared.leaf", root=tmp_path, members=_members()) == (
        tmp_path / "packages/a/src/shared/leaf.py"
    )


def test_a_module_that_is_missing_or_doubled_or_under_no_member_is_refused(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/a/src/shared/leaf.py", "packages/b/src/shared/leaf.py")
    with pytest.raises(RuntimeError, match=r"module 'shared\.leaf' is 2 files"):
        repo_paths.module_path("shared.leaf", root=tmp_path, members=_members())
    with pytest.raises(RuntimeError, match=r"module 'shared\.gone' is 0 files"):
        repo_paths.module_path("shared.gone", root=tmp_path, members=_members())
    with pytest.raises(ValueError, match=r"no member holds the import root of 'nowhere\.x'"):
        repo_paths.module_path("nowhere.x", root=tmp_path, members=_members())


def test_the_live_residue_module_resolves() -> None:
    path = repo_paths.module_path("entropic_substrate.kernel.identity.reader_manifest")
    assert path.is_file()
    assert path.is_relative_to(repo_paths.source_roots()[0])
    assert path.parts[-3:] == ("kernel", "identity", "reader_manifest.py")


def test_a_keyed_scan_names_each_file_by_its_path_below_the_import_root(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/a/src/shared/x/m.py", "packages/b/src/shared/x/sub/n.py")
    keyed = repo_paths.package_files_keyed("shared.x", root=tmp_path, members=_members())
    assert sorted(keyed) == ["x/m.py", "x/sub/n.py"]
    assert keyed["x/sub/n.py"] == tmp_path / "packages/b/src/shared/x/sub/n.py"


def test_a_key_two_portions_produce_is_refused_and_an_empty_package_too(tmp_path: Path) -> None:
    _touch(tmp_path, "packages/a/src/shared/x/m.py", "packages/b/src/shared/x/m.py")
    with pytest.raises(RuntimeError, match=r"key 'x/m\.py' of 'shared\.x' is produced by"):
        repo_paths.package_files_keyed("shared.x", root=tmp_path, members=_members())
    (tmp_path / "packages/c/src/solo/empty").mkdir(parents=True)
    with pytest.raises(RuntimeError, match=r"holds no Python file"):
        repo_paths.package_files_keyed("solo.empty", root=tmp_path, members=_members())


def test_the_child_source_path_lists_every_members_source_root_in_table_order(
    tmp_path: Path,
) -> None:
    expected = [str(path) for path in repo_paths.source_roots()]
    assert repo_paths.source_path().split(os.pathsep) == expected
    # one rule, two statements: the stage driver's source paths must be the same roots, in order
    stage_expected = [str(path) for path in stages.source_paths(repo_paths.REPO_ROOT)]
    assert repo_paths.source_path().split(os.pathsep) == stage_expected
    assert len(expected) == len(member_table.MEMBERS)
    assert repo_paths.source_path(root=tmp_path).split(os.pathsep)[0] == str(tmp_path / "src")
    ghost = member_table.Member("g", "packages/g/src", ("g",), "packages/g/tests", ("unit",))
    assert repo_paths.source_path(root=tmp_path, members=(ghost,)) == str(
        tmp_path / "packages/g/src"
    )
    assert repo_paths.source_path(members=()) == ""
