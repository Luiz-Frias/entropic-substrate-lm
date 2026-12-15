"""Reader manifest of the ladder layer: the run, capture and worker modules whose bytes the readers bind.

This module names only files of its own layer, relative to this package directory, in
ascending dotted-name order. Membership is declared here as data, never by importing a
member: the composition root reads the declared files once. A first-party module a
member imports that is not itself a member is recorded under ``exclusions`` with its
reason; the standing import review fails on a module that is neither.

Each exclusion also declares ``names``, the use surface members bind from it, and the four
judgment rows carry ``reviewed_digest``; the standing review fails when either drifts.
"""

from pathlib import Path

from entropic_substrate.kernel.identity.reader_manifest import (
    BOTH_FAMILIES,
    CHECKPOINT_ONLY,
    ExclusionRow,
    LayerManifest,
    MemberRow,
)

MANIFEST = LayerManifest(
    layer="ladder",
    directory=Path(__file__).parent,
    members=(
        MemberRow("capture/capture.py", BOTH_FAMILIES),
        MemberRow("capture/custody/fineweb.py", CHECKPOINT_ONLY),
        MemberRow("run/admission.py", CHECKPOINT_ONLY),
        MemberRow("run/checkpoint.py", CHECKPOINT_ONLY),
        MemberRow("run/codec_handoff.py", CHECKPOINT_ONLY),
        MemberRow("run/evaluation_records.py", CHECKPOINT_ONLY),
        MemberRow("run/execution.py", CHECKPOINT_ONLY),
        MemberRow("run/generation.py", CHECKPOINT_ONLY),
        MemberRow("run/journal.py", CHECKPOINT_ONLY),
        MemberRow("run/mechanism_evidence.py", CHECKPOINT_ONLY),
        MemberRow("run/native_verification.py", CHECKPOINT_ONLY),
        MemberRow("run/object_worker.py", CHECKPOINT_ONLY),
        MemberRow("run/run_authority.py", CHECKPOINT_ONLY),
        MemberRow("run/runner.py", CHECKPOINT_ONLY),
        MemberRow("run/seals.py", CHECKPOINT_ONLY),
        MemberRow("run/span_diagnostics.py", CHECKPOINT_ONLY),
        MemberRow("run/span_probe.py", CHECKPOINT_ONLY),
        MemberRow("run/span_probe_artifacts.py", CHECKPOINT_ONLY),
        MemberRow("run/span_states.py", CHECKPOINT_ONLY),
        MemberRow("run/trace_capture.py", CHECKPOINT_ONLY),
        MemberRow("run/training.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_command.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_completion.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_execution.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_request.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_snapshot.py", CHECKPOINT_ONLY),
        MemberRow("run/worker_transport.py", CHECKPOINT_ONLY),
    ),
    exclusions=(
        ExclusionRow(
            "capture/adapters/composite.py",
            "tracking mirror",
            "build_sink_for_run wires the tracking mirror; the mirror is never admitted back",
            names=("build_sink_for_run",),
        ),
        ExclusionRow(
            "capture/ports/metric_sink.py",
            "port",
            "MetricSink is the sink port members emit through; it carries no rule that decides an artifact",
            names=("MetricSink",),
        ),
        ExclusionRow(
            "capture/ports/run_descriptor.py",
            "tracking mirror",
            "TrackingRunDescriptor names a mirrored run; the mirror is never admitted back",
            names=("TrackingRunDescriptor",),
        ),
        ExclusionRow(
            "capture/reader/sinks.py",
            "tracking mirror",
            "tag names and config hashes feed the tracking mirror only",
            names=(
                "CONFIG_HASH_TAG",
                "EXP_TAG",
                "git_sha",
                "h_config_hash",
            ),
        ),
        ExclusionRow(
            "capture/resource/resource_meter_models.py",
            "names-only vocabulary",
            "phase labels passed to the timers; a closed set of names with no further rule",
            names=("ResourcePhase",),
        ),
        ExclusionRow(
            "capture/resource/resource_meter_runtime.py",
            "host-side value off the read path",
            "device timing and peak memory are measured on the host and recorded, never admitted back. Judgment row: file reviewed 2026-12-02 under ruling D32",
            names=(
                "TorchCudaPeakMemory",
                "TorchCudaPhaseTimer",
                "build_torch_cuda_adapters",
            ),
            reviewed_digest="085db70cb82ee09b8dee13a6758c4e70327d3c22624ca8dd2988c0dc329ceeb6",  # pragma: allowlist secret
        ),
        ExclusionRow(
            "register/h_preservation.py",
            "names-only vocabulary",
            "a closed enum of exclusion reasons; labels with no further rule",
            names=("H1ExclusionReason",),
        ),
        ExclusionRow(
            "run/campaign/d1_operator_values.py",
            "host-side value off the read path",
            "require_d1_pod_id checks the format of the executing pod id, a fact of the host. Judgment row: file reviewed 2026-12-02 under ruling D32",
            names=("require_d1_pod_id",),
            reviewed_digest="055d6b487186f416abad3d46a6933275e2c2c319946b06df94acc35019707705",  # pragma: allowlist secret
        ),
        ExclusionRow(
            "run/h_metric_extractor.py",
            "tracking mirror",
            "the metric extractor feeds the tracking sink only",
            names=("HTrainingStepExtractor",),
        ),
        ExclusionRow(
            "run/pair_run_tags.py",
            "names-only vocabulary",
            "lifecycle and outcome tag names with no further rule",
            names=(
                "CellLifecycle",
                "LIFECYCLE_TAG",
                "PAIR_OUTCOME_TAG",
                "PairOutcome",
            ),
        ),
        ExclusionRow(
            "run/transport/d1_dvc_remote_config.py",
            "transport of digest-addressed bytes",
            "remote endpoint and bucket for moving objects that are already addressed by digest",
            names=("load_d1_dvc_s3_remote",),
        ),
        ExclusionRow(
            "run/transport/d1_trainer_mailbox_contracts.py",
            "transport of digest-addressed bytes",
            "object identity records (key, size, digest) of the transport",
            names=(
                "D1TrainerMailboxObjectIdentity",
                "D1TrainerMailboxObjectRead",
            ),
        ),
        ExclusionRow(
            "run/transport/d1_trainer_object_transport.py",
            "port",
            "the object transport port; it moves bytes and decides no artifact",
            names=("D1TrainerMailboxObjectPort",),
        ),
        ExclusionRow(
            "run/transport/d1_trainer_s3_object_adapter.py",
            "transport of digest-addressed bytes",
            "the object-store adapter behind the transport port",
            names=(
                "Boto3D1TrainerMailboxObjectAdapter",
                "D1S3ClientPort",
                "D1TrainerS3ObjectError",
            ),
        ),
        ExclusionRow(
            "run/worker/d1_predecessor_loader.py",
            "transport of digest-addressed bytes",
            "opens the hash-bound code bundle; the bundle is verified by digest before it is used. Judgment row: file reviewed 2026-12-02 under ruling D32",
            names=("verified_git_bundle",),
            reviewed_digest="bd7c1294663414a6077cd1279156192937f8efa936951fd1cc8a661e787afda6",  # pragma: allowlist secret
        ),
        ExclusionRow(
            "run/worker/hardware.py",
            "host-side value off the read path",
            "accelerator inventory and the image source-tree check are facts of the executing host. Judgment row: file reviewed 2026-12-02 under ruling D32; re-reviewed 2026-12-09 under D32 after one added attested prefix, `packages` (plan row D38): still a host-side check that writes and admits no artifact",
            names=(
                "measure_hardware",
                "verify_source_tree",
            ),
            reviewed_digest="ac3e04ea84853af747b4e3f5895764ab8fa6059842a485e416024f8f37a94f28",  # pragma: allowlist secret
        ),
        ExclusionRow(
            "run/worker_log_events.py",
            "logging",
            "event names and their rendering; no value reaches a written or admitted artifact",
            names=(
                "ADMISSION_CALLERS",
                "ADMISSION_END",
                "ADMISSION_ROOTS",
                "ADMISSION_START",
                "CHECKPOINT_SEAL",
                "COMPLETION_WRITTEN",
                "EVALUATION_END",
                "EVALUATION_START",
                "PHASE_END",
                "PHASE_START",
                "PUBLISH_END",
                "PUBLISH_RETRY",
                "PUBLISH_START",
                "PUBLISH_VERIFY_READ",
                "SNAPSHOT_END",
                "SNAPSHOT_START",
                "STAGE_END",
                "STAGE_START",
                "STOP_MARKER_OBSERVED",
                "STOP_MARKER_RETRY",
                "WORKER_END",
                "WORKER_START",
                "render",
            ),
        ),
    ),
)
