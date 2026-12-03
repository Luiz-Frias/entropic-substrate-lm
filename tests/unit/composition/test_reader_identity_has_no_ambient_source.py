"""The reader identity has one source and no ambient holder.

Two negative clauses of the door contract, pinned by AST so a violation fails here rather than
passing quietly:

* no environment variable decides what the readers admit, so an ``os.environ`` switch cannot
  skip a mismatch refusal;
* no module-level holder keeps the identity, and nothing memoises its composition, so every
  main composes once and hands the value down explicitly.
"""

from __future__ import annotations

import ast
from pathlib import Path

import repo_paths

_SRC = repo_paths.REPO_ROOT / "src" / "entropic_substrate"
_READER_GATES = (
    _SRC / "ladder" / "run" / "checkpoint.py",
    _SRC / "ladder" / "capture" / "capture.py",
    _SRC / "kernel" / "identity" / "reader_manifest.py",
    _SRC / "composition" / "reader_root.py",
)
_COMPOSERS = frozenset({"load_readers", "compose_readers", "compose_identity"})
_IDENTITY_HOME = (_SRC / "kernel" / "identity" / "reader_manifest.py", _SRC / "composition")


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
                if isinstance(part, ast.Call) and _names(part.func) & _COMPOSERS:
                    lines.append(node.lineno)
    return lines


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
    return path == _IDENTITY_HOME[0] or _IDENTITY_HOME[1] in path.parents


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
    for path in sorted(_SRC.rglob("*.py")):
        if _is_identity_home(path):
            continue
        scanned += 1
        assert _holders(_tree(path)) == [], path
    assert scanned > 100, "the scan found too few modules to mean anything"


def test_the_identity_home_holds_no_identity_at_module_level() -> None:
    for path in (_IDENTITY_HOME[0], *sorted(_IDENTITY_HOME[1].rglob("*.py"))):
        assert _holders(_tree(path)) == [], path
