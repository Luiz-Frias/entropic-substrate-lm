"""release-please is the only publisher of stable ``vX.Y.Z`` tags; this pins its inputs.

Guard teeth for the manifest-driven release-please setup (``release-please-config.json``,
``.release-please-manifest.json``, ``.github/workflows/release-please.yml``). Every file
that carries the project version must agree with the manifest AND be owned by a
release-please updater, otherwise a release PR bumps one copy and leaves another stale:

- ``pyproject.toml`` ``[project].version``: the python strategy's own updater.
- Python source: NONE. The package ``__version__`` lived in
  ``src/entropic_substrate/__init__.py`` as a ``generic`` extra-file (the python strategy
  probes ``src/<project name>/__init__.py`` for ``entropic-substrate-lm`` and
  ``entropic_substrate_lm`` only, release-please v17.11.2 ``src/strategies/python.ts``).
  RETRACTED 2026-12-05 (FOR-1897): that file is deleted, so ``entropic_substrate`` is a PEP 420
  namespace that several workspace members share; the version's only homes are
  ``pyproject.toml`` and the manifest, and nothing in Python source states or reads it.
- ``uv.lock``: records the editable project's own version. MEASURED 2026-09-28: bumping
  ``pyproject.toml`` to 0.1.1 alone makes ``uv lock --check`` fail ("needs to be updated");
  bumping the one ``uv.lock`` line with it passes. So ``uv.lock`` is a ``toml`` extra-file.
  The jsonpath reads ``@.name.value`` because release-please's TOML parser tags every
  scalar as ``{value, start, end}`` (``src/util/toml-edit.ts``).

The bootstrap SHA must be a full 40-hex commit on this history: release-please stops its
first commit walk there, and a SHA it never meets means walking the whole history.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import member_table
import pytest
import yaml

import repo_paths

REPO = repo_paths.REPO_ROOT
CONFIG_PATH = REPO / "release-please-config.json"
MANIFEST_PATH = REPO / ".release-please-manifest.json"
WORKFLOW_PATH = REPO / ".github" / "workflows" / "release-please.yml"
DELETED_VERSION_HOME = "src/entropic_substrate/__init__.py"


def _config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _manifest_version() -> str:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert list(manifest) == ["."], f"expected a single root package, got {manifest!r}"
    return manifest["."]


def _pyproject() -> dict[str, Any]:
    with (REPO / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)


def _root_package() -> dict[str, Any]:
    packages = _config()["packages"]
    assert list(packages) == ["."], f"expected exactly the root package, got {list(packages)}"
    return packages["."]


def _extra_files() -> list[dict[str, Any]]:
    extra = _root_package().get("extra-files", [])
    assert all(isinstance(e, dict) for e in extra), f"extra-files must be typed objects: {extra}"
    return extra


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)


def test_manifest_version_equals_pyproject_version() -> None:
    assert _manifest_version() == _pyproject()["project"]["version"]


def test_config_is_python_root_package_with_bare_v_tags() -> None:
    config = _config()
    assert config["release-type"] == "python"
    assert config["include-component-in-tag"] is False
    assert _root_package().get("include-component-in-tag", False) is False


def _version_assignments(root: Path, *, base: Path = REPO) -> list[str]:
    """``path:line`` of every ``__version__`` assignment in the Python files under ``root``."""
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
                if isinstance(node, ast.AnnAssign)
                else []
            )
            if any(isinstance(t, ast.Name) and t.id == "__version__" for t in targets):
                found.append(f"{path.relative_to(base).as_posix()}:{node.lineno}")
    return found


def test_the_version_has_no_python_source_home() -> None:
    """The version is stated in pyproject.toml and the manifest, never in Python source."""
    roots = [REPO / package for package in member_table.package_dirs() if (REPO / package).is_dir()]
    assert roots, "no member source root exists; the pin would judge nothing"
    assert [site for root in roots for site in _version_assignments(root)] == []
    assert not (REPO / DELETED_VERSION_HOME).exists()
    python_files = [e for e in _extra_files() if str(e.get("path", "")).endswith(".py")]
    assert python_files == [], (
        f"release-please would rewrite Python source for the version: {python_files}"
    )
    assert not any(e.get("path") == DELETED_VERSION_HOME for e in _extra_files())


def test_the_version_pin_sees_an_assignment_under_a_source_root(tmp_path: Path) -> None:
    """The control: the scan finds what it is there to find, plain or annotated."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "one.py").write_text('__version__ = "1.0"\n', encoding="utf-8")
    (tmp_path / "pkg" / "two.py").write_text('__version__: str = "1.0"\n', encoding="utf-8")
    (tmp_path / "pkg" / "three.py").write_text('version = "1.0"\n', encoding="utf-8")
    sites = _version_assignments(tmp_path, base=tmp_path)
    assert len(sites) == 2


def test_uv_lock_project_version_is_owned_and_matches_manifest() -> None:
    name = _pyproject()["project"]["name"]
    with (REPO / "uv.lock").open("rb") as f:
        lock = tomllib.load(f)
    versions = [p.get("version") for p in lock["package"] if p["name"] == name]
    assert versions == [_manifest_version()], versions
    expected = {
        "type": "toml",
        "path": "uv.lock",
        "jsonpath": f"$.package[?(@.name.value=='{name}')].version",
    }
    assert expected in _extra_files()


# --- one version for the whole workspace (R24) ----------------------------------------
#
# Each member carries a STATIC version equal to the root's. Release-please keeps its one
# package row ("."): it bumps the root through the python strategy, and every member's
# own project file and uv.lock row through an extra-file, or the first release PR would
# leave seven stale versions and a lock `uv lock --check` refuses.


def _members() -> list[member_table.Member]:
    return [member for member in member_table.MEMBERS if member.name != "residue"]


def _project_file(member: member_table.Member) -> Path:
    """The member's own pyproject.toml: the parent of its source root."""
    return REPO / Path(member.source_root).parent / "pyproject.toml"


def _member_project(member: member_table.Member) -> dict[str, Any]:
    return tomllib.loads(_project_file(member).read_text(encoding="utf-8"))["project"]


def test_every_member_has_a_static_version_equal_to_the_roots() -> None:
    members = _members()
    assert members, "no member row exists; the pin would judge nothing"
    root_version = _pyproject()["project"]["version"]
    wrong: list[str] = []
    for member in members:
        project = _member_project(member)
        assert "dynamic" not in project, f"{member.name} derives its version at build time"
        assert project["name"] == member.name
        if project.get("version") != root_version:
            wrong.append(f"{member.name}: {project.get('version')!r} != {root_version!r}")
    assert wrong == []


def test_every_member_version_and_lock_row_is_owned_by_an_extra_file() -> None:
    extra = _extra_files()
    missing: list[str] = []
    for member in _members():
        relative = _project_file(member).relative_to(REPO).as_posix()
        project_file = {"type": "toml", "path": relative, "jsonpath": "$.project.version"}
        lock_row = {
            "type": "toml",
            "path": "uv.lock",
            "jsonpath": f"$.package[?(@.name.value=='{member.name}')].version",
        }
        missing += [
            f"{member.name}: {entry}" for entry in (project_file, lock_row) if entry not in extra
        ]
    assert missing == []
    assert list(_config()["packages"]) == ["."], "one release lane: members add no package row"


def test_every_member_row_in_the_lock_is_at_the_roots_version() -> None:
    with (REPO / "uv.lock").open("rb") as f:
        lock = tomllib.load(f)
    rows = {package["name"]: package.get("version") for package in lock["package"]}
    root_version = _pyproject()["project"]["version"]
    first_party = {_pyproject()["project"]["name"], *(member.name for member in _members())}
    assert sorted(name for name in rows if name in first_party) == sorted(first_party)
    assert {name: rows[name] for name in first_party} == dict.fromkeys(first_party, root_version)


def test_no_member_source_states_a_version() -> None:
    """The version lives in the project files and the manifest only (R24)."""
    for member in _members():
        source = REPO / member.source_root
        assert _version_assignments(source) == [], member.name


def test_bootstrap_sha_is_a_full_sha() -> None:
    sha = _config()["bootstrap-sha"]
    assert re.fullmatch(r"[0-9a-f]{40}", sha), f"bootstrap-sha must be a full 40-hex SHA: {sha!r}"


def test_bootstrap_sha_is_an_ancestor_of_head() -> None:
    shallow = _git("rev-parse", "--is-shallow-repository").stdout.strip()
    if shallow != "false":
        pytest.skip(f"shallow or unreadable clone (is-shallow={shallow!r}): history absent")
    sha = _config()["bootstrap-sha"]
    exists = _git("cat-file", "-e", f"{sha}^{{commit}}")
    assert exists.returncode == 0, f"bootstrap-sha {sha} is not a commit here: {exists.stderr}"
    ancestor = _git("merge-base", "--is-ancestor", sha, "HEAD")
    assert ancestor.returncode == 0, f"bootstrap-sha {sha} is not an ancestor of HEAD"


def test_changelog_sections_use_only_commit_types_the_schema_admits() -> None:
    pattern = _pyproject()["tool"]["commitizen"]["customize"]["schema_pattern"]
    admitted = set(re.search(r"\(\?:\(\?:([a-z|]+)\)", pattern).group(1).split("|"))  # type: ignore[union-attr]
    sections = _config()["changelog-sections"]
    types = [s["type"] for s in sections]
    assert set(types) <= admitted, set(types) - admitted
    assert len(types) == len(set(types)), types


def test_workflow_runs_the_action_on_main_with_both_files() -> None:
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    triggers = workflow[True] if True in workflow else workflow["on"]  # YAML 1.1 reads `on` as True
    assert triggers["push"]["branches"] == ["main"]
    steps = [s for job in workflow["jobs"].values() for s in job["steps"]]
    action = [
        s for s in steps if str(s.get("uses", "")).startswith("googleapis/release-please-action@")
    ]
    assert len(action) == 1, action
    # The action is pinned to a full commit SHA, never a mutable tag (review on
    # PR #306, 2026-09-28): `v5.0.0` is a lightweight tag on this commit, and
    # a moved tag would otherwise change what runs with `contents: write`.
    ref = str(action[0]["uses"]).split("@", 1)[1]
    assert re.fullmatch(r"[0-9a-f]{40}", ref), f"action must be SHA-pinned, got {ref!r}"
    inputs = action[0]["with"]
    assert inputs["config-file"] == CONFIG_PATH.name
    assert inputs["manifest-file"] == MANIFEST_PATH.name
