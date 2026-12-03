"""The pod worker's process entry composes the reader identity once and hands it on.

The old worker module has no identity to give its readers, so run directly it refuses by name
rather than start a worker or exit 0 having done nothing.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

import repo_paths
from entropic_substrate.composition import reader_root
from entropic_substrate.composition.entrypoints import pod_worker
from entropic_substrate.ladder.run import worker_command

_ENTRY = "entropic_substrate.composition.entrypoints.pod_worker"


def _source() -> tuple[Path, ast.Module]:
    path = Path(pod_worker.__file__)
    return path, ast.parse(path.read_text(encoding="utf-8"))


def test_the_entry_has_no_shebang_and_composes_nothing_at_import() -> None:
    path, tree = _source()
    assert not path.read_text(encoding="utf-8").startswith("#!")
    for node in tree.body:
        assert not isinstance(node, ast.Expr) or isinstance(node.value, ast.Constant), (
            "module-level call"
        )
        assert not isinstance(node, (ast.Assign, ast.AnnAssign)) or not isinstance(
            node.value, ast.Call
        ), "a module-level call would compose at import"


def test_main_configures_logging_first() -> None:
    _, tree = _source()
    main = next(
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    body = (
        main.body[1:]
        if isinstance(main.body[0], ast.Expr) and isinstance(main.body[0].value, ast.Constant)
        else main.body
    )
    first = body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
    assert isinstance(first.value.func, ast.Name) and first.value.func.id == "configure_logging"


def test_main_hands_the_composed_identity_to_the_worker_main(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    composed: list[int] = []
    seen: list[tuple[Sequence[str] | None, object]] = []

    def fake_load() -> object:
        composed.append(1)
        return identity

    def fake_main(argv: Sequence[str] | None = None, *, readers: object) -> int:
        seen.append((argv, readers))
        return 37

    monkeypatch.setattr(pod_worker, "load_readers", fake_load)
    monkeypatch.setattr(worker_command, "main", fake_main)
    assert pod_worker.main(["--flag"]) == 37
    assert composed == [1]
    assert seen == [(["--flag"], identity)]


def test_a_composition_failure_stops_the_worker_before_it_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken() -> object:
        raise RuntimeError("manifest row missing")

    def never(*_: object, **__: object) -> int:
        raise AssertionError("the worker started without an identity")

    monkeypatch.setattr(pod_worker, "load_readers", broken)
    monkeypatch.setattr(worker_command, "main", never)
    with pytest.raises(RuntimeError, match="manifest row missing"):
        pod_worker.main([])


def test_running_the_old_worker_module_directly_refuses_by_name() -> None:
    env = {**os.environ, "PYTHONPATH": str(repo_paths.REPO_ROOT / "src")}
    done = subprocess.run(
        [sys.executable, "-m", "entropic_substrate.ladder.run.worker_command", "--help"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=120,
    )
    assert done.returncode == 2
    assert _ENTRY in done.stderr
    assert done.stdout == ""


def test_the_worker_main_requires_the_identity() -> None:
    with pytest.raises(TypeError):
        worker_command.main([])  # type: ignore[call-arg]  # the guard under test
