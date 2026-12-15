"""The two liftable roots never import the shared namespace: the ban is red under one planted line.

Plan ruling R14 makes the lift boundary a ban: ``entropic_kernel`` imports no other workspace
member, ``entropic_platform`` imports nothing but the kernel, and neither imports the shared
namespace. ``.importlinter`` carries one forbidden contract per liftable root. A contract that
has never been seen red is not evidence (house rule 5), so each arm below plants ONE line in a
scratch copy of a root, runs ``lint-imports`` over the COMMITTED contract text, and asserts the
cause: the ban's name, the word BROKEN and the exact planted edge. Each revert is KEPT.

* the scratch is laid out by the member table and carries the committed text byte for byte;
  the ban contracts are READ from it and selected by id, so deleting them from ``.importlinter``
  turns every arm red rather than green;
* every interpreter that resolves the scratch roots is a child started with ``-S``: this session
  never puts a second portion of an owned root on its path (the origin check of
  ``tests/suite_plugin.py``);
* a KEPT arm for an edge that is allowed (the platform importing the kernel) carries a control
  in the same file: a forbidden import planted beside it goes BROKEN, so the file is analysed
  and KEPT means allowed, not unread;
* the string form of the same import is out of this contract's reach by construction and is held
  by ``tests/architecture/test_string_import_ban.py``, the other half of the boundary.

The shared-namespace module a plant lands on is a real node of the graph. ``cli`` sits in the
member that owns it in the real tree, read from the member table, so an import of one of the
namespace's member parts is a real import of a member's part.
"""

from __future__ import annotations

import re
from pathlib import Path

import member_table
import pytest

from ban_contracts import (
    Ban,
    assert_broken,
    assert_kept,
    ban_for,
    bans,
    build_scratch,
    committed_text,
    liftable_roots,
    lint,
    namespace_module_dir,
    parse,
    plant,
    revert,
    root_of,
    shared_roots,
    tail,
    unbanned_roots,
)

KERNEL = root_of("entropic-kernel")
PLATFORM = root_of("entropic-platform")
NAMESPACE_KERNEL = "entropic_substrate.kernel"
NAMESPACE_MEMBER_PART = "entropic_substrate.cli"


def _found(text: str | None = None) -> list[Ban]:
    return bans(parse(committed_text() if text is None else text))


def _require_bans(text: str) -> list[Ban]:
    """The ban contracts of ``text``, one per liftable root; anything else fails the arm."""
    found = _found(text)
    assert unbanned_roots(member_table.MEMBERS, parse(text)) == [], "a liftable root has no ban"
    assert len(found) == len(liftable_roots()), [ban.contract_id for ban in found]
    return found


# --- the committed text and the table ------------------------------------------------------------


def test_the_roots_and_the_namespace_come_from_the_table() -> None:
    assert liftable_roots() == (KERNEL, PLATFORM)
    assert len(shared_roots()) == 1
    namespace = next(iter(shared_roots()))
    assert {NAMESPACE_KERNEL.split(".")[0], NAMESPACE_MEMBER_PART.split(".")[0]} == {namespace}


def test_the_member_part_sits_under_the_member_that_owns_it_not_under_the_residue() -> None:
    owner = member_table.owner_of(namespace_module_dir(NAMESPACE_MEMBER_PART).as_posix())
    assert owner.name == "entropic-cli"
    residue = member_table.owner_of(namespace_module_dir(NAMESPACE_KERNEL).as_posix())
    assert residue.name == "residue"


def test_the_committed_text_bans_every_liftable_root_one_contract_each() -> None:
    found = _require_bans(committed_text())
    assert sorted(ban.source for ban in found) == sorted(liftable_roots())
    namespace = shared_roots()
    for ban in found:
        assert namespace <= set(ban.forbidden), ban.contract_id
    assert PLATFORM in ban_for(KERNEL, found).forbidden, "the kernel never imports the platform"
    assert PLATFORM not in ban_for(PLATFORM, found).forbidden
    assert KERNEL not in ban_for(PLATFORM, found).forbidden, "the platform may import the kernel"


def test_a_contract_text_with_the_bans_deleted_fails_the_requirement() -> None:
    """The standing test reads the committed text: with the ban sections gone it goes RED."""
    parser = parse(committed_text())
    for ban in _found():
        parser.remove_section(f"importlinter:contract:{ban.contract_id}")
    assert sorted(unbanned_roots(member_table.MEMBERS, parser)) == sorted(liftable_roots())
    stripped = _stripped_text()
    with pytest.raises(AssertionError):
        _require_bans(stripped)


def _stripped_text() -> str:
    """The committed text without the section of every ban contract."""
    ids = {f"[importlinter:contract:{ban.contract_id}]" for ban in _found()}
    kept: list[str] = []
    skipping = False
    for line in committed_text().splitlines(keepends=True):
        if line.startswith("["):
            skipping = line.strip() in ids
        if not skipping:
            kept.append(line)
    return "".join(kept)


def test_a_scratch_without_the_ban_contracts_cannot_select_them(tmp_path: Path) -> None:
    """Deleting the ban turns the arm red at the run too: the selected id no longer exists."""
    found = _require_bans(committed_text())
    scratch = build_scratch(tmp_path, config_text=_stripped_text())
    plant(scratch, KERNEL, f"import {NAMESPACE_KERNEL}\n")
    done = lint(scratch, found)
    assert done.returncode != 0
    assert "BROKEN" not in done.stdout, "no contract ran, so nothing can be named broken"


# --- one planted line, BROKEN, and the revert KEPT -----------------------------------------------

ARMS = [
    pytest.param(KERNEL, NAMESPACE_KERNEL, id="kernel-to-a-residue-module-of-the-namespace"),
    pytest.param(KERNEL, NAMESPACE_MEMBER_PART, id="kernel-to-a-member-part-of-the-namespace"),
    pytest.param(PLATFORM, NAMESPACE_KERNEL, id="platform-to-a-residue-module-of-the-namespace"),
    pytest.param(PLATFORM, NAMESPACE_MEMBER_PART, id="platform-to-a-member-part-of-the-namespace"),
    pytest.param(KERNEL, PLATFORM, id="kernel-to-the-platform"),
]


@pytest.mark.parametrize(("importer", "target"), ARMS)
def test_one_planted_import_is_broken_and_its_revert_is_kept(
    tmp_path: Path, importer: str, target: str
) -> None:
    found = _require_bans(committed_text())
    scratch = build_scratch(tmp_path)
    plant(scratch, importer, f"import {target}\n")
    done = lint(scratch, found)
    assert_broken(done, ban_for(importer, found), [f"{importer} -> {target}"])
    others = [ban for ban in found if ban.source != importer]
    assert all(f"{ban.name} KEPT" in " ".join(done.stdout.split()) for ban in others)
    revert(scratch, importer)
    assert_kept(lint(scratch, found), found)


def test_the_ban_also_reads_a_chain_not_only_a_direct_import(tmp_path: Path) -> None:
    """The platform imports the kernel (allowed) and the kernel imports the namespace (not):
    the platform reaches the namespace through the kernel, and its own ban is BROKEN as well."""
    found = _require_bans(committed_text())
    scratch = build_scratch(tmp_path)
    plant(scratch, KERNEL, f"import {NAMESPACE_KERNEL}\n")
    plant(scratch, PLATFORM, f"import {KERNEL}\n")
    done = lint(scratch, found)
    assert_broken(done, ban_for(PLATFORM, found), [f"{PLATFORM} -> {KERNEL}"])
    assert_broken(done, ban_for(KERNEL, found), [f"{KERNEL} -> {NAMESPACE_KERNEL}"])


def test_the_platform_importing_the_kernel_is_kept_and_the_file_is_analysed(
    tmp_path: Path,
) -> None:
    found = _require_bans(committed_text())
    scratch = build_scratch(tmp_path)
    plant(scratch, PLATFORM, f"import {KERNEL}\n")
    assert_kept(lint(scratch, found), found)
    # the control, in the same file: a forbidden import beside the allowed one goes BROKEN
    plant(scratch, PLATFORM, f"import {NAMESPACE_KERNEL}\n")
    done = lint(scratch, found)
    assert_broken(done, ban_for(PLATFORM, found), [f"{PLATFORM} -> {NAMESPACE_KERNEL}"])
    assert f"{PLATFORM} -> {KERNEL}" not in " ".join(done.stdout.split())


def test_an_ignore_line_would_leave_the_planted_import_kept_and_the_pin_refuses_it(
    tmp_path: Path,
) -> None:
    """Why the ban's shape is closed: with one ignore line the same plant is GREEN, so a contract
    carrying one must read as absent."""
    text = committed_text()
    ban = ban_for(KERNEL, _require_bans(text))
    marker = f"[importlinter:contract:{ban.contract_id}]\n"
    weakened = text.replace(
        marker, marker + f"ignore_imports =\n    {KERNEL} -> {NAMESPACE_KERNEL}\n"
    )
    assert weakened != text
    assert KERNEL in unbanned_roots(member_table.MEMBERS, parse(weakened))
    scratch = build_scratch(tmp_path, config_text=weakened)
    plant(scratch, KERNEL, f"import {NAMESPACE_KERNEL}\n")
    done = lint(scratch, [ban])
    assert_kept(done, [ban])


# The scratch analysed by the child: MEASURED 2026-12-10 on this layout (five modules plus two
# implicit packages). A child that loses ``-S`` also reads the real tree, which analyses hundreds.
SCRATCH_ANALYSED_FILES = 7


def test_the_scratch_child_analyses_only_the_scratch(tmp_path: Path) -> None:
    """``-S`` gives the scratch its own graph: the analysed count is the scratch's, not the tree's."""
    done = lint(build_scratch(tmp_path), _found())
    match = re.search(r"Analyzed (\d+) files", done.stdout)
    assert done.returncode == 0 and match is not None, tail(done)
    assert int(match.group(1)) == SCRATCH_ANALYSED_FILES, tail(done)
