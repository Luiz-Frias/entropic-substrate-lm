"""The refusal's text names the file, the key path and the reason class."""

from __future__ import annotations

import pytest

from entropic_kernel.spec.refusal import Reason, SpecRefusal, dotted


def test_the_message_carries_the_file_the_path_the_reason_and_the_detail() -> None:
    refusal = SpecRefusal(
        file="a.toml", key_path=("tools", "x"), reason=Reason.TYPE, detail="declared int"
    )
    assert str(refusal) == "a.toml: tools.x: type: declared int"
    assert (refusal.file, refusal.key_path, refusal.reason, refusal.detail) == (
        "a.toml",
        ("tools", "x"),
        Reason.TYPE,
        "declared int",
    )


def test_a_whole_document_refusal_has_no_key() -> None:
    assert dotted(()) == "<document>"


@pytest.mark.parametrize(
    ("path", "text"),
    [
        (("a",), "a"),
        (("a-b", "c_d"), "a-b.c_d"),
        (("a.b",), "'a.b'"),
        (("a b", "c"), "'a b'.c"),
        (("",), "''"),
    ],
)
def test_a_key_that_is_not_bare_is_quoted(path: tuple[str, ...], text: str) -> None:
    assert dotted(path) == text


def test_the_reasons_are_a_closed_set_of_distinct_names() -> None:
    names = [reason.value for reason in Reason]
    assert len(names) == len(set(names)) == 11
    assert all(name == name.lower() for name in names)


def test_one_exception_type_carries_every_reason() -> None:
    for reason in Reason:
        refusal = SpecRefusal(file="f", key_path=(), reason=reason, detail="d")
        assert isinstance(refusal, Exception)
        assert refusal.reason is reason
