"""The one collector of series-prefixed names, and the baseline it is held against.

Plan row D33 and ruling R27: a name that carries a series token (``e``, ``d``, ``h``, bare or
numbered, or ``probe``) belongs to a series' own member, and every other file is series-neutral.
This module owns the two expressions that say what a series token is, the function that finds
the names a module DEFINES, and the exact-match baseline of the names that existed when the rule
began to bind. ``tests/repo/test_series_neutral_names.py`` judges the tree against it, and
``tests/architecture/test_reader_door_hygiene.py`` uses the same definitions for its own rules.

A row is ``(file, name)``: the repo-relative POSIX path of a scanned file and one name that file
defines, or the file's own base name when that carries a series prefix (the file-name row, which
catches a tracked file named with a token even when it defines no token identifier). The scanned
files are every member's tests root plus ``scripts`` and ``tools``. A file under a member the
table marks as a series' own is outside the rule.

The baseline only shrinks. ``regenerated`` is the one generation function: the committed rows that
the tree still holds, never a row the tree gained, so running the command the failing test prints
can remove a stale row and can never admit a new name (MEASURED 2026-12-03, FOR-1820: a name
written three times and then regenerated left every test green when the generator rewrote the
whole file).

Run as a script it rewrites the baseline file named on its command line in place. It is never
called by a test, a hook or a gate.
"""

from __future__ import annotations

import ast
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

import member_table

import repo_paths

# A series prefix is the letter of a series (e, d, h), bare or numbered (d1, h1, h2), as a whole
# word of a path; ``probe`` is the retired brand of the H0 wave and is refused the same way.
SERIES_PREFIXES = re.compile(r"(^|[_/])((h|d|e)\d*|probe)(_|$|\.)")
SERIES_IDENTIFIER = re.compile(r"(^|_)((h|d|e)\d*|probe)(_|$)")

Row = tuple[str, str]
SEPARATOR = "\t"


# A CamelCase name is read by its words: ``ProbeRunner`` is ``probe_runner``, ``CompletedD1Case`` is
# ``completed_d1_case``. A boundary falls after a lower-case letter or digit that meets an upper-case
# one, and before the last capital of an acronym that meets a lower-case letter.
CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def carries_series_token(name: str) -> bool:
    """A name whose words, as written or with CamelCase split, include a series token."""
    return bool(
        SERIES_IDENTIFIER.search(name.lower())
        or SERIES_IDENTIFIER.search(CASE_BOUNDARY.sub("_", name).lower())
    )


def _defined_names(node: ast.AST) -> list[str]:
    """The names this one node binds, when it binds any."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        return [node.id]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.alias):
        return [node.asname] if node.asname else []
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
        return [node.name] if node.name else []
    if isinstance(node, ast.MatchMapping):
        return [node.rest] if node.rest else []
    if isinstance(node, (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)):
        return [node.name]
    if isinstance(node, ast.TypeAlias):
        return [node.name.id]
    return []


def defined_series_identifiers(source: str) -> list[str]:
    """The names a module DEFINES that carry a series token, in ascending order.

    A definition is a function, class or parameter name, a stored name, an import alias, the
    name bound by ``except ... as``, a ``match`` capture, a PEP 695 type parameter or alias.
    """
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        names.update(_defined_names(node))
    return sorted(name for name in names if carries_series_token(name))


def scanned_files(root: Path, members: Sequence[member_table.Member] | None = None) -> list[Path]:
    """Every Python file of every member's tests root, plus ``scripts`` and ``tools``."""
    roots = [*repo_paths.tests_roots(root=root, members=members), root / "scripts", root / "tools"]
    return repo_paths.python_files(roots)


def outside_the_rule(relative: str, members: Sequence[member_table.Member]) -> bool:
    """A file under a series' own member, decided by the member table and never by its path."""
    return member_table.is_series_member(member_table.owner_of(relative, members=members))


def collect(
    root: Path, members: Sequence[member_table.Member] | None = None
) -> tuple[list[str], set[Row]]:
    """``(every file read, the rows they define)`` for the tree at ``root``.

    A file that will not decode or parse is an error naming the file, never a skip: a scan that
    passes over a file it cannot read passes on nothing.
    """
    table = member_table.MEMBERS if members is None else members
    read: list[str] = []
    rows: set[Row] = set()
    for path in scanned_files(root, table):
        relative = path.relative_to(root).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
            found = defined_series_identifiers(source)
        except (UnicodeDecodeError, SyntaxError) as error:
            message = f"{relative}: cannot be read as Python source: {error}"
            raise ValueError(message) from error
        read.append(relative)
        if not outside_the_rule(relative, table):
            rows |= {(relative, name) for name in found}
            if SERIES_PREFIXES.search(path.name):
                rows.add((relative, path.name))
    return read, rows


def render(rows: Iterable[Row]) -> str:
    """The baseline text: one ``file<TAB>name`` line per row, sorted, one trailing newline."""
    lines = [f"{file}{SEPARATOR}{name}" for file, name in sorted(set(rows))]
    return "".join(f"{line}\n" for line in lines)


def parse(text: str) -> set[Row]:
    """The rows of a baseline text; a line that is not ``file<TAB>name`` is refused by number."""
    rows: set[Row] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        file, separator, name = line.partition(SEPARATOR)
        if not (file and separator and name) or SEPARATOR in name:
            message = f"baseline line {number} is not 'file<TAB>name': {line!r}"
            raise ValueError(message)
        rows.add((file, name))
    return rows


def regenerated(committed: set[Row], fresh: set[Row]) -> set[Row]:
    """The committed rows the tree still holds: the baseline with its stale rows removed.

    The intersection and nothing more, so no row the tree gained can enter through it.
    """
    return committed & fresh


def rewrite(baseline: Path, root: Path) -> tuple[int, int, list[Row]]:
    """Rewrite ``baseline`` with its stale rows removed, judged against the tree at ``root``.

    Returns ``(rows kept, rows before, the rows the tree holds that the baseline does not)``.
    The last are reported and never written.
    """
    committed = parse(baseline.read_text(encoding="utf-8"))
    _, fresh = collect(root)
    kept = regenerated(committed, fresh)
    baseline.write_text(render(kept), encoding="utf-8")
    return len(kept), len(committed), sorted(fresh - committed)


def main(argv: Sequence[str]) -> int:
    """Rewrite the baseline file named by ``argv[0]`` with its stale rows removed."""
    if len(argv) != 1:
        sys.stderr.write("usage: name_collector.py <baseline file>\n")
        return 2
    baseline = Path(argv[0])
    kept, before, new = rewrite(baseline, repo_paths.REPO_ROOT)
    sys.stdout.write(f"{baseline}: kept {kept} of {before} rows\n")
    if new:
        sys.stderr.write(
            "names the baseline does not hold (rename them, this command never adds one):\n"
        )
        sys.stderr.writelines(f"  {file}: {name}\n" for file, name in new)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
