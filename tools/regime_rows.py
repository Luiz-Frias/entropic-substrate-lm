#!/usr/bin/env python3
"""Compute the reader identity for a given regime.

Conductor tooling. The identity the readers are handed is composed once, by
``entropic_substrate.composition.reader_root.compose_readers``, from the files each layer
declares and three regime strings. Two of its values hash a regime string next to the
regime-independent file digests: the checkpoint id keys on ``(python_version,
torch.__version__)`` and the source id keys on ``(python_version, pysbd version)``. The manifest
digest hashes no regime string at all.

This tool calls that same function with regime strings passed in, so a value for a regime this
machine cannot run (CI's Linux torch build) is computable here from MEASURED regime strings plus
the file digests at this tip. The strings are inputs, never guessed by this tool: measure them (a
dry-run resolution on CI's platform, or CI's own log) and pass them in.

Control: fed the local regime strings it must reproduce the live identity exactly (pinned by
tests/unit/ladder/capture/test_regime_rows.py). Run from the repo root with ``PYTHONPATH=src``
or ``uv run --no-sync``:

    uv run --no-sync python tools/regime_rows.py --python 3.12.14 --torch 2.13.0+cpu --pysbd 0.3.4
"""

from __future__ import annotations

import argparse
import sys

from entropic_substrate.composition.reader_root import compose_readers
from entropic_substrate.kernel.identity.reader_manifest import (
    CHECKPOINT_FAMILY,
    MANIFEST_FAMILY,
    SOURCE_FAMILY,
    ReaderIdentity,
)


def identity_for(python: str, torch_version: str, pysbd_version: str) -> ReaderIdentity:
    """The identity the root composes for these regime strings."""
    return compose_readers(python=python, torch=torch_version, pysbd=pysbd_version)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--python", required=True, help="platform.python_version() string of the target regime"
    )
    parser.add_argument(
        "--torch", required=True, help="torch.__version__ string of the target regime"
    )
    parser.add_argument(
        "--pysbd", required=True, help="pysbd distribution version of the target regime"
    )
    args = parser.parse_args(argv)
    identity = identity_for(args.python, args.torch, args.pysbd)
    print(f"{MANIFEST_FAMILY} {identity.manifest_digest}")
    print(f"{CHECKPOINT_FAMILY} {args.python!r} {args.torch!r} {identity.checkpoint_id}")
    print(f"{SOURCE_FAMILY} {args.python!r} {args.pysbd!r} {identity.source_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
