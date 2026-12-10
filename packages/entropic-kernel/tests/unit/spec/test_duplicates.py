"""``locate`` finds a duplicate's key path from the text alone, and says nothing it cannot place."""

from __future__ import annotations

import sys
import tomllib

import pytest

from entropic_kernel.spec.duplicates import locate


@pytest.mark.parametrize(
    ("text", "path"),
    [
        pytest.param("a = 1\na = 2\n", ("a",), id="top-level-key"),
        pytest.param("[t]\nx = 1\nx = 2\n", ("t", "x"), id="key-in-table"),
        pytest.param("[t.u]\nx = 1\nx = 2\n", ("t", "u", "x"), id="key-in-nested-table"),
        pytest.param("[t]\nx = 1\n[t]\ny = 2\n", ("t",), id="table"),
        pytest.param("[t]\n[t.u]\nx = 1\n[t.u]\ny = 2\n", ("t", "u"), id="nested-table"),
        pytest.param("a.b = 1\na.b = 2\n", ("a", "b"), id="dotted-key"),
        pytest.param("[t]\nx = 1\n[o]\n[t.x]\n", ("t", "x"), id="table-over-a-key"),
        pytest.param("[t]\nx = 1\n[o]\nx = 2\n[t]\n", ("t",), id="table-after-another"),
        pytest.param('a = """\n[x]\n"""\na = 1\n', ("a",), id="after-a-multiline-string"),
        pytest.param("a = [\n1,\n2,\n]\na = 1\n", ("a",), id="after-a-multiline-array"),
        pytest.param('"a.b" = 1\n"a.b" = 2\n', ("a.b",), id="quoted-key-with-a-dot"),
        pytest.param("# note\n\n[t]  # note\nx = 1  # note\nx = 2\n", ("t", "x"), id="comments"),
    ],
)
def test_the_first_duplicate_is_located_by_its_key_path(text: str, path: tuple[str, ...]) -> None:
    with pytest.raises(tomllib.TOMLDecodeError):
        tomllib.loads(text)
    assert locate(text) == path


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("a = = 1\n", id="syntax-error"),
        pytest.param("a = { b = 1, b = 2 }\n", id="duplicate-inside-an-inline-table"),
        pytest.param("[[a]]\nx = 1\n[[a]]\nx = 2\n[a]\n", id="array-of-tables"),
        pytest.param('a = """\nnever closed\n', id="unterminated-string"),
        pytest.param("", id="empty"),
    ],
)
def test_a_refusal_it_cannot_place_is_none(text: str) -> None:
    assert locate(text) is None


def test_a_text_with_no_duplicate_is_none_even_when_it_loads() -> None:
    text = "a = 1\n[t]\nx = 1\n[u]\nx = 2\n"
    assert tomllib.loads(text)
    assert locate(text) is None


def test_the_first_duplicate_wins_over_a_later_one() -> None:
    assert locate("a = 1\na = 2\n[t]\nx = 1\nx = 2\n") == ("a",)


def test_a_dotted_key_as_deep_as_the_parser_admits_does_not_hide_a_later_duplicate() -> None:
    """The traversal of a statement's keys is iterative, so its depth is bounded by memory.

    MEASURED 2026-12-10 (Python 3.12.15, CodeRabbit local review, loop 3): the parser admits a
    dotted key of as many parts as the recursion limit; a recursive walk of that key then raised
    ``RecursionError`` out of ``locate`` and the duplicate below it was never found.
    """
    deepest = ".".join(["a"] * sys.getrecursionlimit())
    assert tomllib.loads(f"{deepest} = 1\n"), (
        "the parser must admit the key, or this proves nothing"
    )
    assert locate(f"{deepest} = 1\nx = 1\nx = 2\n") == ("x",)
    assert locate(f"{deepest} = 1\nx = 1\ny = 2\n") is None
