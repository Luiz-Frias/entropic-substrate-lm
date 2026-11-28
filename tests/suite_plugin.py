"""The suite's cross-cutting jobs as a pytest plugin. CPU-only, deterministic tests.

Loaded by name from the root conftest (``pytest_plugins = ["suite_plugin"]``).
A conftest only reaches the tests under its own folder; a plugin is loaded by
whoever names it, which is what a member with its own tests root needs (plan
horizon M4 moves this module into the kernel member's ``testing`` extra).

Five jobs, in the order pytest meets them:

1. marker registration and the host suite lock (``pytest_configure``);
2. the origin probe: nothing this tree owns may be loaded from outside it;
3. git isolation: hook-owned ``GIT_*`` variables stay out of fixture repos;
4. determinism: one seed and a pinned thread count for every test;
5. logging: loguru sinks that follow pytest's capture stream swaps.

``torch`` and ``loguru`` are imported inside the fixtures that use them, never
at module level, so loading the plugin costs nothing and decides nothing about
what a member has declared. Both imports are unconditional where they happen:
this tree declares both, and a missing one must fail the test, not skip a job.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path
from types import ModuleType

import pytest

# Folders whose modules are imported by BARE name (the root conftest puts them
# on ``sys.path``): beside the source roots, they are what a tree owns.
BARE_MODULE_DIRS = ("scripts", "tests", "tests/support")


def pytest_configure(config: pytest.Config) -> None:
    """Register markers so the suite also runs standalone (strict-markers safe).

    Then take the host suite lock on an xdist controller (``tests/suite_lock.py``
    carries the measurements): a second ``-n`` suite on this host refuses with
    the holder's start time instead of racing the first one into swap.
    """
    from suite_lock import configure_suite_lock

    # The folder says what kind a test is; these two say what it needs and
    # what it costs. Registered here as well as in the root pyproject, so a
    # member that loads this plugin from its own rootdir has them too.
    config.addinivalue_line(
        "markers", "integration: needs a DVC payload or the live stack; the full gate runs it"
    )
    config.addinivalue_line("markers", "slow: costs more than the fast tier allows")
    configure_suite_lock(config)


def pytest_unconfigure(config: pytest.Config) -> None:
    from suite_lock import release_suite_lock

    release_suite_lock(config)


# --- the origin probe --------------------------------------------------------


def owned_names(root: Path) -> set[str]:
    """Top-level module names the tree at ``root`` owns.

    Every member's import roots (``scripts/member_table.py``, as imported in
    this session), plus every module file in the bare-name folders that exist
    under ``root``.
    """
    import member_table

    names = {name for member in member_table.MEMBERS for name in member.import_roots}
    for folder in BARE_MODULE_DIRS:
        if (root / folder).is_dir():
            names |= {path.stem for path in (root / folder).glob("*.py")}
    return names


def _locations(module: ModuleType) -> list[str]:
    """Where a module's bytes live: its file, or every portion of a namespace package."""
    file = getattr(module, "__file__", None)
    if isinstance(file, str):
        return [file]
    return [str(entry) for entry in getattr(module, "__path__", ())]


def foreign_modules(
    modules: Mapping[str, ModuleType | None], *, root: Path, owned: Collection[str]
) -> list[str]:
    """``name (location)`` for each owned module loaded from outside ``root``.

    Locations are resolved before the comparison: a symlink inside the tree
    that points out of it is outside it, because the bytes are.
    """
    home = root.resolve()
    found: list[str] = []
    for name, module in sorted(modules.items()):
        if module is None or name.split(".", 1)[0] not in owned:
            continue
        found += [
            f"{name} ({location})"
            for location in _locations(module)
            if not Path(location).resolve().is_relative_to(home)
        ]
    return found


def _refuse_foreign(root: Path, when: str) -> None:
    foreign = foreign_modules(sys.modules, root=root, owned=owned_names(root))
    if foreign:
        listed = "\n".join(f"    {entry}" for entry in foreign[:20])
        pytest.fail(
            f"{len(foreign)} module(s) this tree owns were loaded from outside the tree under "
            f"test ({root}), seen {when}:\n{listed}\n"
            "A result from this session would vouch for code it did not run.",
            pytrace=False,
        )


@pytest.fixture(scope="session", autouse=True)
def _first_party_origin(request: pytest.FixtureRequest) -> Iterator[None]:
    """Refuse a session that tested another checkout's code.

    The tree under test is the one pytest was started in (its rootdir): the
    live checkout for ``just check``, the throwaway export for a post-commit
    or pre-push stage (``scripts/suite_stages.py``). Checked when the session
    starts, for what the bootstrap already imported, and again when it ends,
    for everything the tests pulled in. Under xdist every worker runs both.
    """
    root = request.config.rootpath
    _refuse_foreign(root, "at session start")
    yield
    _refuse_foreign(root, "at session end")


# --- git isolation -----------------------------------------------------------


@pytest.fixture(scope="session", autouse=True)
def _isolate_callers_git_context() -> Iterator[None]:
    """Keep hook-owned indexes out of fixture repositories, including module fixtures.

    Git path-only commits export a temporary index. Regressions that exercise
    hostile context inject it inside their own tests, after this isolation.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in tuple(os.environ):
            if name.startswith("GIT_"):
                patch.delenv(name)
        yield


# --- determinism -------------------------------------------------------------


@pytest.fixture(autouse=True)
def _deterministic() -> None:
    """Pin the global RNG and thread count for every test.

    Thread count comes from ``tests/xdist_policy.py``: 1 inside an xdist
    worker (``PYTEST_XDIST_WORKER`` set), 2 in a serial session. The old
    hardcoded 2 meant N workers x 2 intra-op threads on an N-CPU runner
    before any subprocess a test spawns (FOR-1618 P4b; the wall-time
    measurement is in that PR's ledger, not here).
    """
    import torch

    from xdist_policy import torch_threads_for

    torch.manual_seed(1234)
    torch.set_num_threads(torch_threads_for(os.environ))


# --- logging -----------------------------------------------------------------


@pytest.fixture(autouse=True)
def _configure_logging(capsys: pytest.CaptureFixture[str]) -> Iterator[None]:
    """Install loguru sinks that follow pytest's capsys stream swaps.

    loguru binds a stream sink to the literal object passed to
    ``logger.add()`` at call time. pytest's ``capsys`` gives each capture
    PHASE (setup, call, teardown) a fresh ``sys.stdout``/``sys.stderr`` and
    closes the previous phase's stream when the phase ends
    (``_pytest/capture.py`` 9.1.1: ``item_capture`` per phase,
    ``CaptureFixture._start`` builds a new ``MultiCapture``,
    ``SysCaptureBase.done`` closes the tmpfile). Sinks bound here, during
    fixture SETUP, would hold the setup phase's stream: closed by the time
    the test body runs, so a body-time ``logger.*`` call produced loguru's
    "Logging error" dump instead of a line, and a ``capsys.readouterr()``
    substring check still passed against the dump's ``Record was: {...}``
    text (see ``entropic_substrate.kernel.runtime.logging``'s module
    docstring).

    RETRACTION (FOR-1649, house rule 4): this docstring used to say capsys
    swaps "a fresh object per test" and that a setup-time rebind therefore
    followed it. Measured false: the swap is per phase, and the object this
    fixture saw at setup was not the one the test body wrote to
    (``tests/repo/test_conftest_sink_binding.py`` pins both facts).

    ``resolve_streams=True`` makes the sinks look ``sys.stdout``/``sys.stderr``
    up on every write, so they follow every phase's swap. Declaring
    ``capsys`` as a parameter still matters: it makes pytest start capsys
    before this body runs, so the setup-phase emissions are captured too.

    ``json_path=None``: the structured JSON sink is exercised directly by
    ``tests/unit/kernel/runtime/test_logging.py``; every other test in this ~300+-test suite
    would otherwise append to ``logs/entropic-substrate.jsonl`` on every
    run for no reason.

    TEARDOWN removes the sinks before yielding control back to pytest. With
    write-time resolution a late emission (e.g. a slow-to-join background
    thread started by a live integration test) no longer hits a closed
    stream, but a sink that a test body bound through a production CLI entry
    point (``configure_logging()`` without ``resolve_streams``) still holds a
    call-phase stream that is closed at the end of that phase; removing the
    sinks here closes that window for the teardown phase: a late emission
    after this point hits zero handlers and is dropped silently.
    """
    from loguru import logger

    from entropic_substrate.kernel.runtime.logging import configure_logging

    configure_logging(json_path=None, resolve_streams=True)
    yield
    logger.remove()
