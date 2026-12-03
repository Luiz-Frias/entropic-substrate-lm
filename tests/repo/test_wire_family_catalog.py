"""The wire-family catalog and the define-once lint (FOR-1820, plan register row D3, ruling R18).

A wire family is a versioned name such as ``<name>-v<N>``. The literals stay in
code; ``scripts/wire_family_catalog.py`` generates ONE committed catalog of them
by AST, and this module holds the lint that reads it:

* DRIFT: the committed catalog equals what the generator makes from the tree.
* RESET: a family in the reset set is written exactly once under ``scripts``,
  ``src`` and ``tools``. This is the only rule a regeneration cannot clear.
* RATCHET: no family is written more often than the committed catalog records, so
  a count may fall and may not rise, and a name the catalog does not hold fails
  until the catalog is regenerated.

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
RESET_FAMILIES: frozenset[str] = frozenset(
    {"reader-manifest-v1", "reader-identity-checkpoint-v1", "reader-identity-source-v1"}
)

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
        shape = ".+".join(re.escape(part) for part in skeleton.split("{}"))
        found.extend(
            f"template {skeleton} can build reset family {name}: {_where(templates[skeleton])}"
            for name in sorted(reset)
            if re.fullmatch(shape, name)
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
