"""The reader identity has one source and no ambient holder.

Two negative clauses of the door contract, pinned by AST so a violation fails here rather than
passing quietly:

* no environment variable decides what the readers admit, so an ``os.environ`` switch cannot
  skip a mismatch refusal;
* no module-level holder keeps the identity, and nothing memoises its composition, so every
  main composes once and hands the value down explicitly.

The holder clause is checked in four forms, because each of the last three stayed green under
the first: an annotated or composed module-level name, an identity built by hand into an
unannotated constant, a decorated wrapper around a composer anywhere in the source tree, the
tools or the scripts, and a slot filled through ``global`` from inside a function.

Accepted residue, not scanned: a holder on a class or an instance attribute, and a memo kept in
a container that is mutated in place. Both need a value flow analysis that an AST scan cannot
give; the import-cost test beside this one catches the import-time form of either.
"""

from __future__ import annotations

import ast
from pathlib import Path

import repo_paths

_MANIFEST = repo_paths.module_path("entropic_substrate.kernel.identity.reader_manifest")
_COMPOSITION = repo_paths.package_dirs("entropic_substrate.composition")
_READER_GATES = (
    repo_paths.module_path("entropic_substrate.ladder.run.checkpoint"),
    repo_paths.module_path("entropic_substrate.ladder.capture.capture"),
    _MANIFEST,
    repo_paths.module_path("entropic_substrate.composition.reader_root"),
)
_COMPOSERS = frozenset({"load_readers", "compose_readers", "compose_identity"})
_IDENTITY_NAMES = _COMPOSERS | {"ReaderIdentity"}
_IDENTITY_HOME = (_MANIFEST, _COMPOSITION)


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _ambient_environment_uses(tree: ast.Module) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv", "environb"}:
            lines.append(node.lineno)
        if isinstance(node, ast.Name) and node.id in {"environ", "getenv"}:
            lines.append(node.lineno)
        if isinstance(node, ast.ImportFrom) and any(
            alias.name in {"environ", "getenv"} for alias in node.names
        ):
            lines.append(node.lineno)
    return lines


def _names(node: ast.AST) -> set[str]:
    return {
        part.id if isinstance(part, ast.Name) else part.attr
        for part in ast.walk(node)
        if isinstance(part, (ast.Name, ast.Attribute))
    }


def _holders(tree: ast.Module) -> list[int]:
    """Module-level statements that hold or compose an identity at import time."""
    lines: list[int] = []
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and "ReaderIdentity" in _names(node.annotation):
            lines.append(node.lineno)
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.Expr)) and node.value is not None:
            for part in ast.walk(node.value):
                # a composer call, or the identity built by hand: an unannotated constant
                if isinstance(part, ast.Call) and _names(part.func) & _IDENTITY_NAMES:
                    lines.append(node.lineno)
    return sorted(set(lines))


def _decorated_callers(tree: ast.Module) -> list[str]:
    """Functions under any decorator whose body composes: a memo by another name.

    ``_decorated_composers`` guards the composers themselves; this guards a wrapper around
    them, wherever it lives. No decorator is exempt, because an aliased cache cannot be told
    from an innocent one by its name.
    """
    return sorted(
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.decorator_list
        and any(
            isinstance(part, ast.Call) and _names(part.func) & _COMPOSERS
            for statement in node.body
            for part in ast.walk(statement)
        )
    )


# Modules allowed a ``global`` statement, each with its reason. Empty on purpose: the tree has
# none, and a slot filled through ``global`` from inside a function holds a value with no
# module-level statement that names it, which is the one holder the scan above cannot see. A
# module that needs one is added here by a reviewer who has read what the slot holds.
_PERMITTED_GLOBAL_SLOTS: dict[str, str] = {}


def _global_slots(tree: ast.Module) -> list[int]:
    return sorted(node.lineno for node in ast.walk(tree) if isinstance(node, ast.Global))


def _decorated_composers(tree: ast.Module) -> list[str]:
    """The composing functions are plain: any decorator, aliased cache included, is a finding."""
    return [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        and node.name in _COMPOSERS | {"layer_digests", "measure_regime"}
        and node.decorator_list
    ]


def _is_identity_home(path: Path) -> bool:
    return path == _IDENTITY_HOME[0] or any(
        directory in path.parents for directory in _IDENTITY_HOME[1]
    )


def test_no_reader_gate_reads_the_environment() -> None:
    for path in _READER_GATES:
        assert path.is_file(), path
        assert _ambient_environment_uses(_tree(path)) == [], path


def test_nothing_memoises_the_composition() -> None:
    for path in _READER_GATES:
        assert _decorated_composers(_tree(path)) == [], path


def test_no_module_outside_the_identity_home_holds_or_composes_an_identity_at_module_level() -> (
    None
):
    scanned = 0
    for path in repo_paths.python_files(repo_paths.source_roots()):
        if _is_identity_home(path):
            continue
        scanned += 1
        assert _holders(_tree(path)) == [], path
    assert scanned > 100, "the scan found too few modules to mean anything"


def test_the_identity_home_holds_no_identity_at_module_level() -> None:
    for path in (_IDENTITY_HOME[0], *repo_paths.python_files(_IDENTITY_HOME[1])):
        assert _holders(_tree(path)) == [], path


def _scanned_outside_tests() -> list[Path]:
    repo = repo_paths.REPO_ROOT
    return [
        *repo_paths.python_files(repo_paths.source_roots()),
        *sorted((repo / "tools").glob("*.py")),
        *sorted((repo / "scripts").glob("*.py")),
    ]


def test_no_decorated_function_anywhere_composes() -> None:
    found = {
        path.relative_to(repo_paths.REPO_ROOT).as_posix(): names
        for path in _scanned_outside_tests()
        if (names := _decorated_callers(_tree(path)))
    }
    assert found == {}


def test_no_module_declares_a_global_slot() -> None:
    scanned = _scanned_outside_tests()
    assert len(scanned) > 100, "the scan found too few modules to mean anything"
    found = {
        path.relative_to(repo_paths.REPO_ROOT).as_posix(): lines
        for path in scanned
        if (lines := _global_slots(_tree(path)))
    }
    assert set(found) == set(_PERMITTED_GLOBAL_SLOTS), found


def test_the_scans_see_each_disguised_holder() -> None:
    # Each form below held or memoised the identity while the earlier scans stayed green.
    constant = ast.parse("_HELD = ReaderIdentity('0' * 64, 'a', 'b')\n")
    assert _holders(constant) == [1]
    wrapper = ast.parse(
        "import functools\n"
        "@functools.cache\n"
        "def _identity():\n"
        "    return load_readers()\n"
        "def plain():\n"
        "    return load_readers()\n"
    )
    assert _decorated_callers(wrapper) == ["_identity"]
    slot = ast.parse("_SLOT = None\ndef keep(readers):\n    global _SLOT\n    _SLOT = readers\n")
    assert _global_slots(slot) == [3]
    assert _global_slots(ast.parse("_SLOT = None\ndef keep(readers):\n    return readers\n")) == []
