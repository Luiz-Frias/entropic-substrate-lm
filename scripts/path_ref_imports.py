#!/usr/bin/env python3
"""The dotted half of ``rewrite_path_refs``: module names and import statements.

``rewrite_path_refs`` takes ONE mapping of old file path to new file path. A
move also changes every dotted name the file answered to, and those cannot be
found by text alone (``from pkg import sub`` never spells ``pkg.sub``). Two
pieces live here, both derived from that one mapping:

* ``module_map``: old dotted module name to new, from the path pairs and the
  SOURCE ROOTS that say where a dotted name starts. The old side's roots come
  from ``member_table.MEMBERS``; the new side may sit in a root the table does
  not hold yet (``extra_roots``). A mapped ``.py`` path under no known root is
  refused by name: a rewriter that skipped it would report clean over a name
  it never looked at.
* ``rewrite_imports``: the three import forms of one Python file, by ``ast``
  with exact source-span edits, so comments, layout and ``# noqa`` outside the
  touched names stay byte-identical.

    form A        ``import old.mod [as m]``               -> ``import new.mod [as m]``
    form B        ``from old.mod import a [as b]``        -> ``from new.mod import ...``
    form B-sub    ``from old.pkg import sub [as s]`` where ``old/pkg/sub.py`` moves:
                  each name is imported from where it now lives; a statement
                  whose names land in different modules is split, ``as`` aliases
                  are kept, and a renamed leaf keeps the old local name bound
                  (``from new.pkg2 import newleaf as sub``).

Dotted names in strings, comments and other files are the caller's token rule.
Standard library only (plus the member table beside it).
"""

from __future__ import annotations

import ast
import keyword
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import member_table
from path_ref_checks import (
    Layout,
    ambiguous_export,
    leftover_root_reference,
    stale_relative,
)

FORM_IMPORT = "import"
FORM_FROM = "from"
FORM_SUBMODULE = "from-submodule"


class MappingError(ValueError):
    """The path mapping cannot be turned into dotted names without guessing."""


class UnknownSourceRootError(MappingError):
    """A mapped ``.py`` path sits under no known source root."""


class InvalidModuleNameError(MappingError):
    """A mapped module would get a dotted name no import statement can spell."""


class AmbiguousPackageMoveError(MappingError):
    """A package ``__init__.py`` is paired with a directory its siblings did not move to."""


def source_roots(extra: Sequence[str] = ()) -> tuple[tuple[str, str], ...]:
    """``(directory, dotted prefix)`` pairs: where a dotted module name starts.

    A source root contributes names relative to itself. A tests root is imported
    as a package (``tests.unit.x``), so it keeps its own name as the prefix.
    """
    roots = [(member.source_root, "") for member in member_table.MEMBERS]
    roots += [
        (member.tests_root, member.tests_root.rsplit("/", 1)[-1] + ".")
        for member in member_table.MEMBERS
    ]
    roots += [(root.strip("/"), "") for root in extra]
    return tuple(roots)


def module_name(path: str, roots: Sequence[tuple[str, str]]) -> str:
    """The dotted module a ``.py`` path answers to, by its longest source root."""
    best = max(
        (root for root in roots if path.startswith(f"{root[0]}/")),
        key=lambda root: len(root[0]),
        default=None,
    )
    if best is None:
        known = ", ".join(directory for directory, _ in roots)
        message = f"{path}: under no known source root ({known}); pass --source-root DIR"
        raise UnknownSourceRootError(message)
    directory, prefix = best
    parts = path[len(directory) + 1 : -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts.pop()
    return (prefix + ".".join(parts)).rstrip(".")


def _check_package_pairs(pairs: Mapping[str, str]) -> None:
    """Refuse an ``__init__.py`` pair its sibling files contradict.

    ``git diff -M`` pairs identical blobs arbitrarily, and the empty
    ``__init__.py`` files of different packages are identical. MEASURED: six
    packages moved together, each ``__init__.py`` paired with another package's
    new directory while its own modules went elsewhere. Such a pair would send
    every ``old.pkg`` reference to the wrong package.
    """
    landed: dict[str, set[str]] = {}
    for old, new in pairs.items():
        if old.endswith(".py") and new.endswith(".py") and not old.endswith("/__init__.py"):
            landed.setdefault(old.rpartition("/")[0], set()).add(new.rpartition("/")[0])
    for old, new in pairs.items():
        if old.endswith("/__init__.py") and new.endswith("/__init__.py"):
            where = landed.get(old.rpartition("/")[0])
            if where and new.rpartition("/")[0] not in where:
                message = (
                    f"{old} -> {new}: its sibling modules moved to {sorted(where)}; "
                    "pass the package move explicitly with --mapping-json"
                )
                raise AmbiguousPackageMoveError(message)


def _importable(dotted: str) -> bool:
    return all(part.isidentifier() and not keyword.iskeyword(part) for part in dotted.split("."))


def module_map(pairs: Mapping[str, str], extra_roots: Sequence[str] = ()) -> dict[str, str]:
    """Old dotted module name to new, for every mapped ``.py`` pair that renames one."""
    _check_package_pairs(pairs)
    roots = source_roots(extra_roots)
    modules: dict[str, str] = {}
    for old, new in pairs.items():
        if not (old.endswith(".py") and new.endswith(".py")):
            continue
        old_module, new_module = module_name(old, roots), module_name(new, roots)
        if old_module and not _importable(old_module):
            continue  # nothing could import it before, so no reference follows it
        if new_module and not _importable(new_module):
            message = f"{old} -> {new}: {new_module!r} is not a name an import can spell"
            raise InvalidModuleNameError(message)
        if old_module and new_module and old_module != new_module:
            modules[old_module] = new_module
    return modules


def _has_unmapped_file(directory: Path, relative: str, pairs: Mapping[str, str]) -> bool:
    return any(
        f"{relative}/{path.relative_to(directory).as_posix()}" not in pairs
        for path in directory.rglob("*.py")
    )


def kept_modules(
    pairs: Mapping[str, str], root: Path, extra_roots: Sequence[str] = ()
) -> frozenset[str]:
    """Unmapped modules that live inside a package whose ``__init__.py`` moves.

    ``old.pkg`` moving does not carry ``old.pkg.stayer``: that file is still
    where it was. Without the tree the rewriter cannot know, so the caller
    passes the repository root and these names are left alone.
    """
    roots = source_roots(extra_roots)
    kept: set[str] = set()
    for old in pairs:
        if not old.endswith("/__init__.py"):
            continue
        directory = old.rpartition("/")[0]
        if not (root / directory).is_dir():  # already moved away: nothing left behind
            continue
        for entry in sorted((root / directory).iterdir()):
            relative = f"{directory}/{entry.name}"
            if entry.is_file() and entry.suffix == ".py" and entry.name != "__init__.py":
                key = relative
            elif entry.is_dir() and (entry / "__init__.py").is_file():
                key = f"{relative}/__init__.py"
            elif entry.is_dir() and _has_unmapped_file(entry, relative, pairs):
                kept.add(module_name(f"{relative}/__init__.py", roots))  # a namespace package
                continue
            else:
                continue
            if key not in pairs:
                kept.add(module_name(key, roots))
    return frozenset(kept)


@dataclass
class ImportResult:
    """The rewritten text, what was rewritten by form, and what was left to a human."""

    text: str
    counts: Counter[str] = field(default_factory=Counter)
    unresolved: list[str] = field(default_factory=list)
    # Import statements in the NEW text. The ast owns them: the caller's token
    # rule must not run over them again (``from old.pkg import stayer`` keeps its
    # module on purpose). Empty when the file was not examined as Python.
    protected: list[tuple[int, int]] = field(default_factory=list)
    # Old module names whose dotted tokens must stay: their import was not rewritten.
    blocked: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class _Edit:
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class _Name:
    """One imported name as it will be written: ``name [as alias]``."""

    name: str
    alias: str | None

    def render(self) -> str:
        return self.name if self.alias is None else f"{self.name} as {self.alias}"


class _Offsets:
    """``ast`` positions are (line, UTF-8 byte column); edits want character offsets."""

    def __init__(self, text: str) -> None:
        self._text = text
        self._starts = [0] + [m.end() for m in re.finditer(r"\r\n|\r|\n", text)]

    def at(self, line: int, byte_column: int) -> int:
        start = self._starts[line - 1]
        prefix = self._text[start:].encode()[:byte_column].decode()
        return start + len(prefix)

    def span(self, node: ast.stmt | ast.alias) -> tuple[int, int]:
        """Character offsets of a statement or alias, end exclusive."""
        end_line, end_column = node.end_lineno, node.end_col_offset
        if end_line is None or end_column is None:  # unreachable on py>=3.10; keeps the type honest
            message = f"{type(node).__name__} has no end position"
            raise ValueError(message)
        return self.at(node.lineno, node.col_offset), self.at(end_line, end_column)


def _plan_from(
    node: ast.ImportFrom, modules: Mapping[str, str], kept: frozenset[str]
) -> list[tuple[str, list[_Name]]]:
    """A ``from`` statement's names as RUNS: each destination with the adjacent names it takes.

    The runs keep the order the names were imported in. Imports execute top to
    bottom and a module may rely on one imported before it, so names are never
    regrouped across a name that goes elsewhere: ``a, b, c`` with ``a`` and
    ``c`` moving is three statements, not ``a, c`` followed by ``b``.
    """
    module = node.module or ""
    home = modules.get(module, module)
    runs: list[tuple[str, list[_Name]]] = []

    def place(destination: str, name: _Name) -> None:
        if runs and runs[-1][0] == destination:
            runs[-1][1].append(name)
        else:
            runs.append((destination, [name]))

    for alias in node.names:
        moved = modules.get(f"{module}.{alias.name}")
        if f"{module}.{alias.name}" in kept:  # an unmoved sibling stays where it is
            place(module, _Name(alias.name, alias.asname))
        elif moved is None:
            place(home, _Name(alias.name, alias.asname))
        else:
            parent, _, leaf = moved.rpartition(".")
            local = alias.asname or (alias.name if leaf != alias.name else None)
            place(parent, _Name(leaf, local))
    return runs


def _statement(destination: str, names: Sequence[_Name]) -> str:
    listed = ", ".join(name.render() for name in names)
    return f"import {listed}" if not destination else f"from {destination} import {listed}"


def _file_module(label: str, layout: Layout | None) -> str | None:
    """The dotted name of the importing file, or None when its path says none."""
    if layout is None or not label.endswith(".py"):
        return None
    try:
        return module_name(label, layout.roots)
    except UnknownSourceRootError:
        return None


def rewrite_imports(
    text: str,
    modules: Mapping[str, str],
    label: str = "",
    kept: frozenset[str] = frozenset(),
    layout: Layout | None = None,
) -> ImportResult:
    """Rewrite every import of a mapped module in one Python source."""
    result = ImportResult(text)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        result.unresolved.append(f"{label}: does not parse, import statements not examined")
        return result
    offsets = _Offsets(text)
    edits: list[_Edit] = []
    statements: list[tuple[int, int]] = []
    file_module = _file_module(label, layout)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            statements.append(offsets.span(node))
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in modules:
                    continue
                stranded = _stranded_root(tree, node, alias, modules)
                if stranded is not None:
                    result.blocked.add(alias.name)
                    result.unresolved.append(
                        f"{label}:{node.lineno} import {alias.name} not rewritten: it would stop "
                        f"binding {alias.name.split('.')[0]!r}, still used at line {stranded}"
                    )
                    continue
                start, _ = offsets.span(alias)
                if text[start : start + len(alias.name)] != alias.name:
                    result.unresolved.append(f"{label}:{node.lineno} import spelled oddly")
                    continue
                edits.append(_Edit(start, start + len(alias.name), modules[alias.name]))
                result.counts[FORM_IMPORT] += 1
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            _plan_edits(node, text, modules, kept, offsets, edits, result, label, layout)
        elif isinstance(node, ast.ImportFrom) and file_module is not None:
            is_init = label.endswith("/__init__.py") or label == "__init__.py"
            if stale_relative(node, file_module, is_init=is_init, modules=modules, kept=kept):
                dots = "." * node.level + (node.module or "")
                result.unresolved.append(
                    f"{label}:{node.lineno} relative import `from {dots} import ...` "
                    "no longer reaches the same module after the move"
                )

    def shift(position: int) -> int:
        return sum(len(e.text) - (e.end - e.start) for e in edits if e.end <= position)

    result.protected = sorted((a + shift(a), b + shift(b)) for a, b in statements)
    for edit in sorted(edits, key=lambda e: e.start, reverse=True):
        text = text[: edit.start] + edit.text + text[edit.end :]
    result.text = text
    return result


def _stranded_root(
    tree: ast.AST, node: ast.Import, alias: ast.alias, modules: Mapping[str, str]
) -> int | None:
    """Line of a bare-root use an unaliased ``import a.b`` rewrite would strand.

    ``import old.mod`` binds ``old``; ``import new.mod`` binds ``new``. Uses of
    ``old.mod.x`` follow through the token pass, but a bare ``old`` does not.
    """
    top = alias.name.split(".")[0]
    if alias.asname is not None or modules[alias.name].split(".")[0] == top:
        return None
    # Another import keeps the old root bound only where it is known to run in
    # the module's own scope: an unconditional statement at module level. One
    # inside a function, a class, an `if` or a `try` proves nothing here.
    for other in getattr(tree, "body", []):
        if isinstance(other, ast.Import):
            for peer in other.names:
                if peer is alias or peer.asname is not None or peer.name.split(".")[0] != top:
                    continue
                if peer.name not in modules or modules[peer.name].split(".")[0] == top:
                    return None
    return leftover_root_reference(tree, top, modules)


def _plan_edits(  # one statement's inputs; splitting them hides the shared span helper
    node: ast.ImportFrom,
    text: str,
    modules: Mapping[str, str],
    kept: frozenset[str],
    offsets: _Offsets,
    edits: list[_Edit],
    result: ImportResult,
    label: str,
    layout: Layout | None,
) -> None:
    module = node.module or ""
    for alias in node.names:
        if (
            alias.name != "*"
            and f"{module}.{alias.name}" in modules
            and layout is not None
            and ambiguous_export(layout, module, alias.name)
        ):
            result.unresolved.append(
                f"{label}:{node.lineno} `{alias.name}` is ambiguous: {module}/__init__.py binds "
                "it to something other than the submodule"
            )
            return
    runs = _plan_from(node, modules, kept)
    moved_names = sum(
        1 for alias in node.names if f"{module}.{alias.name}" in modules and alias.name != "*"
    )
    changed = module in modules or moved_names > 0
    if not changed:
        return
    start, end = offsets.span(node)
    where = f"{label}:{node.lineno}"
    if len(runs) == 1 and runs[0][0]:
        destination, written_names = runs[0]
        header = re.match(r"from\s+", text[start:end])
        module_at = start + header.end() if header else -1
        if text[module_at : module_at + len(module)] != module:
            result.unresolved.append(f"{where} module spelled across lines")
            return
        if destination != module:
            edits.append(_Edit(module_at, module_at + len(module), destination))
        for alias, written in zip(node.names, written_names, strict=True):
            if (alias.name, alias.asname) != (written.name, written.alias):
                a_start, a_end = offsets.span(alias)
                edits.append(_Edit(a_start, a_end, written.render()))
    else:
        segment = text[start:end]
        if "#" in segment:
            result.unresolved.append(f"{where} split would drop a comment inside the statement")
            return
        line_start = text.rfind("\n", 0, start) + 1
        indent = text[line_start:start]
        if indent.strip():
            result.unresolved.append(f"{where} split would repeat the code before the import")
            return
        tail = re.match(r"[ \t]*(#[^\r\n]*)", text[end:])
        note = f"  {tail.group(1)}" if tail else ""
        lines = [_statement(dest, names) for dest, names in runs]
        joined = (note + "\n" + indent).join(lines)
        edits.append(_Edit(start, end, joined))
    # Counted only when the statement's module really changes for some name. A
    # statement whose every name is an unmoved sibling of a moved package is left
    # alone on purpose; counting it would report a rewrite of an unchanged file and
    # keep `--check` red over a tree with nothing left to rewrite.
    if module in modules and any(destination != module for destination, _names in runs):
        result.counts[FORM_FROM] += 1
    if moved_names:
        result.counts[FORM_SUBMODULE] += moved_names
