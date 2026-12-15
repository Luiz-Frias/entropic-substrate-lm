"""The one typed refusal of a spec, and the closed vocabulary of reasons it carries.

Every way a spec file can be refused surfaces as ``SpecRefusal``: the decode and the
duplicate refusals, the structure and type refusals, the shape refusals of a declared
pattern, and a schema that cannot be honoured. It names the file, the key path and the
reason class, so a reader of a red run learns which file, which key and which kind of
fault without parsing prose. There is no second exception type for a spec file.

The reason is a class, never a message to be matched: ``Reason`` is a closed ``StrEnum``.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = ["Reason", "SpecRefusal", "dotted"]

_BARE_KEY = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")


class Reason(StrEnum):
    """Why a spec was refused."""

    UNREADABLE = "unreadable"
    DECODE = "decode"
    DUPLICATE = "duplicate"
    UNDECLARED = "undeclared"
    MISSING = "missing"
    NON_FINITE = "non_finite"
    TEMPORAL = "temporal"
    TYPE = "type"
    SHAPE = "shape"
    UNLISTED_VERSION = "unlisted_version"
    SCHEMA = "schema"


def dotted(key_path: tuple[str, ...]) -> str:
    """The key path as one dotted string; a key with a dot or a space is quoted."""
    parts = [part if part and set(part) <= _BARE_KEY else repr(part) for part in key_path]
    return ".".join(parts) if parts else "<document>"


class SpecRefusal(Exception):
    """A spec was refused: the file, the key path, the reason class and the detail."""

    def __init__(
        self, *, file: str, key_path: tuple[str, ...], reason: Reason, detail: str
    ) -> None:
        self.file = file
        self.key_path = key_path
        self.reason = reason
        self.detail = detail
        super().__init__(f"{file}: {dotted(key_path)}: {reason.value}: {detail}")
