"""The composition root of the reader identity: the one place the declared files are read.

Each layer declares its own reader members as data in its ``reader_members`` module. This
module is the only one that reads them: it opens every declared file once through the
kernel's no-follow artifact reader, composes the digests in the order stated below, and
returns one frozen :class:`ReaderIdentity` for the process to hand to the readers. No
member is imported to find out what it is, and nothing is composed at import time.

The layer order is stated here once, in :data:`MANIFESTS`. Nothing sorts: swapping two
layers changes the digest on purpose, so a reordering is a visible edit.

The regime strings are measured here, at the root. ``torch`` is imported inside
:func:`measure_regime` only, so importing this module does not import torch; composing does,
at call time. The torch string is
``str(torch.__version__)``, the string the pod image already computed; the distribution
metadata is not used because it was measured only on a development host and CI, never in
the pod image.
"""

from __future__ import annotations

import platform
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import metadata

from entropic_substrate.composition import reader_members as composition_members
from entropic_substrate.core import reader_members as core_members
from entropic_substrate.kernel import reader_members as kernel_members
from entropic_substrate.kernel.artifacts import read_d1_artifact_bytes
from entropic_substrate.kernel.identity.reader_manifest import (
    LayerDigests,
    LayerManifest,
    MemberDigest,
    ReaderIdentity,
    compose_identity,
    derive_member_name,
)
from entropic_substrate.ladder import reader_members as ladder_members

# The one statement of the composed order.
MANIFESTS: tuple[LayerManifest, ...] = (
    composition_members.MANIFEST,
    core_members.MANIFEST,
    kernel_members.MANIFEST,
    ladder_members.MANIFEST,
)
LAYER_ORDER: tuple[str, ...] = tuple(manifest.layer for manifest in MANIFESTS)


@dataclass(frozen=True, slots=True)
class Regime:
    """The interpreter and distribution strings the two written ids bind."""

    python: str
    torch: str
    pysbd: str


def measure_regime() -> Regime:
    """Measure the regime strings in this process."""
    import torch  # lazy: importing this module stays torch-free; composing pays here

    return Regime(
        python=platform.python_version(),
        torch=str(torch.__version__),
        pysbd=metadata.version("pysbd"),
    )


def layer_digests(manifests: Sequence[LayerManifest]) -> tuple[LayerDigests, ...]:
    """Read every declared member once and return the digests in declared order.

    A missing, misspelled, symlinked or non-regular row raises here, naming the layer and
    the row; the descent never leaves the layer directory.
    """
    layers: list[LayerDigests] = []
    for manifest in manifests:
        members: list[MemberDigest] = []
        for row in manifest.members:
            label = f"reader manifest layer {manifest.layer} row {row.path}"
            _, _, digest = read_d1_artifact_bytes(manifest.directory, row.path, label=label)
            members.append(
                MemberDigest(derive_member_name(manifest.layer, row.path), digest, row.families)
            )
        layers.append(LayerDigests(manifest.layer, tuple(members)))
    return tuple(layers)


def compose_readers(*, python: str, torch: str, pysbd: str) -> ReaderIdentity:
    """Compose the identity from the declared manifests and the given regime strings."""
    return compose_identity(layer_digests(MANIFESTS), python=python, torch=torch, pysbd=pysbd)


def load_readers() -> ReaderIdentity:
    """Measure the regime in this process and compose the identity once, at a main."""
    regime = measure_regime()
    return compose_readers(python=regime.python, torch=regime.torch, pysbd=regime.pysbd)
