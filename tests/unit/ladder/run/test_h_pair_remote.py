"""FOR-1694 (h1-l4c): carry a pair through the remote path, on the L4b pair fixture.

The scientific pair (a ``pilot`` launch under one sealed authority) cannot EXECUTE on a CPU, so
the launch half runs over a pilot pair built from the same two profiles and is proven at the
construction, parse and digest layers; the host half (collection, resume, wave monitor, stop
verb, K3, the host verifier) runs over the real ``local_tiny`` pair the L4b worker executes on
CPU, read through a fake object store whose every publish and read is counted at the port.
"""

import hashlib
import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.unit.ladder.run.test_h_codec_handoff import Pair, make_pair
from tests.unit.ladder.run.test_h_pair_request import (
    BLOCK,
    LIMITS,
    PROBE,
    pair_world,
    run_command,
)
from tests.unit.ladder.run.test_h_probe_launch import PILOT_CEILING, launch
from tests.unit.ladder.run.test_run_authority import authority as sealed_authority
from tests.unit.ladder.run.transport.test_d1_trainer_object_transport import _ObjectStore

import repo_paths
from entropic_substrate.core.sentence.profile import (
    DEVELOPMENT_DIAGNOSTIC_SAMPLES,
    DEVELOPMENT_GENERATION_CONTINUATIONS,
    DEVELOPMENT_IMPORTANCE_SAMPLES,
    HProfile,
)
from entropic_substrate.kernel.lifecycle import ArtifactIdentity, ContentHash
from entropic_substrate.ladder.run.h_probe_collection import collect_probe_terminal
from entropic_substrate.ladder.run.h_probe_launch import (
    LAUNCH_SCHEMA_V3,
    LAUNCH_SCHEMA_V4,
    LAUNCH_SCHEMA_V5,
    H0ProbeLaunch,
    parse_probe_launch,
)
from entropic_substrate.ladder.run.worker_request import (
    BlockBinding,
    PairCell,
    PairProbeRequest,
    pair_identity,
)
from reader_helpers import live_readers

MAX_BYTES = 10_000_000


@pytest.fixture
def pair(tmp_path: Path) -> Pair:
    return make_pair(tmp_path)


def pilot_cell(profile: HProfile) -> HProfile:
    """The cell as a ``pilot`` profile: cuda/bf16 and the development sample counts."""
    return replace(
        profile,
        name=profile.name.removesuffix("-tiny") + "-pilot",  # a smoke name ends in -tiny
        run_class="pilot",
        device="cuda",
        precision="bf16",
        schedule=replace(
            profile.schedule,
            importance_samples=DEVELOPMENT_IMPORTANCE_SAMPLES,
            diagnostic_samples=DEVELOPMENT_DIAGNOSTIC_SAMPLES,
            generation_continuations=DEVELOPMENT_GENERATION_CONTINUATIONS,
        ),
    )


def pilot_pair_request(pair: Pair, **authority_changes: object) -> PairProbeRequest:
    """A valid H1 pilot PAIR request under one sealed authority (constructed, never executed)."""
    donor, recipient = pilot_cell(pair.donor), pilot_cell(pair.recipient)
    source = ArtifactIdentity(
        "source/prepared-corpus.json", ContentHash("sha256", donor.source_digest)
    )
    bundle = ArtifactIdentity("code.bundle", ContentHash("sha256", "b" * 64))
    return PairProbeRequest(
        cells=(PairCell(donor, None, None), PairCell(recipient, None, None)),
        inputs=(source, bundle),
        nonce="1" * 64,
        limits=LIMITS,
        probe=PROBE,
        code_commit="c" * 40,
        code_bundle=bundle,
        image="ghcr.io/luiz-frias/entropic-substrate-lm@sha256:" + "d" * 64,
        binding=BlockBinding(
            BLOCK, pair_identity(donor, recipient), donor.source_digest, donor.seed
        ),
        authority=sealed_authority(**authority_changes),
    )


def pilot_pair_launch(base: Path, **authority_changes: object) -> H0ProbeLaunch:
    """A v5 launch of a pilot pair; ``base`` must be an empty directory the fixture may fill."""
    fixture = base / "pilot-pair"
    fixture.mkdir(parents=True)
    return replace(
        launch(),
        request=pilot_pair_request(make_pair(fixture), **authority_changes),
        cost_guard="host_watchdog_budgeted",
        hourly_price_ceiling=PILOT_CEILING,
    )


# ------------------------------------------------------------------------------ the tracer
def test_a_v5_launch_seals_the_ceiling_and_the_host_collects_both_cells_of_a_pair(
    tmp_path: Path, pair: Pair
) -> None:
    # ---- the launch half: a v5 launch of a pair round-trips and its digest binds everything
    scientific = replace(
        launch(),
        request=pilot_pair_request(pair),
        cost_guard="host_watchdog_budgeted",
        hourly_price_ceiling=PILOT_CEILING,
    )
    request = scientific.request
    assert isinstance(request, PairProbeRequest)
    assert parse_probe_launch(scientific.payload, max_bytes=1_000_000) == scientific
    manifest = scientific.manifest
    assert manifest["schema"] == LAUNCH_SCHEMA_V5
    assert manifest["hourly_price_ceiling"] == PILOT_CEILING and manifest["hours_cap"] == 6.0
    assert manifest["pair"] is True
    assert manifest["cells"] == [request.donor.identity, request.recipient.identity]
    assert replace(scientific, hourly_price_ceiling=30.0).digest != scientific.digest
    assert scientific.pod_name == f"h1-pilot-{scientific.digest[:24]}"
    assert scientific.hourly_ceiling(None) == PILOT_CEILING
    with pytest.raises(ValueError, match="differs from the launch's sealed hourly price"):
        scientific.hourly_ceiling(PILOT_CEILING + 1)
    for schema in (LAUNCH_SCHEMA_V3, LAUNCH_SCHEMA_V4):
        with pytest.raises(ValueError, match="a pair launch requires h-probe-launch-v5"):
            replace(scientific, manifest_schema=schema, hourly_price_ceiling=None)

    # ---- the host half: the L4b worker ran both cells; the host collects ONE v2 collection
    world, objects, marker = pair_world(tmp_path, pair)
    status, error, _workspace, _observability = run_command(tmp_path, objects, marker)
    assert status == 0, error
    destination = tmp_path / "collected"
    destination.mkdir()
    report = collect_probe_terminal(
        objects, world, destination, expected_pod_id=None, max_marker_bytes=MAX_BYTES
    )
    assert report is not None
    assert report["schema"] == "h-probe-terminal-collection-v2"
    assert report["terminal_name"] == "complete"
    assert report["verdict"] == {"verdict": "complete", "reason": None, "cell": None}
    assert report["workload_verified"] is True and report["pair_id"] == world.binding.pair_id
    cells = report["cells"]
    assert [entry["cell"] for entry in cells] == ["donor", "recipient"]
    for entry, profile in zip(cells, (world.donor, world.recipient), strict=True):
        assert entry["run_identity"] == profile.identity
        assert entry["outcome"] == "complete" and entry["successful_optimizer_steps"] == 6
        assert entry["receipt"]["path"].startswith(f"run/{entry['cell']}/")
        assert (destination / entry["capture_root"]).is_dir()
        assert (destination / entry["verification_root"]).is_dir()
    assert json.loads((destination / "collection.json").read_text()) == report


# ------------------------------------------------------------------ the pair collection (v2)
def collect(
    tmp_path: Path, objects: Any, request: PairProbeRequest, name: str = "collected"
) -> dict[str, Any] | None:
    destination = tmp_path / name
    destination.mkdir()
    return collect_probe_terminal(  # type: ignore[return-value]
        objects, request, destination, expected_pod_id=None, max_marker_bytes=MAX_BYTES
    )


def test_a_pair_with_no_terminal_collects_as_none_and_touches_nothing(
    tmp_path: Path, pair: Pair
) -> None:
    request, objects, _marker = pair_world(tmp_path, pair)
    assert collect(tmp_path, objects, request) is None
    assert not list((tmp_path / "collected").iterdir())


def test_an_excluded_pair_is_not_a_verified_workload_even_though_completion_verifies_its_bytes(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The verdict, never the status: completion v2 reports ``probe_completion_verified`` for an
    excluded pair too (it proves the bytes), so a collection that keyed on that status would call
    a scientific exclusion a verified workload and the controller would stop it as
    ``capture_verified``."""
    from tests.unit.ladder.run.test_h_pair_request import Fault

    from entropic_substrate.core.sentence.numerics import UndefinedDirection

    request, objects, marker = pair_world(tmp_path, pair)
    Fault(monkeypatch, "prediction", 1, UndefinedDirection(2))  # the donor diverges after warm-up
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    report = collect(tmp_path, objects, request)
    assert report is not None
    assert report["terminal_name"] == "excluded"
    assert report["reported_outcome"] == "pair_excluded"
    assert report["completion"]["status"] == "probe_completion_verified"  # the trap
    assert report["workload_verified"] is False
    assert report["capture_status"] == "pair_exclusion_bytes_verified"
    assert report["verdict"] == {
        "verdict": "excluded",
        "reason": "nonfinite_endpoint",
        "cell": "donor",
    }
    donor, recipient = report["cells"]
    assert (donor["outcome"], recipient["outcome"]) == ("scientific_gap", "complete")
    assert donor["capture_root"] is None and recipient["capture_root"] == "capture/recipient"
    assert donor["receipt"]["path"].startswith("run/donor/")  # a cell's receipt, its own root


def test_result_v2_is_read_under_the_failure_terminal_and_keyed_on_its_verdict(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DH-47: a training-phase execution stop leaves result v2 beside the v1 failure record in the
    FAILURE snapshot; the host reads it there and records the verdict, never a status."""
    from tests.unit.ladder.run.test_h_pair_request import Fault

    request, objects, marker = pair_world(tmp_path, pair)
    Fault(monkeypatch, "warmup", 1, RuntimeError("injected reader refusal"))
    status, _, _, _ = run_command(tmp_path, objects, marker)
    assert status == 2
    report = collect(tmp_path, objects, request)
    assert report is not None
    assert report["terminal_name"] == "failure"
    assert report["reported_outcome"] == "execution_defect" and report["workload_verified"] is False
    assert report["capture_status"] == "failure_bytes_verified"
    assert report["verdict"] == {"verdict": "excluded", "reason": "reader_refusal", "cell": "donor"}
    assert [c["outcome"] for c in report["cells"]] == ["execution_defect", "not_run"]
    assert report["cells"][1]["receipt"] is None and report["cells"][1]["capture_root"] is None


def test_a_post_training_failure_keeps_the_v1_path_and_names_no_verdict(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DH-45: a post-training failure of a cell stops the pair through the v1 failure record, with
    no result v2 and no exclusion member; the host records evidence it has, never a cell outcome."""
    from entropic_substrate.core.sentence.numerics import UndefinedDirection
    from entropic_substrate.ladder.run import worker_execution

    request, objects, marker = pair_world(tmp_path, pair)
    real = worker_execution.run_probe_generation
    calls: list[str] = []

    def generation(*args: Any, **kwargs: Any) -> Any:
        calls.append("generation")
        if len(calls) == 2:
            raise UndefinedDirection(3)
        return real(*args, **kwargs)

    monkeypatch.setattr(worker_execution, "run_probe_generation", generation)
    status, _, _, _ = run_command(tmp_path, objects, marker)
    assert status == 2
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == "failure"
    assert report["reported_outcome"] == "scientific_gap"
    assert report["capture_status"] == "failure_bytes_verified"
    assert report["verdict"] is None and report["workload_verified"] is False
    assert [c["outcome"] for c in report["cells"]] == ["unreported", "unreported"]
    assert report["cells"][0]["capture_root"] == "capture/donor"  # the donor's evidence is there


def final_snapshot_world(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch, *, excluded: bool
) -> tuple[PairProbeRequest, Any]:
    """A pair whose worker wrote ``worker/result.json`` and then failed at ``final_snapshot``.

    ``object_worker`` writes the result v2 BEFORE it sets ``stage = "final_snapshot"`` and ships
    ``worker/`` in its failure snapshot, so this is the producer's own shape (measured by running
    it, 2026-11-02: the failure snapshot names ``worker/result.json``).
    """
    from tests.unit.ladder.run.test_h_pair_request import Fault

    from entropic_substrate.core.sentence.numerics import UndefinedDirection
    from entropic_substrate.ladder.run import object_worker

    request, objects, marker = pair_world(tmp_path, pair)
    real = object_worker.publish_worker_snapshot
    terminal = "excluded" if excluded else "complete"

    def publish(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("name") == terminal:
            raise OSError("injected final snapshot delivery failure")
        return real(*args, **kwargs)

    with monkeypatch.context() as patch:
        if excluded:
            Fault(patch, "prediction", 1, UndefinedDirection(2))
        patch.setattr(object_worker, "publish_worker_snapshot", publish)
        status, _, _, _ = run_command(tmp_path, objects, marker)
    assert status == 2
    return request, objects


@pytest.mark.parametrize("excluded", [False, True], ids=["complete_verdict", "excluded_verdict"])
def test_a_failure_at_final_snapshot_is_collected_as_evidence_with_its_result_v2(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch, excluded: bool
) -> None:
    """The producer writes result v2 and THEN fails delivering its final snapshot: the failure
    snapshot carries a non-DH-47 result, which the host records (keyed on its verdict) instead of
    raising, exactly as the single-profile path accepts any failure terminal with a valid record."""
    request, objects = final_snapshot_world(tmp_path, pair, monkeypatch, excluded=excluded)
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == "failure"
    assert report["reported_outcome"] == "execution_defect" and report["workload_verified"] is False
    assert report["capture_status"] == "failure_bytes_verified"
    verdict = report["verdict"]
    assert verdict["verdict"] == ("excluded" if excluded else "complete")
    assert [c["outcome"] for c in report["cells"]] == (
        ["scientific_gap", "complete"] if excluded else ["complete", "complete"]
    )


@pytest.mark.slow
def test_a_final_snapshot_failure_with_a_complete_verdict_is_a_resumable_source_an_exclusion_is_not(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    from entropic_substrate.ladder.run.h_probe_resume import build_pair_resume_request

    request, objects = final_snapshot_world(tmp_path, pair, monkeypatch, excluded=False)
    report = collect(tmp_path, objects, request, "c-complete")
    assert report is not None
    resumed = build_pair_resume_request(
        request, tmp_path / "c-complete", nonce="2" * 64, collection=report
    )
    assert resumed.nonce == "2" * 64 and resumed.run_identity == request.run_identity

    excluded_world = tmp_path / "excluded"
    excluded_world.mkdir()
    ex_request, ex_objects = final_snapshot_world(
        excluded_world, make_pair(excluded_world), monkeypatch, excluded=True
    )
    ex_report = collect(excluded_world, ex_objects, ex_request, "c-excluded")
    assert ex_report is not None
    with pytest.raises(ValueError, match="A recorded exclusion is never overwritten"):
        build_pair_resume_request(
            ex_request, excluded_world / "c-excluded", nonce="2" * 64, collection=ex_report
        )


def test_a_non_execution_stop_result_in_a_failure_snapshot_needs_the_final_snapshot_stage(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a worker that reached ``final_snapshot`` wrote a complete, paused, stopped or
    exclusion result, so the same bytes under any other failure stage are refused by name."""
    from entropic_substrate.ladder.run import h_probe_collection

    request, objects = final_snapshot_world(tmp_path, pair, monkeypatch, excluded=False)
    real = h_probe_collection._verify_failure_record

    def other_stage(*args: Any, **kwargs: Any) -> dict[str, object]:
        return {**real(*args, **kwargs), "stage": "execution"}

    monkeypatch.setattr(h_probe_collection, "_verify_failure_record", other_stage)
    with pytest.raises(ValueError, match="failure result differs from an execution stop"):
        collect(tmp_path, objects, request)


def test_a_pair_that_died_before_its_first_cell_collects_as_pair_not_started(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    from entropic_substrate.ladder.run import worker_execution

    request, objects, marker = pair_world(tmp_path, pair)

    def refused(*_: Any, **__: Any) -> Any:
        raise RuntimeError("runtime admission refused before any cell began")

    monkeypatch.setattr(worker_execution, "_runtime", refused)
    status, _, _, observability = run_command(tmp_path, objects, marker)
    assert status == 2 and not observability.exists()  # no sink, no MLflow run, no worker.end
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == "failure"
    assert report["capture_status"] == "pair_not_started"
    assert report["workload_verified"] is False and report["verdict"] is None
    assert all(c["outcome"] == "unreported" and c["capture_root"] is None for c in report["cells"])
    assert (tmp_path / "collected" / "worker" / "failure.json").is_file()


def test_pair_not_started_needs_positive_evidence_a_failed_delivery_is_a_missing_snapshot(
    tmp_path: Path, pair: Pair
) -> None:
    request, _objects, _marker = pair_world(tmp_path, pair)
    failed = {
        "schema": "h-worker-event-v1",
        "request_sha256": request.digest,
        "run_identity": request.run_identity,
        "scientific_authority": "none",
        "at": "2026-11-02T12:00:00+00:00",
        "status": "execution_defect",
        "stage": "execution",
        "error_type": "RuntimeError",
        "error_code": "fixture",
        "evidence_delivery": "failed",
        "snapshot": None,
        "delivery_error_type": "OSError",
    }
    store = _ObjectStore()
    store.values[f"{request.prefix}/failure.json"] = json.dumps(
        failed, sort_keys=True, separators=(",", ":")
    ).encode()
    report = collect(tmp_path, store, request)
    assert report is not None
    assert report["capture_status"] == "missing_failure_snapshot"  # NOT pair_not_started


@pytest.mark.parametrize("terminal", ["paused", "stopped"])
def test_a_paused_or_stopped_pair_hands_back_each_cells_resume_receipt(
    tmp_path: Path, pair: Pair, terminal: str
) -> None:
    from tests.unit.ladder.run.test_h_pair_request import marker_store, pair_request

    from entropic_substrate.ladder.run.object_worker import encode_stop_marker
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    if terminal == "paused":
        request = pair_request(
            pair,
            cells=(
                PairCell(pair.donor, None, None),
                PairCell(pair.recipient, None, ("prediction", 2)),
            ),
        )
        objects: Any = _ObjectStore()
    else:
        request = pair_request(pair)
        objects = marker_store(request, encode_stop_marker(request, ("prediction", 2, "recipient")))
    marker = publish_probe_request(objects, request, tmp_path)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == terminal
    assert (
        report["capture_status"] == f"{'pause' if terminal == 'paused' else 'stop'}_bytes_verified"
    )
    assert report["workload_verified"] is False and report["verdict"]["verdict"] == "none"
    donor, recipient = report["cells"]
    assert donor["outcome"] == "complete"
    assert recipient["outcome"] == ("paused" if terminal == "paused" else "stopped_by_operator")
    assert recipient["successful_optimizer_steps"] == 4
    assert recipient["receipt"]["path"].startswith("run/recipient/")
    assert (tmp_path / "collected" / recipient["receipt"]["path"]).is_file()


@pytest.mark.parametrize("terminal", ["paused", "stopped", "failure_with_result"])
def test_a_pair_result_is_bound_to_the_pod_it_names_on_every_terminal_that_cites_one(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch, terminal: str
) -> None:
    """``_pair_result`` holds the ONLY pod and runtime binding of a paused, a stopped and a
    failure-snapshot result v2 (complete and excluded get a second one in the completion reader):
    a local run's runtime claims no provider allocation, so collecting it for a named pod is
    refused, and with no pod named (the control) the same bytes collect."""
    from tests.unit.ladder.run.test_h_pair_request import marker_store, pair_request

    from entropic_substrate.ladder.run.object_worker import encode_stop_marker
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    expected = {"paused": "paused", "stopped": "stopped", "failure_with_result": "failure"}
    if terminal == "failure_with_result":
        request, objects = final_snapshot_world(tmp_path, pair, monkeypatch, excluded=False)
    else:
        if terminal == "paused":
            request = pair_request(
                pair,
                cells=(
                    PairCell(pair.donor, None, None),
                    PairCell(pair.recipient, None, ("prediction", 2)),
                ),
            )
            objects = _ObjectStore()
        else:
            request = pair_request(pair)
            objects = marker_store(
                request, encode_stop_marker(request, ("prediction", 2, "recipient"))
            )
        marker = publish_probe_request(objects, request, tmp_path)
        status, error, _, _ = run_command(tmp_path, objects, marker)
        assert status == 0, error
    control = collect(tmp_path, objects, request, "c-control")
    assert control is not None and control["terminal_name"] == expected[terminal]
    named = tmp_path / "c-named"
    named.mkdir()
    with pytest.raises(ValueError, match="local completion cannot claim a provider allocation"):
        collect_probe_terminal(
            objects, request, named, expected_pod_id="pod-roundc", max_marker_bytes=MAX_BYTES
        )


def paused_recipient_world(tmp_path: Path, pair: Pair) -> tuple[PairProbeRequest, Path, Any]:
    """A pair whose recipient pauses at prediction step 2 (reported step 4), collected."""
    from tests.unit.ladder.run.test_h_pair_request import pair_request

    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    request = pair_request(
        pair,
        cells=(PairCell(pair.donor, None, None), PairCell(pair.recipient, None, ("prediction", 2))),
    )
    objects: Any = _ObjectStore()
    marker = publish_probe_request(objects, request, tmp_path)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == "paused"
    return request, tmp_path / "collected", report


def forged_recipient_result(
    root: Path,
    report: dict[str, Any],
    mutate: Any,
    *,
    receipt_steps: int | None = None,
    entry_steps: int | None = None,
) -> tuple[Path, dict[str, object]]:
    """A copy of ``root`` whose recipient receipt is ``mutate(row)`` (re-hashed), and the paused
    result that cites it. ``receipt_steps`` and ``entry_steps`` override the receipt's and the
    result entry's own step count; unset, both keep the honest value."""
    import hashlib
    import shutil
    from uuid import uuid4

    donor, recipient = report["cells"]
    forged = root.parent / f"forged-{uuid4().hex}"
    shutil.copytree(root, forged)
    receipt_path = recipient["receipt"]["path"]
    row = mutate(json.loads((forged / receipt_path).read_text()))
    if receipt_steps is not None:
        row["successful_optimizer_steps"] = receipt_steps
    payload = json.dumps(row, sort_keys=True, separators=(",", ":")).encode()
    (forged / receipt_path).write_bytes(payload)
    training = {"path": receipt_path, "sha256": hashlib.sha256(payload).hexdigest()}
    steps = recipient["successful_optimizer_steps"] if entry_steps is None else entry_steps
    result = {
        "cells": [
            {
                "outcome": donor["outcome"],
                "successful_optimizer_steps": donor["successful_optimizer_steps"],
                "training": donor["receipt"],
            },
            {"outcome": "paused", "successful_optimizer_steps": steps, "training": training},
        ]
    }
    return forged, result


def test_a_paused_cells_receipt_is_checked_against_its_own_cell_pair_block_and_endpoint(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.run import h_probe_collection

    request, root, report = paused_recipient_world(tmp_path, pair)
    donor_token = request.cells[0].token
    _, control = forged_recipient_result(root, report, lambda row: row)
    h_probe_collection._verify_cell_receipts(root, request, control, "paused")  # control

    def refused(mutate: Any, **steps: int) -> None:
        forged_root, result = forged_recipient_result(root, report, mutate, **steps)
        with pytest.raises(ValueError):
            h_probe_collection._verify_cell_receipts(forged_root, request, result, "paused")

    refused(lambda row: {**row, "run_identity": request.cells[0].profile.identity})
    refused(lambda row: {**row, "cell": donor_token})
    refused(lambda row: {**row, "pair": "f" * 64})
    refused(lambda row: {**row, "block": "f" * 64})
    refused(lambda row: {**row, "status": "complete"})
    refused(lambda row: row, receipt_steps=5, entry_steps=4)  # receipt step differs from entry
    refused(lambda row: {**row, "schema": "h-probe-training-progress-v9"})  # schema v2 gate
    refused(lambda row: row, receipt_steps=5, entry_steps=5)  # endpoint: pause at 2 + warm-up 2


def test_two_terminal_claims_for_one_pair_are_refused_not_collected_under_the_first_name(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A store that presents the same terminal under two names is a conflict, never a collection
    under whichever name comes first in the terminal order. Control: the unmodified store collects."""
    from tests.unit.ladder.run.test_h_pair_request import pair_request

    from entropic_substrate.ladder.run import h_probe_collection
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    request = pair_request(
        pair,
        cells=(PairCell(pair.donor, None, None), PairCell(pair.recipient, None, ("prediction", 2))),
    )
    objects: Any = _ObjectStore()
    marker = publish_probe_request(objects, request, tmp_path)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    assert collect(tmp_path, objects, request, "control") is not None  # control
    real = h_probe_collection.read_probe_event
    duplicated = {"paused", "stopped"}

    def two_names(store: Any, req: Any, name: str, **options: Any) -> Any:
        return (
            real(store, req, "paused", **options)
            if name in duplicated
            else real(store, req, name, **options)
        )

    monkeypatch.setattr(h_probe_collection, "read_probe_event", two_names)
    with pytest.raises(ValueError, match="conflicting terminal claims"):
        collect(tmp_path, objects, request, "conflict")


def test_a_pause_collection_consults_each_cells_receipt_at_the_paused_outcome(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    from entropic_substrate.ladder.run import h_probe_collection

    calls: list[str] = []
    real = h_probe_collection._verify_cell_receipts

    def spy(root: Path, request: Any, result: Any, outcome: str) -> None:
        calls.append(outcome)
        real(root, request, result, outcome)

    monkeypatch.setattr(h_probe_collection, "_verify_cell_receipts", spy)
    _, _, report = paused_recipient_world(tmp_path, pair)
    assert calls == ["paused"]
    assert report["capture_status"] == "pause_bytes_verified"


@pytest.mark.parametrize("terminal", ["paused", "stopped"])
def test_a_paused_or_stopped_terminal_whose_cited_result_names_the_other_status_is_refused(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch, terminal: str
) -> None:
    """The terminal event and the result it cites must agree on the pair's status. This check is
    the ONLY layer for the lie: a paused terminal citing a ``stopped_by_operator`` result would
    otherwise reach ``_verify_cell_receipts(.., "paused")``, find no paused cell and verify
    nothing, collecting as ``pause_bytes_verified``. Control: the honest world collects."""
    from tests.unit.ladder.run.test_h_pair_request import marker_store, pair_request

    from entropic_substrate.ladder.run import h_probe_collection
    from entropic_substrate.ladder.run.object_worker import encode_stop_marker
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    if terminal == "paused":
        request = pair_request(
            pair,
            cells=(
                PairCell(pair.donor, None, None),
                PairCell(pair.recipient, None, ("prediction", 2)),
            ),
        )
        objects: Any = _ObjectStore()
        lie = "stopped_by_operator"
    else:
        request = pair_request(pair)
        objects = marker_store(request, encode_stop_marker(request, ("prediction", 2, "recipient")))
        lie = "paused"
    marker = publish_probe_request(objects, request, tmp_path)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    control = collect(tmp_path, objects, request, "control")
    assert control is not None and control["terminal_name"] == terminal
    real = h_probe_collection._pair_result

    def other_status(*args: Any, **kwargs: Any) -> dict[str, object]:
        return {**real(*args, **kwargs), "status": lie}

    monkeypatch.setattr(h_probe_collection, "_pair_result", other_status)
    with pytest.raises(ValueError, match=f"{terminal} result differs from its terminal event"):
        collect(tmp_path, objects, request, "lie")


@pytest.mark.slow
def test_a_fresh_donor_run_root_must_not_pre_exist_in_the_workspace(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A request with no donor resume starts the donor in a NEW ``run/donor``. The worker
    command refuses a non-empty workspace at the door, so this guard is the second layer: a
    directory that appears between that check and the donor's start (injected here after runtime
    admission) is refused, never adopted. Only a resuming donor, whose root is materialized from
    its inputs, may find its root there. Control: the same request in its own store runs."""
    from io import StringIO

    from tests.unit.ladder.run.test_h_pair_request import pair_request

    from entropic_substrate.ladder.run import worker_execution
    from entropic_substrate.ladder.run.worker_command import run_worker_command
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    request = pair_request(pair)
    control_objects: Any = _ObjectStore()
    control_marker = publish_probe_request(control_objects, request, tmp_path)
    status, error, _, _ = run_command(tmp_path, control_objects, control_marker, "control-worker")
    assert status == 0, error  # control, in its own store
    objects: Any = _ObjectStore()
    marker = publish_probe_request(objects, request, tmp_path)
    workspace = tmp_path / "raced-worker"
    workspace.mkdir()
    real = worker_execution._runtime  # pyright: ignore[reportPrivateUsage]

    def runtime_then_a_stray_donor_root(req: Any, root: Path, repo_root: Path | None) -> Any:
        admitted = real(req, root, repo_root)
        (root / "run" / "donor").mkdir(parents=True)
        return admitted

    monkeypatch.setattr(worker_execution, "_runtime", runtime_then_a_stray_donor_root)
    output, errors = StringIO(), StringIO()
    status = run_worker_command(
        [
            "run",
            "--repo-root",
            str(tmp_path),
            "--max-object-bytes",
            "10000000",
            "--max-objects",
            "500",
            "--workspace-root",
            str(workspace),
            "--request-key",
            marker.key,
            "--request-sha256",
            marker.sha256,
            "--request-size",
            str(marker.size_bytes),
            "--local-tiny",
        ],
        environ={},
        objects=objects,
        stdout=output,
        stderr=errors,
        readers=live_readers(),
    )
    assert status != 0, "a pre-existing run/donor was adopted"
    report = collect(tmp_path, objects, request, "raced")
    assert report is not None and report["terminal_name"] == "failure"


@pytest.mark.slow
@pytest.mark.parametrize("missing_cell", ["donor", "recipient"])
def test_a_collection_of_one_cell_missing_is_refused_not_collected(
    tmp_path: Path, pair: Pair, missing_cell: str
) -> None:
    """A completion that omits one cell's capture is not a complete pair: the host re-verifies each
    cell against its own capture and verification roots. Both cells are forged: the recipient
    is the one a production-side flip must not be allowed to leave unverified."""
    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    snapshot_key = f"{request.prefix}/snapshots/complete.json"
    manifest = json.loads(objects.values[snapshot_key])
    manifest["files"] = [
        f for f in manifest["files"] if not f["path"].startswith(f"capture/{missing_cell}/")
    ]
    manifest["artifact_count"] = len(manifest["files"])
    manifest["artifact_bytes"] = sum(f["size_bytes"] for f in manifest["files"])
    forged = json.dumps(manifest, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    objects.values[snapshot_key] = forged
    event_key = f"{request.prefix}/complete.json"
    event = json.loads(objects.values[event_key])
    event["snapshot"] = {
        "key": snapshot_key,
        "size_bytes": len(forged),
        "sha256": __import__("hashlib").sha256(forged).hexdigest(),
    }
    objects.values[event_key] = json.dumps(
        event, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()
    with pytest.raises(ValueError, match="could not be opened beneath its root"):
        collect(tmp_path, objects, request)
    # a refused collection still preserves the terminal event it refused, byte for byte, and
    # writes no collection.json (the evidence of the refusal, not a verified record)
    kept = tmp_path / "collected"
    assert (kept / "terminal.json").read_bytes() == objects.values[event_key]
    assert not (kept / "collection.json").exists()


def test_a_pair_collection_presented_as_v1_is_refused_by_name_with_the_minimum_version(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.run.h_probe_collection import admit_pair_collection

    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    report = collect(tmp_path, objects, request)
    assert report is not None
    assert admit_pair_collection(report, request) == report
    with pytest.raises(ValueError) as raised:
        admit_pair_collection({**report, "schema": "h-probe-terminal-collection-v1"}, request)
    assert "h-probe-terminal-collection-v1" in str(raised.value)
    assert "minimum supported version is h-probe-terminal-collection-v2" in str(raised.value)
    for tamper in (
        {"request_sha256": "0" * 64},
        {"pair_id": "0" * 64},
        {"cells": list(reversed(report["cells"]))},
        {"cells": report["cells"][:1]},
        {"schema": "h-probe-terminal-collection-v3"},
    ):
        with pytest.raises(ValueError, match="not a pair terminal collection of this request"):
            admit_pair_collection({**report, **tamper}, request)
    with pytest.raises(ValueError, match="must be an object"):
        admit_pair_collection([report], request)


PAIR_REPORT_KEYS = {
    "schema",
    "scientific_authority",
    "request_sha256",
    "pair_id",
    "terminal",
    "terminal_name",
    "reported_outcome",
    "workload_verified",
    "reported_optimizer_steps",
    "native_validation",
    "verdict",
    "cells",
    "capture_status",
    "terminal_artifact",
}
PAIR_CELL_KEYS = {
    "cell",
    "run_identity",
    "outcome",
    "successful_optimizer_steps",
    "receipt",
    "result",
    "capture_root",
    "verification_root",
}


@pytest.mark.slow
def test_a_pair_collection_v2_has_exactly_its_key_set_and_each_cell_entry_its_own(
    tmp_path: Path, pair: Pair
) -> None:
    """v1's exact key set is pinned beside this one: an extra key, or a missing
    ``terminal_artifact`` (the preserved terminal event's digest), is a change of the record."""
    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    report = collect(tmp_path, objects, request)
    assert report is not None and report["terminal_name"] == "complete"
    assert set(report) == PAIR_REPORT_KEYS | {"completion"}  # a complete pair carries its receipt
    assert all(set(entry) == PAIR_CELL_KEYS for entry in report["cells"])
    artifact = report["terminal_artifact"]
    assert artifact["path"] == "terminal.json"
    assert (
        hashlib.sha256((tmp_path / "collected" / "terminal.json").read_bytes()).hexdigest()
        == (artifact["sha256"])
    )
    # a snapshot-bearing terminal carries its snapshot identity instead of a completion
    paused_world = tmp_path / "paused"
    paused_world.mkdir()
    _, _root, paused = paused_recipient_world(paused_world, make_pair(paused_world))
    assert set(paused) == PAIR_REPORT_KEYS | {"snapshot"}
    assert all(set(entry) == PAIR_CELL_KEYS for entry in paused["cells"])


def test_a_single_profile_collection_stays_v1_with_exactly_its_key_set(tmp_path: Path) -> None:
    from tests.unit.ladder.run.test_sentence_worker_execution import prepared

    from entropic_substrate.ladder.run import object_worker
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    request, inputs = prepared(tmp_path)
    objects = _ObjectStore()
    marker = publish_probe_request(objects, request, inputs)
    worker = tmp_path / "executed"
    worker.mkdir()
    object_worker.run_object_worker(
        objects, marker, worker, max_request_bytes=1_000_000, readers=live_readers()
    )
    destination = tmp_path / "collected"
    destination.mkdir()
    report = collect_probe_terminal(
        objects, request, destination, expected_pod_id=None, max_marker_bytes=1_000_000
    )
    assert report is not None
    assert report["schema"] == "h-probe-terminal-collection-v1"
    assert set(report) == {
        "schema",
        "scientific_authority",
        "request_sha256",
        "terminal",
        "reported_outcome",
        "workload_verified",
        "reported_optimizer_steps",
        "native_validation",
        "capture_status",
        "completion",
        "terminal_artifact",
    }
    assert "cells" not in report and "verdict" not in report and "pair_id" not in report


def test_a_single_profile_collection_refuses_a_destination_that_is_not_fresh_and_empty(
    tmp_path: Path,
) -> None:
    """The single-profile path keeps its fresh-destination refusal byte for byte: the evidence of
    one terminal never lands among files that were already there."""
    from tests.unit.ladder.run.test_sentence_worker_execution import prepared

    from entropic_substrate.ladder.run import object_worker
    from entropic_substrate.ladder.run.worker_transport import publish_probe_request

    request, inputs = prepared(tmp_path)
    objects = _ObjectStore()
    marker = publish_probe_request(objects, request, inputs)
    worker = tmp_path / "executed"
    worker.mkdir()
    object_worker.run_object_worker(
        objects, marker, worker, max_request_bytes=1_000_000, readers=live_readers()
    )
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "earlier.txt").write_text("already here")
    with pytest.raises(
        ValueError, match=f"^{re.escape('terminal collection requires a fresh empty destination')}$"
    ):
        collect_probe_terminal(
            objects, request, occupied, expected_pod_id=None, max_marker_bytes=1_000_000
        )
    assert [path.name for path in occupied.iterdir()] == ["earlier.txt"]  # nothing was written


@pytest.mark.parametrize(
    "tamper",
    [
        {"request_sha256": "0" * 64},
        {"schema": "h-worker-failure-v2"},
        {"scientific_authority": "granted"},
        {"status": "scientific_gap"},
        {"stage": "generation"},
        {"error_type": "OtherError"},
        {"error_code": "other"},
        {"detail": 7},
    ],
    ids=lambda tamper: next(iter(tamper)),
)
def test_a_failure_record_is_bound_to_its_request_and_agrees_with_its_terminal_event(
    tmp_path: Path, pair: Pair, tamper: dict[str, object]
) -> None:
    """Every conjunct of ``_verify_failure_record``, flipped one at a time from an honest record
    (the control passes): the record names this request, no authority, and the terminal event's
    own status, stage and error."""
    from tests.unit.ladder.run.test_h_pair_request import pair_request

    from entropic_substrate.ladder.run import h_probe_collection

    request = pair_request(pair)
    event = {
        "status": "execution_defect",
        "stage": "execution",
        "error_type": "RuntimeError",
        "error_code": "fixture",
    }
    honest = {
        "schema": "h-worker-failure-v1",
        "request_sha256": request.digest,
        "scientific_authority": "none",
        **event,
        "detail": "fixture",
    }

    def verify(record: dict[str, object], name: str) -> dict[str, object]:
        root = tmp_path / name
        (root / "worker").mkdir(parents=True)
        payload = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        (root / "worker" / "failure.json").write_bytes(payload)
        files = [{"path": "worker/failure.json", "sha256": hashlib.sha256(payload).hexdigest()}]
        return h_probe_collection._verify_failure_record(  # pyright: ignore[reportPrivateUsage]
            root, request, files, event
        )

    assert verify(honest, "control") == honest
    with pytest.raises(ValueError, match="failure record differs from its terminal event"):
        verify({**honest, **tamper}, "tampered")


# ----------------------------------------------------------- the controller, on a pair launch
def drive_controller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, objects: Any, request: PairProbeRequest
) -> tuple[dict[str, object], Any]:
    """Run ``run_probe_controller`` over a pair world with the fake provider and guardian.

    The pair that EXECUTES on a CPU is ``local_tiny``, whose runtime names no pod, while the
    controller admits a collection against its allocated pod id; the two runtime-admission
    entry points are therefore replaced by ONE stub that asserts the pod id it was handed and
    returns the runtime unchanged. Everything else (the sealed v5 ceiling, the pair event reader,
    the pair collection, the verdict-keyed ``workload_verified`` and the stop reason) is real.
    """
    from types import SimpleNamespace
    from typing import cast

    from tests.unit.ladder.run.worker.test_h_probe_controller import Guard, Provider

    from entropic_substrate.ladder.run import h_probe_collection, worker_completion
    from entropic_substrate.ladder.run.h_probe_process import ProbeWatchdogProcess
    from entropic_substrate.ladder.run.transport.d1_trainer_object_transport import (
        D1TrainerMailboxObjectPort,
    )
    from entropic_substrate.ladder.run.worker.h_probe_controller import run_probe_controller

    seen: list[object] = []

    def admit(runtime: object, _request: object, expected_pod_id: object) -> object:
        seen.append(expected_pod_id)
        return runtime

    monkeypatch.setattr(worker_completion, "admit_worker_runtime", admit)
    monkeypatch.setattr(h_probe_collection, "admit_worker_runtime", admit)
    monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_events.admit_worker_runtime", admit)
    sealed = pilot_pair_launch(tmp_path / "ctl")
    guard = Guard(tmp_path)
    provider = Provider(guard)
    guard.launch = SimpleNamespace(  # type: ignore[assignment]
        request=request,
        digest=sealed.digest,
        pod_name=sealed.pod_name,
        require_hourly_rate_within_cap=sealed.require_hourly_rate_within_cap,
        hourly_ceiling=sealed.hourly_ceiling,
    )
    provider.pod = replace(provider.pod, name=sealed.pod_name)
    calls: list[str] = []

    def allocate(*_args: object) -> object:
        calls.append("create")
        guard.control.records["create-intent"] = {"guard_pid": guard.pid}
        guard.control.records["allocation"] = {"pod_id": provider.pod.pod_id}
        return provider.pod

    monkeypatch.setattr(
        "entropic_substrate.ladder.run.worker.h_probe_controller.allocate_probe_once", allocate
    )
    monkeypatch.setattr(
        "entropic_substrate.ladder.run.worker.h_probe_controller.read_probe_control",
        lambda _root, _spec, _role, name, **_kw: guard.control.records.get(name),
    )
    destination = tmp_path / "controller-capture"
    destination.mkdir()
    clock = [0.0]
    result = run_probe_controller(
        cast(ProbeWatchdogProcess, guard),
        provider,
        cast(D1TrainerMailboxObjectPort, objects),
        destination,
        poll_seconds=1,
        max_hourly_rate=None,  # the sealed ceiling supplies it
        monotonic=lambda: clock[0],
        wait=lambda seconds: clock.__setitem__(0, clock[0] + seconds),
    )
    assert calls == ["create"] and seen and set(seen) == {"owned-pod"}
    return result, guard


def test_a_pair_launch_is_driven_through_the_controller_to_terminal_collected(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    result, guard = drive_controller(tmp_path, monkeypatch, objects, request)
    assert result["status"] == "terminal_collected" and result["workload_verified"] is True
    collection = result["collection"]
    assert collection["schema"] == "h-probe-terminal-collection-v2"
    assert collection["terminal_name"] == "complete" and len(collection["cells"]) == 2
    assert guard.control.records["stop"]["reason"] == "capture_verified"


def test_an_excluded_pair_is_terminal_collected_but_stops_as_a_partial_capture(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stop reason the controller chooses reads ``collection['workload_verified']``: a wrong
    value there (the status-keyed trap) would write a false ``capture_verified``."""
    from tests.unit.ladder.run.test_h_pair_request import Fault

    from entropic_substrate.core.sentence.numerics import UndefinedDirection

    request, objects, marker = pair_world(tmp_path, pair)
    with monkeypatch.context() as patch:
        Fault(patch, "prediction", 1, UndefinedDirection(2))
        status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    result, guard = drive_controller(tmp_path, monkeypatch, objects, request)
    assert result["status"] == "terminal_collected" and result["workload_verified"] is False
    assert result["collection"]["terminal_name"] == "excluded"
    assert guard.control.records["stop"]["reason"] == "partial_capture"


# ------------------------------------------------------------- the advisory progress tick
class CountingStore(_ObjectStore):
    """The port's every ``read`` and ``publish``, counted at the boundary."""

    def __init__(self) -> None:
        super().__init__()
        self.reads: list[str] = []

    def read(self, key: str) -> Any:
        self.reads.append(key)
        return super().read(key)


def counting_copy(store: _ObjectStore) -> CountingStore:
    copy = CountingStore()
    copy.values.update(store.values)
    return copy


def test_the_pair_progress_tick_names_the_event_it_read_per_cell_and_claims_nothing_else(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.run.worker.h_probe_controller import _CheckpointProgress

    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    prefix = request.prefix
    # a store holding only the donor's events: its newest, and the donor's own name
    donor_only = CountingStore()
    donor_only.values.update(
        {
            key: value
            for key, value in objects.values.items()
            if "checkpoint-recipient" not in key
            and key.startswith(prefix)
            and not key.endswith(("/complete.json", "/snapshots/complete.json"))
        }
    )
    progress = _CheckpointProgress(request)
    assert progress.total == 6
    assert progress.advance(donor_only) == 6 and progress.last_event == "checkpoint-donor-00000006"
    # the whole run: the recipient is as far along, and wins a tie by being the later cell
    full = counting_copy(objects)
    again = _CheckpointProgress(request)
    assert again.advance(full) == 6 and again.last_event == "checkpoint-recipient-00000006"
    # nothing published: no step, no event, and no claim
    empty = CountingStore()
    nothing = _CheckpointProgress(request)
    assert nothing.advance(empty) is None and nothing.last_event is None
    # reads are bounded by the ladders, not by what sits under the prefix
    assert 0 < len(empty.reads) <= 2 and len(full.reads) <= 2 * 6


@pytest.mark.parametrize(
    ("kept", "newest", "event"),
    [
        # the donor is further along than the recipient, and the other way about: the tick
        # reports the NEWEST step any cell has published, in either order of the cells
        ({"donor": 6, "recipient": 4}, 6, "checkpoint-donor-00000006"),
        ({"donor": 4, "recipient": 6}, 6, "checkpoint-recipient-00000006"),
    ],
    ids=["donor_ahead", "recipient_ahead"],
)
def test_the_pair_progress_tick_reports_the_newest_step_of_cells_at_different_steps(
    tmp_path: Path, pair: Pair, kept: dict[str, int], newest: int, event: str
) -> None:
    from entropic_substrate.ladder.run.worker.h_probe_controller import _CheckpointProgress

    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    store = CountingStore()
    for key, value in objects.values.items():
        name = key.removeprefix(request.prefix + "/")
        if not name.startswith("checkpoint-"):
            continue
        _, cell, step = name.removesuffix(".json").split("-")
        if int(step) <= kept[cell]:
            store.values[key] = value
    progress = _CheckpointProgress(request)
    assert progress.advance(store) == newest and progress.last_event == event


def test_the_pair_progress_tick_emits_the_cell_named_event_not_a_single_profile_name(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The advisory line a pair's poll emits carries ``last_event``: the cell-named event the
    ladder read (``checkpoint-<cell>-<total:08d>``), never the single-profile
    ``checkpoint-<total:08d>`` that no pair event has."""
    from entropic_substrate.ladder.run.worker import h_probe_controller as controller

    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    emitted: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(
        controller, "emit", lambda _level, event, **fields: emitted.append((event, fields))
    )
    donor_only = CountingStore()
    donor_only.values.update(
        {k: v for k, v in objects.values.items() if "checkpoint-recipient" not in k}
    )
    controller._progress_tick(  # pyright: ignore[reportPrivateUsage]
        controller._CheckpointProgress(request),  # pyright: ignore[reportPrivateUsage]
        donor_only,
        "pod-x",
    )
    controller._progress_tick(  # pyright: ignore[reportPrivateUsage]
        controller._CheckpointProgress(request),  # pyright: ignore[reportPrivateUsage]
        CountingStore(),
        "pod-x",
    )
    ticks = [fields for event, fields in emitted if event == controller.HOST_POLL_TICK]
    assert [(t["state"], t.get("step"), t.get("last_event")) for t in ticks] == [
        ("step", 6, "checkpoint-donor-00000006"),
        ("no_progress_yet", None, None),
    ]
    assert "last_event" not in ticks[1]


def test_the_pair_progress_tick_never_relies_on_an_attribute_error_being_swallowed(
    tmp_path: Path, pair: Pair
) -> None:
    """A pair has no ``profile`` or ``resume``; the tick must read its cells, so it reaches the
    advisory ``except`` of ``_progress_tick`` for no reason of its own: no AttributeError."""
    from entropic_substrate.ladder.run.worker.h_probe_controller import _CheckpointProgress

    request, _objects, _marker = pair_world(tmp_path, pair)
    progress = _CheckpointProgress(request)
    assert progress.advance(CountingStore()) is None  # would raise AttributeError on the parent


# ----------------------------------------------------------------------------- the stop verb
def stop_kwargs() -> dict[str, Any]:
    ticks = iter(range(1_000_000))  # the clock advances: a dropped bound must time out
    return {
        "wait_seconds": 1.0,
        "poll_seconds": 0.1,
        "monotonic": lambda: float(next(ticks)),
        "sleep": lambda _: None,
    }


def test_a_pair_stop_names_its_cell_publishes_a_v2_marker_and_stops_the_recipient_only(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.run.object_worker import (
        STOP_MARKER_SCHEMA_V2,
        encode_stop_marker,
        stop_marker_key,
    )
    from entropic_substrate.ladder.run.worker.h_probe_stop import request_stop

    request, objects, marker = pair_world(tmp_path, pair)
    assert (
        request_stop(objects, request, target=("prediction", 2), cell="recipient", **stop_kwargs())
        is None
    )  # no worker has run: the marker is published, the receipt is not there yet
    published = objects.values[stop_marker_key(request)]
    assert published == encode_stop_marker(request, ("prediction", 2, "recipient"))
    row = json.loads(published)
    assert row["schema"] == STOP_MARKER_SCHEMA_V2 == "h-probe-stop-marker-v2"
    assert row["target"] == {"phase": "prediction", "step": 2, "cell": "recipient"}
    status, error, workspace, _ = run_command(tmp_path, objects, marker)
    assert status == 0, error
    result = json.loads((workspace / "worker/result.json").read_text())
    assert result["status"] == "stopped_by_operator"
    assert [c["outcome"] for c in result["cells"]] == ["complete", "stopped_by_operator"]
    # the same verb, idempotent, now finds the pair's `stopped` receipt and lists its keys
    keys = request_stop(
        objects, request, target=("prediction", 2), cell="recipient", **stop_kwargs()
    )
    assert keys is not None and f"{request.prefix}/snapshots/stopped.json" in keys
    assert any("/outputs/run/recipient/" in key for key in keys)


@pytest.mark.parametrize(
    ("target", "cell", "message"),
    [
        (("prediction", 2), None, "a pair stop names its cell: pass --at-cell"),
        (None, "recipient", "a pair stop names its seal"),
        (("prediction", 2), "observer", "must be .*phase, positive step, cell"),
        (("prediction", 3), "recipient", "outside the request schedule"),
        (("codec_warmup", 99), "donor", "outside the request schedule"),
    ],
)
def test_a_pair_stop_that_cannot_name_one_cell_at_one_seal_publishes_nothing(
    tmp_path: Path, pair: Pair, target: Any, cell: Any, message: str
) -> None:
    from entropic_substrate.ladder.run.object_worker import stop_marker_key
    from entropic_substrate.ladder.run.worker.h_probe_stop import request_stop

    request, objects, _marker = pair_world(tmp_path, pair)
    before = list(objects.publishes)
    with pytest.raises(ValueError, match=message):
        request_stop(objects, request, target=target, cell=cell, **stop_kwargs())
    assert stop_marker_key(request) not in objects.values and objects.publishes == before


def test_the_stop_command_takes_a_cell_for_a_pair_launch_and_narrates_it_in_its_host_event(
    tmp_path: Path, pair: Pair, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The command parses ``--at-cell`` into the verb for a launch that carries a pair, and the
    host event it narrates names the cell beside the seal."""
    import io

    from entropic_substrate.ladder.run.worker import h_probe_stop

    value = pilot_pair_launch(tmp_path)
    (tmp_path / "launch.json").write_bytes(value.payload)
    seen: dict[str, Any] = {}

    def verb(objects: object, request: Any, **kwargs: Any) -> None:
        seen.update(kwargs)
        seen["pair"] = isinstance(request, PairProbeRequest)

    monkeypatch.setattr(h_probe_stop, "request_stop", verb)
    events: list[tuple[str, dict[str, object]]] = []
    monkeypatch.setattr(
        h_probe_stop, "emit", lambda _level, event, **fields: events.append((event, fields))
    )
    monkeypatch.setattr(h_probe_stop, "build_worker_objects", lambda *_a, **_k: object())
    code = h_probe_stop.run_probe_stop(
        [
            "--launch-root",
            str(tmp_path),
            "--launch-file",
            "launch.json",
            "--repo-root",
            str(tmp_path),
            "--max-launch-bytes",
            "1000000",
            "--wait-seconds",
            "5",
            "--poll-seconds",
            "1",
            "--at-phase",
            "prediction",
            "--at-step",
            "2",
            "--at-cell",
            "recipient",
        ],
        environ={},
        stdout=io.StringIO(),
        stderr=io.StringIO(),
    )
    assert code == 1  # the verb returned None: the stop is unconfirmed, as it should be here
    assert seen["pair"] is True and seen["cell"] == "recipient"
    assert seen["target"] == ("prediction", 2)
    requested = [f for e, f in events if e == h_probe_stop.HOST_STOP_MARKER_REQUESTED]
    assert len(requested) == 1
    assert (requested[0]["at_phase"], requested[0]["at_step"]) == ("prediction", 2)
    assert requested[0]["at_cell"] == "recipient"


# ------------------------------------------------------------------------------- K3, per cell
K3_GOLDEN_PASS = (
    '{"check": "k3", "facts": {"files": [{"path": "{dir}/a-metrics.jsonl", "request_sha256": '
    '"111111111111111111111111111111111111111111111111111111111111111a", "result_status": '
    '"probe_workload_complete", "status": "ok"}, {"path": "{dir}/b-metrics.jsonl", '
    '"request_sha256": "111111111111111111111111111111111111111111111111111111111111111b", '
    '"result_status": "probe_workload_complete", "status": "ok"}]}, "reasons": [], '
    '"verdict": "PASS"}'
)
K3_GOLDEN_FAIL = (
    '{"check": "k3", "facts": {"files": [{"path": "{dir}/a-metrics.jsonl", "request_sha256": '
    '"111111111111111111111111111111111111111111111111111111111111111a", "result_status": '
    '"probe_workload_complete", "status": "ok"}, {"path": "{dir}/a-metrics.jsonl", '
    '"request_sha256": "111111111111111111111111111111111111111111111111111111111111111a", '
    '"result_status": "probe_workload_complete", "status": "ok"}]}, "reasons": ["request '
    "111111111111111111111111111111111111111111111111111111111111111a has 2 captured metrics "
    'files", "declared request 111111111111111111111111111111111111111111111111111111111111111c '
    'has no admissible capture"], "verdict": "FAIL"}'
)


def test_the_single_profile_k3_document_is_byte_identical_to_the_parent_tips(
    tmp_path: Path,
) -> None:
    """The goldens below were taken from the UNMODIFIED parent-tip ``check_capture`` (2026-11-02)
    over the same fixture, before the per-cell key existed."""
    from tests.integration.test_h_aggregate import (
        IDENTITY_A,
        IDENTITY_B,
        REQUEST_A,
        REQUEST_B,
        write_h_run,
    )

    from entropic_substrate.ladder.analyze.h_final_probe_checks import check_capture

    a = write_h_run(tmp_path, IDENTITY_A, REQUEST_A, tag="a")
    b = write_h_run(tmp_path, IDENTITY_B, REQUEST_B, tag="b")
    passed = check_capture([a[0], b[0]], [REQUEST_A, REQUEST_B])
    assert json.dumps(passed.to_json()).replace(str(tmp_path), "{dir}") == K3_GOLDEN_PASS
    failed = check_capture([a[0], a[0]], [REQUEST_A, "1" * 63 + "c"])
    assert json.dumps(failed.to_json()).replace(str(tmp_path), "{dir}") == K3_GOLDEN_FAIL


def pair_metrics(tmp_path: Path, pair: Pair) -> tuple[PairProbeRequest, dict[str, Path]]:
    request, objects, marker = pair_world(tmp_path, pair)
    status, error, _, observability = run_command(tmp_path, objects, marker)
    assert status == 0, error
    return request, {
        "donor": observability / "donor" / "metrics.jsonl",
        "recipient": observability / "recipient" / "metrics.jsonl",
    }


def test_a_pairs_two_metrics_files_are_each_requests_cell_exactly_once(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.analyze.h_final_probe_checks import check_capture

    request, files = pair_metrics(tmp_path, pair)
    cells = {request.digest: (request.donor.identity, request.recipient.identity)}
    result = check_capture([files["donor"], files["recipient"]], [request.digest], cells)
    assert result.verdict == "PASS", result.reasons
    assert [f["profile_identity"] for f in result.facts["files"]] == list(cells[request.digest])
    # the order of the files is not the order of the cells: the key is the identity
    swapped = check_capture([files["recipient"], files["donor"]], [request.digest], cells)
    assert swapped.verdict == "PASS", swapped.reasons
    # collapsed to the request alone (the parent tip's key), a pair's two files are a duplicate
    collapsed = check_capture([files["donor"], files["recipient"]], [request.digest])
    assert collapsed.verdict == "FAIL"
    assert any("has 2 captured metrics files" in reason for reason in collapsed.reasons)


def test_a_missing_a_repeated_or_a_foreign_cell_fails_k3_naming_the_cell(
    tmp_path: Path, pair: Pair
) -> None:
    from entropic_substrate.ladder.analyze.h_final_probe_checks import check_capture

    request, files = pair_metrics(tmp_path, pair)
    cells = {request.digest: (request.donor.identity, request.recipient.identity)}
    missing = check_capture([files["donor"]], [request.digest], cells)
    assert missing.verdict == "FAIL"
    assert f"cell {request.recipient.identity} has no admissible capture" in missing.reasons[0]
    # the donor missing is refused too: K3 requires BOTH cells, not only the recipient
    donor_missing = check_capture([files["recipient"]], [request.digest], cells)
    assert donor_missing.verdict == "FAIL"
    assert f"cell {request.donor.identity} has no admissible capture" in donor_missing.reasons[0]
    repeated = check_capture(
        [files["donor"], files["recipient"], files["donor"]], [request.digest], cells
    )
    assert repeated.verdict == "FAIL"
    assert f"cell {request.donor.identity} has 2 captured metrics files" in repeated.reasons[0]
    other = {request.digest: (request.donor.identity, "9" * 64)}
    foreign = check_capture([files["donor"], files["recipient"]], [request.digest], other)
    assert foreign.verdict == "FAIL"
    assert any("is not a declared cell of pair request" in r for r in foreign.reasons)


def test_the_k3_script_reads_a_pairs_cells_from_its_parsed_request_file(
    tmp_path: Path, pair: Pair
) -> None:
    import importlib.util

    from tests.unit.ladder.run.test_h_pair_request import pair_request

    request, files = pair_metrics(tmp_path, pair)
    script = repo_paths.REPO_ROOT / "scripts" / "h0_final_probe_checks.py"
    spec = importlib.util.spec_from_file_location("h0_final_probe_checks_pair_k3", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "pair-request.json"
    path.write_bytes(pair_request(pair).payload)
    verdict = module.CHECKS["k3"](
        {
            "metrics": [str(files["donor"]), str(files["recipient"])],
            "request_digests": [],
            "pair_requests": [str(path)],
        },
        live_readers(),
    )
    assert verdict.verdict == "PASS", verdict.reasons
    assert request.digest in json.dumps(verdict.to_json())
    single = tmp_path / "single.json"
    from tests.unit.core.probe.test_sentence_worker_request import request as single_request

    single.write_bytes(single_request().payload)
    with pytest.raises(ValueError, match="names a single-profile request"):
        module.CHECKS["k3"](
            {"metrics": [], "request_digests": [], "pair_requests": [str(single)]}, live_readers()
        )
    # K1 and K2 read single-profile arms: a pair request is refused by name, with the way to K3
    with pytest.raises(ValueError, match="K1 and K2 read single-profile arms"):
        module.CHECKS["k2"]({"records": [], "requests": [str(path)]}, live_readers())
    with pytest.raises(ValueError, match=r"K3 check is keyed per \(request, cell\) through"):
        module.CHECKS["k2"]({"records": [], "requests": [str(path)]}, live_readers())


def test_a_non_text_request_digest_in_a_metrics_file_fails_k3_instead_of_raising(
    tmp_path: Path,
) -> None:
    """``run_start.request_sha256`` is captured JSON, so it may be any value; a list or an object
    is unhashable and must reach the check's own refusal, never a ``TypeError`` from the pair
    lookup (found by the local CodeRabbit round, verified here)."""
    from tests.integration.test_h_aggregate import IDENTITY_A, REQUEST_A, write_h_run

    from entropic_substrate.ladder.analyze.h_final_probe_checks import check_capture

    def poison(rows: list[dict[str, Any]]) -> None:
        rows[0]["request_sha256"] = ["not", "text"]

    bad = write_h_run(tmp_path, IDENTITY_A, REQUEST_A, tag="a", mutate_metrics=poison)
    cells = {REQUEST_A: (IDENTITY_A, "9" * 64)}
    result = check_capture([bad[0]], [REQUEST_A], cells)
    assert result.verdict == "FAIL" or any("request_sha256" in r for r in result.reasons)
