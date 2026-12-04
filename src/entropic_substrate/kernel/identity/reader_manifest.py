"""Reader manifest value types and the canonical encoding of the reader identity.

Two readers admit artifacts by an identity of the code that wrote them: the checkpoint
reader binds a set of source files plus the Python and torch strings, the source reader
binds a smaller set plus the Python and pysbd strings. Each layer declares which of its
own files belong to which family as a :class:`LayerManifest`. The composition root reads
the declared files once and hands the digests to :func:`compose_identity`, which returns
one frozen :class:`ReaderIdentity`. This module is pure: it never opens a file, never
imports a member and never imports torch or pysbd.

Canonical bytes (stated here so a later horizon can reproduce them)::

    E(v) = json.dumps(v, ensure_ascii=True, allow_nan=False, sort_keys=False,
                      separators=(",", ":")).encode("ascii")
    H(v) = sha256(E(v)).hexdigest()

Values are lists of strings only: no dicts, numbers or None. With ``L`` a layer name,
``N`` a member's dotted name without the package prefix, ``D`` the lowercase 64-hex
SHA-256 of the member file's bytes and ``F`` the member's family labels in the fixed
order of :data:`FAMILIES`, filtered to its membership and never empty::

    manifest digest = H([MANIFEST_FAMILY, [[L, [[N, D, [F, ...]], ...]], ...]])
    checkpoint id   = H([CHECKPOINT_FAMILY, python, torch, [[N, D], ...]])
    source id       = H([SOURCE_FAMILY, python, pysbd, [[N, D], ...]])

The id rows are the members whose ``F`` holds that family's label, in composed order.
Rows are hashed in the order they were declared. Nothing here sorts: a declared order
that is not strictly ascending by dotted name is refused by name, so a reordering is a
visible edit, never a silent no-op. Exclusion rows are review metadata and enter no
digest. The regime strings enter only the two written ids, never the manifest digest.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path, PurePosixPath
from typing import Final, cast

MANIFEST_FAMILY: Final = "reader-manifest-v1"
CHECKPOINT_FAMILY: Final = "reader-identity-checkpoint-v1"
SOURCE_FAMILY: Final = "reader-identity-source-v1"

# The fixed order family labels appear in inside a row's family list.
FAMILIES: Final = (CHECKPOINT_FAMILY, SOURCE_FAMILY)
CHECKPOINT_ONLY: Final = (CHECKPOINT_FAMILY,)
BOTH_FAMILIES: Final = FAMILIES

# The closed reasons a first-party module a member imports may be recorded as an
# exclusion rather than a member (operator ruling D32).
EXCLUSION_CATEGORIES: Final = (
    "port",
    "names-only vocabulary",
    "logging",
    "tracking mirror",
    "transport of digest-addressed bytes",
    "host-side value off the read path",
)

_HEX64 = re.compile(r"[0-9a-f]{64}")


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{label} must be a nonblank string")
    return value


def _digest(value: object, label: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise ValueError(f"{label} must be 64 lowercase hex characters")
    return value


def _families(value: object, label: str) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{label} families must be a tuple")
    labels = tuple(value)  # pyright: ignore[reportUnknownArgumentType]
    if not labels or any(item not in FAMILIES for item in labels):
        raise ValueError(f"{label} families must be a nonempty subset of {FAMILIES}")
    if labels != tuple(item for item in FAMILIES if item in labels):
        raise ValueError(f"{label} families must be unique and in the fixed family order")
    return labels


def _use_surface(value: object, label: str) -> tuple[str, ...]:
    """Admit the names members bind from an excluded module: nonempty, identifiers, ascending."""
    if type(value) is not tuple:
        raise TypeError(f"{label} names must be a tuple")
    names = tuple(value)  # pyright: ignore[reportUnknownArgumentType]
    if not names or any(type(name) is not str or not name.isidentifier() for name in names):
        raise ValueError(f"{label} names must be a nonempty tuple of identifiers")
    if any(left >= right for left, right in pairwise(names)):
        raise ValueError(f"{label} names must be strictly ascending")
    return names


def validate_member_path(path: object) -> str:
    """Admit one relative POSIX path to a Python file below a layer directory."""
    text = _text(path, "member path")
    pure = PurePosixPath(text)
    if (
        "\\" in text
        or pure.is_absolute()
        or ".." in pure.parts
        or pure.as_posix() != text
        or pure.suffix != ".py"
    ):
        raise ValueError(f"member path {text!r} must be a normalized relative path to a .py file")
    return text


def derive_member_name(layer: str, path: str) -> str:
    """Derive the hashed dotted name from a layer and a path, never written twice.

    Strip ``.py``, turn ``/`` into ``.``, map ``x/__init__.py`` to ``x`` and prefix the
    layer, so ``sentence/__init__.py`` in layer ``core`` is ``core.sentence``.
    """
    parts = list(PurePosixPath(validate_member_path(path)).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    if not parts:
        raise ValueError(f"member path {path!r} names the layer package itself")
    return ".".join((_text(layer, "layer"), *parts))


@dataclass(frozen=True, slots=True)
class MemberRow:
    """One file of a layer a reader binds, with the families that bind it."""

    path: str
    families: tuple[str, ...]

    def __post_init__(self) -> None:
        validate_member_path(self.path)
        _families(self.families, f"member {self.path!r}")


@dataclass(frozen=True, slots=True)
class ExclusionRow:
    """A first-party module a member imports that is deliberately not a member.

    An exclusion is a claim about what members USE from a module, so ``names`` declares
    that use surface: the strictly ascending tuple of every name any member binds from it.
    ``reviewed_digest`` is the SHA-256 of the file's bytes as last reviewed under ruling D32;
    only the rows whose verdict hangs on a judgment carry one. Neither field enters any
    digest of the reader identity.
    """

    path: str
    category: str
    reason: str
    names: tuple[str, ...]
    reviewed_digest: str | None = None

    def __post_init__(self) -> None:
        validate_member_path(self.path)
        if self.category not in EXCLUSION_CATEGORIES:
            raise ValueError(f"exclusion {self.path!r} category must be one of the closed six")
        _text(self.reason, f"exclusion {self.path!r} reason")
        _use_surface(self.names, f"exclusion {self.path!r}")
        if self.reviewed_digest is not None:
            _digest(self.reviewed_digest, f"exclusion {self.path!r} reviewed digest")


@dataclass(frozen=True, slots=True)
class LayerManifest:
    """What one layer declares: its own members, in stated order, and its exclusions.

    ``directory`` is the layer package directory, resolved by the declaring module from
    its own ``__file__``; every row is relative to it.
    """

    layer: str
    directory: Path
    members: tuple[MemberRow, ...]
    exclusions: tuple[ExclusionRow, ...] = ()

    def __post_init__(self) -> None:
        _text(self.layer, "layer")
        # runtime guard: the annotation alone is not enforced
        if not isinstance(cast(object, self.directory), Path):
            raise TypeError(f"layer {self.layer!r} directory must be a Path")
        names = [derive_member_name(self.layer, row.path) for row in self.members]
        if len(set(names)) != len(names):
            raise ValueError(f"layer {self.layer!r} names a member twice")
        if names != sorted(names):
            raise ValueError(f"layer {self.layer!r} rows are not in ascending dotted-name order")
        excluded = [derive_member_name(self.layer, row.path) for row in self.exclusions]
        if len(set(excluded)) != len(excluded):
            raise ValueError(f"layer {self.layer!r} excludes a module twice")
        if excluded != sorted(excluded):
            raise ValueError(f"layer {self.layer!r} exclusions are not in ascending order")
        if set(excluded) & set(names):
            raise ValueError(f"layer {self.layer!r} lists a module as both member and exclusion")

    @property
    def member_names(self) -> tuple[str, ...]:
        return tuple(derive_member_name(self.layer, row.path) for row in self.members)

    @property
    def exclusion_names(self) -> tuple[str, ...]:
        return tuple(derive_member_name(self.layer, row.path) for row in self.exclusions)


@dataclass(frozen=True, slots=True)
class MemberDigest:
    """A declared member with the SHA-256 of its file bytes, read by the root."""

    name: str
    sha256: str
    families: tuple[str, ...]

    def __post_init__(self) -> None:
        _text(self.name, "member name")
        _digest(self.sha256, f"member {self.name!r} digest")
        _families(self.families, f"member {self.name!r}")


@dataclass(frozen=True, slots=True)
class LayerDigests:
    """One layer's members with their digests, in the order the layer declared."""

    layer: str
    members: tuple[MemberDigest, ...]

    def __post_init__(self) -> None:
        _text(self.layer, "layer")
        prefix = f"{self.layer}."
        names = [member.name for member in self.members]
        if any(not name.startswith(prefix) for name in names):
            raise ValueError(f"layer {self.layer!r} holds a member of another layer")
        if len(set(names)) != len(names):
            raise ValueError(f"layer {self.layer!r} holds a member twice")
        if names != sorted(names):
            raise ValueError(f"layer {self.layer!r} members are not in ascending order")


def encode(value: object) -> bytes:
    """The canonical bytes ``E(v)`` of a list-of-strings value."""
    return json.dumps(
        value, ensure_ascii=True, allow_nan=False, sort_keys=False, separators=(",", ":")
    ).encode("ascii")


def _hash(value: object) -> str:
    return hashlib.sha256(encode(value)).hexdigest()


def _checked(layers: Sequence[LayerDigests]) -> tuple[LayerDigests, ...]:
    admitted = tuple(layers)
    if not admitted or any(type(layer) is not LayerDigests for layer in admitted):
        raise TypeError("a reader identity composes LayerDigests values")
    seen = [layer.layer for layer in admitted]
    if len(set(seen)) != len(seen):
        raise ValueError("a layer appears twice in one composition")
    names = [member.name for layer in admitted for member in layer.members]
    if len(set(names)) != len(names):
        raise ValueError("a member name appears twice in one composition")
    return admitted


def manifest_digest(layers: Sequence[LayerDigests]) -> str:
    """The regime-free digest of the whole declared shape and every member's bytes."""
    admitted = _checked(layers)
    return _hash(
        [
            MANIFEST_FAMILY,
            [
                [
                    layer.layer,
                    [[m.name, m.sha256, list(m.families)] for m in layer.members],
                ]
                for layer in admitted
            ],
        ]
    )


def _family_rows(layers: Sequence[LayerDigests], family: str) -> list[list[str]]:
    return [
        [member.name, member.sha256]
        for layer in layers
        for member in layer.members
        if family in member.families
    ]


def checkpoint_id(layers: Sequence[LayerDigests], *, python: str, torch: str) -> str:
    """The id written into a checkpoint: its family's members plus the Python and torch strings."""
    admitted = _checked(layers)
    rows = _family_rows(admitted, CHECKPOINT_FAMILY)
    if not rows:
        raise ValueError("the checkpoint family has no members")
    return _hash(
        [CHECKPOINT_FAMILY, _text(python, "python string"), _text(torch, "torch string"), rows]
    )


def source_id(layers: Sequence[LayerDigests], *, python: str, pysbd: str) -> str:
    """The id written into a source capture: its family's members plus Python and pysbd strings."""
    admitted = _checked(layers)
    rows = _family_rows(admitted, SOURCE_FAMILY)
    if not rows:
        raise ValueError("the source family has no members")
    return _hash(
        [SOURCE_FAMILY, _text(python, "python string"), _text(pysbd, "pysbd string"), rows]
    )


@dataclass(frozen=True, slots=True)
class ReaderIdentity:
    """The composed identity the two readers are handed: one digest and two written ids."""

    manifest_digest: str
    checkpoint_id: str
    source_id: str

    def __post_init__(self) -> None:
        _digest(self.manifest_digest, "manifest digest")
        _digest(self.checkpoint_id, "checkpoint id")
        _digest(self.source_id, "source id")


def compose_identity(
    layers: Sequence[LayerDigests], *, python: str, torch: str, pysbd: str
) -> ReaderIdentity:
    """Compose the frozen identity from the declared layers and the measured regime strings."""
    admitted = _checked(layers)
    return ReaderIdentity(
        manifest_digest=manifest_digest(admitted),
        checkpoint_id=checkpoint_id(admitted, python=python, torch=torch),
        source_id=source_id(admitted, python=python, pysbd=pysbd),
    )


def admit_readers(value: object, *, parameter: str) -> ReaderIdentity:
    """Refuse anything but a :class:`ReaderIdentity`, naming the parameter that carried it."""
    if type(value) is not ReaderIdentity:
        raise TypeError(f"{parameter} must be a ReaderIdentity")
    return value
