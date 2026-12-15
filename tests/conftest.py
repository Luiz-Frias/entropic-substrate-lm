"""Root conftest: put this tree's code on the path, then load the suite plugin.

The cross-cutting jobs (the host suite lock, the origin probe, git isolation,
determinism, the loguru sinks) lived here until 2026-11-27. They are in
``tests/suite_plugin.py`` now: a conftest reaches only the tests under its own
folder, and a member with a tests root of its own has to be able to load the
same jobs by name. What stays is what must run BEFORE a plugin can be
imported, the path bootstrap, and one data fixture that belongs to this
tree's tests. ``tests/repo/test_suite_plugin.py`` fails if a job creeps back.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
SCRIPTS = REPO_ROOT / "scripts"
if str(SRC) not in sys.path:  # allow `pytest` without `pip install -e .`
    sys.path.insert(0, str(SRC))
if str(SCRIPTS) not in sys.path:  # scripts/ is not a package; import exit_gate directly
    # append, not insert(0): scripts/ currently holds only download_enwik8.py
    # and exit_gate.py/run_exit_gate.py, so there's no live collision, but
    # putting it ahead of src/ and the stdlib (as insert(0) would) means any
    # FUTURE top-level script name matching a stdlib or src module would
    # silently shadow it for the whole test session. Lowest priority instead.
    sys.path.append(str(SCRIPTS))
# Shared helper modules live in tests/support and are imported by bare name
# (`from helpers import ...`) from every folder under tests/. tests/ itself stays
# on the path for `suite_plugin`, `suite_lock` and `xdist_policy`, which sit
# beside this file.
for _helper_dir in (Path(__file__).parent, Path(__file__).parent / "support"):
    if str(_helper_dir) not in sys.path:
        sys.path.insert(0, str(_helper_dir))

# An environment's editable entry names ONE checkout, so a session started on another
# tree with that environment sees a second portion of the same namespace root. Before
# anything imports an owned root, drop every entry outside this tree that holds one
# (tests/import_isolation.py; it refuses the session, by name, for an entry it cannot
# drop). Since FOR-1898 an export stage runs under an interpreter of its own that
# carries no such entry (scripts/suite_stages.py), so there this is the second layer;
# for any other session started that way it is the first.
import member_table  # noqa: E402

import import_isolation  # noqa: E402

import_isolation.prune_foreign_roots(
    tree=REPO_ROOT,
    owned=[root for member in member_table.MEMBERS for root in member.import_roots],
)


pytest_plugins = ["suite_plugin"]


@pytest.fixture
def sample_bytes() -> bytes:
    """A small, structured byte corpus for transition counting."""
    from entropic_substrate.ladder.capture.custody.synthetic import synthetic_text

    return synthetic_text(60_000, seed=7).encode("utf-8")
