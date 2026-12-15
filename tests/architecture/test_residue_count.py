"""The residue holds exactly the stated number of modules.

The residue is everything not yet landed in a member of its own, and its row in the member table
is deleted when the refactor closes (plan horizon M12). Plan "Tests refactor", tooth 7: a count
that only falls. This test pins the exact figure and cannot see its direction: a commit that adds
a module and raises the figure with it passes, and a reviewer refuses that raise. Each horizon that moves modules out lowers ``RESIDUE_MODULES`` in the commit that
moves them, so the figure stays true; a module added to the residue fails this test, and so does
a module moved out without the figure following it.

The unit is a FILE, and the count is of the files the member table assigns to the residue
(``member_table.owner_of``). Why not import-graph modules: ``tests/support/graph_modules.py``
reads the namespace ``entropic_substrate`` across every portion, which here includes the other
members' modules and the namespace's own nodes (MEASURED 2026-12-10 at the parent tip: 401 graph
modules against 397 residue files). A namespace-wide figure does not change when a module moves
from the residue to a member that shares the namespace, so it could never fall. Counted by owner,
the two units agree today, and ``test_the_file_count_is_the_import_graph_module_count`` pins that,
so a file that is not a module of the graph shows.

A package marker counts: it is a module of the residue and leaves with it.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import member_table
import pytest

import graph_modules
import repo_paths

# The one statement of the number. MEASURED 2026-12-10 at 2257ac15 by `git ls-files` over the
# residue's source root: 397 Python files.
RESIDUE_MODULES = 397
RESIDUE_NAME = "residue"
ROOT = repo_paths.REPO_ROOT


def _residue(members: Sequence[member_table.Member]) -> member_table.Member:
    held = [member for member in members if member.name == RESIDUE_NAME]
    assert len(held) == 1, "the table must hold exactly one residue row"
    return held[0]


def scan(
    root: Path, members: Sequence[member_table.Member] = member_table.MEMBERS
) -> tuple[list[str], list[str]]:
    """``(residue modules, modules of the other members)`` read over every source root.

    Every member's source root is read, so a count that cannot see a member's own file is
    visible: the second list is what proves the scan reached past the residue.
    """
    residue = _residue(members)
    mine: list[str] = []
    others: list[str] = []
    for path in repo_paths.python_files(repo_paths.source_roots(root=root, members=members)):
        relative = path.relative_to(root).as_posix()
        owner = member_table.owner_of(relative, members=members)
        (mine if owner == residue else others).append(relative)
    return mine, others


def verdict(count: int, stated: int) -> str | None:
    """Why the count and the stated figure disagree, or ``None`` when they are one number."""
    if count > stated:
        return (
            f"the residue holds {count} modules, {count - stated} more than the stated "
            f"{stated}; a module belongs in a member, not in the residue"
        )
    if count < stated:
        return (
            f"the residue holds {count} modules, {stated - count} fewer than the stated "
            f"{stated}; lower RESIDUE_MODULES in the commit that moved them"
        )
    return None


def test_the_residue_holds_the_stated_number_of_modules() -> None:
    mine, _ = scan(ROOT)
    assert verdict(len(mine), RESIDUE_MODULES) is None, verdict(len(mine), RESIDUE_MODULES)


def test_the_scan_reached_past_the_residue_and_read_something() -> None:
    mine, others = scan(ROOT)
    assert mine, "a scan that read no residue file proves nothing"
    assert others, "a scan that never saw a member's own file cannot tell it from the residue"
    assert not set(mine) & set(others)


def test_the_file_count_is_the_import_graph_module_count() -> None:
    residue = _residue(member_table.MEMBERS)
    owned = [
        path
        for path in graph_modules.module_names("entropic_substrate").values()
        if member_table.owner_of(path.relative_to(ROOT).as_posix()) == residue
    ]
    mine, _ = scan(ROOT)
    assert len(owned) == len(mine)


def _write(root: Path, relative: str, text: str = "VALUE = 1\n") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _tree(root: Path) -> tuple[member_table.Member, member_table.Member, member_table.Member]:
    residue, kernel, series = (
        member_table.MEMBERS[0],
        next(member for member in member_table.MEMBERS if member.name == "entropic-kernel"),
        next(member for member in member_table.MEMBERS if member.name == "entropic-series-e"),
    )
    _write(root, f"{residue.source_root}/entropic_substrate/first.py")
    _write(root, f"{residue.source_root}/entropic_substrate/second.py")
    _write(root, f"{kernel.source_root}/entropic_kernel/__init__.py")
    _write(root, f"{series.source_root}/entropic_substrate/series/e/__init__.py")
    return residue, kernel, series


def test_a_module_planted_in_the_residue_is_counted_and_goes_red(tmp_path: Path) -> None:
    residue, _, _ = _tree(tmp_path)
    mine, _ = scan(tmp_path)
    assert len(mine) == 2
    assert verdict(len(mine), 2) is None
    _write(tmp_path, f"{residue.source_root}/entropic_substrate/third.py")
    planted, _ = scan(tmp_path)
    assert len(planted) == 3
    assert verdict(len(planted), 2) is not None


def test_the_stated_number_moved_by_one_either_way_goes_red() -> None:
    assert verdict(RESIDUE_MODULES, RESIDUE_MODULES + 1) is not None
    assert verdict(RESIDUE_MODULES, RESIDUE_MODULES - 1) is not None
    assert verdict(RESIDUE_MODULES, RESIDUE_MODULES) is None


def test_a_module_in_another_members_root_is_not_the_residues(tmp_path: Path) -> None:
    _tree(tmp_path)
    mine, others = scan(tmp_path)
    assert len(mine) == 2
    assert len(others) == 2


@pytest.mark.parametrize("figure", [0, 1, 3])
def test_the_verdict_names_which_way_the_figure_is_wrong(figure: int) -> None:
    message = verdict(2, figure)
    assert message is not None
    assert ("more than" if figure < 2 else "fewer than") in message


def test_a_table_without_a_residue_row_is_refused_by_name() -> None:
    with pytest.raises(AssertionError, match="exactly one residue row"):
        scan(ROOT, members=member_table.MEMBERS[1:])
