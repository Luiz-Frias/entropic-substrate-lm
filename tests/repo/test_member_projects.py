"""Every member's project file says the same few things, and says nothing it must not.

A member directory is a project of its own (``packages/<name>/pyproject.toml``) under the
root's one lockfile. These pins are derived from the member table, never listed by name,
and each fails in the safe direction: a member that grows a setting this file refuses is a
decision, not a drift.

Why the refusals matter, MEASURED 2026-12-08 with pytest 9.1.1 and ruff 0.16.1 on scratch
members:

* a ``[tool.pytest.ini_options]`` table in a member moves pytest's ``rootdir`` to the member,
  so a run that selects one member's unit folder (the commit stage can) would leave the root's
  ``--strict-markers --import-mode=importlib`` behind; without one the root's configuration
  governs from any member directory;
* a ``[tool.ruff]`` table in a member replaces the root's rules for its files: the same
  unused import was an error under the root and passed under a member table selecting E only.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path
from typing import Any

import member_table
import pytest

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
ROOT_NAME = "entropic_substrate"
MEMBERS = [member for member in member_table.MEMBERS if member.name != "residue"]
REFUSED_TABLES = (("tool", "pytest"), ("tool", "ruff"), ("tool", "uv"))
REFUSED_FILES = ("pytest.ini", ".pytest.ini", "tox.ini", "setup.cfg", "ruff.toml", ".ruff.toml")


def _project_file(member: member_table.Member) -> Path:
    return REPO_ROOT / member_table.member_dir(member) / "pyproject.toml"


def _load(path: Path) -> dict[str, Any]:
    return tomllib.loads(path.read_text(encoding="utf-8"))


ROOT = _load(REPO_ROOT / "pyproject.toml")


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_member_has_a_project_file_that_names_it(member: member_table.Member) -> None:
    project = _load(_project_file(member))["project"]
    assert project["name"] == member.name
    assert project["requires-python"] == ROOT["project"]["requires-python"]


# The exact dependency table: what each member declares, and why. Every row not named is empty.
# A declared, unused dependency fails the member's own deptry run (DEP002), so a row exists only
# where the member imports the dependency.
DECLARED_DEPENDENCIES: dict[str, list[str]] = {
    # Plan ruling 3 of the spec door (the platform's one workspace edge) and R14: the platform
    # depends on the kernel and on no other member. The root's [tool.uv.sources] already
    # declares the kernel as a workspace source, so the member adds no table of its own.
    "entropic-platform": ["entropic-kernel"],
}


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_member_declares_nothing_it_does_not_import_yet(member: member_table.Member) -> None:
    """A declared, unused dependency fails the member's own deptry run (DEP002)."""
    expected = DECLARED_DEPENDENCIES.get(member.name, [])
    assert _load(_project_file(member))["project"]["dependencies"] == expected


def test_the_dependency_table_names_only_members_and_never_the_residue() -> None:
    names = {member.name for member in MEMBERS}
    assert set(DECLARED_DEPENDENCIES) <= names
    assert all(set(declared) <= names for declared in DECLARED_DEPENDENCIES.values())
    assert DECLARED_DEPENDENCIES == {"entropic-platform": ["entropic-kernel"]}


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_member_uses_the_roots_build_backend_and_the_simple_src_layout(
    member: member_table.Member,
) -> None:
    config = _load(_project_file(member))
    assert config["build-system"] == ROOT["build-system"]
    setuptools = config["tool"]["setuptools"]
    assert setuptools["package-dir"] == {"": "src"}, "any other layout installs an import hook"
    assert setuptools["packages"]["find"] == {"where": ["src"]}
    assert Path(member.source_root).name == "src"


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_member_carries_no_table_that_would_move_the_roots_regime(
    member: member_table.Member,
) -> None:
    config = _load(_project_file(member))
    held = [".".join(path) for path in REFUSED_TABLES if path[1] in config.get(path[0], {})]
    assert held == []
    present = [name for name in REFUSED_FILES if list((_project_file(member).parent).rglob(name))]
    assert present == []


def test_no_configuration_file_of_another_regime_sits_anywhere_under_packages() -> None:
    found = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for name in REFUSED_FILES
        for path in (REPO_ROOT / "packages").rglob(name)
    )
    assert found == []


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_namespace_member_tells_deptry_the_namespace_is_first_party(
    member: member_table.Member,
) -> None:
    """Plan row D26: without it a member importing its own namespace is reported DEP003."""
    deptry = _load(_project_file(member)).get("tool", {}).get("deptry", {})
    if ROOT_NAME in member.import_roots:
        assert deptry.get("known_first_party") == [ROOT_NAME]
    else:
        assert "known_first_party" not in deptry


@pytest.mark.parametrize("member", MEMBERS, ids=lambda member: member.name)
def test_a_members_type_check_table_restates_the_roots_strict_settings(
    member: member_table.Member,
) -> None:
    mine = _load(_project_file(member))["tool"]["basedpyright"]
    root = ROOT["tool"]["basedpyright"]
    assert mine["typeCheckingMode"] == root["typeCheckingMode"] == "strict"
    assert mine["pythonVersion"] == root["pythonVersion"]
    assert mine["include"] == ["src"]


def test_the_roots_dev_group_and_sources_name_every_member_and_only_them() -> None:
    names = sorted(member.name for member in MEMBERS)
    dev = [entry for entry in ROOT["dependency-groups"]["dev"] if isinstance(entry, str)]
    assert sorted(name for name in dev if name in names) == names
    sources = ROOT["tool"]["uv"]["sources"]
    assert sorted(sources) == names
    assert all(value == {"workspace": True} for value in sources.values())
    assert ROOT["tool"]["uv"]["workspace"] == {"members": ["packages/*"]}


def test_an_installed_member_is_a_static_path_file_and_never_an_import_hook() -> None:
    """The path bootstrap edits ``sys.path`` only; a meta-path finder it cannot see would load
    this checkout's member code from an export (tests/import_isolation.py)."""
    site = [Path(entry) for entry in sys.path if entry.endswith("site-packages")]
    assert site, "no site-packages entry: the pin would judge nothing"
    stems = {member.name.replace("-", "_") for member in MEMBERS}
    finders = sorted(
        path.name
        for directory in site
        for path in directory.glob("__editable___*_finder.py")
        if any(path.name.startswith(f"__editable___{stem}") for stem in stems)
    )
    assert finders == []
