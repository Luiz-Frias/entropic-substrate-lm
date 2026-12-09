"""The two roots a member's tests ask for, found by marker and never by depth.

This file is byte-identical in every member's tests root (``tests/repo/test_member_roots.py``
pins that, and the one thing it may import beyond the standard library). It answers two
questions for the tests beside it, from the member's own directory with no environment
activated and no workspace test support on the path:

* ``member_root``: the nearest directory above this file that holds a ``pyproject.toml``;
* ``workspace_root``: the nearest directory above it whose ``pyproject.toml`` declares
  ``[tool.uv.workspace]``.

It holds nothing else: no plugin, no hook, no autouse fixture and no change to ``sys.path``,
so nothing here runs unless a test asks. Every ``pyproject.toml`` on the walk is parsed and one
that does not parse stops the search by name, because skipping it could carry the walk out of
this workspace into another one.
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

import pytest

PROJECT_FILE = "pyproject.toml"


def _read_project(project_file: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(project_file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as error:
        message = f"cannot read {project_file}: {error}"
        raise RuntimeError(message) from error


def find_roots(start: Path) -> tuple[Path, Path]:
    """``(member root, workspace root)`` for a file whose directory is ``start``."""
    member: Path | None = None
    for directory in (start, *start.parents):
        project_file = directory / PROJECT_FILE
        if not project_file.is_file():
            continue
        project = _read_project(project_file)
        if member is None:
            member = directory
        if "workspace" in project.get("tool", {}).get("uv", {}):
            return member, directory
    message = f"no {PROJECT_FILE} declaring [tool.uv.workspace] at or above {start}"
    raise RuntimeError(message)


_ROOTS = find_roots(Path(__file__).resolve().parent)


@pytest.fixture(scope="session")
def member_root() -> Path:
    """The directory of the member these tests belong to."""
    return _ROOTS[0]


@pytest.fixture(scope="session")
def workspace_root() -> Path:
    """The workspace root: the directory whose project file declares the uv workspace."""
    return _ROOTS[1]
