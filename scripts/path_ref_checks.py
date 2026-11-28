#!/usr/bin/env python3
"""Cases the import rewriter must NOT guess at: pure checks for ``path_ref_imports``.

Each function answers one question that a rewrite of a single statement cannot
answer from the mapping alone, so the caller reports the statement instead of
rewriting it:

* ``ambiguous_export``: does ``pkg/__init__.py`` bind a name to something other
  than the submodule of that name?
* ``leftover_root_reference``: after ``import old.mod`` becomes ``import new.mod``
  the file no longer binds ``old``; does it still use the bare name?
* ``stale_relative``: does a relative import still reach the same module after
  the mapping moves the importing file, its target, or only one of them?

Standard library only.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Layout:
    """The repository root and the ``(directory, dotted prefix)`` source roots."""

    root: Path | None
    roots: tuple[tuple[str, str], ...]


def package_init(dotted: str, layout: Layout) -> Path | None:
    """The ``__init__.py`` of a dotted package on disk, or None when there is none."""
    if layout.root is None:
        return None
    for directory, prefix in layout.roots:
        if not prefix:
            relative = dotted
        elif dotted == prefix.rstrip("."):
            relative = ""
        elif dotted.startswith(prefix):
            relative = dotted[len(prefix) :]
        else:
            continue
        candidate = layout.root / directory / relative.replace(".", "/") / "__init__.py"
        if candidate.is_file():
            return candidate
    return None


def _walk_statements(body: Sequence[ast.stmt]) -> list[ast.stmt]:
    """Top-level statements, descending into ``if``/``try``/``with``/loops but not defs."""
    found: list[ast.stmt] = []
    for stmt in body:
        found.append(stmt)
        if isinstance(stmt, ast.If | ast.For | ast.While | ast.With):
            found += _walk_statements(stmt.body)
            found += _walk_statements(getattr(stmt, "orelse", []))
        elif isinstance(stmt, ast.Try):
            for block in (stmt.body, stmt.orelse, stmt.finalbody, *(h.body for h in stmt.handlers)):
                found += _walk_statements(block)
    return found


def _import_source(stmt: ast.ImportFrom, package: str) -> str | None:
    """The module a ``from`` statement in ``package/__init__.py`` imports from."""
    if not stmt.level:
        return stmt.module
    if stmt.level == 1:
        return f"{package}.{stmt.module}" if stmt.module else package
    return None


def _bindings(stmt: ast.stmt, package: str, name: str) -> list[str]:
    """``"submodule"`` or ``"other"`` for each way a statement binds ``name``."""
    kinds: list[str] = []
    if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        if stmt.name == name:
            kinds.append("other")
    elif isinstance(stmt, ast.Assign | ast.AnnAssign | ast.AugAssign):
        targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
        if any(isinstance(n, ast.Name) and n.id == name for t in targets for n in ast.walk(t)):
            kinds.append("other")
    elif isinstance(stmt, ast.Import):
        for alias in stmt.names:
            if (alias.asname or alias.name.split(".")[0]) == name:
                same = alias.asname == name and alias.name == f"{package}.{name}"
                kinds.append("submodule" if same else "other")
    elif isinstance(stmt, ast.ImportFrom):
        for alias in stmt.names:
            if alias.name == "*":  # binds whatever its source exports: not readable here
                kinds.append("other")
            elif (alias.asname or alias.name) == name:
                source = _import_source(stmt, package)
                same = alias.name == name and source == package
                kinds.append("submodule" if same else "other")
    return kinds


def ambiguous_export(layout: Layout, package: str, name: str) -> bool:
    """True when the package initializer binds ``name`` to something but the submodule.

    An initializer that cannot be found, read or parsed is not ambiguous by
    itself, and neither is one that never binds the name (the import system then
    binds the submodule) or binds it by importing exactly that submodule. A star
    import anywhere in the initializer may bind any name, so it is ambiguous.
    """
    init = package_init(package, layout)
    if init is None:
        return False
    try:
        tree = ast.parse(init.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return False
    return any(
        kind == "other"
        for stmt in _walk_statements(tree.body)
        for kind in _bindings(stmt, package, name)
    )


def _chain(name: ast.Name, parents: Mapping[ast.AST, ast.AST]) -> list[str]:
    parts = [name.id]
    node: ast.AST = name
    while isinstance((parent := parents.get(node)), ast.Attribute) and parent.value is node:
        parts.append(parent.attr)
        node = parent
    return parts


def leftover_root_reference(tree: ast.AST, top: str, modules: Mapping[str, str]) -> int | None:
    """Line of a use of the bare name ``top`` that the dotted-token pass cannot repair.

    A use is repaired when some prefix of its attribute chain is a mapped module
    (``old.mod.f`` with ``old.mod`` mapped). Import statements do not count.
    """
    parents = {child: p for p in ast.walk(tree) for child in ast.iter_child_nodes(p)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Name) or node.id != top:
            continue
        chain = _chain(node, parents)
        prefixes = {".".join(chain[:n]) for n in range(1, len(chain) + 1)}
        if not prefixes & set(modules):
            return node.lineno
    return None


def identities(file_module: str, modules: Mapping[str, str]) -> list[tuple[str, str]]:
    """Every ``(old name, new name)`` the file at this dotted name may have under the mapping.

    The sweep runs after a move as well as before it, and the path alone does not
    say which: a name that is a source is about to leave, a name that is a
    destination came from somewhere else, and a name that is both may be either.
    """
    found: list[tuple[str, str]] = []
    if file_module in modules:
        found.append((file_module, modules[file_module]))
    found += [(old, new) for old, new in modules.items() if new == file_module and old != new]
    return found or [(file_module, file_module)]


def stale_relative(
    node: ast.ImportFrom,
    file_module: str,
    *,
    is_init: bool,
    modules: Mapping[str, str],
    kept: frozenset[str],
) -> bool:
    """True when ``from .x import y`` reaches a different module once the mapping applies.

    Judged under every identity the importing file may have; one broken reading is enough.
    """
    return any(
        _stale_as(node, old, new, is_init=is_init, modules=modules, kept=kept)
        for old, new in identities(file_module, modules)
    )


def _stale_as(
    node: ast.ImportFrom,
    old_file: str,
    new_file: str,
    *,
    is_init: bool,
    modules: Mapping[str, str],
    kept: frozenset[str],
) -> bool:
    def target(package_of_file: str) -> str | None:
        parts = package_of_file.split(".") if package_of_file else []
        if node.level - 1 > len(parts):
            return None
        base = parts[: len(parts) - (node.level - 1)]
        return ".".join([*base, *([node.module] if node.module else [])])

    old_package = old_file if is_init else old_file.rpartition(".")[0]
    new_package = new_file if is_init else new_file.rpartition(".")[0]
    before, after = target(old_package), target(new_package)
    if before is None or after is None:
        return False
    module_ok = after == modules.get(before, before)
    for alias in node.names:
        sub = f"{before}.{alias.name}"
        if sub in modules:  # a moved submodule must be found where it now lives
            if f"{after}.{alias.name}" != modules[sub]:
                return True
        elif (sub in kept and after != before) or not module_ok:
            return True
    return False
