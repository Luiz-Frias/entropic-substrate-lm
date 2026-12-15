"""The schema of ``platform.toml``: the image digest and the pins of the tools a pod runs.

The file sits at the repository root. It holds ``spec_version``, an ``[image]`` table (the
reference and the digest, which together name the one pinned image) and a ``[tools]`` table
with one table per tool: the ``runpodctl`` version line with the SHA-256 of its binary, and
the ``pysbd`` version. The values are compared verbatim by their consumers, so each is stored
in the form its consumer compares: the ``runpodctl`` version is the whole line that
``runpodctl version`` prints, the binary digest is bare lowercase hex, and the image digest
carries its ``sha256:`` prefix.

``load`` refuses through the kernel's one typed error, shapes included. ``digest`` is the
spec's SHA-256 under the kernel's canonical scheme, bound to ``FAMILY``.

Run as ``python -m entropic_platform.spec.schema FILE`` it prints the digest of ``FILE``, which is
how the identity pin is recomputed from the loader and is the module's one entrypoint.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Final

from entropic_kernel.spec.canonical import spec_digest
from entropic_kernel.spec.declared import Shape
from entropic_kernel.spec.loader import load_spec, load_spec_file

__all__ = [
    "FAMILY",
    "VERSIONS",
    "Image",
    "PlatformSpec",
    "Pysbd",
    "Runpodctl",
    "Tools",
    "digest",
    "load",
    "load_text",
    "main",
]

FAMILY: Final = "platform-spec-v1"
VERSIONS: Final = (1,)

_REFERENCE = r"[a-z0-9]+(?:[._/-][a-z0-9]+)*"
_IMAGE_DIGEST = r"sha256:[0-9a-f]{64}"
_BINARY_DIGEST = r"[0-9a-f]{64}"
_RUNPODCTL_VERSION = r"runpodctl [0-9]+\.[0-9]+\.[0-9]+-[0-9a-f]+"
_PACKAGE_VERSION = r"[0-9]+(?:\.[0-9]+)*"


@dataclass(frozen=True, slots=True)
class Image:
    """The pinned image: a repository reference and the digest that fixes its content."""

    reference: Annotated[str, Shape(_REFERENCE)]
    digest: Annotated[str, Shape(_IMAGE_DIGEST)]


@dataclass(frozen=True, slots=True)
class Runpodctl:
    """The pod CLI: the version line it prints and the SHA-256 of its binary."""

    version: Annotated[str, Shape(_RUNPODCTL_VERSION)]
    sha256: Annotated[str, Shape(_BINARY_DIGEST)]


@dataclass(frozen=True, slots=True)
class Pysbd:
    """The sentence splitter's version, as its package metadata and the lockfile give it."""

    version: Annotated[str, Shape(_PACKAGE_VERSION)]


@dataclass(frozen=True, slots=True)
class Tools:
    """The tool pins, one table each."""

    runpodctl: Runpodctl
    pysbd: Pysbd


@dataclass(frozen=True, slots=True)
class PlatformSpec:
    """``platform.toml`` as a frozen value."""

    spec_version: int
    image: Image
    tools: Tools


def load_text(text: str, *, file: str) -> PlatformSpec:
    """The spec ``text`` holds, or the kernel's ``SpecRefusal`` naming ``file``."""
    return load_spec(text, PlatformSpec, file=file, versions=VERSIONS)


def load(path: Path) -> PlatformSpec:
    """The spec the file at ``path`` holds, or the kernel's ``SpecRefusal`` naming it."""
    return load_spec_file(path, PlatformSpec, versions=VERSIONS)


def digest(spec: PlatformSpec) -> str:
    """The spec's digest: SHA-256 of its canonical bytes under ``FAMILY``."""
    return spec_digest(FAMILY, spec)


def main(argv: Sequence[str] | None = None) -> int:
    """Print the digest of the spec file named on the command line; a refusal is the error."""
    parser = argparse.ArgumentParser(description="Print the digest of a platform spec file.")
    parser.add_argument("file", type=Path, help="the platform.toml to load and digest")
    arguments = parser.parse_args(argv)
    print(digest(load(arguments.file)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
