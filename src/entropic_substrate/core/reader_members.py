"""Reader manifest of the core layer: the sentence model, its records and the scoring rules the readers bind.

This module names only files of its own layer, relative to this package directory, in
ascending dotted-name order. Membership is declared here as data, never by importing a
member: the composition root reads the declared files once. A first-party module a
member imports that is not itself a member is recorded under ``exclusions`` with its
reason; the standing import review fails on a module that is neither.
"""

from pathlib import Path

from entropic_substrate.kernel.identity.reader_manifest import (
    BOTH_FAMILIES,
    CHECKPOINT_ONLY,
    LayerManifest,
    MemberRow,
)

MANIFEST = LayerManifest(
    layer="core",
    directory=Path(__file__).parent,
    members=(
        MemberRow("latent/dynamics.py", CHECKPOINT_ONLY),
        MemberRow("latent/metric.py", CHECKPOINT_ONLY),
        MemberRow("probe/predictive_probe.py", CHECKPOINT_ONLY),
        MemberRow("probe/predictive_score_gain.py", CHECKPOINT_ONLY),
        MemberRow("probe/score_gain.py", CHECKPOINT_ONLY),
        MemberRow("sentence/__init__.py", BOTH_FAMILIES),
        MemberRow("sentence/boundary.py", CHECKPOINT_ONLY),
        MemberRow("sentence/codec.py", CHECKPOINT_ONLY),
        MemberRow("sentence/consumer.py", CHECKPOINT_ONLY),
        MemberRow("sentence/corpus.py", BOTH_FAMILIES),
        MemberRow("sentence/head.py", CHECKPOINT_ONLY),
        MemberRow("sentence/law.py", CHECKPOINT_ONLY),
        MemberRow("sentence/model.py", CHECKPOINT_ONLY),
        MemberRow("sentence/numerics.py", CHECKPOINT_ONLY),
        MemberRow("sentence/objective.py", CHECKPOINT_ONLY),
        MemberRow("sentence/profile.py", CHECKPOINT_ONLY),
        MemberRow("sentence/records.py", BOTH_FAMILIES),
        MemberRow("sentence/recovery_state.py", CHECKPOINT_ONLY),
        MemberRow("sentence/rollout.py", CHECKPOINT_ONLY),
        MemberRow("sentence/runtime_precision.py", CHECKPOINT_ONLY),
        MemberRow("sentence/sampling.py", CHECKPOINT_ONLY),
        MemberRow("sentence/scoring.py", CHECKPOINT_ONLY),
        MemberRow("sentence/segmentation.py", BOTH_FAMILIES),
        MemberRow("sentence/spine.py", CHECKPOINT_ONLY),
    ),
    exclusions=(),
)
