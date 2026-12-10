"""One canonical byte scheme for a frozen spec value, and the digest bound to a family.

The scheme is named by ``SCHEME``. Its domain is exactly: ``str``, ``int``, ``bool``, a
``list`` or ``tuple`` of values, a mapping with ``str`` keys, and a dataclass instance, which
is read field by field under its own field names. Anything else (a float, ``None``, a set, a
subclass of ``int`` or ``str``) is refused by ``to_plain`` with a ``TypeError`` naming the
path: a value the scheme does not name has no canonical bytes, and a type edit such as ``1``
to ``"1"`` or ``True`` to ``1`` always changes them.

The bytes are ``json.dumps`` with ``allow_nan=False``, ``ensure_ascii=True``, the separators
``(",", ":")`` and ``sort_keys=True``. On the shared domain they equal what the residue's
``canonical_json`` writes; ``tests/repo`` pins that from the root tier, because this member
never imports the residue.

The digest is the SHA-256 of the scheme's bytes over one envelope, a mapping with exactly two
keys, ``family`` and ``value``. The envelope is the family binding: two families holding equal
content write different bytes, and no family name can be read as part of the value, because
the family sits in its own string. The preimage is the validated value alone, never file
bytes, a path or any provenance, and its keys are the spec's own key names.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Final, cast

__all__ = ["SCHEME", "canonical_json", "spec_digest", "to_plain"]

SCHEME: Final = "kernel-canonical-json-v1"


def to_plain(value: object, *, path: tuple[str, ...] = ()) -> object:
    """The value as plain JSON containers, or a ``TypeError`` naming where the scheme ends."""
    kind = type(value)
    if kind is str or kind is int or kind is bool:
        return value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: to_plain(getattr(value, field.name), path=(*path, field.name))
            for field in dataclasses.fields(value)
        }
    if isinstance(value, Mapping):
        plain: dict[str, object] = {}
        # cast: isinstance narrows to Mapping[Unknown, Unknown]; each key is checked below.
        mapping = cast("Mapping[object, object]", value)
        for key, item in mapping.items():
            if type(key) is not str:
                message = f"{'.'.join(path) or '<value>'}: a key of type {type(key).__name__}"
                raise TypeError(message)
            plain[key] = to_plain(item, path=(*path, key))
        return plain
    if isinstance(value, (list, tuple)):
        # cast: isinstance narrows to list[Unknown] | tuple[Unknown, ...]; each item is converted.
        sequence = cast("Sequence[object]", value)
        return [to_plain(item, path=(*path, str(index))) for index, item in enumerate(sequence)]
    message = f"{'.'.join(path) or '<value>'}: {kind.__name__} is outside the scheme {SCHEME}"
    raise TypeError(message)


def canonical_json(value: object) -> str:
    """The canonical text of ``value`` under the scheme."""
    return json.dumps(
        to_plain(value),
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def spec_digest(family: str, value: object) -> str:
    """Bare lowercase 64-hex SHA-256 of the scheme's bytes over ``{family, value}``."""
    if type(family) is not str or not family:
        message = "a family is a non-empty str"
        raise TypeError(message)
    envelope = {"family": family, "value": to_plain(value)}
    return hashlib.sha256(canonical_json(envelope).encode("utf-8")).hexdigest()
