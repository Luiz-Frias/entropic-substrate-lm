"""Reader manifest of the composition layer: the command line modules whose bytes decide what a run admits.

This module names only files of its own layer, relative to this package directory, in
ascending dotted-name order. Membership is declared here as data, never by importing a
member: the composition root reads the declared files once. A first-party module a
member imports that is not itself a member is recorded under ``exclusions`` with its
reason; the standing import review fails on a module that is neither.
"""

from pathlib import Path

from entropic_substrate.kernel.identity.reader_manifest import (
    CHECKPOINT_ONLY,
    LayerManifest,
    MemberRow,
)

MANIFEST = LayerManifest(
    layer="composition",
    directory=Path(__file__).parent,
    members=(
        MemberRow("capture_cli.py", CHECKPOINT_ONLY),
        MemberRow("cli.py", CHECKPOINT_ONLY),
        MemberRow("source_cli.py", CHECKPOINT_ONLY),
        MemberRow("span_cli.py", CHECKPOINT_ONLY),
    ),
    exclusions=(),
)
