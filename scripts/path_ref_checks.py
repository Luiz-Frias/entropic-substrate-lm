#!/usr/bin/env python3
"""What the rewriter may edit in a Python file, and the cases it must not guess at.

The rewriter edits two things in a Python file: an import statement whose local
names it keeps bound, and text inside string literals and comments. It edits no
expression. Whether ``new`` is bound where ``new.mod.f()`` runs cannot be read
from a path mapping, and reading part of what a file binds was wrong two review
rounds in a row. The pure functions here draw that line:

* ``text_spans``: where the comments and string literals of a source are. A
  quoted annotation is not among them: Python evaluates it as an expression.
* ``code_references``: every expression that names a moved module in full.
* ``ambiguous_export``: may ``pkg/__init__.py`` bind a name to something other
  than the submodule of that name? The initializer is read where it was or
  where the mapping moves it; one the mapping moves that neither path holds is
  reported.
* ``stale_relative``: does a relative import still reach the same module after
  the mapping moves the importing file, its target, or only one of them?

Standard library only.
"""

from __future__ import annotations

import ast
import re
import token
import tokenize
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

_NEWLINE = re.compile(r"\r\n|\r|\n")
_TEXT_TOKENS = frozenset({token.COMMENT, token.STRING, token.FSTRING_MIDDLE})
# Where a string literal is an expression Python evaluates later (``typing.get_type_hints``).
_ANNOTATION_FIELDS = ("annotation", "returns", "bound")


@dataclass(frozen=True)
class Layout:
    """The repository root, the ``(directory, dotted prefix)`` source roots, and, for each
    dotted name an initializer pair answers to, the files that pair names.

    Read from the path pairs, never rebuilt from dotted names: ``pkg/worker.py`` and
    ``pkg/worker/__init__.py`` share a dotted name, so the dotted mapping cannot say an
    initializer moved, and ``pkg/__init__.py`` flattened to ``newpkg.py`` is found only
    where the pair put it. For the same reason ``plain_sources`` holds each dotted name
    whose old path is a plain module: ``pkg.py`` and ``pkg/__init__.py`` moved to
    ``pkg.new`` give one dotted pair and bind ``from pkg import new`` differently.
    """

    root: Path | None
    roots: tuple[tuple[str, str], ...]
    moved_inits: Mapping[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    plain_sources: frozenset[str] = frozenset()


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


def quoted_annotations(tree: ast.AST) -> list[ast.Constant]:
    """String literals written where an annotation goes: parameters, returns, variables."""
    found: list[ast.Constant] = []
    for node in ast.walk(tree):
        held = [getattr(node, name, None) for name in _ANNOTATION_FIELDS]
        if isinstance(node, ast.TypeAlias):
            held.append(node.value)
        for expression in held:
            if isinstance(expression, ast.expr):
                found += [
                    inner
                    for inner in ast.walk(expression)
                    if isinstance(inner, ast.Constant) and isinstance(inner.value, str)
                ]
    return found


def text_spans(text: str, tree: ast.AST) -> list[tuple[int, int]]:
    """Character spans of the comments and string literals of a Python source.

    The literal parts of an f-string count; the expressions between its braces
    are code and do not, and neither does a quoted annotation. Raises
    ``tokenize.TokenError`` or ``SyntaxError`` on a source the tokenizer cannot
    read, and ``tokenize.TokenError`` when a token is not found where its
    position says: a span that is off must not be edited.
    """
    starts = [0, *(match.end() for match in _NEWLINE.finditer(text))]
    held = [text[a:b] for a, b in zip(starts, [*starts[1:], len(text)], strict=True)]
    lines = iter(held)
    # ``ast`` columns are UTF-8 bytes; the tokenizer's are characters.
    code = [
        ((node.lineno, node.col_offset), (node.end_lineno or node.lineno, node.end_col_offset or 0))
        for node in quoted_annotations(tree)
    ]
    spans: list[tuple[int, int]] = []
    for tok in tokenize.generate_tokens(lambda: next(lines, "")):
        if tok.type not in _TEXT_TOKENS:
            continue
        row, column = tok.start
        start = starts[row - 1] + column
        end = starts[tok.end[0] - 1] + tok.end[1]
        if text[start:end] != tok.string:
            message = f"token at line {row} is not where the tokenizer placed it"
            raise tokenize.TokenError(message, tok.start)
        at = (row, len(held[row - 1][:column].encode()))
        if not any(first <= at < last for first, last in code):
            spans.append((start, end))
    return spans


def _dotted_names(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, dotted name)`` for every name with all the attributes read off it.

    Each chain is yielded once and whole: ``old.pkg.stayer.f`` never also as
    ``old.pkg``, which would read as a use of the package beside an unmoved sibling.
    """
    stack: list[ast.AST] = [tree]
    while stack:
        node = stack.pop()
        attributes: list[str] = []
        while isinstance(node, ast.Attribute):
            attributes.append(node.attr)
            node = node.value
        if isinstance(node, ast.Name):
            yield node.lineno, ".".join([node.id, *reversed(attributes)])
        else:
            stack += ast.iter_child_nodes(node)


def code_references(tree: ast.AST, moved: re.Pattern[str]) -> list[tuple[int, str]]:
    """``(line, moved module)`` for every expression that names a moved module in full.

    ``old.mod.f`` is matched as one dotted name however the source spells its
    dots (``old . mod``, a line continuation). A parameter or a local that only
    shares the name cannot be told apart from the package, so it is found too.
    A quoted annotation is an expression as well, and is searched as one.
    """
    found: set[tuple[int, str]] = set()
    for line, dotted in _dotted_names(tree):
        if match := moved.match(dotted):
            found.add((line, match.group(0)))
    for quoted in quoted_annotations(tree):
        if isinstance(quoted.value, str):
            found.update((quoted.lineno, hit.group(0)) for hit in moved.finditer(quoted.value))
    return sorted(found)


def _import_source(stmt: ast.ImportFrom, package: str) -> str | None:
    """The module a ``from`` statement in ``package/__init__.py`` imports from."""
    if not stmt.level:
        return stmt.module
    if stmt.level == 1:
        return f"{package}.{stmt.module}" if stmt.module else package
    return None


def _import_rebinds(node: ast.Import | ast.ImportFrom, package: str, name: str) -> bool:
    """True when an import statement binds ``name`` to anything but the submodule."""
    if isinstance(node, ast.Import):
        return any(
            (alias.asname or alias.name.split(".")[0]) == name
            and not (alias.asname == name and alias.name == f"{package}.{name}")
            for alias in node.names
        )
    source = _import_source(node, package)
    return any(
        alias.name == "*"  # binds whatever its source exports: not readable here
        or ((alias.asname or alias.name) == name and not (alias.name == name and source == package))
        for alias in node.names
    )


def _names_in(node: ast.AST) -> list[str]:
    """Every identifier a node spells itself, outside its child nodes."""
    found: list[str] = []
    for _field, value in ast.iter_fields(node):
        items: list[object] = value if isinstance(value, list) else [value]
        found += [item for item in items if isinstance(item, str)]
    return found


def _may_rebind(tree: ast.AST, package: str, name: str) -> bool:
    """True when anything in a package initializer may bind ``name`` at module level.

    Not a list of statement kinds: every node that spells the identifier counts,
    wherever it sits (``for``, ``with``, ``except ... as``, a walrus, a ``match``
    capture, ``global`` in a function, a keyword argument, an attribute that is
    stored). Left out are the places that cannot bind a module name: a use that
    only reads it, a function parameter, a string, and an import of exactly the
    submodule. A ``__getattr__`` bound outside a class answers for any name.
    """
    stack: list[tuple[ast.AST, bool]] = [(tree, False)]
    while stack:
        node, in_class = stack.pop()
        watched = {name} if in_class else {name, "__getattr__"}
        if isinstance(node, ast.Import | ast.ImportFrom):
            if any(_import_rebinds(node, package, each) for each in watched):
                return True
            continue  # its aliases were judged with it
        reads = isinstance(getattr(node, "ctx", None), ast.Load)
        if (
            not reads
            and not isinstance(node, ast.arg | ast.Constant)
            and watched.intersection(_names_in(node))
        ):
            return True
        inner = in_class or isinstance(node, ast.ClassDef)
        stack += [(child, inner) for child in ast.iter_child_nodes(node)]
    return False


def _package_names(package: str, modules: Mapping[str, str]) -> list[str]:
    """Every dotted name the package may have under the mapping, itself included."""
    return sorted({package, *(each for pair in identities(package, modules) for each in pair)})


def _initializers(names: list[str], layout: Layout) -> set[Path]:
    """Initializer files on disk for any of these names: by package path, or as a pair names them."""
    found = {init for each in names if (init := package_init(each, layout)) is not None}
    if layout.root is not None:
        paired = (layout.root / path for each in names for path in layout.moved_inits.get(each, ()))
        found.update(path for path in paired if path.is_file())
    return found


def _read_initializer(init: Path) -> ast.Module | None:
    """An initializer parsed from its bytes, or None when it cannot be read or parsed.

    From bytes, so its coding line and a byte-order mark are honoured (FOR-1790): MEASURED,
    a Latin-1 initializer with a non-ASCII comment failed a UTF-8 text read and its
    bindings went unseen.
    """
    try:
        return ast.parse(init.read_bytes())
    except (OSError, SyntaxError, ValueError):
        return None


def source_binds(source: bytes, package: str, name: str) -> bool | None:
    """Whether an initializer, given as bytes, may bind ``name`` to something but the submodule.

    ``ambiguous_export`` reads the initializers on disk. The tree a move started from is not
    on disk and hands its initializer over as bytes (FOR-1815): the one on disk may have
    been edited by the move itself. None when the bytes do not parse: what they bind is
    then unknown, which is neither answer.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    return _may_rebind(tree, package, name)


def unreadable_initializer(layout: Layout, package: str, modules: Mapping[str, str]) -> bool:
    """True when an initializer for the package exists and cannot be read or parsed."""
    names = _package_names(package, modules)
    return any(_read_initializer(init) is None for init in _initializers(names, layout))


def unread_initializer(layout: Layout, package: str, modules: Mapping[str, str]) -> bool:
    """True when the mapping moves the package's ``__init__.py`` and no path holds it."""
    if layout.root is None:
        return False
    names = _package_names(package, modules)
    moved = any(each in layout.moved_inits for each in names)
    return moved and not _initializers(names, layout)


def ambiguous_export(layout: Layout, package: str, name: str, modules: Mapping[str, str]) -> bool:
    """True when the package initializer may bind ``name`` to something but the submodule.

    The sweep runs before a move and after it, so the initializer is looked for
    under every name the mapping gives the package (``identities``): where it
    was and where it goes. Found, it is read once per name, because a moved
    initializer may still spell its package the old way or already the new way;
    it is ambiguous only when it may rebind the name under each of them. When
    the mapping moves the initializer and no path holds it, what it binds cannot
    be read, and that is reported rather than guessed.

    An initializer that exists and cannot be read or parsed is ambiguous: a read
    failure does not show it binds nothing. RETRACTED 2026-12-01 (FOR-1790, CodeRabbit
    Major on pull request 472): "An initializer that cannot be read or parsed is not
    ambiguous by itself"; MEASURED, a Latin-1 initializer binding the name failed the
    UTF-8 read and the import was redirected. An initializer that never binds the
    name (the import system then binds the submodule), or binds it by importing
    exactly that submodule, is not ambiguous. A binding made at run time through
    ``globals()`` or ``setattr`` with the name in a string is not readable from the
    source and is not found.
    """
    names = _package_names(package, modules)
    inits = _initializers(names, layout)
    if not inits:
        return unread_initializer(layout, package, modules)
    # A spelling counts only where ``<spelling>.<name>`` is one of the submodule's own
    # names under the mapping: an import of an unrelated module that merely shares the
    # leaf under the other package name binds something else.
    same = set(_package_names(f"{package}.{name}", modules))
    spellings = [each for each in names if f"{each}.{name}" in same] or [package]
    for init in sorted(inits):
        tree = _read_initializer(init)
        if tree is None:  # it exists and cannot be read: what it binds is unknown
            return True
        if all(_may_rebind(tree, each, name) for each in spellings):
            return True
    return False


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
