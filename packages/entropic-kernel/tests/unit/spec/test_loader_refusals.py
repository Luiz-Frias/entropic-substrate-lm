"""Every refusal class of the strict loader, each with a control that differs only in the fault.

A refusal must name the file, the key path and the reason class; the control beside it is the
same text with the refused thing mended, and it loads. A refusal with no control would pass
for any reason at all.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import pytest

from entropic_kernel.spec.declared import Shape
from entropic_kernel.spec.duplicates import locate
from entropic_kernel.spec.loader import load_spec, load_spec_file
from entropic_kernel.spec.refusal import Reason, SpecRefusal


@dataclass(frozen=True, slots=True)
class Inner:
    name: str
    count: int
    flag: bool


@dataclass(frozen=True, slots=True)
class Sample:
    spec_version: int
    title: Annotated[str, Shape(r"[a-z]+")]
    inner: Inner


@dataclass(frozen=True, slots=True)
class Leaf:
    value: int


@dataclass(frozen=True, slots=True)
class Branch:
    leaf: Leaf
    note: str


@dataclass(frozen=True, slots=True)
class Tree:
    spec_version: int
    branch: Branch


SAMPLE_TEXT = """\
spec_version = 1
title = "alpha"

[inner]
name = "first"
count = 3
flag = true
"""

TREE_TEXT = """\
spec_version = 1

[branch]
note = "n"

[branch.leaf]
value = 7
"""

SAMPLE_VALUE = Sample(1, "alpha", Inner("first", 3, True))

FILE = "sample.toml"
VERSIONS = (1,)


def attempt(text: str, schema: type = Sample, versions: tuple[int, ...] = VERSIONS) -> object:
    return load_spec(text, schema, file=FILE, versions=versions)


def refused(text: str, schema: type = Sample, versions: tuple[int, ...] = VERSIONS) -> SpecRefusal:
    with pytest.raises(SpecRefusal) as raised:
        attempt(text, schema, versions)
    return raised.value


def mend(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, old
    return text.replace(old, new)


def test_the_valid_text_loads_into_a_frozen_slotted_value() -> None:
    value = attempt(SAMPLE_TEXT)
    assert value == SAMPLE_VALUE
    assert not hasattr(value, "__dict__")
    with pytest.raises(AttributeError):
        value.title = "other"  # type: ignore[attr-defined]  # frozen: the write is the test


# (id, refused text, mended text, key path, reason)
CASES: list[tuple[str, str, str, tuple[str, ...], Reason]] = [
    (
        "duplicate-top-level-key",
        mend(SAMPLE_TEXT, 'title = "alpha"\n', 'title = "alpha"\ntitle = "beta"\n'),
        SAMPLE_TEXT,
        ("title",),
        Reason.DUPLICATE,
    ),
    (
        "duplicate-key-in-table",
        mend(SAMPLE_TEXT, "count = 3\n", "count = 3\ncount = 4\n"),
        SAMPLE_TEXT,
        ("inner", "count"),
        Reason.DUPLICATE,
    ),
    (
        "duplicate-table",
        SAMPLE_TEXT + '\n[inner]\nname = "second"\n',
        SAMPLE_TEXT,
        ("inner",),
        Reason.DUPLICATE,
    ),
    (
        "undeclared-top-level-key",
        mend(SAMPLE_TEXT, 'title = "alpha"\n', 'title = "alpha"\nextra = 1\n'),
        SAMPLE_TEXT,
        ("extra",),
        Reason.UNDECLARED,
    ),
    (
        "undeclared-key-in-table",
        mend(SAMPLE_TEXT, "flag = true\n", "flag = true\nextra = 1\n"),
        SAMPLE_TEXT,
        ("inner", "extra"),
        Reason.UNDECLARED,
    ),
    (
        "undeclared-table",
        SAMPLE_TEXT + "\n[other]\nvalue = 1\n",
        SAMPLE_TEXT,
        ("other",),
        Reason.UNDECLARED,
    ),
    (
        "missing-top-level-key",
        mend(SAMPLE_TEXT, 'title = "alpha"\n', ""),
        SAMPLE_TEXT,
        ("title",),
        Reason.MISSING,
    ),
    (
        "missing-key-in-table",
        mend(SAMPLE_TEXT, 'name = "first"\n', ""),
        SAMPLE_TEXT,
        ("inner", "name"),
        Reason.MISSING,
    ),
    (
        "missing-table",
        SAMPLE_TEXT.split("\n[inner]")[0] + "\n",
        SAMPLE_TEXT,
        ("inner",),
        Reason.MISSING,
    ),
    *[
        (
            f"non-finite-{token.replace('+', 'plus').replace('-', 'minus')}",
            mend(SAMPLE_TEXT, "count = 3", f"count = {token}"),
            SAMPLE_TEXT,
            ("inner", "count"),
            Reason.NON_FINITE,
        )
        for token in ("inf", "+inf", "-inf", "nan", "+nan", "-nan", "1e400", "-1e400")
    ],
    *[
        (
            f"temporal-{name}",
            mend(SAMPLE_TEXT, "count = 3", f"count = {token}"),
            SAMPLE_TEXT,
            ("inner", "count"),
            Reason.TEMPORAL,
        )
        for name, token in (
            ("date", "1979-05-27"),
            ("time", "07:32:00"),
            ("datetime-utc", "1979-05-27T07:32:00Z"),
            ("datetime-offset", "1979-05-27T00:32:00-07:00"),
            ("datetime-local", "1979-05-27T07:32:00"),
        )
    ],
    (
        "date-where-a-string-is-declared",
        mend(SAMPLE_TEXT, 'name = "first"', "name = 1979-05-27"),
        SAMPLE_TEXT,
        ("inner", "name"),
        Reason.TEMPORAL,
    ),
    (
        "boolean-where-an-integer-is-declared",
        mend(SAMPLE_TEXT, "count = 3", "count = true"),
        SAMPLE_TEXT,
        ("inner", "count"),
        Reason.TYPE,
    ),
    (
        "float-where-an-integer-is-declared",
        mend(SAMPLE_TEXT, "count = 3", "count = 3.0"),
        SAMPLE_TEXT,
        ("inner", "count"),
        Reason.TYPE,
    ),
    (
        "float-where-a-string-is-declared",
        mend(SAMPLE_TEXT, 'name = "first"', "name = 1.5"),
        SAMPLE_TEXT,
        ("inner", "name"),
        Reason.TYPE,
    ),
    (
        "integer-where-a-string-is-declared",
        mend(SAMPLE_TEXT, 'name = "first"', "name = 5"),
        SAMPLE_TEXT,
        ("inner", "name"),
        Reason.TYPE,
    ),
    (
        "integer-where-a-boolean-is-declared",
        mend(SAMPLE_TEXT, "flag = true", "flag = 1"),
        SAMPLE_TEXT,
        ("inner", "flag"),
        Reason.TYPE,
    ),
    (
        "string-where-an-integer-is-declared",
        mend(SAMPLE_TEXT, "count = 3", 'count = "3"'),
        SAMPLE_TEXT,
        ("inner", "count"),
        Reason.TYPE,
    ),
    (
        "array-where-a-scalar-is-declared",
        mend(SAMPLE_TEXT, "count = 3", "count = [3]"),
        SAMPLE_TEXT,
        ("inner", "count"),
        Reason.TYPE,
    ),
    (
        "scalar-where-a-table-is-declared",
        SAMPLE_TEXT.split("\n[inner]")[0] + "inner = 5\n",
        SAMPLE_TEXT,
        ("inner",),
        Reason.TYPE,
    ),
    (
        "table-where-a-scalar-is-declared",
        mend(SAMPLE_TEXT, 'title = "alpha"', 'title = { x = "alpha" }'),
        SAMPLE_TEXT,
        ("title",),
        Reason.TYPE,
    ),
    (
        "shape-wrong-case",
        mend(SAMPLE_TEXT, 'title = "alpha"', 'title = "Alpha"'),
        SAMPLE_TEXT,
        ("title",),
        Reason.SHAPE,
    ),
    (
        "shape-trailing-newline",
        mend(SAMPLE_TEXT, 'title = "alpha"', 'title = "alpha\\n"'),
        SAMPLE_TEXT,
        ("title",),
        Reason.SHAPE,
    ),
    (
        "shape-empty",
        mend(SAMPLE_TEXT, 'title = "alpha"', 'title = ""'),
        SAMPLE_TEXT,
        ("title",),
        Reason.SHAPE,
    ),
    (
        "version-not-enumerated",
        mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 2"),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.UNLISTED_VERSION,
    ),
    (
        "version-zero",
        mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 0"),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.UNLISTED_VERSION,
    ),
    (
        "version-boolean",
        mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = true"),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.TYPE,
    ),
    (
        "version-float",
        mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 1.0"),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.TYPE,
    ),
    (
        "version-string",
        mend(SAMPLE_TEXT, "spec_version = 1", 'spec_version = "1"'),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.TYPE,
    ),
    (
        "version-not-finite",
        mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = nan"),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.NON_FINITE,
    ),
    (
        "version-missing",
        mend(SAMPLE_TEXT, "spec_version = 1\n", ""),
        SAMPLE_TEXT,
        ("spec_version",),
        Reason.MISSING,
    ),
    (
        "syntax-error",
        mend(SAMPLE_TEXT, 'title = "alpha"', "title = = alpha"),
        SAMPLE_TEXT,
        (),
        Reason.DECODE,
    ),
    (
        "duplicate-inside-one-inline-table",
        mend(SAMPLE_TEXT, 'title = "alpha"', "title = { x = 1, x = 2 }"),
        SAMPLE_TEXT,
        (),
        Reason.DECODE,
    ),
]


@pytest.mark.parametrize(
    ("refused_text", "mended_text", "key_path", "reason"),
    [pytest.param(*case[1:], id=case[0]) for case in CASES],
)
def test_a_refusal_names_the_file_the_key_path_and_the_reason_and_its_control_loads(
    refused_text: str, mended_text: str, key_path: tuple[str, ...], reason: Reason
) -> None:
    refusal = refused(refused_text)
    assert refusal.file == FILE
    assert refusal.key_path == key_path
    assert refusal.reason is reason
    assert FILE in str(refusal)
    assert reason.value in str(refusal)
    assert attempt(mended_text) == SAMPLE_VALUE


def test_a_refusal_in_a_nested_table_names_the_whole_path() -> None:
    duplicate = TREE_TEXT + "\n[branch.leaf]\nvalue = 8\n"
    refusal = refused(duplicate, Tree)
    assert (refusal.key_path, refusal.reason) == (("branch", "leaf"), Reason.DUPLICATE)
    undeclared = mend(TREE_TEXT, "value = 7", "value = 7\nextra = 1")
    refusal = refused(undeclared, Tree)
    assert (refusal.key_path, refusal.reason) == (("branch", "leaf", "extra"), Reason.UNDECLARED)
    assert attempt(TREE_TEXT, Tree) is not None


def test_a_future_version_is_refused_as_a_version_and_never_as_an_undeclared_key() -> None:
    future = mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 2") + "\n[later]\nx = 1\n"
    refusal = refused(future)
    assert (refusal.key_path, refusal.reason) == (("spec_version",), Reason.UNLISTED_VERSION)
    assert attempt(mend(future, "spec_version = 2", "spec_version = 1").split("\n[later]")[0]) == (
        SAMPLE_VALUE
    )


def test_a_version_the_caller_enumerates_loads() -> None:
    later = mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 2")
    assert refused(later).reason is Reason.UNLISTED_VERSION
    value = attempt(later, Sample, (1, 2))
    assert value == Sample(2, "alpha", SAMPLE_VALUE.inner)


def test_the_precedence_is_fixed_undeclared_before_missing_and_the_version_gate_first() -> None:
    both = SAMPLE_TEXT.replace('title = "alpha"\n', "extra = 1\n")
    refusal = refused(both)
    assert (refusal.key_path, refusal.reason) == (("extra",), Reason.UNDECLARED)
    gate_and_value_fault = mend(both, "spec_version = 1", "spec_version = 3")
    refusal = refused(gate_and_value_fault)
    assert (refusal.key_path, refusal.reason) == (("spec_version",), Reason.UNLISTED_VERSION)
    value_fault_first = mend(SAMPLE_TEXT, "count = 3", "count = nan").replace(
        'title = "alpha"', 'title = "ALPHA"'
    )
    refusal = refused(value_fault_first)
    assert (refusal.key_path, refusal.reason) == (("title",), Reason.SHAPE)


def test_a_value_class_is_checked_before_the_type_class() -> None:
    refusal = refused(mend(SAMPLE_TEXT, 'name = "first"', "name = inf"))
    assert refusal.reason is Reason.NON_FINITE
    refusal = refused(mend(SAMPLE_TEXT, 'name = "first"', "name = 07:32:00"))
    assert refusal.reason is Reason.TEMPORAL


def test_an_empty_text_is_refused_as_a_missing_version() -> None:
    refusal = refused("")
    assert (refusal.key_path, refusal.reason) == (("spec_version",), Reason.MISSING)


def test_the_loader_reads_no_environment_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    class Forbidden(dict[str, str]):
        def __getitem__(self, key: str) -> str:
            raise AssertionError(f"the loader read the environment variable {key}")

        def get(self, key: str, default: object = None) -> str:
            raise AssertionError(f"the loader read the environment variable {key}")

        def __contains__(self, key: object) -> bool:
            raise AssertionError("the loader asked the environment")

    with monkeypatch.context() as scope:
        scope.setattr(os, "environ", Forbidden())
        assert attempt(SAMPLE_TEXT) == SAMPLE_VALUE
        assert refused("spec_version = 9\n").reason is Reason.UNLISTED_VERSION


def test_the_file_loader_names_the_path_it_read(tmp_path: Path) -> None:
    good = tmp_path / "good.toml"
    good.write_text(SAMPLE_TEXT, encoding="utf-8")
    assert load_spec_file(good, Sample, versions=VERSIONS) == SAMPLE_VALUE
    bad = tmp_path / "bad.toml"
    bad.write_text(mend(SAMPLE_TEXT, "count = 3", "count = nan"), encoding="utf-8")
    with pytest.raises(SpecRefusal) as raised:
        load_spec_file(bad, Sample, versions=VERSIONS)
    assert raised.value.file == str(bad)
    assert raised.value.reason is Reason.NON_FINITE


def test_a_missing_file_is_refused_as_unreadable_and_bytes_that_are_not_utf8_as_decode(
    tmp_path: Path,
) -> None:
    with pytest.raises(SpecRefusal) as raised:
        load_spec_file(tmp_path / "absent.toml", Sample, versions=VERSIONS)
    assert (raised.value.key_path, raised.value.reason) == ((), Reason.UNREADABLE)
    latin = tmp_path / "latin.toml"
    latin.write_bytes(SAMPLE_TEXT.replace("alpha", "alphé").encode("latin-1"))
    with pytest.raises(SpecRefusal) as raised:
        load_spec_file(latin, Sample, versions=VERSIONS)
    assert (raised.value.key_path, raised.value.reason) == ((), Reason.DECODE)


@pytest.fixture
def digit_limit() -> Iterator[int]:
    """The interpreter's integer digit limit pinned to its smallest non-zero value, then restored.

    The limit is process state (``PYTHONINTMAXSTRDIGITS`` can even disable it), so the test sets
    the one value its text is built against and puts the old one back.
    """
    before = sys.get_int_max_str_digits()
    limit = sys.int_info.str_digits_check_threshold
    sys.set_int_max_str_digits(limit)
    try:
        yield limit
    finally:
        sys.set_int_max_str_digits(before)


def test_an_integer_past_the_digit_limit_is_a_decode_refusal_and_never_a_value_error(
    digit_limit: int,
) -> None:
    """The parser converts its own syntax faults only; ``int()`` past the limit escapes bare.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review): ``tomllib.loads`` of an
    integer of 5000 digits raised ``ValueError: Exceeds the limit (4300 digits) for integer
    string conversion``, which is not a ``TOMLDecodeError``, so a caller that handled
    ``SpecRefusal`` alone missed it. The control is the same text at exactly the limit.
    """
    over = mend(SAMPLE_TEXT, "count = 3", f"count = {'9' * (digit_limit + 1)}")
    refusal = refused(over)
    assert (refusal.file, refusal.key_path, refusal.reason) == (FILE, (), Reason.DECODE)
    assert "ValueError" in refusal.detail
    assert FILE in str(refusal) and Reason.DECODE.value in str(refusal)
    at_limit = mend(SAMPLE_TEXT, "count = 3", f"count = {'9' * digit_limit}")
    assert attempt(at_limit) == Sample(1, "alpha", Inner("first", int("9" * digit_limit), True))


def test_a_nesting_past_the_recursion_limit_is_a_decode_refusal_and_never_a_recursion_error() -> (
    None
):
    """The same escape at the same line: the parser recurses once per nesting level.

    MEASURED 2026-12-10 (Python 3.12.15, found beside the digit-limit fault): ``a = [[[...]]]``
    nested 20000 deep raised ``RecursionError`` out of ``tomllib.loads``. The control is the
    same text nested once.
    """
    depth = sys.getrecursionlimit() + 100
    deep = mend(SAMPLE_TEXT, 'title = "alpha"', f"title = {'[' * depth}{']' * depth}")
    refusal = refused(deep)
    assert (refusal.file, refusal.key_path, refusal.reason) == (FILE, (), Reason.DECODE)
    assert "RecursionError" in refusal.detail
    shallow = mend(SAMPLE_TEXT, 'title = "alpha"', "title = [[]]")
    assert refused(shallow).reason is Reason.TYPE


def test_a_version_too_large_to_spell_in_decimal_is_an_unlisted_version_refusal(
    digit_limit: int,
) -> None:
    """The diagnostic must not convert the refused integer to decimal digits.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review, loop 2): a hexadecimal version
    of 4000 digits parses (hexadecimal conversion is exempt from the digit limit), and the
    message built from its ``repr`` raised ``ValueError``, so the gate gave no refusal. The
    control is the same text with that very version enumerated: it loads.
    """
    huge = mend(SAMPLE_TEXT, "spec_version = 1", f"spec_version = 0x{'f' * digit_limit}")
    refusal = refused(huge)
    assert (refusal.file, refusal.key_path) == (FILE, ("spec_version",))
    assert refusal.reason is Reason.UNLISTED_VERSION
    assert "bits" in refusal.detail
    listed = attempt(huge, versions=(int("f" * digit_limit, 16),))
    assert isinstance(listed, Sample)
    assert listed.spec_version == int("f" * digit_limit, 16)
    assert refused(mend(SAMPLE_TEXT, "spec_version = 1", "spec_version = 2")).detail == (
        "2 is not one of (1,)"
    )


@pytest.mark.parametrize(
    "tail",
    [
        pytest.param(lambda limit: f"n = {'1' * (limit + 1)}\n", id="digit-limit"),
        pytest.param(
            lambda _limit: f"n = {'[' * (sys.getrecursionlimit() + 100)}\n", id="nesting-limit"
        ),
    ],
)
def test_a_parser_limit_met_while_locating_a_duplicate_keeps_the_decode_refusal(
    tail: Callable[[int], str], digit_limit: int
) -> None:
    """The locator re-parses statements after the parser refused; its own faults are contained.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review, loop 2): the parser stops at
    ``a = 2`` (a table made by the dotted key above it), but the locator reads on and met the
    oversized statement, raising ``ValueError`` from inside the handler of the first refusal.
    It now ends its scan there, finds nothing and the caller keeps the generic decode refusal.
    """
    text = mend(
        SAMPLE_TEXT, 'title = "alpha"', f'title = "alpha"\nx.y = 1\nx = 2\n{tail(digit_limit)}'
    )
    assert locate(text) is None
    refusal = refused(text)
    assert (refusal.file, refusal.key_path, refusal.reason) == (FILE, (), Reason.DECODE)
    duplicate = mend(SAMPLE_TEXT, 'title = "alpha"', 'title = "alpha"\nx = 1\nx = 2\n')
    assert (refused(duplicate).key_path, refused(duplicate).reason) == (("x",), Reason.DUPLICATE)


@pytest.mark.parametrize("versions", [(), (True,), (1.0,), ("1",)], ids=repr)
def test_versions_are_a_non_empty_tuple_of_integers(versions: tuple[object, ...]) -> None:
    with pytest.raises(SpecRefusal) as raised:
        load_spec(SAMPLE_TEXT, Sample, file=FILE, versions=versions)  # type: ignore[arg-type]
    assert raised.value.reason is Reason.SCHEMA
