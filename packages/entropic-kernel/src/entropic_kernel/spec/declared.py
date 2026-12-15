"""A declared schema: a closed set of field types read from frozen slotted dataclasses.

A schema is a dataclass. Each field is one of:

* ``str``, ``int`` or ``bool``, compared by exact type: a ``bool`` is never an ``int``;
* ``Annotated[str, Shape(pattern)]``: a string that must match ``pattern`` in whole
  (``re.fullmatch``, never a ``$`` anchor, which accepts a trailing newline);
* another schema dataclass, which is a table.

Nothing else is a declaration. ``Any``, ``object``, an optional, a float and an unparametrized
container are refused here as a ``Reason.SCHEMA`` refusal and are never read as accept-anything.
A schema class must be frozen, slotted and keep its generated constructor, and no field may
carry a default, be left out of
``__init__`` or be an ``InitVar``: the loader supplies every value from the file or refuses, so a
default would be a value the file never wrote, and an init-only variable is a constructor
argument that is no field, so no key of the file could supply it. The TOML key of a field is
its own name.
"""

from __future__ import annotations

import dataclasses
import re
import typing
from dataclasses import dataclass

from .refusal import Reason, SpecRefusal

__all__ = ["Scalar", "Shape", "Table", "resolve"]

_KINDS: tuple[type, ...] = (str, int, bool)


@dataclass(frozen=True, slots=True)
class Shape:
    """A string field's whole-match pattern."""

    pattern: str


@dataclass(frozen=True, slots=True)
class Scalar:
    """One declared scalar: its key, its exact type and the shape it must have, if any."""

    name: str
    kind: type
    shape: re.Pattern[str] | None


@dataclass(frozen=True, slots=True)
class Table:
    """One declared table: the class that holds it and its fields in declaration order."""

    name: str
    cls: type
    fields: tuple[Scalar | Table, ...]


def _refuse(file: str, path: tuple[str, ...], detail: str) -> SpecRefusal:
    return SpecRefusal(file=file, key_path=path, reason=Reason.SCHEMA, detail=detail)


def _scalar(hint: object, name: str, path: tuple[str, ...], file: str) -> Scalar | None:
    """The scalar a hint declares, ``None`` when the hint is not a scalar, a refusal if bent."""
    if typing.get_origin(hint) is typing.Annotated:
        base, *extras = typing.get_args(hint)
        if base is not str:
            raise _refuse(file, path, f"a Shape annotates str only, not {base!r}")
        if len(extras) != 1 or type(extras[0]) is not Shape:
            raise _refuse(file, path, f"one Shape is the only annotation, not {extras!r}")
        try:
            return Scalar(name, str, re.compile(extras[0].pattern))
        except re.error as error:
            raise _refuse(file, path, f"the shape pattern does not compile: {error}") from error
    for kind in _KINDS:
        if hint is kind:
            return Scalar(name, kind, None)
    return None


def _table(
    cls: object, name: str, path: tuple[str, ...], file: str, stack: tuple[type, ...]
) -> Table:
    if not isinstance(cls, type) or not dataclasses.is_dataclass(cls):
        raise _refuse(file, path, f"{cls!r} is not a dataclass, a scalar or a table")
    if cls in stack:
        raise _refuse(file, path, f"{cls.__name__} contains itself")
    params: object = getattr(cls, "__dataclass_params__", None)
    if getattr(params, "frozen", False) is not True or "__slots__" not in vars(cls):
        raise _refuse(file, path, f"{cls.__name__} must be a frozen, slotted dataclass")
    if getattr(params, "init", False) is not True:
        # init=False on the class leaves __init__ to object, which takes no arguments, while each
        # field still reads init=True. MEASURED 2026-12-10, Python 3.12.15 (CodeRabbit loop 2).
        raise _refuse(file, path, f"{cls.__name__} must keep its generated constructor")
    try:
        hints = typing.get_type_hints(cls, include_extras=True)
    except (NameError, TypeError) as error:
        raise _refuse(
            file, path, f"the annotations of {cls.__name__} do not resolve: {error}"
        ) from error
    for declared, annotation in hints.items():
        # dataclasses.fields never lists an InitVar, yet the constructor requires it: a schema
        # holding one would resolve and then fail in the build with a bare TypeError. MEASURED
        # 2026-12-10, Python 3.12.15 (CodeRabbit local review).
        if annotation is dataclasses.InitVar or isinstance(annotation, dataclasses.InitVar):
            raise _refuse(
                file, (*path, declared), "an init-only variable is never a key of the file"
            )
    fields: list[Scalar | Table] = []
    for field in dataclasses.fields(cls):
        here = (*path, field.name)
        if (
            field.default is not dataclasses.MISSING
            or field.default_factory is not dataclasses.MISSING
            or not field.init
        ):
            raise _refuse(file, here, "a declared field has no default and is part of __init__")
        hint = hints[field.name]
        scalar = _scalar(hint, field.name, here, file)
        fields.append(scalar or _table(hint, field.name, here, file, (*stack, cls)))
    return Table(name, cls, tuple(fields))


def resolve(cls: type, *, file: str) -> Table:
    """The root table a schema class declares, or a ``Reason.SCHEMA`` refusal naming why not."""
    root = _table(cls, "", (), file, ())
    version = [item for item in root.fields if item.name == "spec_version"]
    if len(version) != 1 or not isinstance(version[0], Scalar) or version[0].kind is not int:
        raise _refuse(file, ("spec_version",), "the root declares spec_version as an int")
    if version[0].shape is not None:
        raise _refuse(file, ("spec_version",), "spec_version carries no shape")
    return root
