"""The live reader identity for tests that drive a reader-bound function.

Composed once per test process from the real manifests, so a test that hands a reader the live
identity exercises the same composition the entries use. A test that needs a DIFFERENT identity
(the mismatch refusals) composes one from other regime strings with
``entropic_substrate.composition.reader_root.compose_readers``.
"""

from __future__ import annotations

import hashlib
from functools import cache

from entropic_substrate.composition.reader_root import load_readers
from entropic_substrate.kernel.identity.reader_manifest import (
    BOTH_FAMILIES,
    LayerDigests,
    MemberDigest,
    ReaderIdentity,
    compose_identity,
)


@cache
def live_readers() -> ReaderIdentity:
    return load_readers()


def fixed_readers() -> ReaderIdentity:
    """A synthetic identity that depends on no member file and no regime string.

    A capture written under it has the same bytes on every host and after every member edit, so a
    pin that freezes a wire digest built from such a capture moves only when the wire does.
    """
    digest = hashlib.sha256(b"fixture member").hexdigest()
    layers = (LayerDigests("fixture", (MemberDigest("fixture.one", digest, BOTH_FAMILIES),)),)
    return compose_identity(layers, python="fixture", torch="fixture", pysbd="fixture")
