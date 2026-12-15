"""No source file is longer than the ceiling, and the ceiling only ratchets down.

Plan "Tests refactor", ruling R17 and the 2026-11-01 amendment: the file ceiling is "set to the
tightest threshold the tree fits ... and only ratchets down". This test walks every member's
source root from the member table and holds two lines:

* no file is longer than ``CEILING``;
* the longest file is exactly ``CEILING``, so a tree that shrinks lowers the number in the
  change that shrinks it.

``CEILING`` is stated once, in the file each member carries (``test_file_length_ceiling.py``,
byte-identical in every member's ``tests/unit``, pinned so by ``tests/repo/test_member_roots.py``).
That copy is the only place a member copied out alone can read it, so this test reads the number
from that file's syntax tree and never states it again, and never imports the file. The member
copies hold the upper bound only: most members hold a package marker, and an equality would be red
in each of them.

The unit is the line as ``wc -l`` counts it (a newline, plus one for an unterminated last line).
MEASURED 2026-12-10 at 2257ac15: the longest file under any member's source root is
``ladder/run/object_worker.py`` at 1280 lines (`wc -l` and this unit agree). ``scripts`` and
``tools`` are outside this walk: the plan places the ceiling on member source, and tests do not
carry one. RETRACTED 2026-12-15: "``scripts`` (longest 1060) and ``tools`` (longest 510) fit under
that figure". ``scripts/suite_stages.py`` is longer than the ceiling since FOR-1898, and nothing
here sees it (FOR-1921).

``entropic-core`` holds no Python file yet (``tests/architecture/test_member_gates.py`` states the
same zero), so a scan that read only members holding files would pass with core unread; the count
per member is stated below.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path

import member_table
import pytest

import repo_paths

ROOT = repo_paths.REPO_ROOT
CHECK_NAME = "test_file_length_ceiling.py"
EMPTY_SOURCE = ("entropic-core",)


def check_file(member: member_table.Member, root: Path = ROOT) -> Path:
    """The ceiling check a member carries, in the member's unit folder."""
    (folder,) = member_table.tier_paths("unit", members=[member])
    return root / folder / CHECK_NAME


def stated_ceiling(source: str) -> int:
    """The one ``CEILING = <int>`` of the member check: refused when there is not exactly one."""
    found = [
        node.value.value
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and [target.id for target in node.targets if isinstance(target, ast.Name)] == ["CEILING"]
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, int)
    ]
    if len(found) != 1:
        message = f"expected exactly one CEILING = <int> in the member check, found {len(found)}"
        raise ValueError(message)
    return found[0]


def length(path: Path) -> int:
    data = path.read_bytes()
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def lengths(
    root: Path, members: Sequence[member_table.Member] = member_table.MEMBERS
) -> dict[str, int]:
    """``{file: lines}`` over every member's source root."""
    return {
        path.relative_to(root).as_posix(): length(path)
        for path in repo_paths.python_files(repo_paths.source_roots(root=root, members=members))
    }


def verdict(measured: dict[str, int], ceiling: int) -> str | None:
    """Why the files and the ceiling disagree, or ``None`` when the ceiling is the longest file."""
    if not measured:
        return "no source file was read"
    longest = max(measured.values())
    over = {file: count for file, count in measured.items() if count > ceiling}
    if over:
        return f"files longer than the ceiling {ceiling}: {over}"
    if longest < ceiling:
        return (
            f"the longest file is {longest} lines, under the ceiling {ceiling}; lower CEILING "
            "to the longest file in all seven member copies"
        )
    return None


def _ceiling() -> int:
    return stated_ceiling(check_file(member_table.MEMBERS[1]).read_text(encoding="utf-8"))


def test_the_ceiling_is_stated_once_in_each_member_check_and_is_a_positive_number() -> None:
    for member in member_table.MEMBERS[1:]:
        source = check_file(member).read_text(encoding="utf-8")
        assert stated_ceiling(source) == _ceiling(), member.name
        assert source.count("CEILING =") == 1, member.name
    assert _ceiling() > 0


def test_no_member_source_file_is_longer_than_the_ceiling_and_the_ceiling_is_the_longest() -> None:
    measured = lengths(ROOT)
    assert verdict(measured, _ceiling()) is None, verdict(measured, _ceiling())


def test_the_walk_reached_every_member_and_states_the_one_empty_source_root() -> None:
    measured = lengths(ROOT)
    per_member = {
        member.name: sum(1 for file in measured if file.startswith(f"{member.source_root}/"))
        for member in member_table.MEMBERS
    }
    assert per_member[member_table.MEMBERS[0].name] > 0
    empty = tuple(name for name, count in per_member.items() if count == 0)
    assert empty == EMPTY_SOURCE
    assert measured, "a walk that read no file proves nothing"


def test_the_unit_is_the_line_count_of_a_text_reader_for_the_longest_file() -> None:
    measured = lengths(ROOT)
    longest = max(measured, key=lambda file: measured[file])
    assert measured[longest] == len((ROOT / longest).read_text(encoding="utf-8").splitlines())


def _write(root: Path, relative: str, lines: int) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x = 1\n" * lines, encoding="utf-8")


def test_a_file_padded_past_the_ceiling_in_a_scratch_tree_goes_red(tmp_path: Path) -> None:
    residue = member_table.MEMBERS[0].source_root
    kernel = member_table.MEMBERS[1].source_root
    _write(tmp_path, f"{residue}/entropic_substrate/short.py", 10)
    _write(tmp_path, f"{kernel}/entropic_kernel/exact.py", 50)
    assert verdict(lengths(tmp_path), 50) is None
    _write(tmp_path, f"{residue}/entropic_substrate/padded.py", 51)
    message = verdict(lengths(tmp_path), 50)
    assert message is not None
    assert "padded.py" in message


def test_the_stated_ceiling_moved_by_one_either_way_goes_red() -> None:
    measured = {"first.py": 5, "second.py": 9}
    assert verdict(measured, 9) is None
    assert verdict(measured, 10) is not None
    assert verdict(measured, 8) is not None


def test_a_file_in_a_members_own_root_is_judged_too(tmp_path: Path) -> None:
    kernel = member_table.MEMBERS[1].source_root
    _write(tmp_path, f"{kernel}/entropic_kernel/padded.py", 51)
    assert verdict(lengths(tmp_path), 50) is not None


@pytest.mark.parametrize(
    "source",
    [
        "VALUE = 1\n",
        "CEILING = 1\nCEILING = 2\n",
        "CEILING = 'one'\n",
        "CEILING: int = 1\n",
    ],
)
def test_a_member_check_without_exactly_one_integer_ceiling_is_refused(source: str) -> None:
    with pytest.raises(ValueError, match="exactly one CEILING"):
        stated_ceiling(source)


def test_a_walk_with_no_file_is_refused_not_passed(tmp_path: Path) -> None:
    assert verdict(lengths(tmp_path), 50) == "no source file was read"
