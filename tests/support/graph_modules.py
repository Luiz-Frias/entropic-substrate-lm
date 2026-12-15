"""The modules of one first-party import root across every member that holds a portion of it.

``tools/import_graph.py`` measures one package directory at a time, and its dotted names are
relative to that directory's parent. A shared namespace has a portion in several members, so a
guard that asks for "every module" has to ask each portion and read one module set out of the
answers. Edges are never merged: an edge resolved against one portion's modules would drop the
targets another portion holds, so only the module names are taken.
"""

from __future__ import annotations

import sys
from pathlib import Path

import repo_paths


def module_names(package: str, *, root: Path = repo_paths.REPO_ROOT) -> dict[str, Path]:
    """``{dotted name: file}`` over every portion of ``package``; a name two files give is refused.

    A portion that holds no Python file yet contributes nothing (a member may hold only a
    marker); that no portion at all contributed is refused, so the answer is never empty.
    """
    tools_dir = root / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    from import_graph import build_graph  # local import: tools/ is not a package

    names: dict[str, Path] = {}
    for directory in repo_paths.package_dirs(package, root=root):
        if not repo_paths.python_files([directory]):
            continue
        portion, _edges = build_graph(directory, package)
        clash = sorted(set(names) & set(portion))
        if clash:
            message = f"dotted names produced by two portions of {package}: {clash}"
            raise AssertionError(message)
        names.update(portion)
    if not names:
        message = f"no portion of {package} holds a Python file under {root}"
        raise AssertionError(message)
    return names
