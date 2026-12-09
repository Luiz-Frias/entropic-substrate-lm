#!/usr/bin/env python3
"""The wire-family catalog: the versioned wire names this repository writes as literals, by AST.

A wire family is a string such as ``<name>-v<N>``: a reader admits a record only
when its schema field spells one of them. The literals stay in code (ruling R18);
this script reads every ``*.py`` under ``ROOTS`` and writes ONE committed file,
``scripts/wire_family_catalog.json``, that says which names exist, how many times
each is written, and in which files. ``tests/repo/test_wire_family_catalog.py``
regenerates it in memory and fails on any difference, and holds the define-once
lint that reads it.

The catalog is a pure function of the ``*.py`` files under the roots. It reads
neither its own previous output nor git, so it means the same thing in a
checkout, in the throwaway export a stage runs in, and in CI.

A name is counted only as a WHOLE string or bytes constant (bytes must decode as
ASCII): a family quoted inside a longer message is prose, not a spelling. A name
built by an f-string has no literal to count, so each f-string whose text forms a
versioned name with a field in it is catalogued as a TEMPLATE, never expanded.

WHAT THIS DOES NOT COUNT, so that nobody reads the catalog as complete:

* a name BUILT at run time by ``+``, ``%``, ``str.format`` or ``str.join``. MEASURED
  2026-12-03 (FOR-1820, review round 2): four such sites build two step and two
  checkpoint schema names of the D ladder from a prefix, and those names have no
  row here or a row that counts only their reader. The lint pins those sites as an
  exact set (``BUILT_NAME_SITES``), so the blind spot cannot grow unseen; the
  horizon that moves that code spells the names as constants and empties the set;
* a versioned name that is the PREFIX of a longer constant, such as a hash domain
  tag written ``name-v1:``;
* a versioned label spelled with underscores: the pattern is hyphens only.

Standard library only: it runs from a bare interpreter before the project
environment is trusted and imports nothing first-party.

    python -I scripts/wire_family_catalog.py            write the catalog
    python -I scripts/wire_family_catalog.py --check    exit 1 when the committed file differs
    python -I scripts/wire_family_catalog.py --stdout   print what would be written
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

SCHEMA: Final = "wire-family-catalog-v1"
CATALOG_RELATIVE: Final = "scripts/wire_family_catalog.json"
OWN_RELATIVE: Final = "scripts/wire_family_catalog.py"

# The member table's source roots are not read here (this script imports nothing first-party);
# tests/repo/test_wire_family_catalog.py fails when a member's source root is missing from this.
# tests/ is deliberately absent: a test spells a family as an expected value, by design.
ROOTS: Final = (
    "scripts",
    "src",
    "tools",
    "packages/entropic-kernel/src",
    "packages/entropic-platform/src",
    "packages/entropic-core/src",
    "packages/entropic-series-e/src",
    "packages/entropic-series-d/src",
    "packages/entropic-series-h/src",
    "packages/entropic-cli/src",
)

# The inclusion rule: a whole string constant that fullmatches this is a wire name.
PATTERN: Final = r"[a-z][a-z0-9]*(-[a-z0-9]+)*-v[0-9]+"
_NAME: Final = re.compile(PATTERN)
# A template: an f-string whose text, each formatted field written ``{}``, is a versioned name.
# The version may mix digits and fields in any order (``-v{major}1``, ``-v{a}{b}``): MEASURED
# 2026-12-04 (Codex on pull request 485), "digits OR one field" left ``f"x-v{prefix}1"`` neither
# a literal nor a template.
_TEMPLATE: Final = re.compile(r"(?:[a-z0-9]|\{\})(?:[a-z0-9-]|\{\})*-v(?:[0-9]|\{\})+")

# The names the pattern matches that are not wire families, each by exact name with its reason.
# Read from the site of each use (2026-12-03). A name that reads two ways stays a family.
# The generator skips the VALUE nodes of this assignment, in this file only (see _skipped).
_TABLE_NAMES: Final = frozenset({"EXCLUSIONS"})
EXCLUSIONS: Final[Mapping[str, str]] = {
    # Content-identity derivation tags: the first element of a content_identity tuple, hashed
    # into an identity value. A rename moves the derived digest, not a reader's admission.
    "h-uniform-target-length-buckets-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "prepared-sentence-corpus-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-byte-codec-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-law-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-preparation-v2": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-segmentation-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-source-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    "sentence-split-v1": "hashed into an identity value; a rename moves the derived digest, not a reader's admission",
    # Method, policy or construction labels carried as a value inside a record.
    "d1-seeded-normal-v1": "method label carried as a value inside a record: the encoder initialization name",
    "docker-fixed-argv-read-only-network-none-v2": "method label carried as a value inside a record: the isolation mechanism of the external analysis adapter",
    "enwik8-page-v1": "construction label carried as a value inside a record: the page construction version bound into the capture revision",
    "identity-byte-v1": "construction label carried as a value inside a record: construction_label of the identity byte codec",
    "permuted-byte-v1": "construction label carried as a value inside a record: construction_label of the permuted byte codec",
    "sha256-registered-seed-alias-sort-v1": "method label carried as a value inside a record: the roster algorithm of the blind review packet",
    "state-plus-log1p-horizon-v1": "method label carried as a value inside a record: feature_map of the span probe manifest",
    "stratified-reservoir-by-lag-v1": "policy label carried as a value inside a record: selection_policy of the span probe state",
    "synthetic-local-smoke-v1": "construction label carried as a value inside a record: the dataset of the local smoke manifest",
    "torch-cuda-events-and-peak-memory-v1": "method label carried as a value inside a record: the resource provider of the resource registration",
    "trapezoidal-monotonic-ns-v1": "method label carried as a value inside a record: the power integration method",
    "uniform-canonical-byte-v1": "construction label carried as a value inside a record: the identity of the uniform control binding",
}


@dataclass(frozen=True, slots=True)
class Site:
    """One place a name is written: a repository-relative POSIX path and a line."""

    path: str
    line: int


@dataclass(frozen=True, slots=True)
class Scan:
    """Every site of every wire name, and of every template, found under the roots."""

    literals: Mapping[str, tuple[Site, ...]]
    templates: Mapping[str, tuple[Site, ...]]


@dataclass(frozen=True, slots=True)
class CatalogCounts:
    """What a committed catalog says, decoded once: count per name or skeleton."""

    families: Mapping[str, int]
    exclusions: Mapping[str, int]
    templates: Mapping[str, int]


def repo_root() -> Path:
    """The checkout this file sits in, never the working directory."""
    root = Path(__file__).resolve().parents[1]
    if not (root / "pyproject.toml").is_file():
        message = f"{root} holds no pyproject.toml; this script must sit in <repo>/scripts"
        raise SystemExit(message)
    return root


def _skipped(tree: ast.Module, relative: str) -> frozenset[int]:
    """The exclusion table's own value nodes, found by assignment target, in this file only."""
    if relative != OWN_RELATIVE:
        return frozenset()
    skipped: set[int] = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
            value: ast.expr | None = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
            value = node.value
        else:
            continue
        if value is not None and any(name in _TABLE_NAMES for name in targets):
            skipped.update(id(inner) for inner in ast.walk(value))
    return frozenset(skipped)


def _skeleton(node: ast.JoinedStr) -> str:
    """The text of an f-string with each formatted field written ``{}``."""
    parts: list[str] = []
    for part in node.values:
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            parts.append(part.value)
        else:
            parts.append("{}")
    return "".join(parts)


def _whole_name(value: object) -> str | None:
    """The wire name a constant spells, if it is one: a str, or a bytes that decodes as ASCII."""
    if isinstance(value, bytes):
        try:
            text = value.decode("ascii")
        except UnicodeDecodeError:
            return None
    elif isinstance(value, str):
        text = value
    else:
        return None
    return text if _NAME.fullmatch(text) else None


def _scan_file(text: str, relative: str) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    tree = ast.parse(text, filename=relative)
    skipped = _skipped(tree, relative)
    format_specs = {
        id(node.format_spec)
        for node in ast.walk(tree)
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None
    }
    names: list[tuple[str, int]] = []
    templates: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        if isinstance(node, ast.Constant):
            name = _whole_name(node.value)
            if name is not None:
                names.append((name, node.lineno))
        elif isinstance(node, ast.JoinedStr) and id(node) not in format_specs:
            skeleton = _skeleton(node)
            if "{}" in skeleton and _TEMPLATE.fullmatch(skeleton):
                templates.append((skeleton, node.lineno))
    return names, templates


def scan_tree(root: Path, *, roots: Sequence[str] = ROOTS) -> Scan:
    """Every wire name and template written in a ``*.py`` under ``roots`` of ``root``.

    A root that is missing, a file that does not decode and a file that does not
    parse each raise and name the path: a measurement never skips what it cannot read.
    """
    literals: dict[str, list[Site]] = {}
    templates: dict[str, list[Site]] = {}
    for member_root in roots:
        base = root / member_root
        if not base.is_dir():
            message = f"scan root {member_root!r} is missing under {root}"
            raise FileNotFoundError(message)
        for file in sorted(base.rglob("*.py")):
            relative = file.relative_to(root).as_posix()
            try:
                found, built = _scan_file(file.read_text(encoding="utf-8"), relative)
            except (UnicodeDecodeError, SyntaxError) as error:
                message = f"{relative}: cannot be decoded or parsed: {error}"
                raise ValueError(message) from error
            for name, line in found:
                literals.setdefault(name, []).append(Site(relative, line))
            for skeleton, line in built:
                templates.setdefault(skeleton, []).append(Site(relative, line))
    return Scan(
        literals={name: tuple(sites) for name, sites in literals.items()},
        templates={skeleton: tuple(sites) for skeleton, sites in templates.items()},
    )


def _rows(sites_by_name: Mapping[str, Sequence[Site]], key: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for name in sorted(sites_by_name):
        per_path: dict[str, int] = {}
        for site in sites_by_name[name]:
            per_path[site.path] = per_path.get(site.path, 0) + 1
        rows.append(
            {
                key: name,
                "count": len(sites_by_name[name]),
                "sites": [{"path": path, "count": per_path[path]} for path in sorted(per_path)],
            }
        )
    return rows


def build_catalog(
    scan: Scan, exclusions: Mapping[str, str] = EXCLUSIONS, *, roots: Sequence[str] = ROOTS
) -> dict[str, object]:
    """The catalog as a JSON-ready value. Lists are sorted; no line numbers, no hashes."""
    family_sites = {name: sites for name, sites in scan.literals.items() if name not in exclusions}
    excluded_sites = {name: sites for name, sites in scan.literals.items() if name in exclusions}
    excluded_rows = _rows(excluded_sites, "name")
    for row in excluded_rows:
        row["reason"] = exclusions[str(row["name"])]
    every = scan.literals
    totals: dict[str, int] = {
        "occurrences": sum(len(sites) for sites in every.values()),
        "names": len(every),
        "written_more_than_once": sum(1 for sites in every.values() if len(sites) > 1),
        "written_in_more_than_one_file": sum(
            1 for sites in every.values() if len({site.path for site in sites}) > 1
        ),
        "family_names": len(family_sites),
        "exclusion_names": len(excluded_sites),
        "template_sites": sum(len(sites) for sites in scan.templates.values()),
    }
    return {
        "schema": SCHEMA,
        "pattern": PATTERN,
        "roots": sorted(roots),
        "totals": totals,
        "families": _rows(family_sites, "name"),
        "exclusions": excluded_rows,
        "templates": _rows(scan.templates, "skeleton"),
    }


def render(catalog: Mapping[str, object]) -> str:
    """The catalog's exact bytes as text: ASCII, indent 2, LF, one trailing newline."""
    return json.dumps(catalog, indent=2, ensure_ascii=True) + "\n"


def _counts(rows: object, key: str) -> dict[str, int]:
    if not isinstance(rows, list):
        message = f"catalog {key} rows are not a list"
        raise TypeError(message)
    found: dict[str, int] = {}
    for row in rows:  # pyright: ignore[reportUnknownVariableType] -- narrowed by isinstance below
        if not isinstance(row, dict):
            message = f"a catalog {key} row is not an object"
            raise TypeError(message)
        name = row.get(key)  # pyright: ignore[reportUnknownMemberType]
        count = row.get("count")  # pyright: ignore[reportUnknownMemberType]
        if not isinstance(name, str) or not isinstance(count, int) or isinstance(count, bool):
            message = f"a catalog {key} row has no {key} string or count integer"
            raise TypeError(message)
        found[name] = count
    return found


def catalog_counts(text: str) -> CatalogCounts:
    """Decode a committed catalog once, at the boundary. Anything unexpected raises."""
    loaded: object = json.loads(text)
    if not isinstance(loaded, dict) or loaded.get("schema") != SCHEMA:  # pyright: ignore[reportUnknownMemberType]
        message = f"not a {SCHEMA} catalog"
        raise ValueError(message)
    return CatalogCounts(
        families=_counts(loaded.get("families"), "name"),  # pyright: ignore[reportUnknownMemberType]
        exclusions=_counts(loaded.get("exclusions"), "name"),  # pyright: ignore[reportUnknownMemberType]
        templates=_counts(loaded.get("templates"), "skeleton"),  # pyright: ignore[reportUnknownMemberType]
    )


def generate(root: Path) -> str:
    """The catalog text for the tree under ``root``."""
    return render(build_catalog(scan_tree(root)))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the wire-family catalog.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="exit 1 when the committed file differs")
    mode.add_argument("--stdout", action="store_true", help="print the catalog, write nothing")
    args = parser.parse_args(argv)
    root = repo_root()
    text = generate(root)
    target = root / CATALOG_RELATIVE
    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        committed = target.read_bytes() if target.is_file() else b""
        if committed == text.encode("ascii"):
            return 0
        sys.stderr.write(
            f"{CATALOG_RELATIVE} is stale; run: python scripts/wire_family_catalog.py\n"
        )
        return 1
    target.write_bytes(text.encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
