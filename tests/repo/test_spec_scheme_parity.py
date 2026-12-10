"""The kernel's canonical scheme writes the same bytes as the residue's encoder, on the shared domain.

The kernel member imports the standard library only and never the residue, so the one place the
two encoders meet is a root-tier test (brief ruling 4). The shared domain is exactly: strings,
integers, booleans, lists and tuples, and string-keyed mappings. Over it, the scheme named in
``entropic_kernel.spec.canonical`` and ``canonical_json`` of the residue's identity primitives
agree byte for byte, so a digest written under either is one a reader of the other can re-derive.

Past the shared domain the scheme is narrower, by design: the residue's encoder accepts a float,
the scheme refuses it (a finite float has no canonical spelling the scheme has pinned), so no
value is silently written two ways.

The residue's encoder thaws a frozen mapping or a tuple but does not look inside a list, so a frozen
mapping is sampled only where it is not under a list.

The inputs are seeded and generated with the standard library, so a red run replays.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from types import MappingProxyType

import pytest

import entropic_kernel.spec.canonical as scheme
from entropic_substrate.kernel.identity import d1_primitives

SEED = 20261210
SAMPLES = 400
ALPHABET = [
    "a",
    "Z",
    "0",
    " ",
    '"',
    "\\",
    "/",
    "\n",
    "\t",
    "\x00",
    "\x7f",
    "é",
    "☃",
    "\U0001f600",
    "퟿",
    ",",
    ":",
    "{",
    "}",
]


def _text(rng: random.Random) -> str:
    return "".join(rng.choice(ALPHABET) for _ in range(rng.randrange(0, 6)))


def _value(rng: random.Random, depth: int) -> object:
    kinds = ["str", "int", "bool"] + (["list", "tuple", "map"] if depth else [])
    kind = rng.choice(kinds)
    if kind == "str":
        return _text(rng)
    if kind == "int":
        return rng.choice(
            [0, 1, -1, 7, -300, 2**31, -(2**63), 10**30, rng.randrange(-(10**6), 10**6)]
        )
    if kind == "bool":
        return rng.choice([True, False])
    if kind in ("list", "tuple"):
        items = [_value(rng, depth - 1) for _ in range(rng.randrange(0, 4))]
        return items if kind == "list" else tuple(items)
    pairs = [(_text(rng), _value(rng, depth - 1)) for _ in range(rng.randrange(0, 4))]
    return dict(pairs)


def _samples() -> list[object]:
    rng = random.Random(SEED)
    fixed: list[object] = [
        "",
        0,
        True,
        False,
        [],
        (),
        {},
        {"b": 1, "a": 2},
        {"a": {"y": [1, (2, 3)], "x": {}}},
        {"é": "é", "e": "e", "☃": ["\U0001f600"]},
        {"k": True, "j": 1, "i": "1"},
        MappingProxyType({"m": MappingProxyType({"n": ()})}),
        {"a\nb": "c\td", 'q"': "\\"},
    ]
    return [*fixed, *(_value(rng, 4) for _ in range(SAMPLES))]


def test_the_scheme_equals_the_residues_encoder_byte_for_byte() -> None:
    differing = [
        index
        for index, sample in enumerate(_samples())
        if scheme.canonical_json(sample).encode("utf-8")
        != d1_primitives.canonical_json(sample).encode("utf-8")
    ]
    assert differing == [], f"samples whose bytes differ (seed {SEED}): {differing}"


def test_the_generated_domain_is_not_trivial() -> None:
    samples = _samples()
    assert len(samples) == SAMPLES + 13
    kinds = {type(sample).__name__ for sample in samples}
    assert {"str", "int", "bool", "list", "tuple", "dict", "mappingproxy"} <= kinds
    nested = [sample for sample in samples if isinstance(sample, Mapping) and sample]
    assert len(nested) > 20
    non_ascii = [sample for sample in samples if "\\u" in d1_primitives.canonical_json(sample)]
    assert len(non_ascii) > 20


def test_the_scheme_refuses_a_float_the_residue_encoder_would_write() -> None:
    assert d1_primitives.canonical_json(1.5) == "1.5"
    with pytest.raises(TypeError):
        scheme.canonical_json(1.5)


def test_a_non_ascii_key_is_sorted_by_code_point_in_both() -> None:
    value = {"é": 1, "z": 2, "☃": 3, "A": 4}
    assert scheme.canonical_json(value) == d1_primitives.canonical_json(value)
    assert scheme.canonical_json(value).index('"A"') < scheme.canonical_json(value).index('"z"')


def test_a_key_above_the_surrogates_sorts_before_a_supplementary_key_in_both() -> None:
    """Code-point order puts U+E000 first; a UTF-16 code-unit order puts U+1F600 first.

    The generated alphabet and the key sample above hold no pair that tells the two orders apart:
    they differ only when one key holds a character in U+E000 to U+FFFF and another a
    supplementary character at the same position. Python's ``sort_keys`` orders by code point,
    and so does a reader that re-derives a digest; a port that sorted by UTF-16 unit would not.
    """
    value = {"\U0001f600": 1, "\ue000": 2}
    written = scheme.canonical_json(value)
    assert written == d1_primitives.canonical_json(value)
    assert written == '{"\\ue000":2,"\\ud83d\\ude00":1}'
