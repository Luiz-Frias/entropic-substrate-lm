"""Control tests for tools/regime_rows.py (conductor tooling).

The two ids written into artifacts hash a measured regime: (python, torch) for a checkpoint
and (python, pysbd) for a source capture; the manifest digest hashes none. A phase that must
know a value for a regime it cannot run locally (CI's Linux regime) computes it with this tool
from measured input strings. The tool is trustworthy only if, fed the LOCAL regime strings, it
reproduces the live identity exactly; that control is what these tests pin. They never compare
against the pinned digest: that is the door test's one job.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

import repo_paths

sys.path.insert(0, str(repo_paths.REPO_ROOT / "tools"))

import regime_rows

from entropic_substrate.composition import reader_root
from entropic_substrate.kernel.identity import reader_manifest as rm


def _local() -> reader_root.Regime:
    return reader_root.measure_regime()


def test_the_tool_reproduces_the_live_identity_under_the_local_regime() -> None:
    regime = _local()
    live = reader_root.load_readers()
    assert regime_rows.identity_for(regime.python, regime.torch, regime.pysbd) == live


def test_a_different_torch_string_moves_only_the_checkpoint_id() -> None:
    regime = _local()
    local = regime_rows.identity_for(regime.python, regime.torch, regime.pysbd)
    other = regime_rows.identity_for(regime.python, regime.torch + "+other", regime.pysbd)
    assert other.checkpoint_id != local.checkpoint_id
    assert other.source_id == local.source_id
    assert other.manifest_digest == local.manifest_digest


def test_a_different_pysbd_string_moves_only_the_source_id() -> None:
    regime = _local()
    local = regime_rows.identity_for(regime.python, regime.torch, regime.pysbd)
    other = regime_rows.identity_for(regime.python, regime.torch, regime.pysbd + "+other")
    assert other.source_id != local.source_id
    assert other.checkpoint_id == local.checkpoint_id
    assert other.manifest_digest == local.manifest_digest


def test_cli_prints_the_manifest_digest_and_both_ids_for_the_given_regime(
    capsys: pytest.CaptureFixture[str],
) -> None:
    regime = _local()
    live = reader_root.load_readers()
    assert (
        regime_rows.main(
            ["--python", regime.python, "--torch", regime.torch, "--pysbd", regime.pysbd]
        )
        == 0
    )
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in lines] == [
        rm.MANIFEST_FAMILY,
        rm.CHECKPOINT_FAMILY,
        rm.SOURCE_FAMILY,
    ]
    assert lines[0].endswith(live.manifest_digest)
    assert lines[1].endswith(live.checkpoint_id)
    assert lines[2].endswith(live.source_id)


def test_the_tool_has_no_string_import_and_no_pre_reset_label() -> None:
    text = (repo_paths.REPO_ROOT / "tools" / "regime_rows.py").read_text(encoding="utf-8")
    assert "h-checkpoint-reader" not in text and "h-source-reader" not in text
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            assert name not in {"import_module", "__import__"}
    assert "_READER_MODULES" not in text


def test_the_tool_keeps_its_shebang_and_executable_bit() -> None:
    path = Path(regime_rows.__file__)
    assert path.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3")
    assert path.stat().st_mode & 0o111
