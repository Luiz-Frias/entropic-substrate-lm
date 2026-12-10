"""Run a gate tool in a child interpreter that sees only the roots it is handed.

The origin check of ``tests/suite_plugin.py`` refuses a session whose own path holds a second
portion of an owned import root, so a scratch project is never put on this session's path. A
child is started instead: ``-S`` (no site path files, so the environment's editable portions
are not on its path at all), ``PYTHONPATH`` set to exactly the roots the caller names plus the
interpreter's purelib, and ``PYTHONPATH`` and ``VIRTUAL_ENV`` scrubbed from what the child
inherits. No argv starts with ``uv``: a re-sync of the project environment under a running
suite is the race ``tests/repo/test_subprocess_env_hygiene.py`` forbids.

Shared by the proof that the shared namespace resolves under each gate tool and by the proof
that the liftable roots are banned from it. A bound is not raised here to make a test pass
(house rule 3): ``TIMEOUT_SECONDS`` is the value the first caller carried.
"""

from __future__ import annotations

import os
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
import sysconfig
from collections.abc import Sequence
from pathlib import Path

TIMEOUT_SECONDS = 300

_LINT_IMPORTS = "import sys\nfrom importlinter.cli import lint_imports_command\nsys.exit(lint_imports_command())\n"


def child_env(path: str) -> dict[str, str]:
    """The inherited environment with ``PYTHONPATH`` replaced by ``path`` and no virtualenv."""
    env = {key: value for key, value in os.environ.items() if key not in ("PYTHONPATH",)}
    env.pop("VIRTUAL_ENV", None)
    env["PYTHONPATH"] = path
    return env


def run(argv: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        argv, cwd=cwd, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT_SECONDS
    )


def run_import_linter(
    config: Path,
    *,
    cwd: Path,
    path: str,
    contracts: Sequence[str] = (),
    no_cache: bool = False,
) -> subprocess.CompletedProcess[str]:
    """``lint-imports`` over ``config`` in a child that finds its roots on ``path`` alone.

    ``contracts`` limits the run to those ids (the flag ``--contract``, repeated). ``no_cache``
    drops grimp's per-module parse cache, which is keyed only on a file's modification time.
    """
    argv = [sys.executable, "-S", "-c", _LINT_IMPORTS, "--config", str(config)]
    for contract in contracts:
        argv += ["--contract", contract]
    if no_cache:
        argv.append("--no-cache")
    site = sysconfig.get_paths()["purelib"]
    return run(argv, cwd=cwd, env=child_env(os.pathsep.join([path, site])))
