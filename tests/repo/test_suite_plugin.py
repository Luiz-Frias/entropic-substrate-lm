"""Teeth for ``tests/suite_plugin.py``: the suite's cross-cutting jobs, as a plugin.

``tests/conftest.py`` used to BE those jobs: the host suite lock, git
isolation, RNG and thread pinning, the loguru sinks. A conftest only reaches
the tests under its own folder, and the platform refactor gives each member a
tests root of its own, so the jobs move into a plugin module that the root
conftest loads today and a member can load by name tomorrow (the kernel
member's ``testing`` extra, plan horizon M4).

The plugin also carries one new job, the origin probe. A stage that runs in a
throwaway export of a commit files its result under that commit's tree. That
is only honest if the code under test was loaded FROM the export. An editable
install, or a member whose source root the path bootstrap does not know,
resolves to the live checkout instead, and the record then vouches for bytes
the run never executed. The probe refuses a session in which any module the
tree owns was loaded from outside the tree pytest was started in.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess  # nosec B404 -- this interpreter, fixed pytest argv
import sys
from pathlib import Path
from types import ModuleType

import pytest

import repo_paths
import suite_plugin

pytestmark = pytest.mark.unit

REPO_ROOT = repo_paths.REPO_ROOT
CONFTEST = repo_paths.TESTS_ROOT / "conftest.py"
PLUGIN = repo_paths.TESTS_ROOT / "suite_plugin.py"
# The one fixture the root conftest keeps: test DATA for this tree's tests, not
# a cross-cutting job, so it does not travel with the plugin.
CONFTEST_FIXTURES = {"sample_bytes"}
HEAVY = {"torch", "loguru", "entropic_substrate"}


def _top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".", 1)[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".", 1)[0])
    return names


def _functions(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


# --- the jobs left the conftest ----------------------------------------------


def test_the_root_conftest_only_bootstraps_paths_and_loads_the_plugin() -> None:
    assert _functions(CONFTEST) == CONFTEST_FIXTURES
    tree = ast.parse(CONFTEST.read_text(encoding="utf-8"))
    declared = [
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "pytest_plugins"
            for target in node.targets
        )
    ]
    assert declared == [["suite_plugin"]]


def test_neither_the_conftest_nor_the_plugin_imports_heavy_packages_at_module_level() -> None:
    """torch and loguru load where a fixture uses them, never at plugin import."""
    assert _top_level_imports(CONFTEST) & HEAVY == set()
    assert _top_level_imports(PLUGIN) & HEAVY == set()


def test_the_plugin_carries_every_job_the_conftest_had() -> None:
    assert {
        "pytest_configure",
        "pytest_unconfigure",
        "_isolate_callers_git_context",
        "_deterministic",
        "_configure_logging",
        "_first_party_origin",
    } <= _functions(PLUGIN)


def test_the_plugin_is_loaded_in_this_very_session(pytestconfig: pytest.Config) -> None:
    assert pytestconfig.pluginmanager.has_plugin("suite_plugin")
    assert pytestconfig.pluginmanager.get_plugin("suite_plugin") is suite_plugin


# --- the origin probe: the decision ------------------------------------------


def _module(name: str, file: str | None, *, search: list[str] | None = None) -> ModuleType:
    module = ModuleType(name)
    module.__file__ = file
    if search is not None:
        module.__path__ = search
    return module


def test_a_module_the_tree_owns_but_loaded_from_elsewhere_is_foreign(tmp_path: Path) -> None:
    tree, live = tmp_path / "export", tmp_path / "live"
    modules = {
        "pkg": _module("pkg", f"{tree}/src/pkg/__init__.py"),
        "pkg.inside": _module("pkg.inside", f"{tree}/src/pkg/inside.py"),
        "pkg.outside": _module("pkg.outside", f"{live}/src/pkg/outside.py"),
        "helpers": _module("helpers", f"{live}/tests/support/helpers.py"),
        "torch": _module("torch", f"{live}/site-packages/torch/__init__.py"),  # not owned
        "builtin_like": _module("builtin_like", None),
        "gone": None,
    }
    assert suite_plugin.foreign_modules(
        modules, root=tree, owned={"pkg", "helpers", "builtin_like"}
    ) == [
        f"helpers ({live}/tests/support/helpers.py)",
        f"pkg.outside ({live}/src/pkg/outside.py)",
    ]


def test_a_namespace_package_with_a_portion_outside_the_tree_is_foreign(tmp_path: Path) -> None:
    """Five members will share one namespace root; a stray portion is the hazard."""
    tree, live = tmp_path / "export", tmp_path / "live"
    inside = _module("shared", None, search=[f"{tree}/a/src/shared", f"{tree}/b/src/shared"])
    stray = _module("shared", None, search=[f"{tree}/a/src/shared", f"{live}/b/src/shared"])
    assert suite_plugin.foreign_modules({"shared": inside}, root=tree, owned={"shared"}) == []
    assert suite_plugin.foreign_modules({"shared": stray}, root=tree, owned={"shared"}) == [
        f"shared ({live}/b/src/shared)"
    ]


def test_a_symlink_out_of_the_tree_does_not_hide_where_the_bytes_are(tmp_path: Path) -> None:
    tree, live = tmp_path / "export", tmp_path / "live"
    (live / "pkg").mkdir(parents=True)
    (live / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tree / "src").mkdir(parents=True)
    (tree / "src" / "pkg").symlink_to(live / "pkg", target_is_directory=True)
    module = _module("pkg", f"{tree}/src/pkg/__init__.py")
    assert suite_plugin.foreign_modules({"pkg": module}, root=tree, owned={"pkg"}) == [
        f"pkg ({tree}/src/pkg/__init__.py)"
    ]


def test_the_owned_names_are_the_import_roots_and_the_bare_helper_modules() -> None:
    owned = suite_plugin.owned_names(REPO_ROOT)
    assert {
        "entropic_substrate",
        "suite_plugin",
        "suite_lock",
        "repo_paths",
        "member_table",
    } <= owned
    assert "torch" not in owned
    assert "pytest" not in owned
    assert suite_plugin.owned_names(REPO_ROOT / "no-such-tree") == {"entropic_substrate"}


def test_this_session_loaded_nothing_it_owns_from_outside_the_tree(
    pytestconfig: pytest.Config,
) -> None:
    """The control: the probe passes on an honest session, with real modules to judge."""
    root = pytestconfig.rootpath
    owned = suite_plugin.owned_names(root)
    judged = [name for name in sys.modules if name.split(".", 1)[0] in owned]
    assert len(judged) > 5, "the probe judged almost nothing, so its pass says nothing"
    assert suite_plugin.foreign_modules(sys.modules, root=root, owned=owned) == []


# --- the origin probe: a real session -----------------------------------------


def _tree(tmp_path: Path, *, with_source: bool) -> Path:
    """A minimal tree shaped like this repository, optionally with its own source."""
    tree = tmp_path / "tree"
    (tree / "tests" / "unit").mkdir(parents=True)
    (tree / "scripts").mkdir()
    (tree / "pyproject.toml").write_text(
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = ["--import-mode=importlib"]\n',
        encoding="utf-8",
    )
    for name in ("conftest.py", "suite_plugin.py", "suite_lock.py", "xdist_policy.py"):
        shutil.copy(repo_paths.TESTS_ROOT / name, tree / "tests" / name)
    shutil.copy(REPO_ROOT / "scripts" / "member_table.py", tree / "scripts" / "member_table.py")
    (tree / "tests" / "unit" / "test_one.py").write_text(
        "def test_one() -> None:\n    assert True\n", encoding="utf-8"
    )
    if with_source:
        shutil.copytree(
            REPO_ROOT / "src", tree / "src", ignore=shutil.ignore_patterns("__pycache__")
        )
    return tree


def _session(tree: Path, *, pythonpath: Path) -> subprocess.CompletedProcess[str]:
    env = {
        key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "PYTEST_"))
    }
    env["PYTHONPATH"] = str(pythonpath)
    return subprocess.run(  # nosec B603 -- this interpreter, fixed pytest argv
        [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider"],
        cwd=tree,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name(
    tmp_path: Path,
) -> None:
    tree = _tree(tmp_path, with_source=False)

    done = _session(tree, pythonpath=REPO_ROOT / "src")

    assert done.returncode != 0, done.stdout[-2000:]
    assert "loaded from outside the tree under test" in done.stdout
    assert f"entropic_substrate.kernel.runtime.logging ({REPO_ROOT / 'src'}" in done.stdout
    # The test itself passes; the session is what is refused, when it ends.
    assert "1 error" in done.stdout.splitlines()[-1]


def test_the_same_session_passes_when_the_tree_carries_its_own_source(tmp_path: Path) -> None:
    """The control for the refusal above: same tree, same test, source inside."""
    tree = _tree(tmp_path, with_source=True)

    done = _session(tree, pythonpath=tree / "src")

    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-1000:]
    assert done.stdout.splitlines()[-1].startswith("1 passed")
