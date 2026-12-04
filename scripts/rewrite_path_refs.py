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

One shape of text reads two ways (FOR-1815): after ``pkg.py`` moves to ``pkg/new.py``,
``"pkg.new"`` is the module's attribute where it was written before the move, and
belongs at ``pkg.new.new``, and the destination where it was written after. The same
holds wherever a destination, or a package above one, sits under a moved name that
could have had an attribute of that spelling: always for a plain module, and for a
package when its initializer may bind it. Only "before" can be shown, and it is shown
for a whole file: the tree the move started from is read from git at the root swept
(``path_ref_clock``), and a file that IS that tree's copy of it has every such name
rewritten; a file that is that copy swept is left, so a second sweep changes nothing;
in any other file each such name is reported as ``needs a human`` and left, and the
rest of the file is rewritten as usual. No line is judged apart from its file: two
reviews of a first cut that did found wrong writes in every way it told lines apart.

A reference is rewritten only as a whole token. ``tests/test_a.py`` inside
``src/tests/test_a.py`` or ``tests/test_a.pyc`` is a different path and is
left alone (pinned by tests/repo/test_rewrite_path_refs.py).

Git metadata is never swept (FOR-1834): a ``.git`` entry and everything beneath one,
below the root swept, is neither read nor written, whatever target reaches it. A target
named inside one is refused in one line on stderr and changes no exit code. Other tools'
metadata under a target is still swept (FOR-1836): name the trees, never the repository
root. A folder that git places inside a git directory holds nothing but metadata (FOR-1837).
"""

from __future__ import annotations

import argparse
import ast
import bisect
import fnmatch
import json
import os
import re
import stat
import subprocess  # nosec B404 -- fixed git argv, validated revisions, no shell
import sys
import tokenize
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import path_ref_imports
from path_ref_checks import (
    Layout,
    ambiguous_export,
    code_references,
    source_binds,
    text_spans,
    unread_initializer,
)
from path_ref_clock import SHORT, Clock, GitClock, NoClock, Started, inside_git_directory
from path_ref_imports import (
    AmbiguousPackageMoveError,
    InvalidModuleNameError,
    UnknownSourceRootError,
)

RENAME_FIELDS = 3
UNRESOLVED_EXIT = 3
FORM_PATH = "path"
FORM_DOTTED = "dotted"
_NEWLINE = re.compile(r"\r\n|\r|\n")
_REST = re.compile(r"(?:\.\w+)*")  # the rest of a dotted name after its matched start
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
    # The dotted form in TEXT (FOR-1815). ``pattern`` holds a moved name back in front of
    # a destination; ``text`` matches it there, and ``nested`` says by key what follows
    # when the name may be read either way. ``moved`` is the file pair behind each key and
    # ``datable`` is False when rewriting a mapped path would change a line number.
    text: re.Pattern[str] | None = None
    nested: Mapping[str, re.Pattern[str]] = field(default_factory=dict[str, re.Pattern[str]])
    moved: Mapping[str, tuple[str, str]] = field(default_factory=dict[str, tuple[str, str]])
    datable: bool = True

    @property
    def in_text(self) -> re.Pattern[str]:
        """What this rule matches in a string, a comment or a file that is not Python."""
        return self.text or self.pattern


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


def _text_pattern(
    modules: Mapping[str, str], kept: frozenset[str]
) -> tuple[re.Pattern[str], dict[str, re.Pattern[str]]]:
    """The dotted pattern for text, and per key the components that make a name two-sided.

    ``_dotted_pattern`` never matches a moved name in front of one of the mapping's
    destinations. In text that name may be the moved module's attribute instead, so here
    it is matched, and the second value says what must follow it for the question to
    arise: the first component of any destination below the key, which covers a package
    above a destination as well (``pkg.sub`` after ``pkg.py`` moves to ``pkg/sub/new.py``).
    A kept sibling of that spelling is not held back either: once the destination is on
    disk it is listed as kept, and the two are told apart by what the initializer binds.
    """
    destinations = frozenset(modules.values())
    items: list[str] = []
    nested: dict[str, re.Pattern[str]] = {}
    for key in sorted(modules, key=len, reverse=True):
        heads = sorted(
            {d[len(key) + 1 :].split(".")[0] for d in destinations if d.startswith(f"{key}.")}
        )
        if heads:
            nested[key] = re.compile(rf"\.({'|'.join(map(re.escape, heads))})(?!\w)")
        below = sorted(
            k[len(key) + 1 :]
            for k in kept
            if k.startswith(f"{key}.") and k[len(key) + 1 :].split(".")[0] not in heads
        )
        guard = rf"(?!\.(?:{'|'.join(map(re.escape, below))})(?!\w))" if below else ""
        items.append(re.escape(key) + guard)
    return re.compile(rf"(?<![\w./])(?:{'|'.join(items)})(?![\w/])"), nested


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
            text, nested = _text_pattern(modules, kept)
            rules.append(
                Rule(
                    _dotted_pattern(modules, kept),
                    modules,
                    FORM_DOTTED,
                    kept,
                    layout,
                    text,
                    nested,
                    path_ref_imports.source_paths(pairs, source_roots),
                    datable=not any(
                        _NEWLINE.search(path) for pair in pairs.items() for path in pair
                    ),
                )
            )
    return tuple(rules)


# Asked of a name that may be read either way: the rule, the match, and the component
# after it that makes it so. True rewrites the match; False leaves it.
Judge = Callable[[Rule, re.Match[str], str], bool]


def _two_sided(rule: Rule, match: re.Match[str]) -> str | None:
    """The component after a matched name that makes it a possible destination, or None."""
    tail = rule.nested.get(match.group(0))
    found = tail.match(match.string, match.end()) if tail else None
    return found.group(1) if found else None


def _rewrite_tokens(
    text: str, rules: Sequence[Rule], judge: Judge | None = None
) -> tuple[str, Counter[str]]:
    """Apply each rule in turn. A name that may be a destination is left unless ``judge`` says
    it is not one; with no judge every such name is left.

    So is one an earlier rule wrote: a mapped path may spell such a name (a file moved
    to ``pkg.new`` at the top), and what the mapping itself wrote is its destination,
    whatever the file's age. ``written`` marks those characters, kept only while a rule
    can ask. MEASURED 2026-12-03 on a cut without it: in a file from before the move the
    path rule wrote ``pkg.new`` and the dotted rule made it ``pkg.new.new``, exit 0.
    """
    counts: Counter[str] = Counter()
    written = bytearray(len(text)) if any(rule.nested for rule in rules) else None
    for rule in rules:
        pieces: list[str] = []
        marks = bytearray()
        position = 0
        for match in rule.in_text.finditer(text):
            head = _two_sided(rule, match)
            if head is not None and (
                (written is not None and any(written[match.start() : match.end()]))
                or not (judge is not None and judge(rule, match, head))
            ):
                continue
            new = rule.replacements[match.group(0)]
            pieces += [text[position : match.start()], new]
            if written is not None:
                marks += written[position : match.start()] + b"\x01" * len(new)
            position = match.end()
        if pieces:
            if written is not None:
                written = marks + written[position:]
            text = "".join([*pieces, text[position:]])
            counts[rule.form] += len(pieces) // 2
    return text, counts


@dataclass(frozen=True)
class Asked:
    """A clock and the swept file to ask it about: its path, and where the mapping says it was."""

    clock: Clock
    relative: str
    former: tuple[str, ...] = ()
    # What each moved name was before its move, kept for the whole sweep: it is a fact
    # about the move, and a sweep that rewrites the moved module must not read it twice.
    sides: dict[tuple[str, str], bool | None] = field(
        default_factory=dict[tuple[str, str], bool | None], compare=False
    )


def _lines(text: str) -> list[str]:
    """The lines of a text without their endings: a checkout may hold a file with other ones."""
    return _NEWLINE.split(text)


@dataclass
class _Dater:
    """Judges, for one file, each name that reads one way before a move and another after.

    ``body`` is the file as it is on disk and ``asked`` reads the tree a move started
    from. ``inner`` marks a sweep of that tree's own copy of the file, made to see
    whether the file is that copy swept: it asks no further such question, so two
    moves in one mapping cannot ask about each other for ever. ``line`` is the line
    the text handed to the token rules starts on and ``reading`` the text those lines
    belong to when import rewrites came between it and ``body``; both serve only to say
    where a reported name stands. Every name left because neither side could be shown
    is in ``notes``.
    """

    rules: Sequence[Rule]
    label: str
    body: str
    python: bool
    asked: Asked | None
    inner: bool = False
    line: int = 0
    reading: str | None = None
    notes: list[str] = field(default_factory=list[str])
    _sides: dict[tuple[str, str], bool | None] = field(
        default_factory=dict[tuple[str, str], bool | None]
    )
    _starts: dict[str, Started | NoClock] = field(default_factory=dict[str, "Started | NoClock"])
    _verdicts: dict[tuple[str, str], str | None] = field(
        default_factory=dict[tuple[str, str], str | None]
    )
    _counted: tuple[str, list[int]] | None = None
    _once: dict[str, int | None] | None = None
    rewrote: int = 0  # names that read two ways and were rewritten as from before the move

    def side(self, rule: Rule, key: str, head: str) -> bool | None:
        """Whether ``key.head`` was an attribute of the moved module: True, False, or None
        when that cannot be told.

        A plain module can hold nothing else under its name (FOR-1814 reports the import for
        the same reason). A package has an attribute of that name only when its initializer
        may bind one; when it binds none the text can only name the new home (FOR-1787).
        The initializer asked is the one the tree before the move holds, when there is
        such a tree: the one on disk may have been edited by the move itself. Where that
        tree also holds a module or a package of the name under the old one, the name was
        a real submodule that stayed, whatever the initializer may bind: not told, and
        never rewritten. That is asked of a plain module too: a folder of its name may
        stand beside it (MEASURED 2026-12-03: another file landed at ``pkg/sub/extra.py``
        one commit before ``pkg.py`` moved to ``pkg/sub/new.py``, and ``pkg.sub.extra``
        became ``pkg.sub.new.sub.extra`` with exit 0). With no tree the initializers on disk are read, and one the
        mapping moves that neither path holds says nothing: the text is left as FOR-1787
        pinned it, where the import of the same name is reported.
        """
        sides = self._sides if self.asked is None else self.asked.sides
        if (key, head) not in sides:
            sides[key, head] = self._side(rule, key, head)
        return sides[key, head]

    def _side(self, rule: Rule, key: str, head: str) -> bool | None:
        layout, modules, asked = rule.layout, rule.replacements, self.asked
        started = self._started(rule, key)
        if layout is None:
            return False
        plain = key in layout.plain_sources
        if not isinstance(started, Started) or asked is None:
            if plain:
                return True
            try:
                return ambiguous_export(layout, key, head, modules) and not unread_initializer(
                    layout, key, modules
                )
            except (RecursionError, MemoryError):  # an initializer the parser cannot take
                return None
        binds = True if plain else source_binds(started.source, key, head)
        if not binds:
            return binds
        old = rule.moved[key][0]
        folder = old.removesuffix(".py") if plain else old.rpartition("/")[0]
        stayed = any(
            asked.clock.holds(started.revision, path)
            for path in (f"{folder}/{head}.py", f"{folder}/{head}")
        )
        return None if stayed else True

    def decides(self, rule: Rule, match: re.Match[str], head: str) -> bool:
        """What ``__call__`` answers, with nothing noted: for a value judged after its tokens."""
        key = match.group(0)
        return self.side(rule, key, head) is True and self._verdict(rule, key, head) is None

    def __call__(self, rule: Rule, match: re.Match[str], head: str) -> bool:
        key = match.group(0)
        side = self.side(rule, key, head)
        if side is False:
            return False
        why = (
            f"whether {key}.{head} was an attribute of {key} before the move cannot be read"
            if side is None
            else self._verdict(rule, key, head)
        )
        if why is None:
            self.rewrote += 1
            return True
        if why:
            number = self._number(match)
            rest = _REST.match(match.string, match.end())
            where = self.label if number is None else f"{self.label}:{number + 1}"
            self.notes.append(
                f"{where} `{key}{rest.group(0) if rest else ''}` is ambiguous: an attribute "
                f"of {key} before the move and the new {key}.{head} after it; {why}"
            )
        return False

    def _verdict(self, rule: Rule, key: str, head: str) -> str | None:
        """None: the file is from before the move, rewrite. Empty: it is already swept. Else why not."""
        if (key, head) not in self._verdicts:
            self._verdicts[key, head] = self._judge(rule, key, head)
        return self._verdicts[key, head]

    def _judge(self, rule: Rule, key: str, head: str) -> str | None:
        own, started, asked = rule.replacements[key], self._started(rule, key), self.asked
        if own != f"{key}.{head}" and not own.startswith(f"{key}.{head}."):
            # `pkg.py` to `other/new.py` while another file lands at `pkg/extra.py`: the
            # attribute left with one move and the new home came with another.
            return (
                f"{key} itself moves to {own}, and {key}.{head} is where another mapped "
                "file lands: two moves are not told apart by one tree"
            )
        if isinstance(started, NoClock) or asked is None:
            return started.reason if isinstance(started, NoClock) else "no checkout was given"
        tree = f"{started.revision[:SHORT]}, the tree before the move,"
        copy = asked.clock.copy(started.revision, asked.relative, asked.former)
        if isinstance(copy, NoClock):
            return copy.reason
        if copy is None:
            return f"{tree} does not hold this file"
        now = _lines(self.body)
        if _lines(copy) == now:
            return None
        changed = (
            f"{tree} holds this file otherwise than it is now, and it is not that copy "
            "swept: which of its lines are from before the move no tree says"
        )
        if self.inner:
            return changed
        child = _Dater(self.rules, self.label, copy, self.python, asked, True, _starts=self._starts)
        try:
            swept = _rewrite(copy, self.rules, child).text
        except (RecursionError, MemoryError):  # an old blob must not end a sweep of today's files
            return f"{tree} holds a copy of this file that cannot be read"
        return "" if _lines(swept) == now else changed

    def _started(self, rule: Rule, key: str) -> Started | NoClock:
        if key not in self._starts:
            moved = rule.moved.get(key)
            if not rule.datable:
                found: Started | NoClock = NoClock("a mapped path holds a line break")
            elif moved is None:
                found = NoClock(f"more than one mapped file answers to {key}")
            elif self.asked is None:
                found = NoClock("no checkout was given to read the tree before the move from")
            else:
                found = self.asked.clock.started(moved)
            self._starts[key] = found
        return self._starts[key]

    def _number(self, match: re.Match[str]) -> int | None:
        """The line of ``body`` a reported name stands on, or None when it has no one line.

        Import rewrites may stand between the file and the text the name is read from: a
        split adds lines. The line is then found by its text, where the file holds that
        text once. No two texts are aligned: MEASURED 2026-12-02 on an earlier cut that
        did, 8.9 s for one reported name in an 8,000-line file against 0.24 s at ea7de7d4.
        """
        if self._counted is None or self._counted[0] is not match.string:
            self._counted = (match.string, [m.end() for m in _NEWLINE.finditer(match.string)])
        read = self.line + bisect.bisect_right(self._counted[1], match.start())
        if self.reading is None:
            return read
        if self._once is None:
            self._once = {}
            for number, line in enumerate(_lines(self.body)):
                self._once[line] = None if line in self._once else number
        lines = _lines(self.reading)
        return self._once.get(lines[read]) if read < len(lines) else None


def rewrite_text(text: str, rules: Sequence[Rule]) -> tuple[str, int]:
    """Apply every rule as a whole-token rewrite; return the text and the count."""
    text, counts = _rewrite_tokens(text, rules)
    return text, sum(counts.values())


def rewrite_source(
    text: str,
    rules: Sequence[Rule],
    *,
    python: bool,
    label: str = "",
    asked: Asked | None = None,
) -> path_ref_imports.ImportResult:
    """Rewrite one file.

    Any other file is text from end to end. A Python file has its import
    statements rewritten by ``ast``, then the token rules run over its string
    literals and comments only, and every expression that names a moved module
    is reported instead of edited. One that cannot be read is left as it was.
    ``asked`` reads the tree a move started from; a name that reads one way before
    a move and another after it is rewritten only in a file that is that tree's copy,
    and reported where neither side can be shown.
    """
    first = _Dater(rules, label, text, python, asked)
    result = _rewrite(text, rules, first)
    if result.text == text or not any(rule.nested for rule in rules):
        return result
    # Where a moved name's new home lies under the old one, what a sweep writes can read
    # as unswept to the next: `"pkg"` edited in after the move becomes `"pkg.new"`, which
    # may be, byte for byte, the file from before the move. So the sweep is run once more
    # over its own output. A file in which that second sweep would rewrite such a name is
    # not written. Only that is asked, not whether the text would change at all: a chain
    # in the same mapping (`a` to `b`, `b` to `c`) changes twice by its nature.
    second = _Dater(rules, label, result.text, python, asked)
    _rewrite(result.text, rules, second)
    if second.rewrote:
        return path_ref_imports.ImportResult(
            text, unresolved=[*result.unresolved, f"{label}: {NOT_STABLE}"]
        )
    if len(second.notes) > len(first.notes):
        # Written all the same: the names are right as the mapping reads them. The next
        # sweep reports them, so this one says so and exits as that one will.
        result.unresolved.append(
            f"{label}: this sweep writes {len(second.notes) - len(first.notes)} name(s) "
            "that read two ways from now on, and the next sweep reports each"
        )
    return result


def _rewrite(text: str, rules: Sequence[Rule], dater: _Dater) -> path_ref_imports.ImportResult:
    label = dater.label
    if not dater.python:
        new_text, counts = _rewrite_tokens(text, rules, dater)
        return path_ref_imports.ImportResult(new_text, counts, list(dater.notes))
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
        wanted = any(rule.in_text.search(result.text) for rule in rules)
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
    starts = [0, *(match.end() for match in _NEWLINE.finditer(result.text))]
    if result.text != text:
        dater.reading = result.text
    for start, end in spans:
        dater.line = bisect.bisect_right(starts, start) - 1
        inside, token_counts = _rewrite_tokens(result.text[start:end], rules, dater)
        pieces += [result.text[position:start], inside]
        result.counts.update(token_counts)
        position = end
    result.unresolved += dater.notes
    final = "".join([*pieces, result.text[position:]])
    if final != result.text and not _text_only(result.text, final, rules, dater):
        # The file is left as it was; the notes already raised for it are kept.
        return path_ref_imports.ImportResult(
            text, unresolved=[*result.unresolved, f"{label}: {TEXT_BECAME_CODE}"]
        )
    result.text = final
    return result


NOT_STABLE = (
    "a second sweep would change what this one writes, rewriting a name this one wrote: "
    "which of the two is right is not told, left as it was"
)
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


def _text_only(before: str, after: str, rules: Sequence[Rule], dater: _Dater) -> bool:
    """True when ``after`` parses to ``before``'s code with only literal values rewritten.

    Each literal is untouched or holds exactly the old value with the rules applied to it:
    a quote that ends a string early, a backslash that starts an escape, or a brace
    that opens an f-string field changes the code or the value, never only the text.
    A name that reads two ways is rewritten in a value exactly where ``dater`` rewrites
    it in a token, which it decides for the whole file and so for the value as well.
    MEASURED 2026-12-02 on a first cut that took either spelling of each such name:
    ``("pkg." "new.helper")`` written AFTER the move became ``pkg.new.new.helper``, since
    no one piece spells the name and the value check was the only thing left to refuse it.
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
        held = now if isinstance(now, str) else now.decode("latin-1")
        if held != _rewrite_tokens(text, rules, dater.decides)[0]:
            return False
    return True


def _names_git(path: str, top: str) -> bool:
    """True when a ``.git`` component stands in ``path`` below ``top``, both absolute.

    Only what is below ``top`` counts, so a tree kept beneath a folder named ``.git`` is
    still swept; a path that is not below ``top`` at all is judged by all of its components.
    Letter case is ignored, as git itself refuses ``.GIT`` in a tree on every platform.
    Text, not ``pathlib``: MEASURED 2026-12-03 on a cut that asked ``PurePath.is_relative_to``
    of every file, 4.4 s of a 7.7 s walk of 20,000 files went to it.
    """
    below = _below(path, top)
    parts = (path if below is None else below).split(os.sep)
    return any(part.casefold() == ".git" for part in parts)


def _below(path: str, top: str) -> str | None:
    """What ``path`` holds below ``top``, or None when it is not below it.

    A path that does not start with ``top`` as text may still be below it, where the
    filesystem ignores case and a link spells the root another way, so the filesystem is
    asked (MEASURED 2026-12-03 on a first cut that compared text alone, root ``.git/wt``:
    a link spelled through ``.git/WT`` was dropped from the sweep in silence).
    """
    if path == top:
        return ""
    lead = top.rstrip(os.sep) + os.sep
    if path.startswith(lead):
        return path[len(lead) :]
    pieces, depth = path.split(os.sep), len(top.split(os.sep))
    if len(pieces) >= depth and _same_file(os.sep.join(pieces[:depth]) or os.sep, top):
        return os.sep.join(pieces[depth:])
    return None


def _same_file(one: str, other: str) -> bool:
    try:
        return os.path.samefile(one, other)
    except (OSError, ValueError):  # one of them is not there: not the same file
        return False


_LINKS = 40  # no kernel follows more links than this in one path (32 on macOS, 40 on Linux)


def _names_through_links(name: str) -> Iterator[str]:
    """Each further name a path takes as the kernel follows one link after another.

    A link is replaced by the text it holds, ``..`` steps back from where the links so
    far have led, and nothing is folded ahead of its turn; a path with no link in it has
    no further name. MEASURED 2026-12-03 at
    ``8883c5eb``, CodeRabbit on pull request 482: with ``repo/.git`` a link to ``../store``
    and ``docs/cfg`` a link to ``../.git/config``, a sweep of ``docs`` rewrote
    ``store/config``. The name as spelled and the name fully resolved hold no ``.git``;
    the one in between, ``repo/.git/config``, does.
    """
    pending = (name if os.path.isabs(name) else os.path.join(os.getcwd(), name)).split(os.sep)
    done: list[str] = []
    links = 0
    while pending:
        part = pending.pop(0)
        if part in ("", os.curdir):
            continue
        if part == os.pardir:
            del done[-1:]
            continue
        try:
            held = os.readlink(os.sep + os.sep.join([*done, part]))
        except (OSError, ValueError):  # no link: a folder, a file, or nothing there
            done.append(part)
            continue
        links += 1
        if links > _LINKS:  # a loop, or a chain the kernel gives up on as well
            return
        if os.path.isabs(held):
            done = []
        pending = held.split(os.sep) + pending
        yield os.path.normpath(os.sep + os.sep.join(each for each in (*done, *pending) if each))


def _git_metadata(root: Path) -> Callable[[Path], bool]:
    """The test for git metadata under ``root``: a ``.git`` entry, or anything beneath one.

    A ``.git`` entry is a directory, or the one-line file a linked worktree and a submodule
    hold. A path is judged under every name it has: as spelled, with ``..`` folded so
    ``.git/../docs/a.md`` stays an ordinary file, and under each name it takes as the kernel
    follows one link after another, down to the real one, since every one of them reaches
    the same bytes. MEASURED 2026-12-03 at ``1adcfc7b`` (FOR-1834), each with ``--apply``:
    a sweep of ``.`` rewrote ``.git/config`` to ``[branch "pkg.new"]`` after ``pkg.py``
    moved to ``pkg/new.py`` on a branch named ``pkg``, and three more files beside it;
    ``docs/cfg`` linked to ``../.git/config`` wrote the config under the link's name; and
    the target ``.GIT/config`` wrote it on a filesystem that ignores case, where the
    resolved path keeps the case typed. Names are judged below the root only; beyond
    them each folder swept is put to git, and one git places inside a git directory holds
    nothing but metadata (FOR-1837; MEASURED the same day, at ``1adcfc7b`` as well: a root
    of ``.git`` swept ``config`` with exit 0). A linked worktree kept at ``.git/wt`` is a
    work tree to git and is swept, from any root (MEASURED at ``a35f3a89``, which asked git
    once, for the root: a bare clone's worktree named from the clone was refused).

    A folder is judged once and a file in it costs one ``lstat``, unless the file is a
    link (MEASURED on a first cut that resolved every file: 7.1 s for the walk of 20,000
    files, 0.5 s before, 0.8 s as built). No more links are followed than a kernel follows:
    nothing is read or written through a longer chain, and resolving one of 994 links
    raised RecursionError on that first cut. Known limit, pinned (FOR-1836): a git
    directory under another name, a bare repository or the folder a ``.git`` file points
    to, is not recognised below the root, and neither is any other tool's metadata.
    """
    spelled = os.path.abspath(root)
    real = os.path.realpath(root) if os.path.exists(root) else spelled
    folders: dict[str, bool] = {}

    def reaches_git(name: str) -> bool:
        return any(_names_git(each, real) for each in _names_through_links(name))

    def held_by_git(folder: str) -> bool:
        if folder not in folders:
            folders[folder] = reaches_git(folder) or inside_git_directory(Path(folder))
        return folders[folder]

    def inside(path: Path) -> bool:
        name = os.fspath(path)
        if _names_git(os.path.abspath(name), spelled):
            return True
        try:
            mode = os.lstat(name).st_mode
        except (OSError, ValueError):  # nothing the kernel will open
            return False
        if stat.S_ISLNK(mode):
            if reaches_git(name):
                return True
            if not os.path.exists(name):
                return False
            found = os.path.realpath(name)
            return held_by_git(found if os.path.isdir(found) else os.path.dirname(found))
        return held_by_git(name if stat.S_ISDIR(mode) else os.path.dirname(name))

    return inside


def _files(root: Path, targets: Sequence[Path]) -> list[Path]:
    """Every file a target names or holds, less byte-code caches and git metadata."""
    in_git = _git_metadata(root)
    found: list[Path] = []
    for target in targets:
        path = root / target
        held = (
            [path]
            if path.is_file()
            else [
                p for p in sorted(path.rglob("*")) if p.is_file() and "__pycache__" not in p.parts
            ]
        )
        found.extend(p for p in held if not in_git(p))
    return found


def run(
    root: Path,
    targets: Sequence[Path],
    rules: Sequence[Rule],
    *,
    excludes: Sequence[str],
    apply: bool,
    clock: Clock | None = None,
) -> Report:
    """Sweep the targets under ``root``; write only when ``apply`` is set.

    ``clock`` reads the tree a move started from, for the names that read one way before
    a move and another after it; without one every such name is reported.
    """
    report = Report()
    former: dict[str, list[str]] = {}
    sides: dict[tuple[str, str], bool | None] = {}
    for old, new in (rules[0].replacements if rules else {}).items():
        former.setdefault(new, []).append(old)
    for path in _files(root, targets):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        relative = path.relative_to(root).as_posix()
        asked = (
            None
            if clock is None
            else Asked(clock, relative, tuple(former.get(relative, ())), sides)
        )
        result = rewrite_source(
            text, rules, python=path.suffix == ".py", label=relative, asked=asked
        )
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
    in_git = _git_metadata(root)
    for target in args.targets:
        if in_git(root / target):  # named by the caller, so never passed over in silence
            print(f"rewrite_path_refs: {target}: git metadata is never swept", file=sys.stderr)
    clock = GitClock(root)
    try:
        report = run(
            root, args.targets, rules, excludes=args.exclude, apply=args.apply, clock=clock
        )
    finally:
        clock.close()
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
