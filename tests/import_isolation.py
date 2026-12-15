"""Keep a test session on the tree under test: drop path entries that hold another copy.

A tree's own source reaches ``sys.path`` through the root conftest. An environment
reaches it too, through an editable install that names ONE checkout, so a session
started in a throwaway export of a commit would see its own source and the
checkout's as portions of one namespace package. The origin check in
``tests/suite_plugin.py`` refuses that session; this module is what keeps it from
happening, by removing the foreign entries before anything imports an owned root.

Standard library only, and it takes everything from its caller: the tree under
test and the import roots it owns. It never derives a root from its own location,
because a member that has a tests root of its own calls it by name from its own
conftest.

Each ``sys.path`` entry is judged by what it contains, and doubt fails closed:

- inside the tree under test: kept, whatever it holds;
- outside the tree, holding no owned root: kept, it is none of this module's business;
- outside the tree, holding an owned root and nothing else importable: dropped;
- outside the tree, holding an owned root beside any other importable name
  (a site-packages directory, a plain ``PYTHONPATH`` directory with other code in
  it), or one that cannot be listed: the session is refused by name. Dropping it
  would prune third-party code, and keeping it would test code from outside the
  tree, so neither is a choice this module may make for the caller.

"Holds an owned root" is what the import system answers, not a spelling check: a
bare directory with no ``__init__.py`` counts, because that is exactly what a
namespace portion is. "Inside the tree" is judged on resolved paths, symlinks
followed, a relative entry (and the empty string) read against the working
directory at the moment the bootstrap runs, the way the origin check judges it.

``sys.path`` is edited in place, and the import caches are invalidated at the end of the
prune, so no finder cached before the edit answers for it. A refusal raises, which ends the session with a
non-zero status; there is no skip and no quiet exit.
"""

from __future__ import annotations

import importlib
import importlib.machinery
import os
import sys
from collections.abc import Collection, Iterable
from pathlib import Path

__all__ = ["ForeignSourceError", "holds_owned_root", "prune_foreign_roots"]

# Directory names that are not importable names: installed-distribution metadata
# and the bytecode cache. Everything else, a directory with or without an
# ``__init__.py``, is a name the import system would resolve.
_METADATA_SUFFIXES = (".dist-info", ".egg-info", ".data")
_NOT_NAMES = frozenset({"__pycache__"})


class ForeignSourceError(RuntimeError):
    """A path entry outside the tree holds an owned root and cannot be dropped."""


def _resolved(entry: str) -> Path:
    # ``Path("")`` is the working directory, which is what an empty entry means.
    return Path(entry).resolve()


def holds_owned_root(entry: str, owned: Collection[str]) -> list[str]:
    """The owned names the import system would find in ``entry``, as it would find them."""
    return sorted(
        name
        for name in owned
        if importlib.machinery.PathFinder.find_spec(name, [entry or "."]) is not None
    )


def _importable_names(directory: Path) -> set[str]:
    """Top-level names the import system could resolve from ``directory``.

    Raises ``OSError`` when the directory cannot be listed.
    """
    suffixes = tuple(importlib.machinery.all_suffixes())
    names: set[str] = set()
    for item in os.scandir(directory):
        name = item.name
        if item.is_dir():
            if name in _NOT_NAMES or name.endswith(_METADATA_SUFFIXES):
                continue
            if name.isidentifier():
                names.add(name)
        elif name.endswith(suffixes):
            stem = name.split(".", 1)[0]
            if stem.isidentifier():
                names.add(stem)
    return names


def _inside(candidate: Path, tree: Path) -> bool:
    return candidate.is_relative_to(tree)


def prune_foreign_roots(*, tree: Path, owned: Iterable[str]) -> list[str]:
    """Drop the ``sys.path`` entries that hold an owned root from outside ``tree``.

    Returns the entries dropped, as they were spelled. Raises
    ``ForeignSourceError`` for an entry that must not be dropped, and
    ``ValueError`` when no owned root is given: an empty set would prune nothing
    and report success.
    """
    owned_names = frozenset(owned)
    if not owned_names:
        message = "no owned import root was given; refusing to judge sys.path against nothing"
        raise ValueError(message)
    home = tree.resolve()
    kept: list[str] = []
    dropped: list[str] = []
    for entry in sys.path:
        if not isinstance(entry, str):
            kept.append(entry)
            continue
        directory = _resolved(entry)
        if _inside(directory, home):
            kept.append(entry)
            continue
        # Asked of the resolved directory: the import system caches a finder per
        # spelled entry, and a relative one would answer for an earlier working directory.
        found = holds_owned_root(str(directory), owned_names)
        if not found:
            kept.append(entry)
            continue
        try:
            others = _importable_names(directory) - owned_names
        except OSError as error:
            message = (
                f"sys.path entry {entry!r} holds {', '.join(found)} from outside the tree under "
                f"test ({home}), and its other content cannot be listed ({error}); refusing the "
                "session rather than keep or drop it unseen"
            )
            raise ForeignSourceError(message) from error
        if others:
            listed = ", ".join(sorted(others)[:8])
            message = (
                f"sys.path entry {entry!r} holds {', '.join(found)} from outside the tree under "
                f"test ({home}) and also other importable code ({listed}). It cannot be dropped "
                "without pruning that code and cannot be kept without testing source from "
                "outside the tree; remove the installed copy or run in an environment without it"
            )
            raise ForeignSourceError(message)
        dropped.append(entry)
    sys.path[:] = kept
    # The edit changed what the import system may find. A finder cached for an entry
    # keeps the listing it built (a relative spelling can also be cached for an earlier
    # working directory; CPython 3.12.15 deletes those entries here), so every cached
    # finder is asked to forget before anything imports an owned root.
    importlib.invalidate_caches()
    return dropped
