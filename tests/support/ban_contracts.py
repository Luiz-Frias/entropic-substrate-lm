"""The lift boundary as import contracts: which contracts ban a liftable root, and a scratch
project that shows each one red.

Plan ruling R14: the two liftable roots never import the shared namespace, and the kernel never
imports the platform. This module holds the two halves the proofs share.

* A PURE reading of the committed contract text against the member table. A root is liftable
  when it is not held by several members (the shared namespace is the one root they split).
  ``unbanned_roots`` names every liftable root with no ban contract. A contract counts as a ban
  only in its closed shape: type ``forbidden``, exactly one source module that is the root, the
  shared roots among its forbidden modules, and no other key. An ``ignore_imports`` line, an
  ``allow_indirect_imports`` or an ``as_packages`` setting, a wildcard or an unparsable module
  value makes the contract count as ABSENT, never as satisfying, so a ban weakened later reads
  as missing. A parse error raises: nothing here swallows one.
* A SCRATCH project laid out by the member table, carrying the committed contract text byte for
  byte, in which a line is planted into a liftable root and ``lint-imports`` is run in a child
  that sees only the scratch roots (``tests/support/import_linter_child.py``). The scratch holds
  the namespace's modules at the member that owns each in the real tree, so a planted import of
  a member's part resolves to a real node of the graph.

Assertions prove the cause and not an exit code: the contract's name, the word BROKEN or KEPT,
and the exact planted edge. A forbidden module that is not in the graph is dropped silently by
import-linter, so a plant that never resolved reads KEPT; every KEPT arm that matters therefore
needs a control in the same layout that shows the file is analysed.
"""

from __future__ import annotations

import os
import re
import subprocess  # nosec B404 -- type annotations only; the child is started in import_linter_child
from collections import Counter
from collections.abc import Sequence
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path

import member_table

import repo_paths
from import_linter_child import run_import_linter

CONTRACT_PREFIX = "importlinter:contract:"
CLOSED_KEYS = frozenset({"name", "type", "source_modules", "forbidden_modules"})
# The only [importlinter] header keys the ban proof accepts: the roots the analysis reads and the
# external-package setting. Any other header key is a header-level weakening (see header_is_closed).
HEADER_KEYS = frozenset({"root_packages", "include_external_packages"})
_MODULE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")

# The modules of the shared namespace a plant can land on. Plain literals, each under a landed
# first segment; the scratch makes each at the member that holds it in the real tree.
NAMESPACE_MODULES = (
    "entropic_substrate.kernel",
    "entropic_substrate.cli",
    "entropic_substrate.composition",
)
CONFIG_NAME = "scratch.importlinter"
STUB = '"""A scratch root."""\n\nfrom __future__ import annotations\n\n__all__: list[str] = []\n'


@dataclass(frozen=True)
class Ban:
    """One admissible ban contract: its id, its printed name, its source and its forbidden set."""

    contract_id: str
    name: str
    source: str
    forbidden: tuple[str, ...]


# --- the committed text against the member table (pure) ------------------------------------


def shared_roots(members: Sequence[member_table.Member] = member_table.MEMBERS) -> frozenset[str]:
    """The import roots more than one member holds: the shared namespace."""
    held = Counter(root for member in members for root in set(member.import_roots))
    shared = frozenset(root for root, count in held.items() if count > 1)
    if not shared:
        message = "no import root is held by more than one member: the table has no namespace"
        raise ValueError(message)
    return shared


def liftable_roots(
    members: Sequence[member_table.Member] = member_table.MEMBERS,
) -> tuple[str, ...]:
    """Every import root that is not the shared namespace, in table order, once each."""
    shared = shared_roots(members)
    seen: dict[str, None] = {}
    for member in members:
        for root in member.import_roots:
            if root not in shared:
                seen.setdefault(root)
    return tuple(seen)


def root_of(name: str, members: Sequence[member_table.Member] = member_table.MEMBERS) -> str:
    """The one import root of the member called ``name``; refused by name when it has none."""
    for member in members:
        if member.name == name and len(member.import_roots) == 1:
            return member.import_roots[0]
    message = f"no member {name!r} with exactly one import root"
    raise LookupError(message)


def committed_text() -> str:
    """The committed ``.importlinter``: what every proof reads, so deleting a ban turns it red."""
    return (repo_paths.REPO_ROOT / ".importlinter").read_text(encoding="utf-8")


def parse(text: str) -> ConfigParser:
    """The contract file as a parser. A duplicate section or option, or a missing header, raises."""
    config = ConfigParser()
    config.read_string(text)
    return config


def _modules(value: str | None) -> tuple[str, ...] | None:
    """The module names of a multi-line value, or ``None`` when any is not a plain dotted name."""
    if value is None:
        return None
    names = tuple(line.strip() for line in value.splitlines() if line.strip())
    if not names or not all(_MODULE.fullmatch(name) for name in names):
        return None
    return names


def _ban_of(config: ConfigParser, section: str, shared: frozenset[str]) -> Ban | None:
    body = config[section]
    name = body.get("name")  # read first: a stray percent sign raises here, loudly
    if name is None or body.get("type") != "forbidden" or not set(body) <= CLOSED_KEYS:
        return None
    sources = _modules(body.get("source_modules"))
    forbidden = _modules(body.get("forbidden_modules"))
    if sources is None or forbidden is None or len(sources) != 1 or not shared <= set(forbidden):
        return None
    return Ban(section.removeprefix(CONTRACT_PREFIX), name, sources[0], forbidden)


def header_is_closed(config: ConfigParser) -> bool:
    """True when ``[importlinter]`` carries only the keys the ban proof was written against.

    A header-level option such as ``exclude_type_checking_imports`` applies to every contract, so
    it weakens a ban without touching the contract's own closed shape. The header is therefore
    pinned by exact allow-list, not by ``_ban_of``.
    """
    if not config.has_section("importlinter"):
        return True  # no header carries no header-level option; a contract's own parse still reads
    return set(config["importlinter"]) <= HEADER_KEYS


def bans(
    config: ConfigParser, members: Sequence[member_table.Member] = member_table.MEMBERS
) -> list[Ban]:
    """Every contract in its closed ban shape whose one source is a liftable root.

    A header outside ``HEADER_KEYS`` makes every ban count as ABSENT: the result is empty, so
    ``unbanned_roots`` names every liftable root and the weakening reads as missing, never as kept.
    """
    if not header_is_closed(config):
        return []
    shared, liftable = shared_roots(members), set(liftable_roots(members))
    found = (
        _ban_of(config, section, shared)
        for section in config.sections()
        if section.startswith(CONTRACT_PREFIX)
    )
    return [ban for ban in found if ban is not None and ban.source in liftable]


def unbanned_roots(members: Sequence[member_table.Member], config: ConfigParser) -> list[str]:
    """The liftable roots of the table that no ban contract names as its source."""
    banned = {ban.source for ban in bans(config, members)}
    return [root for root in liftable_roots(members) if root not in banned]


def ban_for(root: str, found: Sequence[Ban]) -> Ban:
    """The one ban whose source is ``root``; none, or two, is refused."""
    matching = [ban for ban in found if ban.source == root]
    if len(matching) != 1:
        message = f"expected exactly one ban contract for {root!r}, found {len(matching)}"
        raise LookupError(message)
    return matching[0]


# --- the scratch project ---------------------------------------------------------------------


@dataclass(frozen=True)
class Scratch:
    root: Path
    config: Path

    def source_path(self) -> str:
        """Every member's source root under the scratch: all a child interpreter is given."""
        return os.pathsep.join(
            str(self.root / member.source_root) for member in member_table.MEMBERS
        )

    def root_file(self, import_root: str) -> Path:
        """The ``__init__.py`` of a liftable root, at the one member that holds it."""
        holders = [member for member in member_table.MEMBERS if import_root in member.import_roots]
        if len(holders) != 1:
            message = f"{import_root!r} is held by {len(holders)} members, expected one"
            raise LookupError(message)
        return self.root / holders[0].source_root / import_root / "__init__.py"


def namespace_module_dir(dotted: str) -> Path:
    """The repo-relative directory that holds ``dotted`` in the REAL tree, at exactly one member."""
    present = [
        relative
        for relative in member_table.package_candidates(dotted)
        if (repo_paths.REPO_ROOT / relative).is_dir()
    ]
    if len(present) != 1:
        message = f"{dotted!r} is a directory under {len(present)} members, expected one"
        raise LookupError(message)
    return Path(present[0])


def build_scratch(root: Path, *, config_text: str | None = None) -> Scratch:
    """Lay out one source root per table row, the namespace modules, and the contract text.

    ``config_text`` is the committed ``.importlinter`` byte for byte unless a test hands a
    mutated text. Each liftable root is a regular package holding only ``STUB``.
    """
    shared = shared_roots()
    for member in member_table.MEMBERS:
        for import_root in member.import_roots:
            directory = root / member.source_root / import_root
            directory.mkdir(parents=True, exist_ok=True)  # a namespace portion has no __init__
            if import_root not in shared:
                (directory / "__init__.py").write_text(STUB, encoding="utf-8")
    for dotted in NAMESPACE_MODULES:
        module = root / namespace_module_dir(dotted)
        module.mkdir(parents=True, exist_ok=True)
        (module / "__init__.py").write_text("", encoding="utf-8")
    config = root / CONFIG_NAME
    if config_text is None:
        config.write_bytes((repo_paths.REPO_ROOT / ".importlinter").read_bytes())
    else:
        config.write_text(config_text, encoding="utf-8")
    return Scratch(root=root, config=config)


def plant(scratch: Scratch, import_root: str, text: str) -> None:
    """Append ``text`` to a liftable root, after its docstring, future import and ``__all__``."""
    with scratch.root_file(import_root).open("a", encoding="utf-8") as handle:
        handle.write(text)


def revert(scratch: Scratch, import_root: str) -> None:
    """Put a liftable root back to ``STUB``: the revert every BROKEN arm is followed by."""
    scratch.root_file(import_root).write_text(STUB, encoding="utf-8")


def lint(scratch: Scratch, selected: Sequence[Ban]) -> subprocess.CompletedProcess[str]:
    """``lint-imports`` over the selected ban contracts of the scratch, parse cache off."""
    return run_import_linter(
        scratch.config,
        cwd=scratch.root,
        path=scratch.source_path(),
        contracts=[ban.contract_id for ban in selected],
        no_cache=True,
    )


# --- assertions that name the cause ------------------------------------------------------------


def squash(text: str) -> str:
    """The report wraps a long line; an edge or a name does not wrap, so compare squashed."""
    return " ".join(text.split())


def tail(done: subprocess.CompletedProcess[str]) -> str:
    return done.stdout[-2000:] + done.stderr[-1000:]


def assert_broken(done: subprocess.CompletedProcess[str], ban: Ban, edges: Sequence[str]) -> None:
    """Exit 1, the ban named as BROKEN, and each planted edge printed."""
    report = squash(done.stdout)
    assert done.returncode == 1, tail(done)
    assert f"{ban.name} BROKEN" in report, tail(done)
    for edge in edges:
        assert edge in report, (edge, tail(done))


def assert_kept(done: subprocess.CompletedProcess[str], found: Sequence[Ban]) -> None:
    """Exit 0 and every ban named as KEPT, none BROKEN."""
    report = squash(done.stdout)
    assert done.returncode == 0, tail(done)
    assert "BROKEN" not in report, tail(done)
    for ban in found:
        assert f"{ban.name} KEPT" in report, tail(done)
