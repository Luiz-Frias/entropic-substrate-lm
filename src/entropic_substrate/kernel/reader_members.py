"""Reader manifest of the kernel layer: the artifact reader and the lifecycle values the readers bind.

This module names only files of its own layer, relative to this package directory, in
ascending dotted-name order. Membership is declared here as data, never by importing a
member: the composition root reads the declared files once. A first-party module a
member imports that is not itself a member is recorded under ``exclusions`` with its
reason; the standing import review fails on a module that is neither.
"""

from pathlib import Path

from entropic_substrate.kernel.identity.reader_manifest import (
    BOTH_FAMILIES,
    ExclusionRow,
    LayerManifest,
    MemberRow,
)

MANIFEST = LayerManifest(
    layer="kernel",
    directory=Path(__file__).parent,
    members=(
        MemberRow("artifacts.py", BOTH_FAMILIES),
        MemberRow("lifecycle.py", BOTH_FAMILIES),
    ),
    exclusions=(
        ExclusionRow(
            "identity/reader_manifest.py",
            "port",
            "the ReaderIdentity value the readers are handed; membership is the declared rows, not the module that declares them (ruling D29)",
            names=(
                "ReaderIdentity",
                "admit_readers",
            ),
        ),
        ExclusionRow(
            "runtime/logging.py",
            "logging",
            "configure_logging and logger only; no sink or event wording reaches a written or admitted value",
            names=(
                "configure_logging",
                "logger",
            ),
        ),
        ExclusionRow(
            "runtime/paths.py",
            "host-side value off the read path",
            "source_root() locates the source tree for the remote guard; it is compared, never written",
            names=("source_root",),
        ),
    ),
)
