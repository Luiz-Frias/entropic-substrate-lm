"""The strict loader: TOML text and a declared schema in, a frozen value or one refusal out.

``load_spec`` returns the schema's frozen, slotted dataclass built from the file's own values,
or raises ``SpecRefusal``. It never returns a partial value, never defaults a key, never
coerces a type and reads no environment variable. An accepted value always comes from one
``tomllib.loads`` of the unmodified text.

Refusal precedence is fixed, so one input always gives the same key path and reason class:

1. the text does not parse: a duplicate key or table (``Reason.DUPLICATE``, key path from
   ``duplicates.locate``) or any other decode fault (``Reason.DECODE``), the parser's own
   ``ValueError`` past the integer digit limit and its ``RecursionError`` on deep nesting
   included;
2. the ``spec_version`` gate, before any key set is read: missing, then the value checks
   below, then not one of the versions the caller enumerates in code
   (``Reason.UNLISTED_VERSION``), so a future version is refused as a version and never as an
   undeclared key of this one;
3. each table, depth first, from the root: its undeclared keys in sorted order, then its
   missing keys in declaration order, then each declared key in declaration order, a table
   recursing and a scalar meeting the value checks.

The value checks of a scalar, in order: a non-finite float (``Reason.NON_FINITE``, ``1e400``
included, which the parser reads as ``inf``); a date, a time or a datetime
(``Reason.TEMPORAL``); an exact-type mismatch (``Reason.TYPE``); a string that is not the
whole of its declared shape (``Reason.SHAPE``).
"""

from __future__ import annotations

import datetime
import math
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from .declared import Scalar, Table, resolve
from .duplicates import locate
from .refusal import Reason, SpecRefusal

__all__ = ["load_spec", "load_spec_file"]

VERSION_KEY = "spec_version"
# An integer wider than this is named by its width and never converted to decimal digits: the
# conversion raises ValueError past the interpreter's digit limit, and a hexadecimal literal of
# any width is a valid version to refuse. MEASURED 2026-12-10, Python 3.12.15 (CodeRabbit loop 2).
_SHOWN_BITS = 64


def _shown(value: object) -> str:
    """A diagnostic spelling of ``value``: an oversized integer is told by its width."""
    if isinstance(value, int) and value.bit_length() > _SHOWN_BITS:
        return f"an integer of {value.bit_length()} bits"
    return repr(value)


def _refuse(file: str, path: tuple[str, ...], reason: Reason, detail: str) -> SpecRefusal:
    return SpecRefusal(file=file, key_path=path, reason=reason, detail=detail)


def _check_scalar(value: object, field: Scalar, path: tuple[str, ...], file: str) -> None:
    if type(value) is float and not math.isfinite(value):
        raise _refuse(file, path, Reason.NON_FINITE, f"{value!r} is not a finite number")
    if isinstance(value, (datetime.date, datetime.time)):
        raise _refuse(file, path, Reason.TEMPORAL, f"a {type(value).__name__} is not admitted")
    if type(value) is not field.kind:
        message = f"declared {field.kind.__name__}, found {type(value).__name__}"
        raise _refuse(file, path, Reason.TYPE, message)
    if field.shape is not None and field.shape.fullmatch(str(value)) is None:
        message = f"does not match the whole of the declared shape {field.shape.pattern!r}"
        raise _refuse(file, path, Reason.SHAPE, message)


def _build(table: Table, data: object, path: tuple[str, ...], file: str) -> object:
    if type(data) is not dict:
        raise _refuse(file, path, Reason.TYPE, f"declared a table, found {type(data).__name__}")
    # cast: the parser's table is a dict of str keys; the exact-type test above is the guard.
    found = cast("dict[str, object]", data)
    declared = {item.name for item in table.fields}
    for key in sorted(found):
        if key not in declared:
            raise _refuse(file, (*path, key), Reason.UNDECLARED, "the schema declares no such key")
    for item in table.fields:
        if item.name not in found:
            raise _refuse(file, (*path, item.name), Reason.MISSING, "a declared key is absent")
    values: dict[str, object] = {}
    for item in table.fields:
        here = (*path, item.name)
        if isinstance(item, Table):
            values[item.name] = _build(item, found[item.name], here, file)
        else:
            _check_scalar(found[item.name], item, here, file)
            values[item.name] = found[item.name]
    try:
        return table.cls(**values)
    except TypeError as error:
        # The one call that runs schema code. A class body that defines its own __init__ keeps
        # it whatever init says, so a constructor that does not take the declared fields is the
        # schema's fault, never the file's. MEASURED 2026-12-10, Python 3.12.15 (CodeRabbit loop 3).
        message = f"{table.cls.__name__} cannot be built from its declared fields: {error}"
        raise _refuse(file, path, Reason.SCHEMA, message) from error


def _gate(root: Table, data: dict[str, object], versions: Sequence[int], file: str) -> None:
    path = (VERSION_KEY,)
    if VERSION_KEY not in data:
        raise _refuse(file, path, Reason.MISSING, "a declared key is absent")
    field = next(
        item for item in root.fields if isinstance(item, Scalar) and item.name == VERSION_KEY
    )
    _check_scalar(data[VERSION_KEY], field, path, file)
    if data[VERSION_KEY] not in versions:
        message = f"{_shown(data[VERSION_KEY])} is not one of {tuple(versions)!r}"
        raise _refuse(file, path, Reason.UNLISTED_VERSION, message)


def load_spec[T](text: str, schema: type[T], *, file: str, versions: Sequence[int]) -> T:
    """The frozen ``schema`` value ``text`` holds, or a ``SpecRefusal`` saying why not."""
    root = resolve(schema, file=file)
    if not versions or any(type(version) is not int for version in versions):
        raise _refuse(file, (VERSION_KEY,), Reason.SCHEMA, "versions are a non-empty tuple of int")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        duplicate = locate(text)
        if duplicate is None:
            raise _refuse(file, (), Reason.DECODE, str(error)) from error
        raise _refuse(file, duplicate, Reason.DUPLICATE, str(error)) from error
    except (ValueError, RecursionError) as error:
        # The parser converts its own syntax faults to TOMLDecodeError (caught above, a
        # ValueError subclass) and nothing else. MEASURED 2026-12-10, Python 3.12.15: an integer
        # of 5000 digits raised a bare ValueError from int() past the interpreter's digit limit,
        # and 20000 nested arrays raised RecursionError. Both are text the parser could not
        # read, so both are a decode refusal, never a second exception type for a spec file.
        raise _refuse(file, (), Reason.DECODE, f"{type(error).__name__}: {error}") from error
    _gate(root, data, versions, file)
    value = _build(root, data, (), file)
    if not isinstance(value, schema):
        message = f"built {type(value).__name__}, not {schema.__name__}"
        raise _refuse(file, (), Reason.SCHEMA, message)
    return value


def load_spec_file[T](path: Path, schema: type[T], *, versions: Sequence[int]) -> T:
    """``load_spec`` over the UTF-8 file at ``path``; the refusals name ``str(path)``."""
    file = str(path)
    try:
        text = path.read_bytes().decode("utf-8")
    except OSError as error:
        raise _refuse(file, (), Reason.UNREADABLE, str(error)) from error
    except UnicodeDecodeError as error:
        raise _refuse(file, (), Reason.DECODE, f"not UTF-8: {error}") from error
    return load_spec(text, schema, file=file, versions=versions)
