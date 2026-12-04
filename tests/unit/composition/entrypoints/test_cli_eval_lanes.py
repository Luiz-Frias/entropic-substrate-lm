"""``eval`` composes the reader identity on the ``h`` lane only.

The E-series ``--ckpt`` lane reads no reader-bound artifact, so it must never pay for the
composition. Both arms are pinned by making ``load_readers`` raise: the ``--ckpt`` lane is
unaffected, the ``h`` lane fails on it.
"""

from __future__ import annotations

import argparse

import pytest

from entropic_substrate.composition.entrypoints import cli


class _ComposedOnTheWrongLane(RuntimeError):
    pass


def _raising_load() -> object:
    raise _ComposedOnTheWrongLane("load_readers was called")


def test_the_ckpt_lane_never_composes_the_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[argparse.Namespace] = []

    def fake_eval(args: argparse.Namespace) -> int:
        seen.append(args)
        return 0

    monkeypatch.setattr(cli, "load_readers", _raising_load)
    monkeypatch.setattr(cli, "cmd_eval", fake_eval)
    assert cli.main(["eval", "--ckpt", "ck.pt"]) == 0
    assert [item.command for item in seen] == ["eval"]


def test_the_reader_bound_lane_fails_when_the_identity_cannot_be_composed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reached: list[object] = []

    def fake_handler(args: argparse.Namespace, emit: object, readers: object) -> int:
        reached.append(readers)
        return 0

    monkeypatch.setattr(cli, "load_readers", _raising_load)
    monkeypatch.setattr(cli, "cmd_eval_h", fake_handler)
    with pytest.raises(_ComposedOnTheWrongLane):
        cli.main(["eval", "h", "--run", "a", "b"])
    assert reached == []


def test_the_reader_bound_lane_hands_the_composed_identity_to_the_analysis_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinel = object()
    handed: list[object] = []

    def fake_handler(args: argparse.Namespace, emit: object, readers: object) -> int:
        handed.append(readers)
        return 0

    monkeypatch.setattr(cli, "load_readers", lambda: sentinel)
    monkeypatch.setattr(cli, "cmd_eval_h", fake_handler)
    assert cli.main(["eval", "h", "--run", "a", "b"]) == 0
    assert handed == [sentinel]
