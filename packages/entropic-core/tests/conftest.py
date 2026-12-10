"""The two roots a member's tests ask for, found by marker and never by depth.

This file is byte-identical in every member's tests root (``tests/repo/test_member_roots.py``
pins that, and the one thing it may import beyond the standard library). It answers two
questions for the tests beside it, from the member's own directory with no environment
activated and no workspace test support on the path:

* ``member_root``: the nearest directory above this file that holds a ``pyproject.toml``;
* ``workspace_root``: the nearest directory above it whose ``pyproject.toml`` declares
  ``[tool.uv.workspace]``.

A member lifts out of the workspace whole, so its tests collect with no workspace above them:
nothing is resolved when this file is imported, the member root never depends on a workspace,
and the workspace root is looked for only when a test asks for it, then refused by name when
there is none. It holds nothing else: no plugin, no hook, no autouse fixture and no change to
``sys.path``, so nothing here runs unless a test asks. Every ``pyproject.toml`` on the
workspace walk is parsed and one that does not parse stops the search by name, because skipping
it could carry the walk out of this workspace into another one.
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


def find_member_root(start: Path) -> Path:
    """The member root for a file whose directory is ``start``: its nearest project file."""
    for directory in (start, *start.parents):
        if (directory / PROJECT_FILE).is_file():
            return directory
    message = f"no {PROJECT_FILE} at or above {start}"
    raise RuntimeError(message)


def find_workspace_root(start: Path) -> Path:
    """The workspace root for a file whose directory is ``start``, or a refusal by name."""
    for directory in (start, *start.parents):
        project_file = directory / PROJECT_FILE
        if not project_file.is_file():
            continue
        if "workspace" in _read_project(project_file).get("tool", {}).get("uv", {}):
            return directory
    message = f"no {PROJECT_FILE} declaring [tool.uv.workspace] at or above {start}"
    raise RuntimeError(message)


@pytest.fixture(scope="session")
def member_root() -> Path:
    """The directory of the member these tests belong to."""
    return find_member_root(Path(__file__).resolve().parent)


@pytest.fixture(scope="session")
def workspace_root() -> Path:
    """The workspace root: the directory whose project file declares the uv workspace."""
    return find_workspace_root(Path(__file__).resolve().parent)
