"""The wire-family catalog and the define-once lint (FOR-1820, plan register row D3, ruling R18).

A wire family is a versioned name such as ``<name>-v<N>``. The literals stay in
code; ``scripts/wire_family_catalog.py`` generates ONE committed catalog of them
by AST, and this module holds the lint that reads it:

* DRIFT: the committed catalog equals what the generator makes from the tree.
* RESET: a family in the reset set is written exactly once under ``scripts``,
  ``src`` and ``tools``, in its home file.
* RATCHET: no family is written more often than the committed catalog records, so
  a count may fall and may not rise, and a name the catalog does not hold fails
  until the catalog is regenerated. A hand-held table of ceilings holds what a
  regeneration cannot clear.

WHAT THE RESET RULE IS A GUARD AGAINST, AND WHERE IT STOPS. It guards against an
honest second spelling: a family written again by someone who did not know it had
a home. Four review rounds (2026-12-04, pull request 485) each found one more way
to PUT A NAME TOGETHER that a shape-matching scan missed: an empty f-string field,
a version that mixes digits and fields, a percent conversion, a builder whose
version comes from a variable, a builder nested in a chain, a nested format spec.
Each is pinned below. The rule that does not depend on recognising a construction
is the STEM rule: the family's name without its version appears in exactly one
string or bytes constant under the roots, its definition. Every form above keeps
that stem whole in some constant, so the stem rule catches all of them at once.

ACCEPTED RESIDUE, recorded and not scanned: a name whose stem is itself split
across pieces (``"reader-" + "manifest" + suffix``), or that comes from data, an
encoding or another process. That is code written to hide a spelling, not an
honest second definition, and no static scan of string constants can be complete
against it. The builder rules below catch some split forms; they are a second
line, not a promise.

Each rule is ONE pure function over in-memory values (the scan, the committed
counts, the reset set). The real-tree test calls it once, and the synthetic tests
below drive both of its arms against trees built under ``tmp_path``: on the real
tree a green drift test means live equals committed, so a comparison turned the
wrong way round stays green there, and only a fixture with a fall turns it red.

``tests/`` is not scanned: a test spells a family as an expected value by design.
"""

from __future__ import annotations

import ast
import functools
import json
import re
import shutil
import stat
import string
import subprocess  # nosec B404 -- fixed argv with sys.executable, no shell
import sys
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

import member_table
import pytest
import wire_family_catalog as catalog

import repo_paths

ROOT = repo_paths.REPO_ROOT
GENERATOR = ROOT / catalog.OWN_RELATIVE
COMMITTED = ROOT / catalog.CATALOG_RELATIVE

# THE reset set: the families already reset to a new name at -v1 (ruling R18). It is declared here
# once, in a root the generator does not scan, so declaring it adds no spelling of its own. A
# horizon that resets a family adds the new name here in the same change; the rule below counts
# it, and a count of zero is red, so renaming a reset family again forces this edit.
#
# Each reset family is bound to its ONE home file, not only to a count of one: the pin this lint
# replaced bound the home too, and a single spelling in the wrong file is still a moved definition.
_READER_HOME = "src/entropic_substrate/kernel/identity/reader_manifest.py"
RESET_HOMES: Mapping[str, str] = {
    "reader-identity-checkpoint-v1": _READER_HOME,
    "reader-identity-source-v1": _READER_HOME,
    "reader-manifest-v1": _READER_HOME,
}
RESET_FAMILIES: frozenset[str] = frozenset(RESET_HOMES)

# THE ratchet a regeneration cannot clear. The catalog is generated from the tree, so comparing
# the tree with it proves only that they agree; a second spelling of a new family is "cleared" by
# regenerating. MEASURED 2026-12-03 (FOR-1820, three review lenses): a brand-new name written
# three times, then regenerated, left every test green. This table is held by hand and is exactly
# the families written more than once TODAY, each with its count. Every family not named here is
# held to ONE spelling, which covers each future reset name without anyone remembering to add it.
# A count that falls needs this number lowered (and the row removed at one), so slack never
# hides a later rise; a count that rises needs a reviewer to raise a number in a table whose
# purpose is to shrink.
SPELLING_CEILINGS: Mapping[str, int] = {
    "d-ladder-local-smoke-v1": 4,
    "d-ladder-pod-bootstrap-v1": 2,
    "d-ladder-profile-v1": 2,
    "d-ladder-remote-request-v1": 2,
    "d-ladder-run-authorization-v1": 2,
    "d-ladder-scientific-capture-v1": 3,
    "d-ladder-scientific-run-v1": 3,
    "d-ladder-source-offsets-v1": 2,
    "d-ladder-statistical-design-v1": 3,
    "d1-alias-commitment-v1": 3,
    "d1-alias-reveal-v1": 3,
    "d1-aliased-machine-analysis-v2": 2,
    "d1-aliased-machine-analysis-v3": 2,
    "d1-analysis-composition-request-v1": 2,
    "d1-baseline-calibration-v1": 2,
    "d1-blind-review-packet-v1": 2,
    "d1-cosine-gap-v1": 2,
    "d1-decision-contract-v1": 2,
    "d1-endpoint-gap-v1": 2,
    "d1-estimate-gap-v1": 2,
    "d1-excluded-capture-v1": 2,
    "d1-execution-protocol-v1": 2,
    "d1-finalized-cell-evidence-v1": 2,
    "d1-heterogeneous-capture-aggregate-v1": 2,
    "d1-heterogeneous-capture-receipt-v1": 2,
    "d1-launch-roster-v1": 2,
    "d1-operator-launch-intent-v2": 3,
    "d1-registered-design-v1": 2,
    "d1-review-adjudication-v1": 2,
    "d1-review-execution-receipt-v2": 3,
    "d1-score-gain-command-v1": 2,
    "d1-trainer-lifecycle-v1": 3,
    "d1-trainer-termination-v2": 2,
    "h-checkpoint-seal-v1": 3,
    "h-codec-handoff-seal-v1": 2,
    "h-codec-handoff-v1": 2,
    "h-generation-failure-v1": 2,
    "h-generation-receipt-v1": 3,
    "h-generation-receipt-v2": 4,
    "h-generation-receipt-v3": 5,
    "h-generation-state-v1": 2,
    "h-journal-shard-v1": 2,
    "h-journal-shard-v2": 5,
    "h-ladder-statistical-design-v1": 2,
    "h-model-capture-command-v2": 2,
    "h-model-trace-capture-v2": 4,
    "h-native-verification-v1": 2,
    "h-predictive-evaluation-v1": 7,
    "h-probe-allocation-v2": 2,
    "h-probe-control-v1": 2,
    "h-probe-controller-result-v1": 2,
    "h-probe-training-failure-v2": 4,
    "h-probe-training-progress-v1": 2,
    "h-probe-training-progress-v2": 2,
    "h-probe-watchdog-ready-v1": 2,
    "h-probe-watchdog-result-v1": 3,
    "h-probe-worker-result-v1": 2,
    "h-rollout-v1": 2,
    "h-run-lifecycle-v1": 4,
    "h-run-profile-v3": 4,
    "h-source-capture-v2": 2,
    "h-source-cursor-v1": 2,
    "h-span-diagnostics-failure-v1": 2,
    "h-span-diagnostics-v1": 3,
    "h-span-probes-v1": 2,
    "h-tiny-trace-v1": 2,
    "h-torch-rng-v1": 2,
    "h-training-checkpoint-v2": 2,
    "h-training-step-v2": 6,
    "h-worker-event-v1": 4,
    "h-worker-failure-v1": 2,
    "h-worker-stage-v1": 2,
    "h1-preservation-block-v1": 2,
    "span-predictive-probe-v1": 2,
}

# Names the code BUILDS at run time, which the generator cannot count (see its docstring). Keyed
# by file and by the built text with each non-constant part written ``{}``; the value is how
# many such expressions the file holds. An exact set: a new builder anywhere under the roots is
# red until it is spelled as a constant or, with a reviewer's reason, added here.
BUILT_NAME_SITES: Mapping[tuple[str, str], int] = {
    ("src/entropic_substrate/historical/d_ladder/d_ladder_artifacts.py", "{}-checkpoint-v1"): 1,
    ("src/entropic_substrate/historical/d_ladder/d_ladder_artifacts.py", "{}-step-v1"): 1,
    ("src/entropic_substrate/historical/d_ladder/d_ladder_execution.py", "{}-checkpoint-v1"): 1,
    ("src/entropic_substrate/historical/d_ladder/d_ladder_execution.py", "{}-step-v1"): 1,
}

Sites = Mapping[str, Sequence[catalog.Site]]


# ---------------------------------------------------------------------------- the rules


def _where(sites: Sequence[catalog.Site]) -> str:
    return ", ".join(f"{site.path}:{site.line}" for site in sites)


def reset_violations(live: Sites, reset: Collection[str]) -> list[str]:
    """A reset name written once is the home; written twice or not at all is red."""
    found: list[str] = []
    for name in sorted(reset):
        sites = live.get(name, ())
        if len(sites) == 1:
            continue
        if not sites:
            found.append(
                f"reset family {name} is written nowhere under the roots: it was renamed again "
                "or is misspelt in the reset set"
            )
        else:
            found.append(
                f"reset family {name} is written {len(sites)} times and the rule is once: "
                f"{_where(sites)}"
            )
    return found


def reset_home_violations(live: Sites, homes: Mapping[str, str]) -> list[str]:
    """A reset family's one spelling sits in its declared home file, nowhere else."""
    return [
        f"reset family {name} is written in {site.path}, not in its home {homes[name]}"
        for name in sorted(homes)
        for site in live.get(name, ())
        if site.path != homes[name]
    ]


def ceiling_violations(live: Sites, ceilings: Mapping[str, int]) -> list[str]:
    """Families outside the table are written once; families inside it exactly as recorded."""
    found: list[str] = []
    for name in sorted(set(live) | set(ceilings)):
        count = len(live.get(name, ()))
        if name not in ceilings:
            if count > 1:
                found.append(
                    f"{name} is written {count} times and a family is defined once: "
                    f"{_where(live[name])}"
                )
        elif count > ceilings[name]:
            found.append(
                f"{name} is written {count} times and its ceiling is {ceilings[name]}: "
                f"{_where(live[name])}"
            )
        elif count < ceilings[name]:
            found.append(
                f"{name} is written {count} times, under its ceiling of {ceilings[name]}: "
                + ("remove its row" if count <= 1 else f"lower the ceiling to {count}")
            )
    return found


_BUILT_NAME = catalog._TEMPLATE  # pyright: ignore[reportPrivateUsage] -- the generator's own shape
# Every conversion Python's percent formatting takes: an optional mapping key, flags, a width,
# a precision, a length modifier and one conversion type. ``%%`` is not a field.
_PERCENT_FIELD = re.compile(
    r"%(?:\([^)]*\))?[-#0 +]*(?:\*|[0-9]+)?(?:\.(?:\*|[0-9]+))?[hlL]?[diouxXeEfFgGcrsa]"
)


def _format_text(text: str) -> str:
    """A ``str.format`` template with each OUTER field written ``{}``.

    ``string.Formatter().parse`` returns a field's spec unparsed, so a nested field inside a
    spec (``{suffix:{width}}``) stays inside its outer field and is replaced with it. A
    template the formatter refuses is returned as written: it then matches no shape.
    """
    try:
        pieces = list(string.Formatter().parse(text))
    except ValueError:
        return text
    return "".join(literal + ("{}" if field is not None else "") for literal, field, _, _ in pieces)


def _parts(node: ast.expr) -> list[str] | None:
    """A ``+`` chain as text parts, ``{}`` for each part whose text is not known.

    An operand that is itself a builder (``%``, ``str.format``, ``str.join``) keeps the text it
    builds: reducing it to one unknown field threw away the very name it spelled.
    """
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _parts(node.left), _parts(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else None
    nested = _built(node)
    return ["{}"] if nested is None else [nested]


def _built(node: ast.AST) -> str | None:
    """The text an expression builds, with ``{}`` for what is not constant, if it builds any."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        parts = _parts(node)
        return None if parts is None or all(part == "{}" for part in parts) else "".join(parts)
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Mod)
        and isinstance(node.left, ast.Constant)
        and isinstance(node.left.value, str)
    ):
        return _PERCENT_FIELD.sub("{}", node.left.value)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Constant)
        and isinstance(node.func.value.value, str)
    ):
        text = node.func.value.value
        if node.func.attr == "format":
            return _format_text(text)
        if (
            node.func.attr == "join"
            and len(node.args) == 1
            and isinstance(node.args[0], (ast.Tuple, ast.List))
        ):
            return text.join(
                item.value
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
                else "{}"
                for item in node.args[0].elts
            )
    return None


def _builder_expressions(root: Path, roots: Sequence[str]) -> list[tuple[str, int, str]]:
    """Every expression under the roots that builds text from parts: file, line, built text.

    ``+`` chains, ``%`` formatting, ``str.format`` and ``str.join`` over a constant. A chain is
    judged once, at its outermost ``+``.
    """
    found: list[tuple[str, int, str]] = []
    for member_root in roots:
        for file in sorted((root / member_root).rglob("*.py")):
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
            inner = {
                id(side)
                for node in ast.walk(tree)
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
                for side in (node.left, node.right)
            }
            relative = file.relative_to(root).as_posix()
            for node in ast.walk(tree):
                if id(node) in inner:
                    continue
                text = _built(node)
                if text is not None:
                    found.append((relative, getattr(node, "lineno", 0), text))
    return found


def built_name_sites(
    root: Path, *, roots: Sequence[str] = catalog.ROOTS
) -> dict[tuple[str, str], int]:
    """Every expression under the roots that BUILDS a versioned name, by file and built text.

    A built text counts when it is a whole versioned name or a versioned name with a field in
    it, the generator's own template shape.
    """
    found: dict[tuple[str, str], int] = {}
    for relative, _, text in _builder_expressions(root, roots):
        if _BUILT_NAME.fullmatch(text):
            found[(relative, text)] = found.get((relative, text), 0) + 1
    return found


def builder_reset_violations(
    root: Path,
    reset: Collection[str],
    *,
    pinned: Mapping[tuple[str, str], int],
    roots: Sequence[str] = catalog.ROOTS,
) -> list[str]:
    """A builder that can build a reset family is a second spelling, version or no version.

    The exact-set pin above sees a builder only when its static text ends in a version. This
    rule does not: ``"reader-manifest" + suffix`` is judged by what its fields COULD hold. A
    site the exact-set table pins by file and built text is the one reviewed exception.
    """
    by_text: dict[str, list[catalog.Site]] = {}
    for relative, line, text in _builder_expressions(root, roots):
        if "{}" in text and _NAME_SHAPED.fullmatch(text) and (relative, text) not in pinned:
            by_text.setdefault(text, []).append(catalog.Site(relative, line))
    return [
        violation.replace("f-string ", "builder ", 1)
        for violation in skeleton_reset_violations(by_text, reset)
    ]


def rise_violations(live: Sites, committed: Mapping[str, int]) -> list[str]:
    """A name written more often than the committed catalog records is red; a fall is free."""
    found: list[str] = []
    for name in sorted(committed):
        sites = live.get(name, ())
        if len(sites) > committed[name]:
            found.append(
                f"{name} is written {len(sites)} times and the catalog records "
                f"{committed[name]}: {_where(sites)}"
            )
    return found


def uncatalogued_violations(live: Sites, catalogued: Collection[str]) -> list[str]:
    """A name the catalog does not hold is red until the catalog is regenerated."""
    found: list[str] = []
    for name in sorted(live):
        if name in catalogued:
            continue
        sites = live[name]
        found.append(
            f"{name} is not in the catalog ({len(sites)} written: {_where(sites)}): admission "
            "needs one definition, then regenerate with python scripts/wire_family_catalog.py"
        )
    return found


def stale_exclusion_violations(live: Sites, exclusions: Collection[str]) -> list[str]:
    """An exclusion that names nothing under the roots is dead weight and is red."""
    return [
        f"exclusion {name} names nothing under the roots: remove it from the generator"
        for name in sorted(exclusions)
        if name not in live
    ]


def template_reset_violations(templates: Sites, reset: Collection[str]) -> list[str]:
    """A template that could build a reset family evades the once-rule and is red."""
    found: list[str] = []
    for skeleton in sorted(templates):
        # ``.*``, not ``.+``: a formatted field can evaluate to the empty string.
        shape = ".*".join(re.escape(part) for part in skeleton.split("{}"))
        found.extend(
            f"template {skeleton} can build reset family {name}: {_where(templates[skeleton])}"
            for name in sorted(reset)
            if re.fullmatch(shape, name)
        )
    return found


_NAME_SHAPED = re.compile(r"(?:[a-z0-9-]|\{\})+")
# Fewer literal characters than this and an f-string is too generic to pin on one family:
# ``f"{a}-{b}"`` can build any name at all.
_LEAST_LITERAL = 6


def name_skeletons(
    root: Path, *, roots: Sequence[str] = catalog.ROOTS
) -> dict[str, list[catalog.Site]]:
    """Every f-string under the roots made only of name characters and fields, by skeleton.

    Wider than the catalog's template group on purpose: it does not ask for a version at the
    end. A format specification is not an f-string of its own and is skipped.
    """
    found: dict[str, list[catalog.Site]] = {}
    for member_root in roots:
        for file in sorted((root / member_root).rglob("*.py")):
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
            specs = {
                id(node.format_spec)
                for node in ast.walk(tree)
                if isinstance(node, ast.FormattedValue) and node.format_spec is not None
            }
            for node in ast.walk(tree):
                if not isinstance(node, ast.JoinedStr) or id(node) in specs:
                    continue
                skeleton = catalog._skeleton(node)  # pyright: ignore[reportPrivateUsage]
                if (
                    "{}" in skeleton
                    and skeleton.replace("{}", "")
                    and _NAME_SHAPED.fullmatch(skeleton)
                ):
                    site = catalog.Site(file.relative_to(root).as_posix(), node.lineno)
                    found.setdefault(skeleton, []).append(site)
    return found


def skeleton_reset_violations(skeletons: Sites, reset: Collection[str]) -> list[str]:
    """An f-string that can build a reset family is a second spelling, whatever its shape.

    The catalog files an f-string as a template only when it ends in a version. This rule
    does not depend on that shape: each field may be anything, the empty string included.
    """
    found: list[str] = []
    for skeleton in sorted(skeletons):
        if len(skeleton.replace("{}", "")) < _LEAST_LITERAL:
            continue
        shape = ".*".join(re.escape(part) for part in skeleton.split("{}"))
        found.extend(
            f"f-string {skeleton} can build reset family {name}: {_where(skeletons[skeleton])}"
            for name in sorted(reset)
            if re.fullmatch(shape, name)
        )
    return found


def _stem_pattern(name: str) -> re.Pattern[str]:
    """The family's name without its version, as a whole word of a name.

    Not preceded by a name character and not running on into a longer name: ``reader-manifest``
    is found in ``reader-manifest-v1``, ``reader-manifest{x}`` and ``reader-manifest-v%d``, and
    not in ``reader-manifests-v1`` or ``reader-manifest-shard-v1``.
    """
    stem = name.rsplit("-v", 1)[0]
    return re.compile(rf"(?<![a-z0-9-]){re.escape(stem)}(?![a-z0-9])(?!-[a-uw-z0-9])")


def stem_sites(
    root: Path, reset: Collection[str], *, roots: Sequence[str] = catalog.ROOTS
) -> dict[str, list[catalog.Site]]:
    """Every string or bytes constant under the roots that holds a reset family's stem.

    Any constant: a whole literal, a part of an f-string, a format string, an operand of a
    chain, a docstring. It does not ask how the constant is used, so it does not depend on
    recognising one more way to put a name together.
    """
    patterns = {name: _stem_pattern(name) for name in sorted(reset)}
    found: dict[str, list[catalog.Site]] = {name: [] for name in patterns}
    for member_root in roots:
        for file in sorted((root / member_root).rglob("*.py")):
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
            relative = file.relative_to(root).as_posix()
            for node in ast.walk(tree):
                if not isinstance(node, ast.Constant) or not isinstance(node.value, (str, bytes)):
                    continue
                value = node.value
                text = value.decode("ascii", "replace") if isinstance(value, bytes) else value
                for name, pattern in patterns.items():
                    if pattern.search(text):
                        found[name].append(catalog.Site(relative, node.lineno))
    for held in found.values():
        held.sort(key=lambda site: (site.path, site.line))
    return found


def stem_violations(sites: Sites, homes: Mapping[str, str]) -> list[str]:
    """One constant holds a reset family's stem, and it sits in the family's home file."""
    found: list[str] = []
    for name in sorted(homes):
        held = sites.get(name, ())
        if len(held) != 1:
            found.append(
                f"the stem of reset family {name} is written in {len(held)} constants and the "
                f"rule is one, its definition: {_where(held)}"
            )
        elif held[0].path != homes[name]:
            found.append(
                f"the stem of reset family {name} is written in {held[0].path}, not in its "
                f"home {homes[name]}"
            )
    return found


# ---------------------------------------------------------------------------- fixtures


@functools.cache
def live_scan() -> catalog.Scan:
    """One scan of the real tree per session, shared by every real-tree test (2.5 s)."""
    return catalog.scan_tree(ROOT)


def committed_text() -> str:
    return COMMITTED.read_bytes().decode("ascii")


def committed_counts() -> catalog.CatalogCounts:
    return catalog.catalog_counts(committed_text())


def make_tree(base: Path, files: Mapping[str, str]) -> Path:
    """A synthetic checkout under ``base``: every scan root, a project marker, the given files."""
    for member_root in catalog.ROOTS:
        (base / member_root).mkdir(parents=True, exist_ok=True)
    (base / "pyproject.toml").write_text("", encoding="utf-8")
    for relative, text in files.items():
        target = base / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return base


def literal_file(*names: str) -> str:
    return "".join(f'LABEL_{index} = "{name}"\n' for index, name in enumerate(names))


# ---------------------------------------------------------------------------- real tree


def test_the_committed_catalog_equals_what_the_generator_makes_from_this_tree() -> None:
    regenerated = catalog.render(catalog.build_catalog(live_scan()))
    assert regenerated == committed_text(), (
        "the committed wire-family catalog is stale; regenerate it: "
        "python scripts/wire_family_catalog.py"
    )


def test_every_reset_family_is_written_exactly_once() -> None:
    assert reset_violations(live_scan().literals, RESET_FAMILIES) == []


def test_no_family_is_written_more_often_than_the_catalog_records() -> None:
    counts = committed_counts()
    assert rise_violations(live_scan().literals, counts.families) == []
    assert rise_violations(live_scan().templates, counts.templates) == []


def test_every_name_under_the_roots_is_in_the_catalog() -> None:
    counts = committed_counts()
    catalogued = {*counts.families, *counts.exclusions}
    assert uncatalogued_violations(live_scan().literals, catalogued) == []
    assert uncatalogued_violations(live_scan().templates, counts.templates) == []


def test_no_exclusion_names_something_that_is_not_there() -> None:
    assert stale_exclusion_violations(live_scan().literals, catalog.EXCLUSIONS) == []


def test_no_template_can_build_a_reset_family() -> None:
    assert template_reset_violations(live_scan().templates, RESET_FAMILIES) == []


def test_every_name_is_a_family_or_a_named_exclusion_with_a_reason() -> None:
    document = json.loads(committed_text())
    families = {row["name"] for row in document["families"]}
    excluded = {row["name"]: row["reason"] for row in document["exclusions"]}
    assert families.isdisjoint(excluded)
    assert set(live_scan().literals) == families | set(excluded)
    assert all(isinstance(reason, str) and reason.strip() for reason in excluded.values())
    assert set(excluded) == set(catalog.EXCLUSIONS)


def test_the_reset_set_is_made_of_catalogued_families_and_no_exclusion() -> None:
    document = json.loads(committed_text())
    families = {row["name"] for row in document["families"]}
    assert RESET_FAMILIES <= families
    assert RESET_FAMILIES.isdisjoint(catalog.EXCLUSIONS)
    for name in RESET_FAMILIES:
        assert re.fullmatch(catalog.PATTERN, name), name


def test_the_totals_in_the_catalog_are_the_scans_own() -> None:
    document = json.loads(committed_text())
    literals = live_scan().literals
    totals = document["totals"]
    assert totals["occurrences"] == sum(len(sites) for sites in literals.values())
    assert totals["names"] == len(literals)
    assert totals["written_more_than_once"] == sum(1 for s in literals.values() if len(s) > 1)
    assert totals["written_in_more_than_one_file"] == sum(
        1 for s in literals.values() if len({site.path for site in s}) > 1
    )
    assert totals["family_names"] + totals["exclusion_names"] == totals["names"]
    assert totals["template_sites"] == sum(len(s) for s in live_scan().templates.values())


def test_every_member_source_root_is_scanned_and_tests_are_not() -> None:
    roots = set(catalog.ROOTS)
    assert {member.source_root for member in member_table.MEMBERS} <= roots
    assert "tests" not in roots
    assert {"src", "tools", "scripts"} <= roots


def test_the_committed_catalog_bytes_are_hook_stable_and_hold_no_location_detail() -> None:
    text = committed_text()
    assert text.isascii()
    assert "\r" not in text
    assert text.endswith("}\n")
    assert all(line == line.rstrip() for line in text.splitlines())
    document = json.loads(text)
    assert catalog.render(document) == text
    assert list(document) == [
        "schema",
        "pattern",
        "roots",
        "totals",
        "families",
        "exclusions",
        "templates",
    ]
    assert document["schema"] == catalog.SCHEMA
    assert document["pattern"] == catalog.PATTERN
    assert document["roots"] == sorted(catalog.ROOTS)
    for group in ("families", "exclusions"):
        names = [row["name"] for row in document[group]]
        assert names == sorted(names)
    for row in (*document["families"], *document["exclusions"], *document["templates"]):
        assert row["count"] == sum(site["count"] for site in row["sites"])
        assert [site["path"] for site in row["sites"]] == sorted(s["path"] for s in row["sites"])
        for site in row["sites"]:
            assert set(site) == {"path", "count"}
            assert not site["path"].startswith("/") and "\\" not in site["path"]
    assert re.search(r"[0-9a-f]{40}", text) is None


def test_the_catalog_holds_its_own_schema_as_a_family() -> None:
    assert catalog.SCHEMA in committed_counts().families


# ---------------------------------------------------------------------------- rules, both arms


def test_a_second_spelling_of_a_reset_family_under_tools_is_red_naming_both_sites(
    tmp_path: Path,
) -> None:
    home = "src/entropic_substrate/home.py"
    second = "tools/second.py"
    make_tree(
        tmp_path,
        {
            home: literal_file("reader-manifest-v1"),
            second: literal_file("reader-manifest-v1"),
        },
    )
    live = catalog.scan_tree(tmp_path).literals
    found = reset_violations(live, {"reader-manifest-v1"})
    assert len(found) == 1
    assert "reader-manifest-v1" in found[0]
    assert f"{home}:1" in found[0] and f"{second}:1" in found[0]


@pytest.mark.parametrize(("spellings", "red"), [(0, True), (1, False), (2, True), (3, True)])
def test_the_reset_rule_is_red_at_zero_green_at_one_and_red_above(
    tmp_path: Path, spellings: int, red: bool
) -> None:
    files = {f"src/pkg/m{index}.py": literal_file("gamma-v1") for index in range(spellings)}
    make_tree(tmp_path, files)
    live = catalog.scan_tree(tmp_path).literals
    found = reset_violations(live, {"gamma-v1"})
    assert bool(found) is red
    if spellings == 0:
        assert "written nowhere" in found[0]


def test_the_reset_rule_judges_the_whole_set_not_one_name(tmp_path: Path) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("alpha-v1")})
    live = catalog.scan_tree(tmp_path).literals
    found = reset_violations(live, {"alpha-v1", "beta-v1"})
    assert len(found) == 1 and "beta-v1" in found[0]


def test_the_rise_rule_is_red_on_a_rise_green_on_equal_and_green_on_a_fall(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("alpha-v1", "alpha-v1", "alpha-v1")})
    live = catalog.scan_tree(tmp_path).literals
    rise = rise_violations(live, {"alpha-v1": 2})
    assert len(rise) == 1 and "alpha-v1" in rise[0] and "src/pkg/a.py:3" in rise[0]
    assert rise_violations(live, {"alpha-v1": 3}) == []
    assert rise_violations(live, {"alpha-v1": 4}) == []
    assert rise_violations(live, {"alpha-v1": 3, "gone-v1": 5}) == []


def test_the_rise_rule_counts_the_total_so_a_move_between_files_is_free(tmp_path: Path) -> None:
    make_tree(
        tmp_path,
        {"src/pkg/a.py": literal_file("alpha-v1"), "src/pkg/b.py": literal_file("alpha-v1")},
    )
    before = catalog.scan_tree(tmp_path).literals
    (tmp_path / "src/pkg/b.py").unlink()
    (tmp_path / "src/pkg/c.py").write_text(literal_file("alpha-v1"), encoding="utf-8")
    after = catalog.scan_tree(tmp_path).literals
    assert rise_violations(after, {"alpha-v1": len(before["alpha-v1"])}) == []


def test_a_name_the_catalog_does_not_hold_is_red_until_the_catalog_is_regenerated(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("alpha-v1")})
    held = catalog.catalog_counts(catalog.generate(tmp_path))
    (tmp_path / "src/pkg/new.py").write_text(literal_file("fresh-v1"), encoding="utf-8")
    live = catalog.scan_tree(tmp_path).literals
    found = uncatalogued_violations(live, {*held.families, *held.exclusions})
    assert len(found) == 1
    assert "fresh-v1" in found[0] and "admission needs one definition" in found[0]
    regenerated = catalog.catalog_counts(catalog.generate(tmp_path))
    assert uncatalogued_violations(live, {*regenerated.families, *regenerated.exclusions}) == []


def test_a_new_literal_in_a_copy_of_a_source_file_is_red_until_regenerated(
    tmp_path: Path,
) -> None:
    original = ROOT / "src/entropic_substrate/kernel/identity/reader_manifest.py"
    relative = "src/entropic_substrate/kernel/identity/reader_manifest.py"
    make_tree(tmp_path, {relative: original.read_text(encoding="utf-8")})
    before = catalog.generate(tmp_path)
    changed = (
        original.read_text(encoding="utf-8") + '\n_ADDED_FOR_THE_TEST = "brand-new-family-v1"\n'
    )
    (tmp_path / relative).write_text(changed, encoding="utf-8")
    after = catalog.generate(tmp_path)
    assert after != before
    held = catalog.catalog_counts(before)
    live = catalog.scan_tree(tmp_path).literals
    assert uncatalogued_violations(live, {*held.families, *held.exclusions}) != []
    assert "brand-new-family-v1" in after


def test_a_one_character_edit_of_the_committed_catalog_is_drift() -> None:
    regenerated = catalog.render(catalog.build_catalog(live_scan()))
    text = committed_text()
    index = text.index('"count": ') + len('"count": ')
    flipped = text[:index] + ("9" if text[index] != "9" else "8") + text[index + 1 :]
    assert flipped != regenerated
    assert text == regenerated


def test_the_ratchet_lets_a_count_fall_after_a_regeneration_and_blocks_a_rise(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("alpha-v1", "alpha-v1")})
    held = catalog.catalog_counts(catalog.generate(tmp_path))
    assert held.families["alpha-v1"] == 2
    (tmp_path / "src/pkg/b.py").write_text(literal_file("alpha-v1"), encoding="utf-8")
    live = catalog.scan_tree(tmp_path).literals
    assert len(rise_violations(live, held.families)) == 1
    (tmp_path / "src/pkg/b.py").unlink()
    (tmp_path / "src/pkg/a.py").write_text(literal_file("alpha-v1"), encoding="utf-8")
    live = catalog.scan_tree(tmp_path).literals
    assert rise_violations(live, held.families) == []
    lowered = catalog.catalog_counts(catalog.generate(tmp_path))
    assert lowered.families["alpha-v1"] == 1
    assert lowered.families["alpha-v1"] < held.families["alpha-v1"]
    assert rise_violations(live, lowered.families) == []


def test_an_exclusion_that_names_nothing_is_red() -> None:
    live = {"alpha-v1": (catalog.Site("src/a.py", 1),)}
    found = stale_exclusion_violations(live, {"alpha-v1", "ghost-v1"})
    assert len(found) == 1 and "ghost-v1" in found[0]
    assert stale_exclusion_violations(live, {"alpha-v1"}) == []
    assert stale_exclusion_violations(live, set()) == []


def test_a_template_that_can_build_a_reset_family_is_red() -> None:
    site = (catalog.Site("src/a.py", 4),)
    reset = {"reader-manifest-v1"}
    assert template_reset_violations({"reader-{}-v1": site}, reset) != []
    assert template_reset_violations({"{}-v1": site}, reset) != []
    assert template_reset_violations({"reader-manifest-v{}": site}, reset) != []
    assert template_reset_violations({"other-{}-v1": site}, reset) == []
    assert template_reset_violations({"reader-{}-v2": site}, reset) == []


def test_a_template_whose_field_may_be_empty_can_build_a_reset_family_and_is_red(
    tmp_path: Path,
) -> None:
    # A formatted field can evaluate to the empty string: ``f"reader-manifest{suffix}-v1"`` with
    # ``suffix = ""`` IS the reset family, written a second time. MEASURED 2026-12-04 (Codex on
    # pull request 485): the rule asked each field for at least one character and passed it.
    tree = make_tree(tmp_path, {"tools/built.py": 'NAME = f"reader-manifest{suffix}-v1"\n'})
    templates = catalog.scan_tree(tree).templates
    assert set(templates) == {"reader-manifest{}-v1"}
    found = template_reset_violations(
        templates, {"reader-manifest-v1", "reader-identity-source-v1"}
    )
    assert found == [
        "template reader-manifest{}-v1 can build reset family reader-manifest-v1: tools/built.py:1"
    ]
    # A field between two fixed parts that do not meet in any reset name is still left alone.
    other = make_tree(tmp_path / "other", {"tools/built.py": 'NAME = f"alpha{suffix}-v1"\n'})
    assert template_reset_violations(catalog.scan_tree(other).templates, RESET_FAMILIES) == []


def test_a_removed_exclusion_moves_a_row_so_the_drift_test_would_fail(tmp_path: Path) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("sentence-law-v1", "alpha-v1")})
    scan = catalog.scan_tree(tmp_path)
    kept = catalog.render(catalog.build_catalog(scan, {"sentence-law-v1": "a reason"}))
    dropped = catalog.render(catalog.build_catalog(scan, {}))
    assert kept != dropped
    assert '"exclusion_names": 1' in kept and '"exclusion_names": 0' in dropped


# ---------------------------------------------------------------------------- counting method


def test_only_whole_string_and_bytes_constants_count_not_a_name_inside_a_message(
    tmp_path: Path,
) -> None:
    make_tree(
        tmp_path,
        {
            "src/pkg/a.py": (
                'LABEL = "alpha-v1"\n'
                'MESSAGE = "refused: alpha-v1 is not admitted"\n'
                'BYTES = b"beta-v1"\n'
                'UPPER = "Gamma-v1"\n'
                'NOVERSION = "delta"\n'
                'FIELD = "epsilon-v"\n'
                'NONASCII = b"\\xff-v1"\n'
            )
        },
    )
    assert set(catalog.scan_tree(tmp_path).literals) == {"alpha-v1", "beta-v1"}


def test_a_bytes_spelling_of_a_reset_family_is_a_second_site_and_red(tmp_path: Path) -> None:
    home = "src/entropic_substrate/home.py"
    second = "tools/second.py"
    make_tree(
        tmp_path,
        {
            home: literal_file("reader-manifest-v1"),
            second: 'DIGEST = hashlib.sha256(b"reader-manifest-v1")\n',
        },
    )
    live = catalog.scan_tree(tmp_path).literals
    found = reset_violations(live, {"reader-manifest-v1"})
    assert len(found) == 1 and f"{second}:1" in found[0]


def test_a_str_encode_spelling_of_a_reset_family_is_a_second_site_and_red(tmp_path: Path) -> None:
    home = "src/entropic_substrate/home.py"
    second = "tools/second.py"
    make_tree(
        tmp_path,
        {
            home: literal_file("reader-manifest-v1"),
            second: 'DIGEST = "reader-manifest-v1".encode()\n',
        },
    )
    live = catalog.scan_tree(tmp_path).literals
    found = reset_violations(live, {"reader-manifest-v1"})
    assert len(found) == 1 and f"{second}:1" in found[0]


def test_a_docstring_and_an_fstring_part_are_counted_as_the_walk_yields_them(
    tmp_path: Path,
) -> None:
    make_tree(
        tmp_path,
        {"src/pkg/a.py": '"""zeta-v1"""\nVALUE = f"theta-v2{1}"\nOTHER = f"{1}iota-v3"\n'},
    )
    assert set(catalog.scan_tree(tmp_path).literals) == {"zeta-v1", "theta-v2", "iota-v3"}


def test_a_file_that_does_not_parse_or_decode_raises_and_names_the_file(tmp_path: Path) -> None:
    make_tree(tmp_path, {"src/pkg/broken.py": "def (:\n"})
    with pytest.raises(ValueError, match=r"src/pkg/broken\.py"):
        catalog.scan_tree(tmp_path)
    (tmp_path / "src/pkg/broken.py").write_bytes(b"X = '\xff\xfe'\n")
    with pytest.raises(ValueError, match=r"src/pkg/broken\.py"):
        catalog.scan_tree(tmp_path)


def test_a_missing_scan_root_raises_instead_of_scanning_less(tmp_path: Path) -> None:
    make_tree(tmp_path, {})
    shutil.rmtree(tmp_path / "tools")
    with pytest.raises(FileNotFoundError, match="tools"):
        catalog.scan_tree(tmp_path)


def test_a_scan_narrowed_to_src_only_sees_less_than_the_roots(tmp_path: Path) -> None:
    make_tree(
        tmp_path,
        {
            "src/pkg/a.py": literal_file("alpha-v1"),
            "tools/t.py": literal_file("beta-v1"),
            "scripts/s.py": literal_file("gamma-v1"),
            "tests/t.py": literal_file("kappa-v1"),
        },
    )
    assert set(catalog.scan_tree(tmp_path).literals) == {"alpha-v1", "beta-v1", "gamma-v1"}
    assert set(catalog.scan_tree(tmp_path, roots=("src",)).literals) == {"alpha-v1"}


_TEMPLATE_SOURCE = """
FIRST = f"{x}-v1"
SECOND = f"alpha-{k}-v{n}"
THIRD = f"step-{n:06d}-v1"
SPEC_ONLY = f"{x:{width}-v1}"
NOT_VERSIONED = f"alpha-{x}-tiny"
NOT_A_NAME = f"step-{n}.pt"
FORMATTED = f"{n:06d}"
SITES = {
    "schema": f"alpha-remote-{kind}-v{version}",
}
SAME = row["schema"] != f"alpha-remote-{kind}-v{2 if timed else 1}"
WATCH = row["schema"] != f"beta-{name}-v1"
"""


def test_the_template_detector_finds_versioned_f_strings_and_nothing_else(tmp_path: Path) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": _TEMPLATE_SOURCE})
    found = {
        skeleton: len(sites) for skeleton, sites in catalog.scan_tree(tmp_path).templates.items()
    }
    assert found == {
        "{}-v1": 1,
        "alpha-{}-v{}": 1,
        "step-{}-v1": 1,
        "alpha-remote-{}-v{}": 2,
        "beta-{}-v1": 1,
    }


def test_a_template_is_catalogued_in_its_own_group_and_outside_the_family_totals(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": 'LABEL = "alpha-v1"\nBUILT = f"beta-{x}-v1"\n'})
    document = json.loads(catalog.generate(tmp_path))
    assert [row["skeleton"] for row in document["templates"]] == ["beta-{}-v1"]
    assert [row["name"] for row in document["families"]] == ["alpha-v1"]
    assert document["totals"]["names"] == 1
    assert document["totals"]["template_sites"] == 1


# ---------------------------------------------------------------------------- the generator


def test_the_generator_imports_only_the_standard_library() -> None:
    tree = ast.parse(GENERATOR.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import is first-party"
            assert node.module is not None
            imported.add(node.module.split(".")[0])
    assert imported, "the generator imports nothing at all: the AST walk is broken"
    assert imported <= set(sys.stdlib_module_names), sorted(imported - set(sys.stdlib_module_names))
    assert "subprocess" not in imported and "importlib" not in imported
    banned = {"__import__", "import_module"}
    called = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
    }
    assert called.isdisjoint(banned)


def test_the_generator_is_executable_because_it_has_a_shebang() -> None:
    assert GENERATOR.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3")
    assert GENERATOR.stat().st_mode & stat.S_IXUSR


def test_the_generator_run_by_a_bare_interpreter_prints_the_committed_bytes() -> None:
    done = subprocess.run(
        [sys.executable, "-I", str(GENERATOR), "--stdout"],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout == committed_text()


def test_the_generator_modes_write_check_and_refuse_a_stale_file(tmp_path: Path) -> None:
    make_tree(tmp_path, {"src/pkg/a.py": literal_file("alpha-v1")})
    copy = tmp_path / catalog.OWN_RELATIVE
    shutil.copy2(GENERATOR, copy)

    def run(*flags: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(copy), *flags],
            capture_output=True,
            text=True,
            check=False,
            cwd=tmp_path,
        )

    assert run("--check").returncode == 1, "no catalog yet is stale, not green"
    assert run().returncode == 0
    written = (tmp_path / catalog.CATALOG_RELATIVE).read_bytes()
    assert written == catalog.generate(tmp_path).encode("ascii")
    assert run("--check").returncode == 0
    (tmp_path / catalog.CATALOG_RELATIVE).write_bytes(written.replace(b"alpha", b"alphb"))
    stale = run("--check")
    assert stale.returncode == 1 and "stale" in stale.stderr
    assert run("--stdout").stdout == written.decode("ascii")


def test_the_generators_own_exclusion_table_is_skipped_and_nothing_else_in_the_file(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {})
    copy = tmp_path / catalog.OWN_RELATIVE
    shutil.copy2(GENERATOR, copy)
    names = set(catalog.scan_tree(tmp_path).literals)
    assert names == {catalog.SCHEMA}, "the table is skipped and the schema literal is counted"
    with copy.open("a", encoding="utf-8") as handle:
        handle.write('\nELSEWHERE = "sentence-law-v1"\nOTHER = "stray-pattern-v1"\n')
    sites = catalog.scan_tree(tmp_path).literals
    assert set(sites) == {catalog.SCHEMA, "sentence-law-v1", "stray-pattern-v1"}
    assert len(sites["sentence-law-v1"]) == 1


def test_a_copy_of_the_generator_elsewhere_than_its_own_path_is_not_skipped(
    tmp_path: Path,
) -> None:
    make_tree(tmp_path, {})
    shutil.copy2(GENERATOR, tmp_path / "tools" / "wire_family_catalog.py")
    names = set(catalog.scan_tree(tmp_path).literals)
    assert catalog.SCHEMA in names and set(catalog.EXCLUSIONS) <= names


# ---------------------------------------------------------------------------- conductor sweep


def _live_families() -> dict[str, Sequence[catalog.Site]]:
    return {
        name: sites
        for name, sites in live_scan().literals.items()
        if name not in catalog.EXCLUSIONS
    }


def test_every_family_is_written_once_unless_the_ceiling_table_names_it() -> None:
    assert ceiling_violations(_live_families(), SPELLING_CEILINGS) == []


def test_the_ceiling_table_holds_no_reset_family_and_no_exclusion() -> None:
    assert RESET_FAMILIES.isdisjoint(SPELLING_CEILINGS)
    assert set(catalog.EXCLUSIONS).isdisjoint(SPELLING_CEILINGS)
    assert all(count > 1 for count in SPELLING_CEILINGS.values())


def test_a_new_family_written_twice_is_red_and_a_regeneration_does_not_clear_it(
    tmp_path: Path,
) -> None:
    tree = make_tree(
        tmp_path, {"tools/fresh.py": literal_file("fresh-family-v1", "fresh-family-v1")}
    )
    live = catalog.scan_tree(tree).literals
    regenerated = catalog.catalog_counts(catalog.generate(tree))
    assert rise_violations(live, regenerated.families) == []
    assert uncatalogued_violations(live, regenerated.families) == []
    assert ceiling_violations(live, {}) == [
        "fresh-family-v1 is written 2 times and a family is defined once: "
        "tools/fresh.py:1, tools/fresh.py:2"
    ]
    assert ceiling_violations(live, {"fresh-family-v1": 2}) == []


@pytest.mark.parametrize(
    ("written", "message"),
    [
        (4, "its ceiling is 3"),
        (2, "lower the ceiling to 2"),
        (1, "remove its row"),
        (0, "remove its row"),
    ],
)
def test_a_ceiling_is_exact_in_both_directions(tmp_path: Path, written: int, message: str) -> None:
    tree = make_tree(tmp_path, {"tools/old.py": literal_file(*["old-family-v2"] * written)})
    found = ceiling_violations(catalog.scan_tree(tree).literals, {"old-family-v2": 3})
    assert len(found) == 1
    assert message in found[0]


def test_every_reset_family_sits_in_its_home_file() -> None:
    assert reset_home_violations(live_scan().literals, RESET_HOMES) == []


def test_a_single_spelling_of_a_reset_family_in_another_file_is_red(tmp_path: Path) -> None:
    tree = make_tree(tmp_path, {"tools/moved.py": literal_file("reader-manifest-v1")})
    live = catalog.scan_tree(tree).literals
    assert reset_violations(live, {"reader-manifest-v1"}) == []
    assert reset_home_violations(live, {"reader-manifest-v1": _READER_HOME}) == [
        f"reset family reader-manifest-v1 is written in tools/moved.py, not in its home {_READER_HOME}"
    ]


def test_the_reset_set_holds_the_three_reader_families_the_kernel_defines() -> None:
    # Read from the kernel's own constants: emptying the set, or dropping one name from it, is
    # red here. The import is of a standard-library-only module.
    from entropic_substrate.kernel.identity import reader_manifest

    defined = {
        reader_manifest.MANIFEST_FAMILY,
        reader_manifest.CHECKPOINT_FAMILY,
        reader_manifest.SOURCE_FAMILY,
    }
    assert defined <= RESET_FAMILIES
    assert Path(reader_manifest.__file__).resolve() == (ROOT / _READER_HOME).resolve()


def test_the_names_the_code_builds_are_exactly_the_pinned_sites() -> None:
    assert built_name_sites(ROOT) == dict(BUILT_NAME_SITES)


_BUILDERS = """
A = "reader-manifest-" + "v1"
B = prefix + "-step-v1"
C = "-".join(("reader", "manifest", "v1"))
D = "reader-manifest-v%d" % 1
E = "reader-{}-v1".format(kind)
F = "reader-identity-checkpoint-v" + str(1)
PLAIN = "left" + "right"
NUMBERS = 1 + 2
MESSAGE = "saw %s" % name
"""


def test_each_builder_form_of_a_versioned_name_is_found_and_plain_ones_are_not(
    tmp_path: Path,
) -> None:
    tree = make_tree(tmp_path, {"tools/built.py": _BUILDERS})
    assert built_name_sites(tree) == {
        ("tools/built.py", "reader-manifest-v1"): 2,
        ("tools/built.py", "{}-step-v1"): 1,
        ("tools/built.py", "reader-manifest-v{}"): 1,
        ("tools/built.py", "reader-{}-v1"): 1,
        ("tools/built.py", "reader-identity-checkpoint-v{}"): 1,
    }


def test_the_generator_finds_its_checkout_from_its_own_path_not_the_working_directory(
    tmp_path: Path,
) -> None:
    done = subprocess.run(
        [sys.executable, "-I", str(GENERATOR), "--check"],
        capture_output=True,
        text=True,
        check=False,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize(
    "text",
    [
        json.dumps(
            {"schema": "some-other-catalog-v1", "families": [], "exclusions": [], "templates": []}
        ),
        json.dumps({"schema": catalog.SCHEMA, "families": {}, "exclusions": [], "templates": []}),
        json.dumps(
            {
                "schema": catalog.SCHEMA,
                "families": [{"count": 1}],
                "exclusions": [],
                "templates": [],
            }
        ),
        json.dumps(
            {
                "schema": catalog.SCHEMA,
                "families": [{"name": "a-v1"}],
                "exclusions": [],
                "templates": [],
            }
        ),
        json.dumps(
            {
                "schema": catalog.SCHEMA,
                "families": [{"name": "a-v1", "count": True}],
                "exclusions": [],
                "templates": [],
            }
        ),
    ],
)
def test_a_catalog_that_is_not_one_is_refused_at_the_boundary(text: str) -> None:
    with pytest.raises((ValueError, TypeError)):
        catalog.catalog_counts(text)


# ---------------------------------------------------------------------------- review round 2


def test_a_version_suffix_that_mixes_digits_and_fields_is_a_template_and_reaches_the_reset_rule(
    tmp_path: Path,
) -> None:
    # MEASURED 2026-12-04 (Codex on pull request 485): the template shape ended in digits OR
    # one field, so ``f"reader-manifest-v{prefix}1"`` was neither a literal nor a template and
    # never reached the reset rule, with or without a regeneration.
    tree = make_tree(
        tmp_path,
        {
            "tools/built.py": (
                'A = f"reader-manifest-v{prefix}1"\n'
                'B = f"reader-manifest-v{major}{minor}"\n'
                'C = f"alpha-v{major}0{minor}"\n'
            )
        },
    )
    templates = catalog.scan_tree(tree).templates
    assert set(templates) == {"reader-manifest-v{}1", "reader-manifest-v{}{}", "alpha-v{}0{}"}
    assert template_reset_violations(templates, {"reader-manifest-v1"}) == [
        "template reader-manifest-v{}1 can build reset family reader-manifest-v1: tools/built.py:1",
        "template reader-manifest-v{}{} can build reset family reader-manifest-v1: tools/built.py:2",
    ]


_SKELETON_SOURCE = """
A = f"reader-manifest{suffix}"
B = f"reader-{kind}"
C = f"{a}-{b}"
D = f"alpha-{name}-v1"
E = f"reader-manifest-v1 was refused for {reason}"
F = f"{n:06d}"
"""


def test_any_f_string_of_name_characters_that_can_build_a_reset_family_is_red(
    tmp_path: Path,
) -> None:
    # The reset rule must not depend on the SHAPE the catalog files a template under: an
    # f-string that does not end in a version, ``f"reader-manifest{suffix}"``, builds the
    # family with ``suffix = "-v1"`` and was no template at all.
    tree = make_tree(tmp_path, {"tools/built.py": _SKELETON_SOURCE})
    skeletons = name_skeletons(tree)
    assert set(skeletons) == {"reader-manifest{}", "reader-{}", "{}-{}", "alpha-{}-v1"}
    assert skeleton_reset_violations(skeletons, {"reader-manifest-v1"}) == [
        "f-string reader-manifest{} can build reset family reader-manifest-v1: tools/built.py:2",
        "f-string reader-{} can build reset family reader-manifest-v1: tools/built.py:3",
    ]


def test_no_f_string_under_the_roots_can_build_a_reset_family() -> None:
    assert skeleton_reset_violations(name_skeletons(ROOT), RESET_FAMILIES) == []


_PERCENT_FORMS = """
A = "reader-manifest-v%i" % 1
B = "reader-manifest-v%x" % 1
C = "%(kind)s-step-v1" % {"kind": prefix}
D = "reader-%-8s-v%03d" % (name, 1)
E = "progress %d%%" % done
"""


def test_every_percent_conversion_of_a_versioned_name_is_found(tmp_path: Path) -> None:
    # MEASURED 2026-12-04 (CodeRabbit on pull request 485): the scan knew ``%d`` and a few more
    # and passed ``"reader-manifest-v%i" % 1``, which Python formats as a decimal.
    tree = make_tree(tmp_path, {"tools/built.py": _PERCENT_FORMS})
    assert built_name_sites(tree) == {
        ("tools/built.py", "reader-manifest-v{}"): 2,
        ("tools/built.py", "{}-step-v1"): 1,
        ("tools/built.py", "reader-{}-v{}"): 1,
    }


# ---------------------------------------------------------------------------- review round 3

_RUNTIME_SUFFIX = """
suffix = "-v1"
A = "reader-manifest" + suffix
B = "reader-manifest%s" % suffix
C = "reader-manifest{}".format(suffix)
D = "".join(("reader-manifest", suffix))
E = prefix + "-checkpoint-v1"
PLAIN = "reader " + suffix
SHORT = "re" + suffix
"""


def test_a_builder_whose_version_comes_from_a_variable_can_build_a_reset_family_and_is_red(
    tmp_path: Path,
) -> None:
    # MEASURED 2026-12-04 (Codex on pull request 485): ``"reader-manifest" + suffix`` with
    # ``suffix = "-v1"`` builds the family, but its static text ``reader-manifest{}`` has no
    # version, so the builder scan dropped it and every other rule passed.
    tree = make_tree(tmp_path, {"tools/built.py": _RUNTIME_SUFFIX})
    reset = {"reader-manifest-v1", "reader-identity-checkpoint-v1"}
    assert builder_reset_violations(tree, reset, pinned={}) == [
        "builder reader-manifest{} can build reset family reader-manifest-v1: "
        "tools/built.py:3, tools/built.py:4, tools/built.py:5, tools/built.py:6",
        "builder {}-checkpoint-v1 can build reset family reader-identity-checkpoint-v1: "
        "tools/built.py:7",
    ]
    # A site the exact-set table already pins by file and built text is the one reviewed
    # exception; the same text in any other file is still red.
    pinned = {("tools/built.py", "{}-checkpoint-v1"): 1}
    assert builder_reset_violations(tree, reset, pinned=pinned) == [
        "builder reader-manifest{} can build reset family reader-manifest-v1: "
        "tools/built.py:3, tools/built.py:4, tools/built.py:5, tools/built.py:6"
    ]
    elsewhere = {("tools/other.py", "{}-checkpoint-v1"): 1}
    assert len(builder_reset_violations(tree, reset, pinned=elsewhere)) == 2


def test_no_builder_under_the_roots_can_build_a_reset_family_beyond_the_pinned_sites() -> None:
    assert builder_reset_violations(ROOT, RESET_FAMILIES, pinned=BUILT_NAME_SITES) == []
    # The pinned sites are the exception this rule makes, so the exception must be real:
    # without it the four of them are named.
    assert len(builder_reset_violations(ROOT, RESET_FAMILIES, pinned={})) == 1


# ---------------------------------------------------------------------------- review round 4

_NESTED_BUILDERS = """
A = ("reader-manifest-v%d" % version) + suffix
B = "reader-{}".format("manifest") + suffix
C = "reader-manifest{suffix:{width}}".format(suffix=suffix, width=3)
D = "-".join(("reader", kind)) + "-v1"
PLAIN = ("saw %s" % name) + tail
"""


def test_a_builder_nested_in_a_chain_or_in_a_format_spec_keeps_its_text(tmp_path: Path) -> None:
    # MEASURED 2026-12-04 (Codex and CodeRabbit on pull request 485): a ``%``, ``.format`` or
    # ``.join`` builder used as an operand of ``+`` was reduced to one unknown field and then
    # skipped as part of the chain, and a nested field in a format spec left stray braces, so
    # none of these three reached the reset comparison.
    tree = make_tree(tmp_path, {"tools/built.py": _NESTED_BUILDERS})
    texts = {text for _, _, text in _builder_expressions(tree, catalog.ROOTS)}
    assert texts == {
        "reader-manifest-v{}{}",
        "reader-{}{}",
        "reader-manifest{}",
        "reader-{}-v1",
        "saw {}{}",
    }
    assert builder_reset_violations(tree, {"reader-manifest-v1"}, pinned={}) == [
        "builder reader-manifest-v{}{} can build reset family reader-manifest-v1: tools/built.py:2",
        "builder reader-manifest{} can build reset family reader-manifest-v1: tools/built.py:4",
        "builder reader-{}-v1 can build reset family reader-manifest-v1: tools/built.py:5",
        "builder reader-{}{} can build reset family reader-manifest-v1: tools/built.py:3",
    ]


_STEM_SOURCE = """
HOME = "reader-manifest-v1"
A = f"reader-manifest{suffix}"
B = ("reader-manifest-v%d" % version) + suffix
C = "reader-manifest{suffix:{width}}".format(suffix=suffix, width=3)
D = b"reader-manifest"
E = "the reader-manifest digest moved"
LONGER = "reader-manifests-v1"
OTHER = "reader-manifest-shard-v1"
SPLIT = "reader-" + "manifest" + suffix
"""


def test_the_stem_of_a_reset_family_sits_in_one_constant_and_any_other_is_red(
    tmp_path: Path,
) -> None:
    # THE backstop of the reset rule, and the one that does not depend on recognising how a
    # name is put together: the family's name without its version appears in exactly one
    # string or bytes constant under the roots, its definition. Every form four review rounds
    # found (an f-string, a format string, a nested spec, a builder inside a chain) keeps that
    # stem whole in some constant.
    tree = make_tree(tmp_path, {"src/home.py": _STEM_SOURCE})
    sites = stem_sites(tree, {"reader-manifest-v1"})
    assert [site.line for site in sites["reader-manifest-v1"]] == [2, 3, 4, 5, 6, 7]
    assert stem_violations(sites, {"reader-manifest-v1": "src/home.py"}) == [
        "the stem of reset family reader-manifest-v1 is written in 6 constants and the rule is "
        "one, its definition: src/home.py:2, src/home.py:3, src/home.py:4, src/home.py:5, "
        "src/home.py:6, src/home.py:7"
    ]
    once = make_tree(tmp_path / "once", {"src/home.py": 'HOME = "reader-manifest-v1"\n'})
    assert (
        stem_violations(
            stem_sites(once, {"reader-manifest-v1"}), {"reader-manifest-v1": "src/home.py"}
        )
        == []
    )
    assert (
        stem_violations(
            stem_sites(once, {"reader-manifest-v1"}), {"reader-manifest-v1": "src/elsewhere.py"}
        )
        != []
    )


def test_every_reset_family_stem_sits_in_one_constant_in_its_home() -> None:
    assert stem_violations(stem_sites(ROOT, RESET_FAMILIES), RESET_HOMES) == []
