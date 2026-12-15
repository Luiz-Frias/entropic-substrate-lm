"""Where a duplicate key or table sits, found after the parser has already refused.

``tomllib`` refuses a duplicate but tells it in prose, with a line and a column and no key
path, and the prose is not a versioned interface. So nothing here reads the parser's message.
The text is cut into statements with the parser itself: lines accumulate until the
accumulation parses on its own, and each statement's own parse says which key path it
defines (a table header is told by its leading ``[``). The first statement to define a path
an earlier statement defined is the duplicate. A statement the parser meets a limit on (an
integer past the digit limit, a nesting past the recursion limit) ends the scan.

This runs only after ``tomllib`` has refused the whole text, and nothing it finds ever
becomes a value. A refusal it cannot place (a syntax error, a duplicate inside one inline
table, an array of tables, a clash it does not model) returns ``None`` and the caller
refuses under the generic decode reason.
"""

from __future__ import annotations

import tomllib
from collections.abc import Iterator
from typing import cast

__all__ = ["locate"]


def _statements(text: str) -> Iterator[tuple[str, dict[str, object]]]:
    """Each statement of the text with its own parse; ends early at one that never parses."""
    pending: list[str] = []
    for line in text.splitlines():
        pending.append(line)
        statement = "\n".join(pending)
        try:
            parsed = tomllib.loads(statement)
        except tomllib.TOMLDecodeError:
            continue
        except (ValueError, RecursionError):
            # A parser limit (the integer digit limit, the nesting depth), not a syntax fault: the
            # statement can be neither read nor placed, so the scan ends here and the caller keeps
            # its decode refusal. MEASURED 2026-12-10, Python 3.12.15 (CodeRabbit loop 2): raised
            # bare out of the caller's own handler.
            return
        pending = []
        yield statement, parsed


def _leaves(prefix: tuple[str, ...], value: object) -> Iterator[tuple[str, ...]]:
    """Each leaf path under ``value``, depth first in key order, by an explicit stack.

    Not recursive: the parser admits a dotted key as many parts deep as the recursion limit, and
    a walk that recursed once per part raised ``RecursionError`` out of ``locate``. MEASURED
    2026-12-10, Python 3.12.15 (CodeRabbit loop 3).
    """
    pending: list[tuple[tuple[str, ...], object]] = [(prefix, value)]
    while pending:
        path, item = pending.pop()
        if isinstance(item, dict) and item:
            # cast: isinstance narrows to dict[Unknown, Unknown]; TOML keys are str.
            table = cast("dict[str, object]", item)
            pending.extend(((*path, key), table[key]) for key in reversed(table))
        else:
            yield path


def locate(text: str) -> tuple[str, ...] | None:
    """The key path of the first duplicate key or table in refused ``text``, or ``None``."""
    table: tuple[str, ...] = ()
    keys: set[tuple[str, ...]] = set()
    tables: set[tuple[str, ...]] = set()
    for statement, parsed in _statements(text):
        if not parsed:
            continue
        opening = statement.lstrip()
        if opening.startswith("[["):
            return None
        if opening.startswith("["):
            path = next(_leaves((), parsed))
            if path in tables or path in keys:
                return path
            tables.add(path)
            table = path
            continue
        for path in _leaves(table, parsed):
            if path in keys or path in tables:
                return path
            keys.add(path)
    return None
