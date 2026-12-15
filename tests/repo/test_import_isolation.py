"""Teeth for ``tests/import_isolation.py``: the path bootstrap that keeps a session on its tree.

``entropic_substrate`` is a PEP 420 namespace: no ``__init__.py`` at its root, so
every directory of that name on ``sys.path`` is a portion of ONE package. A
session started on one tree with the interpreter of another checkout finds that
checkout's source through its editable install, so without a bootstrap the two
sources would merge and the origin check in ``tests/suite_plugin.py`` would refuse
the session (ruling R-ORIGIN, FOR-1897). An export stage was the case that showed
it; since FOR-1898 that stage runs under an interpreter of its own.

These tests pin the decision itself, entry by entry. The real sessions, children
that run the root conftest, are in ``tests/repo/test_suite_plugin.py``.
"""

from __future__ import annotations

import ast
import importlib.metadata
import sys
from pathlib import Path

import pytest

import import_isolation
import repo_paths

MODULE = repo_paths.TESTS_ROOT / "import_isolation.py"
OWNED = ("ownedroot",)


@pytest.fixture
def path_list(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """A ``sys.path`` of the test's own, so the real one is never edited."""
    entries: list[str] = []
    monkeypatch.setattr(sys, "path", entries)
    return entries


def _bare_root(entry: Path, name: str = "ownedroot") -> Path:
    """An entry holding a bare directory of the owned name: a namespace portion."""
    (entry / name).mkdir(parents=True)
    return entry


# --- the module's own shape ---------------------------------------------------


def test_the_module_imports_the_standard_library_only() -> None:
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".", 1)[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported
    assert imported <= set(sys.stdlib_module_names), imported - set(sys.stdlib_module_names)


def test_the_module_never_reads_its_own_location() -> None:
    """It takes the tree and the owned roots from its caller, because a member calls it by name."""
    assert "__file__" not in MODULE.read_text(encoding="utf-8")


def test_the_module_name_shadows_nothing_it_does_not_own() -> None:
    """The stem becomes an owned bare name at the front of the path."""
    stem = MODULE.stem
    assert stem not in sys.stdlib_module_names
    assert stem not in importlib.metadata.packages_distributions()


def test_a_module_that_judges_nothing_is_refused(path_list: list[str], tmp_path: Path) -> None:
    path_list.append(str(_bare_root(tmp_path / "foreign")))
    before = list(path_list)

    with pytest.raises(ValueError, match="no owned import root"):
        import_isolation.prune_foreign_roots(tree=tmp_path / "tree", owned=[])

    assert path_list == before


# --- what the import system would find ------------------------------------------


@pytest.mark.parametrize("shape", ["bare directory", "regular package", "module file"])
def test_every_way_the_import_system_finds_an_owned_root_counts(
    path_list: list[str], tmp_path: Path, shape: str
) -> None:
    tree, foreign = tmp_path / "tree", tmp_path / "foreign"
    tree.mkdir()
    foreign.mkdir()
    if shape == "bare directory":
        (foreign / "ownedroot").mkdir()
    elif shape == "regular package":
        (foreign / "ownedroot").mkdir()
        (foreign / "ownedroot" / "__init__.py").write_text("", encoding="utf-8")
    else:
        (foreign / "ownedroot.py").write_text("", encoding="utf-8")
    path_list[:] = [str(tree), str(foreign)]

    dropped = import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)

    assert dropped == [str(foreign)]
    assert path_list == [str(tree)]


def test_an_entry_that_holds_no_owned_root_is_none_of_its_business(
    path_list: list[str], tmp_path: Path
) -> None:
    tree, other = tmp_path / "tree", tmp_path / "other"
    tree.mkdir()
    (other / "somebody_elses_package").mkdir(parents=True)
    path_list[:] = [str(other), str(tree)]

    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == []
    assert path_list == [str(other), str(tree)]


def test_the_empty_directory_of_a_masked_image_is_a_portion_too(
    path_list: list[str], tmp_path: Path
) -> None:
    """An empty directory named like the root is what a mask mount leaves behind."""
    tree = tmp_path / "tree"
    tree.mkdir()
    path_list[:] = [str(_bare_root(tmp_path / "mask"))]

    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == [str(tmp_path / "mask")]
    assert path_list == []


# --- inside or outside, the way the origin check decides it --------------------


def test_an_entry_inside_the_tree_is_kept_whatever_it_holds(
    path_list: list[str], tmp_path: Path
) -> None:
    tree = tmp_path / "tree"
    inside = _bare_root(tree / "src")
    (inside / "third_party_library.py").write_text("", encoding="utf-8")
    path_list[:] = [str(inside)]

    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == []
    assert path_list == [str(inside)]


def test_a_symlink_into_the_tree_is_kept_and_one_out_of_it_is_dropped(
    path_list: list[str], tmp_path: Path
) -> None:
    """Entries are judged by where their bytes are, never by how the path is spelled."""
    tree, foreign = tmp_path / "tree", tmp_path / "foreign"
    inside = _bare_root(tree / "src")
    _bare_root(foreign)
    into_tree = tmp_path / "spelled_outside"
    into_tree.symlink_to(inside, target_is_directory=True)
    out_of_tree = tree / "spelled_inside"
    out_of_tree.symlink_to(foreign, target_is_directory=True)
    path_list[:] = [str(into_tree), str(out_of_tree)]

    dropped = import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)

    assert dropped == [str(out_of_tree)]
    assert path_list == [str(into_tree)]


def test_a_relative_entry_and_the_empty_string_are_read_against_the_working_directory(
    path_list: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree, foreign = tmp_path / "tree", tmp_path / "foreign"
    tree.mkdir()
    _bare_root(foreign / "nested")
    path_list[:] = ["", "nested"]

    monkeypatch.chdir(tree)
    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == []
    assert path_list == ["", "nested"]

    monkeypatch.chdir(foreign)
    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == ["nested"]
    assert path_list == [""]

    monkeypatch.chdir(foreign / "nested")
    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == [""]
    assert path_list == []


def test_entries_that_are_not_strings_are_left_alone(path_list: list[str], tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    odd: object = Path("not-a-string")
    path_list.append(odd)  # pyright: ignore[reportArgumentType] -- sys.path holds hooks in the wild
    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == []
    assert path_list == [odd]


def test_the_path_is_edited_in_place_and_in_order(path_list: list[str], tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    keep_a, keep_b = tmp_path / "a", tmp_path / "b"
    keep_a.mkdir()
    keep_b.mkdir()
    path_list[:] = [str(keep_a), str(_bare_root(tmp_path / "foreign")), str(keep_b), str(tree)]
    same_object = sys.path

    import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)

    assert sys.path is same_object
    assert path_list == [str(keep_a), str(keep_b), str(tree)]


# --- what an entry holds besides the owned root ----------------------------------


def test_metadata_the_bytecode_cache_and_stray_files_are_not_importable_names(
    path_list: list[str], tmp_path: Path
) -> None:
    """The editable entry holds the root and an ``egg-info``; a Finder file beside it is noise."""
    tree = tmp_path / "tree"
    tree.mkdir()
    entry = _bare_root(tmp_path / "checkout_src")
    (entry / "ownedroot_lm.egg-info").mkdir()
    (entry / "ownedroot_lm-1.0.dist-info").mkdir()
    (entry / "__pycache__").mkdir()
    (entry / ".DS_Store").write_text("", encoding="utf-8")
    (entry / "ownedroot.pth").write_text("", encoding="utf-8")
    (entry / "notes.txt").write_text("", encoding="utf-8")
    path_list.append(str(entry))

    assert import_isolation.prune_foreign_roots(tree=tree, owned=OWNED) == [str(entry)]


@pytest.mark.parametrize(
    "other",
    ["third_party_library.py", "third_party_pkg", "native_ext.cpython-312-darwin.so"],
)
def test_other_importable_code_beside_an_owned_root_refuses_the_session_by_name(
    path_list: list[str], tmp_path: Path, other: str
) -> None:
    """A site-packages directory, or a plain one with code in it: never pruned, never kept."""
    tree = tmp_path / "tree"
    tree.mkdir()
    entry = _bare_root(tmp_path / "mixed")
    if other.startswith("third_party_pkg"):
        (entry / other).mkdir()
    else:
        (entry / other).write_text("", encoding="utf-8")
    path_list[:] = [str(tree), str(entry)]
    before = list(path_list)

    with pytest.raises(import_isolation.ForeignSourceError) as caught:
        import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)

    assert str(entry) in str(caught.value)
    assert other.split(".", 1)[0] in str(caught.value)
    assert "cannot be dropped" in str(caught.value)
    assert path_list == before


@pytest.mark.parametrize("name", ["site-packages", "dist-packages", "plain_directory"])
def test_the_refusal_does_not_depend_on_what_the_directory_is_called(
    path_list: list[str], tmp_path: Path, name: str
) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    entry = _bare_root(tmp_path / name)
    (entry / "numpy_like.py").write_text("", encoding="utf-8")
    path_list.append(str(entry))

    with pytest.raises(import_isolation.ForeignSourceError, match="numpy_like"):
        import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)


def test_an_entry_that_cannot_be_listed_is_refused_and_never_judged_unseen(
    path_list: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = tmp_path / "tree"
    tree.mkdir()
    entry = _bare_root(tmp_path / "foreign")
    path_list.append(str(entry))

    def cannot_list(_directory: Path) -> set[str]:
        raise PermissionError("denied")

    monkeypatch.setattr(import_isolation, "_importable_names", cannot_list)

    with pytest.raises(import_isolation.ForeignSourceError, match="cannot be listed") as caught:
        import_isolation.prune_foreign_roots(tree=tree, owned=OWNED)

    assert str(entry) in str(caught.value)
    assert isinstance(caught.value.__cause__, PermissionError)


def test_the_refusal_is_an_error_and_never_a_skip() -> None:
    """The class carries no pytest marker semantics: only a raise ends the session."""
    assert issubclass(import_isolation.ForeignSourceError, RuntimeError)
    source = MODULE.read_text(encoding="utf-8")
    assert "pytest" not in source
    assert "skip" not in source.lower().replace("no skip", "")


# --- the answer is a list of names ----------------------------------------------------


def test_holds_owned_root_names_what_it_found(tmp_path: Path) -> None:
    entry = _bare_root(tmp_path / "foreign")
    (entry / "other").mkdir()
    assert import_isolation.holds_owned_root(str(entry), ("ownedroot", "absent")) == ["ownedroot"]
    assert import_isolation.holds_owned_root(str(tmp_path / "nowhere"), OWNED) == []


# --- the import caches follow the edit (carried finding 4 of slice 1a) ------------------
#
# MEASURED 2026-12-08 by the local CodeRabbit pass on CPython 3.12.15: a relative entry the
# prune keeps can hold a finder in ``sys.path_importer_cache`` built for an earlier working
# directory. ``importlib.invalidate_caches()`` is what drops it (it asks every cached
# finder to forget and deletes the entries keyed by a relative spelling), so the prune
# ends with it.


class _CountingFinder:
    def __init__(self) -> None:
        self.invalidated = 0

    def invalidate_caches(self) -> None:
        self.invalidated += 1


def test_the_prune_drops_a_finder_primed_for_a_relative_entry(
    path_list: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    primed = _CountingFinder()
    monkeypatch.setattr(sys, "path_importer_cache", {"relative_entry": primed})
    path_list[:] = ["relative_entry"]
    assert import_isolation.prune_foreign_roots(tree=tmp_path, owned=OWNED) == []
    assert "relative_entry" not in sys.path_importer_cache, "a stale finder survived the prune"


def test_the_prune_asks_every_cached_finder_to_forget(
    path_list: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = tmp_path / "kept"
    kept.mkdir()
    finder = _CountingFinder()
    monkeypatch.setattr(sys, "path_importer_cache", {str(kept): finder})
    path_list[:] = [str(kept)]
    import_isolation.prune_foreign_roots(tree=tmp_path, owned=OWNED)
    assert finder.invalidated >= 1


def test_the_prune_invalidates_even_when_it_dropped_nothing_and_kept_everything(
    path_list: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control for the two pins above: they hold on the no-op path, not only after a drop."""
    finder = _CountingFinder()
    monkeypatch.setattr(sys, "path_importer_cache", {str(tmp_path): finder})
    path_list[:] = []
    import_isolation.prune_foreign_roots(tree=tmp_path, owned=OWNED)
    assert finder.invalidated >= 1


# --- the root conftest derives the owned roots from the member table (carried finding 3) ---


def _prune_call(path: Path) -> ast.Call:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "prune_foreign_roots"
    ]
    assert len(calls) == 1, "the conftest must call the prune exactly once"
    return calls[0]


def test_the_conftest_derives_the_owned_roots_from_the_member_table() -> None:
    """A literal list would keep today's one root and miss the next member's, with nothing red."""
    call = _prune_call(repo_paths.TESTS_ROOT / "conftest.py")
    owned = next(keyword.value for keyword in call.keywords if keyword.arg == "owned")
    attributes = {
        (node.value.id, node.attr)
        for node in ast.walk(owned)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
    }
    assert ("member_table", "MEMBERS") in attributes
    assert ("member", "import_roots") in attributes
    assert not [node for node in ast.walk(owned) if isinstance(node, ast.Constant)], (
        "an owned root spelled as a literal"
    )


def test_the_derivation_pin_sees_a_literal(tmp_path: Path) -> None:
    """The control: the pin above is not satisfied by any call to the prune."""
    conftest = tmp_path / "conftest.py"
    conftest.write_text(
        "import import_isolation\n"
        "import_isolation.prune_foreign_roots(tree=ROOT, owned=['entropic_substrate'])\n",
        encoding="utf-8",
    )
    owned = next(kw.value for kw in _prune_call(conftest).keywords if kw.arg == "owned")
    assert [node for node in ast.walk(owned) if isinstance(node, ast.Constant)]
