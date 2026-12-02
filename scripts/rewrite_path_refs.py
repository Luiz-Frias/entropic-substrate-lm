#!/usr/bin/env python3
"""Rewrite stale path references in bulk after files move.

Point it at a source of old-to-new paths and at the trees to sweep:

    # preview what a move between two revisions left behind under docs/
    uv run python scripts/rewrite_path_refs.py --git-renames main HEAD docs

    # apply, leaving filed verdicts stale on purpose
    uv run python scripts/rewrite_path_refs.py --git-renames main HEAD --apply \\
        --exclude 'docs/verdicts/*' --exclude 'docs/h0/verdict-*' docs

    # gate form: exit 1 while any stale reference remains
    uv run python scripts/rewrite_path_refs.py --git-renames main HEAD --check docs

Three parts, each replaceable: a MAPPING SOURCE (git renames between two
revisions, or a JSON object of old to new), a RULE SET compiled from the
mapping (path form always, dotted-module form on ``--dotted``), and a SWEEP
over target trees with exclude globs. Dry-run is the default; nothing is
written without ``--apply``. An empty mapping is refused: a rewriter that
examined nothing must not report clean.

``--dotted`` derives every dotted module name from the SAME path mapping, via
the source roots in ``member_table`` plus any ``--source-root DIR`` (a root the
table does not hold yet, for the new side of a move). In other files a dotted
name is rewritten as a whole token, longest first. A dry run reports per file how
many references of each form it would rewrite.

In a Python file the tool edits two things and nothing else:

* an import statement whose local names stay bound to the same thing, by ``ast``:
  ``import a.b as m``, ``from a.b import x``, ``from a import submodule`` (see
  ``path_ref_imports``);
* text inside string literals and comments, as whole tokens: a
  ``monkeypatch.setattr`` target, a docstring, the literal part of an f-string.

It edits no expression. ``old.mod.f()``, a decorator, an annotation written as
code, and the unaliased ``import old.mod`` those are read through are reported as
``needs a human`` and left as they were: whether the new name is bound where the
expression runs cannot be read from a path mapping. A quoted annotation is an
expression too and is reported the same way. Any other string is text whatever
evaluates it later (``eval``, ``typing.cast``). A reference through a local alias
(``r.runner`` after ``from old import pkg as r``) names no moved module in full
and is not found. A Python file that does not parse is reported and left alone, and
so is one whose rewritten strings and comments would change its code or a value.

Exit codes, first match wins: 2 for an invalid mapping; 1 under ``--check`` while
a non-excluded rewrite is pending; 3 when a non-excluded reference needs a human
(see ``path_ref_checks``), with or without pending rewrites; otherwise 0. Without
``--check`` pending rewrites alone do not change the exit code: a dry run that
only reports exits 0.

A reference is rewritten only as a whole token. ``tests/test_a.py`` inside
``src/tests/test_a.py`` or ``tests/test_a.pyc`` is a different path and is
left alone (pinned by tests/repo/test_rewrite_path_refs.py).
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import subprocess  # nosec B404 -- fixed git argv, validated revisions, no shell
import sys
import tokenize
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import path_ref_imports
from path_ref_checks import Layout, code_references, text_spans
from path_ref_imports import (
    AmbiguousPackageMoveError,
    InvalidModuleNameError,
    UnknownSourceRootError,
)

RENAME_FIELDS = 3
UNRESOLVED_EXIT = 3
FORM_PATH = "path"
FORM_DOTTED = "dotted"
__all__ = [
    "AmbiguousDestinationError",
    "AmbiguousPackageMoveError",
    "InvalidModuleNameError",
    "UnknownSourceRootError",
]


class EmptyMappingError(ValueError):
    """The mapping source produced no old-to-new pairs."""


@dataclass(frozen=True)
class Rule:
    """One compiled reference form: a pattern and what each match becomes."""

    pattern: re.Pattern[str]
    replacements: Mapping[str, str]
    form: str = FORM_PATH
    keep: frozenset[str] = frozenset()  # unmoved siblings of a moved package, never rewritten
    layout: Layout | None = None  # where the tree and its source roots are, for the ast checks


@dataclass
class Report:
    """What a sweep found, split by what was done about it."""

    rewritten: dict[str, int] = field(default_factory=dict)
    excluded: dict[str, int] = field(default_factory=dict)
    forms: dict[str, dict[str, int]] = field(default_factory=dict)
    unresolved: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.rewritten.values()) + sum(self.excluded.values())


def mapping_from_git(repo: Path, base: str, head: str) -> dict[str, str]:
    """Old-to-new paths for every rename git detects between two revisions."""
    for revision in (base, head):
        if not revision or revision.startswith("-"):
            message = f"not a revision: {revision!r}"
            raise ValueError(message)
    done = subprocess.run(  # nosec B603 B607 -- git from PATH by design; argv is fixed plus two validated revisions
        ["git", "diff", "--name-status", "-M", "--diff-filter=R", "-z", base, head],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    )
    fields = [part for part in done.stdout.split("\0") if part]
    if len(fields) % RENAME_FIELDS:
        message = f"unexpected git rename output: {len(fields)} fields"
        raise ValueError(message)
    triples = zip(
        fields[0::RENAME_FIELDS], fields[1::RENAME_FIELDS], fields[2::RENAME_FIELDS], strict=True
    )
    return {old: new for _status, old, new in triples}


def mapping_from_json(path: Path) -> dict[str, str]:
    """Old-to-new paths from a JSON object of strings."""
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in loaded.items()
    ):
        message = f"{path} must hold one JSON object mapping old path to new path"
        raise ValueError(message)
    return dict(loaded)


def _alternation(keys: Sequence[str]) -> str:
    return "|".join(re.escape(key) for key in sorted(keys, key=len, reverse=True))


class AmbiguousDestinationError(path_ref_imports.MappingError):
    """A mapped name lies inside the destination of a package moved under itself."""


def _dotted_pattern(modules: Mapping[str, str], kept: frozenset[str]) -> re.Pattern[str]:
    """Whole dotted names, longest first; ``/`` on either side marks a path, not a name.

    A moved package does not carry an unmoved sibling: ``old.pkg`` is not matched
    in front of ``.stayer`` when ``old.pkg.stayer`` is in ``kept``; every shorter
    mapped prefix (``old`` as well) is held back from a kept name below it too. A
    longer key that is mapped itself still wins, being tried first.

    Nor is a mapped name matched in front of one of the mapping's own destinations:
    after ``pkg`` moves to ``pkg.new``, ``pkg.new.api`` names the new home and a
    second sweep must leave it. A mapped name that itself lies in such a
    destination could be read either way, so that mapping is refused by name.
    """
    destinations = frozenset(modules.values())
    # self-nested: a destination inside its OWN source, as `pkg` -> `pkg.new`
    nested = [new for old, new in modules.items() if new.startswith(f"{old}.")]
    for key in sorted(modules):
        clash = next((d for d in sorted(nested) if key == d or key.startswith(f"{d}.")), None)
        if clash is not None:
            message = (
                f"{key!r} is moved and also lies in {clash!r}, where a package moves under "
                "itself: it could name either; move them in two steps"
            )
            raise AmbiguousDestinationError(message)
    items: list[str] = []
    for key in sorted(modules, key=len, reverse=True):
        below = sorted(k[len(key) + 1 :] for k in kept | destinations if k.startswith(f"{key}."))
        guard = rf"(?!\.(?:{'|'.join(map(re.escape, below))})(?!\w))" if below else ""
        items.append(re.escape(key) + guard)
    return re.compile(rf"(?<![\w./])(?:{'|'.join(items)})(?![\w/])")


def compile_rules(
    mapping: Mapping[str, str],
    *,
    dotted: bool = False,
    source_roots: Sequence[str] = (),
    root: Path | None = None,
) -> tuple[Rule, ...]:
    """Compile a mapping into whole-token rewrite rules.

    ``source_roots`` are extra roots beside the member table's; with ``dotted``
    a mapped ``.py`` path under none of them raises ``UnknownSourceRootError``.
    ``root`` is the repository root: given, a moved package leaves its unmoved
    siblings alone; absent, the rewriter cannot see them and assumes none.
    """
    pairs = {old: new for old, new in mapping.items() if old != new}
    if not pairs:
        message = "no old-to-new pairs: nothing would be examined"
        raise EmptyMappingError(message)
    rules = [Rule(re.compile(rf"(?<![\w./-])(?:{_alternation(list(pairs))})(?![\w-]|\.\w)"), pairs)]
    if dotted:
        modules = path_ref_imports.module_map(pairs, source_roots)
        if modules:
            kept = path_ref_imports.kept_modules(pairs, root, source_roots) if root else frozenset()
            layout = Layout(
                root,
                path_ref_imports.source_roots(source_roots),
                path_ref_imports.initializer_packages(pairs, source_roots),
                path_ref_imports.plain_module_sources(pairs, source_roots),
            )
            rules.append(Rule(_dotted_pattern(modules, kept), modules, FORM_DOTTED, kept, layout))
    return tuple(rules)


def _rewrite_tokens(text: str, rules: Sequence[Rule]) -> tuple[str, Counter[str]]:
    counts: Counter[str] = Counter()
    for rule in rules:
        done = 0

        def replace(match: re.Match[str], rule: Rule = rule) -> str:
            nonlocal done
            done += 1
            return rule.replacements[match.group(0)]

        text = rule.pattern.sub(replace, text)
        if done:
            counts[rule.form] += done
    return text, counts


def rewrite_text(text: str, rules: Sequence[Rule]) -> tuple[str, int]:
    """Apply every rule as a whole-token rewrite; return the text and the count."""
    text, counts = _rewrite_tokens(text, rules)
    return text, sum(counts.values())


def rewrite_source(
    text: str, rules: Sequence[Rule], *, python: bool, label: str = ""
) -> path_ref_imports.ImportResult:
    """Rewrite one file.

    Any other file is text from end to end. A Python file has its import
    statements rewritten by ``ast``, then the token rules run over its string
    literals and comments only, and every expression that names a moved module
    is reported instead of edited. One that cannot be read is left as it was.
    """
    if not python:
        new_text, counts = _rewrite_tokens(text, rules)
        return path_ref_imports.ImportResult(new_text, counts)
    dotted = next((rule for rule in rules if rule.form == FORM_DOTTED), None)
    if dotted is None and not any(rule.pattern.search(text) for rule in rules):
        return path_ref_imports.ImportResult(text)  # no path named: nothing to read it for

    def left_alone(reason: str) -> path_ref_imports.ImportResult:
        return path_ref_imports.ImportResult(text, unresolved=[f"{label}: {reason}"])

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return left_alone(path_ref_imports.UNPARSEABLE)
    result = path_ref_imports.ImportResult(text)
    if dotted is not None:
        result = path_ref_imports.rewrite_imports(
            text, tree, dotted.replacements, label, dotted.keep, dotted.layout
        )
    try:
        if result.text != text:
            tree = ast.parse(result.text)
        wanted = any(rule.pattern.search(result.text) for rule in rules)
        spans = text_spans(result.text, tree) if wanted else []
    except SyntaxError:
        return left_alone(
            "its rewritten imports do not parse, a defect in this tool: left as it was"
        )
    except tokenize.TokenError:
        return left_alone(path_ref_imports.UNLOCATED)
    if dotted is not None:
        result.unresolved += [
            f"{label}:{line} `{moved}` is named in an expression: not rewritten"
            for line, moved in code_references(tree, dotted.pattern)
        ]
    pieces: list[str] = []
    position = 0
    for start, end in spans:
        inside, token_counts = _rewrite_tokens(result.text[start:end], rules)
        pieces += [result.text[position:start], inside]
        result.counts.update(token_counts)
        position = end
    final = "".join([*pieces, result.text[position:]])
    if final != result.text and not _text_only(result.text, final, rules):
        # The file is left as it was; the notes already raised for it are kept.
        return path_ref_imports.ImportResult(
            text, unresolved=[*result.unresolved, f"{label}: {TEXT_BECAME_CODE}"]
        )
    result.text = final
    return result


TEXT_BECAME_CODE = (
    "a rewrite inside its strings or comments would not leave them text "
    "(it does not parse, or changes the code or a value): left as it was"
)


def _shape(tree: ast.AST) -> tuple[list[object], list[str | bytes]]:
    """The tree's shape with string and bytes values blanked, and those values in order.

    Two trees give the same shape exactly when ``ast.dump`` gives them the same text with
    those values blanked; ``ast.dump`` stays the definition, and the tests hold this walk to
    it. The tool does not call it because it recurses: a valid file whose expression nests
    about 500 deep raised RecursionError (MEASURED, Python 3.12.15). ``ast.walk`` is
    iterative and visits every node once. Each node records its type and every field that is
    not a node as ``ast.dump`` spells it: a scalar by ``repr``, which keeps ``1``, ``True``
    and ``1.0`` apart where ``==`` does not, and a list entry by entry, a node marked where it
    stands and ``None`` kept in place, since the walk visits the nodes and never the ``None``.
    RETRACTED 2026-12-01: "the length of each child list" was enough. It lost the names in
    ``global y``, a ``**`` entry's place in a dict, and ``True`` against ``1`` (CodeRabbit on
    pull request 475, and the conductor's review of it, MEASURED to write at 922dbebf).
    """
    shape: list[object] = []
    values: list[str | bytes] = []
    for node in ast.walk(tree):
        fields: list[tuple[str, object]] = []
        for name, value in ast.iter_fields(node):
            if (
                isinstance(node, ast.Constant)
                and name == "value"
                and isinstance(value, str | bytes)
            ):
                values.append(value)
                fields.append((name, f"<{type(value).__name__}>"))
            elif isinstance(value, list):
                fields.append((name, tuple(_spelling(each) for each in value)))
            else:
                fields.append((name, _spelling(value)))
        shape.append((type(node).__name__, tuple(fields)))
    return shape, values


_NODE = "<node>"  # no ``repr`` of a value ``ast`` keeps in a field starts with "<"


def _spelling(value: object) -> str:
    """A field value as ``ast.dump`` compares it; a node is recorded where the walk visits it.

    An ``int`` is spelled in hexadecimal: ``repr`` converts to decimal, which raises ValueError
    past 4300 digits (MEASURED, Python 3.12.15: ``0x`` and 4000 ``f`` aborted an ``--apply``
    sweep, Codex on pull request 475), and a power-of-two base has no such limit. The exact
    type is checked because ``bool`` is an ``int`` whose ``True`` would spell as ``1`` does.
    """
    if isinstance(value, ast.AST):
        return _NODE
    if type(value) is int:
        return f"int:{value:#x}"
    return repr(value)


def _text_only(before: str, after: str, rules: Sequence[Rule]) -> bool:
    """True when ``after`` parses to ``before``'s code with only literal values rewritten.

    Each literal is untouched or holds exactly the old value with the rules applied to it:
    a quote that ends a string early, a backslash that starts an escape, or a brace
    that opens an f-string field changes the code or the value, never only the text.
    """
    try:
        old_shape, old_values = _shape(ast.parse(before))
        new_shape, new_values = _shape(ast.parse(after))
    except (SyntaxError, RecursionError):  # unreadable either way: never written
        return False
    if new_shape != old_shape:
        return False
    for was, now in zip(old_values, new_values, strict=True):
        if now == was:  # untouched, a quoted annotation among them
            continue
        text = was if isinstance(was, str) else was.decode("latin-1")
        expected = _rewrite_tokens(text, rules)[0]
        try:
            wanted = expected if isinstance(was, str) else expected.encode("latin-1")
        except UnicodeEncodeError:  # a bytes value the rewrite cannot spell
            return False
        if wanted != now:
            return False
    return True


def _files(root: Path, targets: Sequence[Path]) -> list[Path]:
    found: list[Path] = []
    for target in targets:
        path = root / target
        if path.is_file():
            found.append(path)
        else:
            found.extend(
                p for p in sorted(path.rglob("*")) if p.is_file() and "__pycache__" not in p.parts
            )
    return found


def run(
    root: Path,
    targets: Sequence[Path],
    rules: Sequence[Rule],
    *,
    excludes: Sequence[str],
    apply: bool,
) -> Report:
    """Sweep the targets under ``root``; write only when ``apply`` is set."""
    report = Report()
    for path in _files(root, targets):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        relative = path.relative_to(root).as_posix()
        result = rewrite_source(text, rules, python=path.suffix == ".py", label=relative)
        new_text, count = result.text, sum(result.counts.values())
        excluded = any(fnmatch.fnmatch(relative, glob) for glob in excludes)
        if not excluded:  # a file left stale on purpose owes the sweep nothing
            report.unresolved.extend(result.unresolved)
        if not count:
            continue
        report.forms[relative] = dict(result.counts)
        if excluded:
            report.excluded[relative] = count
            continue
        report.rewritten[relative] = count
        if apply:
            path.write_text(new_text, encoding="utf-8")
    return report


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--git-renames",
        nargs=2,
        metavar=("BASE", "HEAD"),
        help="map every rename between two revisions",
    )
    source.add_argument("--mapping-json", type=Path, help="JSON object of old path to new path")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--apply", action="store_true", help="write the rewrites (default is a dry run)"
    )
    mode.add_argument(
        "--check", action="store_true", help="exit 1 if any non-excluded stale reference remains"
    )
    parser.add_argument(
        "--dotted", action="store_true", help="also rewrite dotted module references"
    )
    parser.add_argument(
        "--source-root",
        action="append",
        default=[],
        metavar="DIR",
        help="extra source root for dotted names (new side of a move); repeatable",
    )
    parser.add_argument(
        "--exclude", action="append", default=[], metavar="GLOB", help="leave matching files stale"
    )
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="repository root (default: cwd)"
    )
    parser.add_argument(
        "targets", nargs="+", type=Path, help="files or directories to sweep, relative to the root"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    root = args.root.resolve()
    mapping = (
        mapping_from_git(root, *args.git_renames)
        if args.git_renames
        else mapping_from_json(args.mapping_json)
    )
    try:
        rules = compile_rules(mapping, dotted=args.dotted, source_roots=args.source_root, root=root)
    except (EmptyMappingError, path_ref_imports.MappingError) as error:
        print(f"rewrite_path_refs: {error}", file=sys.stderr)
        return 2
    report = run(root, args.targets, rules, excludes=args.exclude, apply=args.apply)
    verb = "rewrote" if args.apply else "would rewrite"
    for name, count in sorted(report.rewritten.items()):
        by_form = ", ".join(f"{form} {n}" for form, n in sorted(report.forms[name].items()))
        print(f"{verb} {count:4d}  {name}  ({by_form})")
    for name, count in sorted(report.excluded.items()):
        print(f"left stale {count:4d}  {name}  (excluded)")
    print(
        f"{len(mapping)} mapped paths; {sum(report.rewritten.values())} references in {len(report.rewritten)} files "
        f"{'rewritten' if args.apply else 'pending'}; {sum(report.excluded.values())} left stale by exclusion"
    )
    for note in report.unresolved:
        print(f"needs a human: {note}", file=sys.stderr)
    if args.check and report.rewritten:
        return 1
    return UNRESOLVED_EXIT if report.unresolved else 0


if __name__ == "__main__":
    raise SystemExit(main())
