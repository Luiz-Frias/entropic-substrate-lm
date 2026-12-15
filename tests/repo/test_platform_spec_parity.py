"""The pins in ``platform.toml`` equal the literals the code still holds, and nothing else differs.

Brief rulings 9 and 10: the code literals stay where they are in this horizon (moving a reader
onto the spec belongs to the horizon that moves that module), and a standing test reads both
sides. Each comparison is exact string equality, with no stripping, folding or normalizing, so
a transformation cannot hide drift:

* the image: ``reference + "@" + digest`` equals what ``scripts/logger_smoke.py`` reads from
  ``docs/deploy-h100.md`` (the consumer's own reader, which refuses anything but one pin);
* ``runpodctl``: the version line and the binary digest equal the two constants the pod
  controller compares against, found by AST, each bound exactly once in its file;
* ``pysbd``: its version equals the segmentation policy's ``engine_version`` and the one
  ``[[package]]`` of that name in ``uv.lock``;
* every other string constant that spells a ``runpodctl`` version line, in any member's source
  root, ``scripts`` or ``tools``, equals the spec's, except the rows of ``ALLOWED_DIVERGENCE``.
  That table is exact-match (path below its source root, and value), one row, each with its
  reason. A row that no longer matches a site is red, so the table only shrinks.

The scanned roots come from the member table, never spelled here, so a module that moves
between members is still read. No reader member is edited by this test or by the lane.
"""

from __future__ import annotations

import ast
import re
import shutil
import tomllib
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

import logger_smoke
import member_table
import pytest

import repo_paths
from entropic_platform.spec import schema

ROOT = repo_paths.REPO_ROOT
SPEC_FILE = ROOT / "platform.toml"
DEPLOY_DOC = "docs/deploy-h100.md"
LOCKFILE = "uv.lock"
POD_TOOL_MODULE = "entropic_substrate/ladder/run/h_probe_launch.py"
SEGMENTATION_MODULE = "entropic_substrate/core/sentence/segmentation.py"
ADAPTER_MODULE = "entropic_substrate/ladder/run/provider/d1_runpod_adapter.py"
EXTRA_SCANNED = ("scripts", "tools")
# Every member's source root, read off the table row by row. (Not ``member_table.source_roots()``:
# a call of that is a SITE of tests/architecture/test_guards_read_every_member.py, whose registry
# of guards is not this lane's to edit; the reach is held below by a plant under every row.)
SOURCE_ROOTS: tuple[str, ...] = tuple(member.source_root for member in member_table.MEMBERS)
SITE = re.compile(r"runpodctl [0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]+")

# (path below its source root, the literal) -> why it may differ from the spec, until when.
ALLOWED_DIVERGENCE: Mapping[tuple[str, str], str] = {
    (ADAPTER_MODULE, "runpodctl 2.11.0-0592468"): (
        "the other provider adapter pins its own pod CLI; horizon M8, one pod machinery "
        "(FOR-1737), owns making the two one"
    ),
}


def source_file(root: Path, relative: str) -> Path:
    """The one place ``relative`` exists below a member source root of the tree under ``root``."""
    found = [
        root / source / relative for source in SOURCE_ROOTS if (root / source / relative).is_file()
    ]
    assert len(found) == 1, f"{relative}: found at {[str(path) for path in found]}"
    return found[0]


def bound_constant(path: Path, name: str) -> object:
    """The literal ``name`` is bound to in ``path``: exactly one binding, or an error."""
    bindings: list[ast.expr] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Assign) and node.value is not None:
            targets = node.targets
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        else:
            continue
        bindings.extend(
            node.value
            for target in targets
            if isinstance(target, ast.Name) and target.id == name and node.value is not None
        )
    assert len(bindings) == 1, f"{path.name}: {name} is bound {len(bindings)} times, expected 1"
    return ast.literal_eval(bindings[0])


def lock_version(root: Path, package: str) -> str:
    packages = tomllib.loads((root / LOCKFILE).read_text(encoding="utf-8"))["package"]
    versions = [entry["version"] for entry in packages if entry["name"] == package]
    assert len(versions) == 1, f"{LOCKFILE}: {package} is locked {len(versions)} times"
    return versions[0]


def runpodctl_sites(root: Path) -> list[tuple[str, str]]:
    """Every whole string constant that spells a pod CLI version line: (relative path, value)."""
    found: list[tuple[str, str]] = []
    bases = [*SOURCE_ROOTS, *EXTRA_SCANNED]
    for base in bases:
        top = root / base
        if not top.is_dir():
            continue
        for path in sorted(top.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and SITE.fullmatch(node.value)
                ):
                    found.append((path.relative_to(top).as_posix(), node.value))
    return found


def parity_problems(
    root: Path,
    spec: schema.PlatformSpec,
    allowed: Mapping[tuple[str, str], str] = ALLOWED_DIVERGENCE,
) -> list[str]:
    """One message per place the code or the lock disagrees with the spec; [] when they agree."""
    problems: list[str] = []

    def expect(label: str, observed: object, wanted: str) -> None:
        if observed != wanted:
            problems.append(f"{label}: code holds {observed!r}, platform.toml holds {wanted!r}")

    pinned = f"{spec.image.reference}@{spec.image.digest}"
    expect(
        f"{DEPLOY_DOC} image pin",
        logger_smoke.image_ref(doc=root / DEPLOY_DOC),
        pinned,
    )
    launcher = source_file(root, POD_TOOL_MODULE)
    expect(
        "RUNPODCTL_VERSION",
        bound_constant(launcher, "RUNPODCTL_VERSION"),
        spec.tools.runpodctl.version,
    )
    expect(
        "RUNPODCTL_SHA256",
        bound_constant(launcher, "RUNPODCTL_SHA256"),
        spec.tools.runpodctl.sha256,
    )
    segmentation = source_file(root, SEGMENTATION_MODULE)
    expect(
        "engine_version", bound_constant(segmentation, "engine_version"), spec.tools.pysbd.version
    )
    expect(f"{LOCKFILE} pysbd", lock_version(root, "pysbd"), spec.tools.pysbd.version)
    seen: set[tuple[str, str]] = set()
    for site in runpodctl_sites(root):
        seen.add(site)
        if site not in allowed and site[1] != spec.tools.runpodctl.version:
            problems.append(
                f"runpodctl literal {site[1]!r} in {site[0]} differs from platform.toml "
                f"({spec.tools.runpodctl.version!r}) and is not an allowed divergence"
            )
    problems.extend(
        f"ALLOWED_DIVERGENCE row {row!r} matches no site: remove it"
        for row in allowed
        if row not in seen
    )
    return problems


def committed() -> schema.PlatformSpec:
    return schema.load(SPEC_FILE)


def test_the_committed_spec_and_the_code_agree_on_every_pin() -> None:
    assert parity_problems(ROOT, committed()) == []


def test_the_one_allowed_divergence_names_its_horizon_and_its_ticket() -> None:
    assert list(ALLOWED_DIVERGENCE) == [(ADAPTER_MODULE, "runpodctl 2.11.0-0592468")]
    (reason,) = ALLOWED_DIVERGENCE.values()
    assert "M8" in reason and "FOR-1737" in reason
    assert all(value != committed().tools.runpodctl.version for _, value in ALLOWED_DIVERGENCE)


def test_the_scan_reads_the_sites_it_means_to_and_is_never_empty() -> None:
    sites = runpodctl_sites(ROOT)
    assert (POD_TOOL_MODULE, committed().tools.runpodctl.version) in sites
    assert (ADAPTER_MODULE, "runpodctl 2.11.0-0592468") in sites
    assert len(sites) >= 2


# --- the comparison has teeth: each drift, on a scratch tree, is red by name ------------------

COPIED = (
    DEPLOY_DOC,
    LOCKFILE,
)


@pytest.fixture
def scratch(tmp_path: Path) -> Path:
    """The files the comparison reads, copied to a throwaway tree with the same layout."""
    for relative in COPIED:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    for module in (POD_TOOL_MODULE, SEGMENTATION_MODULE, ADAPTER_MODULE):
        original = source_file(ROOT, module)
        target = tmp_path / original.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, target)
    return tmp_path


def flip_last(text: str) -> str:
    """``text`` with its last character changed to another one: the one-character edit."""
    return text[:-1] + ("0" if text[-1] != "0" else "1")


def edit_file(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (path.name, old)
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_the_scratch_tree_is_green_before_any_edit(scratch: Path) -> None:
    assert parity_problems(scratch, committed()) == []


def test_one_character_of_the_image_digest_in_the_deploy_document_is_red(scratch: Path) -> None:
    digest = committed().image.digest
    edit_file(scratch / DEPLOY_DOC, digest, flip_last(digest))
    problems = parity_problems(scratch, committed())
    assert len(problems) == 1 and "image pin" in problems[0]


def test_one_character_of_each_code_literal_is_red(scratch: Path) -> None:
    spec = committed()
    launcher = source_file(scratch, POD_TOOL_MODULE)
    segmentation = source_file(scratch, SEGMENTATION_MODULE)
    for file, literal in (
        (launcher, spec.tools.runpodctl.version),
        (launcher, spec.tools.runpodctl.sha256),
        (segmentation, spec.tools.pysbd.version),
    ):
        text = file.read_text(encoding="utf-8")
        edit_file(file, f'"{literal}"', f'"{flip_last(literal)}"')
        assert parity_problems(scratch, spec) != [], literal
        file.write_text(text, encoding="utf-8")
    assert parity_problems(scratch, spec) == []


def test_one_character_of_each_spec_value_is_red_against_unchanged_code(scratch: Path) -> None:
    spec = committed()
    variants = {
        "image.digest": replace(
            spec, image=replace(spec.image, digest=flip_last(spec.image.digest))
        ),
        "runpodctl.version": replace(
            spec,
            tools=replace(
                spec.tools,
                runpodctl=replace(
                    spec.tools.runpodctl, version=flip_last(spec.tools.runpodctl.version)
                ),
            ),
        ),
        "runpodctl.sha256": replace(
            spec,
            tools=replace(
                spec.tools,
                runpodctl=replace(
                    spec.tools.runpodctl, sha256=flip_last(spec.tools.runpodctl.sha256)
                ),
            ),
        ),
        "pysbd.version": replace(
            spec, tools=replace(spec.tools, pysbd=replace(spec.tools.pysbd, version="0.3.5"))
        ),
    }
    for name, variant in variants.items():
        assert parity_problems(scratch, variant) != [], name


def test_the_lockfile_version_is_read_from_the_one_package_of_that_name(scratch: Path) -> None:
    lock = scratch / LOCKFILE
    edit_file(lock, 'name = "pysbd"\nversion = "0.3.4"', 'name = "pysbd"\nversion = "0.3.5"')
    problems = parity_problems(scratch, committed())
    assert len(problems) == 1 and LOCKFILE in problems[0]


def test_a_second_differing_runpodctl_site_is_red_and_an_agreeing_one_is_green(
    scratch: Path,
) -> None:
    extra = scratch / SOURCE_ROOTS[0] / "entropic_substrate" / "extra_site.py"
    extra.write_text('VERSION = "runpodctl 9.9.9-abcdef"\n', encoding="utf-8")
    problems = parity_problems(scratch, committed())
    assert len(problems) == 1 and "extra_site.py" in problems[0]
    extra.write_text(f'VERSION = "{committed().tools.runpodctl.version}"\n', encoding="utf-8")
    assert parity_problems(scratch, committed()) == []


def test_a_differing_site_in_scripts_or_tools_is_read_too(scratch: Path) -> None:
    for folder in EXTRA_SCANNED:
        planted = scratch / folder / "planted_pin.py"
        planted.parent.mkdir(exist_ok=True)
        planted.write_text('PIN = "runpodctl 8.8.8-fedcba"\n', encoding="utf-8")
        assert len(parity_problems(scratch, committed())) == 1, folder
        planted.unlink()


def test_the_allowlist_is_exact_the_row_matches_one_path_and_one_value(scratch: Path) -> None:
    adapter = source_file(scratch, ADAPTER_MODULE)
    edit_file(adapter, "runpodctl 2.11.0-0592468", "runpodctl 2.11.1-0592468")
    problems = parity_problems(scratch, committed())
    assert len(problems) == 2, problems  # the new value is a differing site, the row matches none
    assert any("2.11.1" in problem for problem in problems)
    assert any("matches no site" in problem for problem in problems)


def test_an_allowlist_row_that_matches_nothing_is_red(scratch: Path) -> None:
    stale: Mapping[tuple[str, str], str] = {
        **ALLOWED_DIVERGENCE,
        ("entropic_substrate/gone.py", "runpodctl 1.0.0-aaaaaa"): "a row for a file that left",
    }
    problems = parity_problems(scratch, committed(), stale)
    assert len(problems) == 1 and "matches no site" in problems[0]


def test_a_constant_bound_twice_or_not_at_all_is_an_error_never_the_first_match(
    tmp_path: Path,
) -> None:
    twice = tmp_path / "twice.py"
    twice.write_text('NAME = "a"\nNAME = "b"\n', encoding="utf-8")
    with pytest.raises(AssertionError, match="bound 2 times"):
        bound_constant(twice, "NAME")
    with pytest.raises(AssertionError, match="bound 0 times"):
        bound_constant(twice, "OTHER")
    once = tmp_path / "once.py"
    once.write_text('class Policy:\n    NAME: ClassVar[str] = "a"\n', encoding="utf-8")
    assert bound_constant(once, "NAME") == "a"


def test_a_source_file_present_in_two_roots_or_none_is_an_error(scratch: Path) -> None:
    assert len(SOURCE_ROOTS) >= 2
    twin = scratch / SOURCE_ROOTS[1] / POD_TOOL_MODULE
    twin.parent.mkdir(parents=True, exist_ok=True)
    twin.write_text("", encoding="utf-8")
    with pytest.raises(AssertionError, match="found at"):
        source_file(scratch, POD_TOOL_MODULE)
    with pytest.raises(AssertionError, match="found at"):
        source_file(scratch, "entropic_substrate/not_a_module.py")


@pytest.mark.parametrize("member", member_table.MEMBERS, ids=lambda member: member.name)
def test_a_differing_site_planted_under_any_members_source_root_is_found(
    member: member_table.Member, scratch: Path
) -> None:
    """The scan reaches every table row: a plant under each one turns the comparison red."""
    planted = scratch / member.source_root / "planted_site.py"
    planted.parent.mkdir(parents=True, exist_ok=True)
    planted.write_text('PIN = "runpodctl 7.7.7-abcdef"\n', encoding="utf-8")
    problems = parity_problems(scratch, committed())
    assert len(problems) == 1 and "planted_site.py" in problems[0]
