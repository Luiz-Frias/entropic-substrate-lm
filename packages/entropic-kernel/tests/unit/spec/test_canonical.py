"""The canonical scheme and the family-bound digest, pinned against independent bytes."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

import pytest

from entropic_kernel.spec.canonical import SCHEME, canonical_json, spec_digest, to_plain


@dataclass(frozen=True, slots=True)
class Pair:
    left: int
    right: str


@dataclass(frozen=True, slots=True)
class Wrapper:
    pair: Pair
    flags: tuple[bool, ...]


def test_the_scheme_is_named_and_its_bytes_are_compact_sorted_and_ascii() -> None:
    value = {"b": [1, "é", True], "a": {"z": 0, "y": ""}}
    assert canonical_json(value) == '{"a":{"y":"","z":0},"b":[1,"\\u00e9",true]}'
    assert SCHEME.startswith("kernel-")


def test_the_digest_is_the_sha256_of_an_independently_written_envelope() -> None:
    expected_bytes = b'{"family":"sample-family","value":{"a":1,"b":"x"}}'
    expected = hashlib.sha256(expected_bytes).hexdigest()
    assert spec_digest("sample-family", {"b": "x", "a": 1}) == expected
    assert len(expected) == 64
    assert expected == expected.lower()


def test_two_families_with_equal_content_do_not_collide() -> None:
    value = {"a": 1}
    assert spec_digest("first-family", value) != spec_digest("second-family", value)


def test_a_family_cannot_be_read_as_part_of_the_value() -> None:
    """The envelope keeps the family in its own string: splitting a name moves no byte of it."""
    assert spec_digest("ab", {"c": 1}) != spec_digest("a", {"bc": 1})
    assert spec_digest("a", {"family": "b"}) != spec_digest("b", {"family": "a"})
    assert spec_digest("a", "b") != spec_digest("b", "a")


def test_a_dataclass_is_read_field_by_field_under_its_own_names() -> None:
    value = Wrapper(Pair(1, "x"), (True, False))
    assert to_plain(value) == {"pair": {"left": 1, "right": "x"}, "flags": [True, False]}
    plain = {"pair": {"right": "x", "left": 1}, "flags": [True, False]}
    assert spec_digest("f", value) == spec_digest("f", plain)


def test_tuples_and_lists_are_one_value() -> None:
    assert canonical_json((1, [2, (3,)])) == canonical_json([1, (2, [3])]) == "[1,[2,[3]]]"


def test_the_preimage_never_covers_a_class_name() -> None:
    @dataclass(frozen=True, slots=True)
    class Renamed:
        left: int
        right: str

    assert spec_digest("f", Pair(1, "x")) == spec_digest("f", Renamed(1, "x"))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        pytest.param(1, "1", id="integer-and-string"),
        pytest.param(True, 1, id="boolean-and-integer"),
        pytest.param(False, 0, id="false-and-zero"),
        pytest.param("true", True, id="string-and-boolean"),
        pytest.param([1], 1, id="list-and-scalar"),
        pytest.param({"a": 1}, {"a": "1"}, id="value-type-in-a-mapping"),
        pytest.param({}, [], id="empty-mapping-and-empty-list"),
        pytest.param("", [], id="empty-string-and-empty-list"),
    ],
)
def test_a_type_edit_changes_the_bytes_and_the_digest(first: object, second: object) -> None:
    assert canonical_json(first) != canonical_json(second)
    assert spec_digest("f", first) != spec_digest("f", second)


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1.5, id="float"),
        pytest.param(float("nan"), id="nan"),
        pytest.param(None, id="none"),
        pytest.param({1, 2}, id="set"),
        pytest.param(b"x", id="bytes"),
        pytest.param({1: "a"}, id="non-string-key"),
        pytest.param({"a": [1, 2.5]}, id="float-inside-a-list"),
        pytest.param(Pair, id="a-class-not-an-instance"),
    ],
)
def test_a_value_outside_the_scheme_has_no_bytes(value: object) -> None:
    with pytest.raises(TypeError):
        canonical_json(value)
    with pytest.raises(TypeError):
        spec_digest("f", value)


def test_a_subclass_of_a_scalar_is_outside_the_scheme() -> None:
    class Shout(str):
        __slots__ = ()

    class Count(int):
        __slots__ = ()

    for value in (Shout("a"), Count(1)):
        with pytest.raises(TypeError):
            canonical_json(value)


def test_the_error_names_where_the_scheme_ended() -> None:
    with pytest.raises(TypeError, match=r"a\.1: float"):
        canonical_json({"a": [1, 2.5]})


@pytest.mark.parametrize("family", ["", None, 1, b"x"], ids=repr)
def test_a_family_is_a_non_empty_string(family: object) -> None:
    with pytest.raises(TypeError):
        spec_digest(family, {})  # type: ignore[arg-type]


def test_the_bytes_decode_back_to_the_same_plain_value() -> None:
    value = {"k": [1, "x", False], "m": {"n": "☃"}}
    assert json.loads(canonical_json(value)) == value
