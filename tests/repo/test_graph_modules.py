"""``graph_modules.module_names`` reads one module set across every portion of a namespace."""

from __future__ import annotations

from pathlib import Path

import pytest

import graph_modules
import repo_paths

_REAL_TOOLS = repo_paths.REPO_ROOT / "tools"


def _tree(tmp_path: Path, *files: str) -> Path:
    (tmp_path / "tools").symlink_to(_REAL_TOOLS)
    for relative in files:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("X = 1\n", encoding="utf-8")
    return tmp_path


def test_the_modules_of_every_portion_are_one_set(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        "src/entropic_substrate/kernel/a.py",
        "packages/entropic-series-e/src/entropic_substrate/series/e/__init__.py",
    )
    names = graph_modules.module_names("entropic_substrate", root=root)
    assert sorted(names) == ["entropic_substrate.kernel.a", "entropic_substrate.series.e"]


def test_a_portion_holding_no_python_file_contributes_nothing_and_is_not_an_error(
    tmp_path: Path,
) -> None:
    root = _tree(tmp_path, "src/entropic_substrate/kernel/a.py")
    (root / "packages/entropic-core/src/entropic_substrate").mkdir(parents=True)
    assert sorted(graph_modules.module_names("entropic_substrate", root=root)) == [
        "entropic_substrate.kernel.a"
    ]


def test_a_dotted_name_two_portions_produce_is_refused(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        "src/entropic_substrate/series/x.py",
        "packages/entropic-series-e/src/entropic_substrate/series/x.py",
    )
    with pytest.raises(AssertionError, match=r"produced by two portions.*series\.x"):
        graph_modules.module_names("entropic_substrate", root=root)


def test_a_namespace_with_no_python_file_anywhere_is_refused_not_empty(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    (root / "src/entropic_substrate").mkdir(parents=True)
    with pytest.raises(AssertionError, match=r"no portion of entropic_substrate holds"):
        graph_modules.module_names("entropic_substrate", root=root)


def test_the_live_namespace_holds_the_residue_and_the_member_modules() -> None:
    names = graph_modules.module_names("entropic_substrate")
    assert "entropic_substrate.kernel" in names
    assert "entropic_substrate.series.e" in names
