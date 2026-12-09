"""p0 packaging door (frozen_after: p13): pins that ``[tool.setuptools.packages.find]``
auto-discovers the five ruled empty layer packages with zero edits to its own
config (DN-17 -- 'Packaging collapses to a pin: `where = ["src"]` already
auto-discovers nested packages. Assert, do not edit.'), and that the
basedpyright / pre-commit include regexes for src+scripts stay aligned so a
future divergence between them is caught here rather than silently in CI.
"""

from __future__ import annotations

import re
import tomllib

import member_table
from setuptools import find_namespace_packages

import repo_paths

_REPO_ROOT = repo_paths.REPO_ROOT
# The root project is the residue's row of the member table: its build config discovers
# packages under that row's source root, so both that root and its package come from the row.
_RESIDUE = next(member for member in member_table.MEMBERS if member.name == "residue")
_SRC = _REPO_ROOT / _RESIDUE.source_root
_SRC_ROOT = _SRC / _RESIDUE.import_roots[0]

_FROZEN_NEW_LAYER_PACKAGES = (
    "entropic_substrate.composition",
    "entropic_substrate.core",
    "entropic_substrate.historical",
    "entropic_substrate.kernel",
    "entropic_substrate.ladder",
)


def _discovered_packages_from_tree() -> tuple[str, ...]:
    """Derive the set of packages by walking the tree: the namespace root
    ``entropic_substrate`` itself (a PEP 420 namespace since 2026-12-05, so it
    carries no __init__.py), and every directory under it that carries one,
    converted to dotted package names. This replaces the frozen tuple: it
    survives a p3 quarantine move (when __legacy/ and shims appear) and the
    five layer markers without touching this test file."""
    packages: set[str] = {_SRC_ROOT.name} if _SRC_ROOT.is_dir() else set()
    for init_py in sorted(_SRC_ROOT.rglob("__init__.py")):
        if "__pycache__" in init_py.parts:
            continue
        rel = init_py.parent.relative_to(_SRC)
        dotted = ".".join(rel.parts)
        packages.add(dotted)
    return tuple(sorted(packages))


def _pyproject() -> dict:
    with (_REPO_ROOT / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)


def _precommit_basedpyright_files_pattern() -> re.Pattern[str]:
    """Locate the basedpyright hook's own `files:` regex in
    .pre-commit-config.yaml without a YAML parse dependency shift -- a plain
    line scan anchored on the hook id, matching how this file's own comment
    cites the pin. Bounded to THIS hook's block (up to the next `- id:` or
    end of file) so a later hook's `files:` key -- hadolint's, further down --
    is never mistaken for basedpyright's own."""
    precommit_text = (_REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    hook_start = re.search(r"-\s*id:\s*basedpyright\b", precommit_text)
    assert hook_start is not None, "basedpyright hook not found in .pre-commit-config.yaml"
    next_hook = re.search(r"\n\s*-\s*id:\s*\S+", precommit_text[hook_start.end() :])
    block_end = hook_start.end() + next_hook.start() if next_hook else len(precommit_text)
    block = precommit_text[hook_start.start() : block_end]
    match = re.search(r"files:\s*(\S+)", block)
    assert match is not None, "basedpyright hook has no files: key in .pre-commit-config.yaml"
    return re.compile(match.group(1))


class TestPackagesFindDiscoversTheFiveLayerMarkers:
    def test_packages_find_config_is_unedited_where_src(self) -> None:
        config = _pyproject()
        find_cfg = config["tool"]["setuptools"]["packages"]["find"]
        assert find_cfg == {"where": [_RESIDUE.source_root]}, (
            "packages.find config changed -- DN-17 rules this collapses to a "
            "pin, never an edit; a real change here is a DECISION"
        )

    def test_the_build_backend_discovers_namespaces_for_this_config(self) -> None:
        """``packages.find`` in pyproject.toml defaults to namespace discovery
        (setuptools 83.0.0, locked); the root has no __init__.py, so a config
        that switched it off would ship nothing of this tree."""
        find_cfg = _pyproject()["tool"]["setuptools"]["packages"]["find"]
        assert find_cfg.get("namespaces", True) is True

    def test_discovery_over_the_live_tree_includes_the_namespace_root_and_all_five_layers(
        self,
    ) -> None:
        discovered = set(find_namespace_packages(where=str(_SRC)))
        missing = ({_SRC_ROOT.name, *_FROZEN_NEW_LAYER_PACKAGES}) - discovered
        assert not missing, f"packages not discovered: {sorted(missing)}"

    def test_discovery_over_the_live_tree_matches_the_derived_completeness_check(self) -> None:
        discovered = tuple(sorted(find_namespace_packages(where=str(_SRC))))
        expected = _discovered_packages_from_tree()
        assert discovered == expected, (
            f"namespace discovery diverged from walk-derived set: "
            f"missing {sorted(set(expected) - set(discovered))}, "
            f"extra {sorted(set(discovered) - set(expected))}"
        )
        assert set(_FROZEN_NEW_LAYER_PACKAGES) <= set(expected), (
            "five layer markers missing from derived set"
        )


class TestBasedpyrightAndPrecommitIncludeRegexesStayAligned:
    """basedpyright's [tool.basedpyright].include and the pre-commit mirror
    hook's `files:` regex both claim to cover src/entropic_substrate + scripts.
    This asserts they still agree, without editing .pre-commit-config.yaml
    (operator ask-first)."""

    def test_pyproject_basedpyright_include_is_exactly_the_source_roots_and_scripts(self) -> None:
        """Exact, not a superset: a root the table dropped must leave the include too."""
        config = _pyproject()
        include = config["tool"]["basedpyright"]["include"]
        derived = [member.source_root for member in member_table.MEMBERS] + ["scripts"]
        assert sorted(include) == sorted(derived)
        assert len(set(include)) == len(include)

    def test_precommit_basedpyright_files_regex_matches_the_same_tree(self) -> None:
        pattern = _precommit_basedpyright_files_pattern()
        assert pattern.match("src/entropic_substrate/checkpoint.py")
        assert pattern.match("scripts/run_exit_gate.py")
        assert not pattern.match("tests/repo/test_packaging_identity.py")

    def test_precommit_basedpyright_files_regex_covers_every_member_source_root(self) -> None:
        """Derived from the member table, so a member added later is covered or this goes red."""
        pattern = _precommit_basedpyright_files_pattern()
        for member in member_table.MEMBERS:
            rel = f"{member.source_root}/{member.import_roots[0]}/__init__.py"
            assert pattern.match(rel), (
                f"{rel} (member {member.name!r}) not covered by the basedpyright files regex"
            )

    def test_precommit_basedpyright_files_regex_covers_the_five_new_layer_markers(self) -> None:
        pattern = _precommit_basedpyright_files_pattern()
        for pkg in ("kernel", "core", "ladder", "historical", "composition"):
            rel = f"{_RESIDUE.source_root}/{_RESIDUE.import_roots[0]}/{pkg}/__init__.py"
            assert pattern.match(rel), f"{rel} not covered by the basedpyright files regex"
