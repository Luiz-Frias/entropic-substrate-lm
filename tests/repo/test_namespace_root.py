"""The import root is a PEP 420 namespace, and what that leans on stays true.

Ruling D36 and FOR-1897: ``src/entropic_substrate/__init__.py`` is gone so that
every workspace member can put a directory under the same import root. Python
merges directories into one package only when none of them holds an
``__init__.py`` at that level, so these tests pin the property itself (on disk,
not in git, because a re-created file is untracked until someone adds it), the
resolver that used to lean on the file, and the image smoke that the namespace
would otherwise leave running the image's own stale copy.

Every child interpreter that asserts on portions, file origins or the resolver
starts with ``-S`` (no site path files) and an explicit ``PYTHONPATH`` built from
the tree under test and ``tmp_path``. An editable install in the environment, or
the checkout a throwaway export was cut from, therefore never adds a portion.
"""

from __future__ import annotations

import ast
import os
import subprocess  # nosec B404 -- this interpreter, fixed argv
import sys
from pathlib import Path

import member_table
import ship_scope

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
ROOT_NAME = "entropic_substrate"
# The path inside the frozen image where its own regular copy of the package lives.
IMAGE_COPY = "/usr/local/lib/python3.12/dist-packages/entropic_substrate"
MASK_MOUNT = f"--mount type=tmpfs,destination={IMAGE_COPY},ro=true,notmpcopyup"
IMAGE_REFERENCE = '"$(uv run python scripts/logger_smoke.py image-ref)"'


def _run(code: str, *path: Path) -> list[str]:
    """Run ``code`` in a bare interpreter whose import path is exactly ``path``; its stdout lines."""
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    env["PYTHONPATH"] = os.pathsep.join(str(entry) for entry in path)
    done = subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no site path files
        [sys.executable, "-S", "-c", code],
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return done.stdout.splitlines()


def _portion(directory: Path, *modules: str, regular: bool = False) -> Path:
    """A directory holding one portion of the root, with the given modules; returns the entry."""
    (directory / ROOT_NAME).mkdir(parents=True)
    for module in modules:
        (directory / ROOT_NAME / f"{module}.py").write_text("VALUE = 1\n", encoding="utf-8")
    if regular:
        (directory / ROOT_NAME / "__init__.py").write_text("", encoding="utf-8")
    return directory


def _root_files(source_roots: list[Path]) -> list[Path]:
    """Every ``__init__.py`` directly inside a directory named like the root, on disk."""
    found: list[Path] = []
    for source in source_roots:
        if not source.is_dir():
            continue
        for candidate in sorted(source.rglob(ROOT_NAME)):
            if candidate.is_dir() and (candidate / "__init__.py").exists():
                found.append(candidate / "__init__.py")
    return found


# --- the property, on disk ---------------------------------------------------------


def test_no_member_source_root_holds_an_init_file_at_the_namespace_level() -> None:
    """Read from the filesystem for every member: an untracked file counts."""
    members = [m for m in member_table.MEMBERS if ROOT_NAME in m.import_roots]
    assert members, "no member owns the root; the pin would judge nothing"
    sources = [REPO_ROOT / member.source_root for member in members]
    assert all((source / ROOT_NAME).is_dir() for source in sources)
    assert _root_files(sources) == []


def test_the_scan_sees_a_planted_init_file_even_when_it_is_untracked(tmp_path: Path) -> None:
    """The control: the scan is not satisfied by an empty search."""
    _portion(tmp_path / "src", "module")
    assert _root_files([tmp_path / "src"]) == []
    (tmp_path / "src" / ROOT_NAME / "__init__.py").write_text("", encoding="utf-8")
    assert _root_files([tmp_path / "src"]) == [tmp_path / "src" / ROOT_NAME / "__init__.py"]


# --- the property, in an interpreter -------------------------------------------------


def test_the_live_root_has_no_file_and_one_portion_per_contributing_directory() -> None:
    source = REPO_ROOT / "src"
    lines = _run(
        f"import {ROOT_NAME} as root\nprint(root.__file__)\nprint(*root.__path__, sep='\\n')",
        source,
    )
    assert lines[0] == "None"
    assert [Path(line) for line in lines[1:]] == [source / ROOT_NAME]


def test_a_second_directory_on_the_path_contributes_a_module_to_the_root(tmp_path: Path) -> None:
    first = _portion(tmp_path / "first", "from_first")
    second = _portion(tmp_path / "second", "from_second")
    code = (
        f"import {ROOT_NAME}.from_first as one\n"
        f"import {ROOT_NAME}.from_second as two\n"
        f"import {ROOT_NAME} as root\n"
        "print(one.VALUE, two.VALUE, len(root.__path__), root.__file__)"
    )

    assert _run(code, first, second) == ["1 1 2 None"]
    assert _run(code, second, first) == ["1 1 2 None"]


def test_a_regular_package_planted_at_the_root_hides_the_other_directory(tmp_path: Path) -> None:
    """The other arm: with an ``__init__.py`` at the root the second directory is invisible."""
    planted = _portion(tmp_path / "planted", "from_first", regular=True)
    second = _portion(tmp_path / "second", "from_second")
    code = (
        f"import {ROOT_NAME}.from_first\n"
        "try:\n"
        f"    import {ROOT_NAME}.from_second\n"
        "except ModuleNotFoundError:\n"
        "    print('hidden')\n"
        "else:\n"
        "    print('visible')\n"
    )

    assert _run(code, planted, second) == ["hidden"]
    assert _run(code, second, planted) == ["hidden"]


# --- the resolver, with more than one contributor ---------------------------------------


def test_the_resolver_answers_the_same_with_an_empty_portion_before_and_after_the_tree(
    tmp_path: Path,
) -> None:
    """The mask topology of the image: the real tree plus an empty directory of the same name."""
    source = (REPO_ROOT / "src").resolve()
    mask = tmp_path / "mask"
    (mask / ROOT_NAME).mkdir(parents=True)
    code = (
        f"from {ROOT_NAME}.kernel.runtime import paths\n"
        "print(paths.source_root())\nprint(paths.repo_root())"
    )

    for order in ((mask, source), (source, mask)):
        assert _run(code, *order) == [str(source), str(source.parent)]


def test_a_contributor_listed_first_never_moves_the_resolvers_answer(tmp_path: Path) -> None:
    """A second member's directory is a portion; only the residue's kernel layer anchors."""
    source = (REPO_ROOT / "src").resolve()
    planted = _portion(tmp_path / "planted", "other_member_module")
    code = (
        f"from {ROOT_NAME}.kernel.runtime import paths\n"
        f"import {ROOT_NAME} as root\n"
        "print(paths.source_root())\nprint(root.__path__[0])"
    )

    answer, first_portion = _run(code, planted, source)

    assert answer == str(source)
    assert Path(first_portion) == planted / ROOT_NAME, "the planted portion was not listed first"


def test_the_resolver_anchor_is_the_kernel_layer_of_the_residue() -> None:
    """Moving the anchor out of the residue needs a re-anchor; this fails until it has one."""
    from entropic_substrate import kernel
    from entropic_substrate.kernel.runtime import paths

    residue = next(member for member in member_table.MEMBERS if member.name == "residue")
    home = (REPO_ROOT / residue.source_root / ROOT_NAME / "kernel").resolve()
    assert kernel.__file__ is not None
    assert Path(kernel.__file__).resolve().parent == home
    assert paths.source_root() == (REPO_ROOT / residue.source_root).resolve()
    assert paths.repo_root() == REPO_ROOT.resolve()


# --- the recipes ---------------------------------------------------------------------------


def _comment_block_above(justfile: str, recipe: str) -> str:
    lines = justfile.splitlines()
    header = next(
        index
        for index, line in enumerate(lines)
        if line.startswith(f"{recipe}:") or line.startswith(f"@{recipe}:")
    )
    block: list[str] = []
    for line in reversed(lines[:header]):
        if not line.startswith("#"):
            break
        block.append(line)
    return "\n".join(reversed(block))


def test_the_logger_smoke_masks_the_images_own_copy_of_the_package() -> None:
    """The image ships a regular copy; a regular package beats any namespace portion, so the
    mounted tree is imported only when that copy is hidden (MEASURED 2026-12-05: without the
    mask the image resolved the root to its own file and ignored the mount)."""
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    recipe = ship_scope.recipe_text(justfile, "logger-smoke-image")

    assert recipe.count("podman run") == 1, "one container, never two"
    assert recipe.count(MASK_MOUNT) == 1
    assert recipe.index(MASK_MOUNT) < recipe.index(IMAGE_REFERENCE), (
        "podman reads options only before the image reference"
    )
    assert recipe.index("-v ") < recipe.index(MASK_MOUNT), "the tree is mounted, then the mask"
    for forbidden in ("||", "--ignore", "skip", "exit 0", "|| true"):
        assert forbidden not in recipe, f"the recipe must fail, never skip: {forbidden!r}"
    assert "type=tmpfs" in recipe, "an empty mount that needs no directory in a fresh clone"
    assert "notmpcopyup" in recipe, "podman copies the image's directory into a tmpfs by default"
    assert "__init__.py" not in recipe, "never a placeholder file"
    why = _comment_block_above(justfile, "logger-smoke-image")
    assert "regular package beats a namespace portion" in why
    assert "MEASURED" in why


def test_the_lint_imports_echo_prints_every_portion_and_names_no_root_file() -> None:
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    recipe = ship_scope.recipe_text(justfile, "lint-imports")
    assert "*entropic_substrate.__path__" in recipe
    assert "__file__" not in recipe


# --- the resolver's static import (carried finding 3 of slice 1a) ------------------------


def test_the_resolver_binds_its_anchor_by_a_static_import_and_never_by_the_module_table() -> None:
    """``from entropic_substrate import kernel`` is grimp-visible; ``sys.modules`` is not.

    The import-contract tools read import statements. An anchor taken from the module
    table would work at run time and be invisible to every contract, so the edge from the
    runtime layer to the kernel layer would exist on no graph.
    """
    paths_file = REPO_ROOT / "src" / ROOT_NAME / "kernel" / "runtime" / "paths.py"
    tree = ast.parse(paths_file.read_text(encoding="utf-8"))
    static = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == ROOT_NAME
        and node.level == 0
        and [alias.name for alias in node.names] == ["kernel"]
    ]
    assert len(static) == 1
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert "sys" not in names, "the module imports sys: a module-table lookup is possible"
    assert "modules" not in attributes
    assert "import_module" not in names | attributes


# --- the namespace directories the members share, derived (plan row D36) -----------------


def shared_directories(source_roots: list[Path]) -> dict[str, list[Path]]:
    """Each directory (relative to its source root) that two or more roots contribute to.

    Read from the filesystem, so a planted file counts even before git knows it. A
    ``__pycache__`` is not a package directory.
    """
    contributors: dict[str, list[Path]] = {}
    for source in source_roots:
        if not source.is_dir():
            continue
        for directory in sorted(path for path in source.rglob("*") if path.is_dir()):
            relative = directory.relative_to(source)
            if "__pycache__" in relative.parts or any(
                part.endswith(".egg-info") for part in relative.parts
            ):
                continue
            contributors.setdefault(relative.as_posix(), []).append(directory)
    return {name: dirs for name, dirs in sorted(contributors.items()) if len(dirs) >= 2}


def test_no_directory_two_members_share_holds_an_init_file() -> None:
    """Computed from the table and the disk, not spelled: a regular package in ONE member hides
    every other member's directory of that name whole, and a scan of the root level alone would
    never see it at ``series/``."""
    sources = [REPO_ROOT / member.source_root for member in member_table.MEMBERS]
    shared = shared_directories(sources)
    assert ROOT_NAME in shared
    assert len(shared[ROOT_NAME]) == len(
        [m for m in member_table.MEMBERS if ROOT_NAME in m.import_roots]
    )
    assert f"{ROOT_NAME}/series" in shared, "the series members contribute one directory each"
    planted = [
        directory / "__init__.py"
        for directories in shared.values()
        for directory in directories
        if (directory / "__init__.py").exists()
    ]
    assert planted == [], "a regular package where members share a directory hides the others"


def test_the_shared_directory_scan_sees_a_regular_package_at_any_depth(tmp_path: Path) -> None:
    """The control: the pin above is not satisfied by looking at the root level only."""
    for member in ("one", "two"):
        (tmp_path / member / ROOT_NAME / "series" / member).mkdir(parents=True)
    roots = [tmp_path / "one", tmp_path / "two"]
    shared = shared_directories(roots)
    assert sorted(shared) == [ROOT_NAME, f"{ROOT_NAME}/series"]
    (tmp_path / "one" / ROOT_NAME / "series" / "__init__.py").write_text("", encoding="utf-8")
    held = [
        directory / "__init__.py"
        for directories in shared.values()
        for directory in directories
        if (directory / "__init__.py").exists()
    ]
    assert held == [tmp_path / "one" / ROOT_NAME / "series" / "__init__.py"]
