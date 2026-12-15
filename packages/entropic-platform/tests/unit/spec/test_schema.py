"""The platform's schema: what it loads, what shape it holds each pin to, and how it digests.

The text is inline: a member copied out alone has no repository root, so the committed
``platform.toml`` is read by the root tiers and never here. The digest-shaped values are derived
with ``hashlib`` over a label, never written out.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from entropic_kernel.spec.canonical import canonical_json
from entropic_kernel.spec.refusal import Reason, SpecRefusal
from entropic_platform.spec import schema

FILE = "inline.toml"
IMAGE_HEX = hashlib.sha256(b"sample image").hexdigest()
BINARY_HEX = hashlib.sha256(b"sample binary").hexdigest()

TEXT = f"""\
spec_version = 1

[image]
reference = "registry.example/team/app"
digest = "sha256:{IMAGE_HEX}"

[tools.runpodctl]
version = "runpodctl 1.2.3-abc123"
sha256 = "{BINARY_HEX}"

[tools.pysbd]
version = "9.8.7"
"""


def load(text: str) -> schema.PlatformSpec:
    return schema.load_text(text, file=FILE)


def refusal_of(text: str) -> SpecRefusal:
    with pytest.raises(SpecRefusal) as raised:
        load(text)
    return raised.value


def edit(old: str, new: str) -> str:
    assert TEXT.count(old) == 1, old
    return TEXT.replace(old, new)


def test_the_text_loads_into_the_frozen_value() -> None:
    spec = load(TEXT)
    assert spec == schema.PlatformSpec(
        1,
        schema.Image("registry.example/team/app", f"sha256:{IMAGE_HEX}"),
        schema.Tools(schema.Runpodctl("runpodctl 1.2.3-abc123", BINARY_HEX), schema.Pysbd("9.8.7")),
    )


@pytest.mark.parametrize(
    ("old", "new", "path"),
    [
        pytest.param(f"sha256:{IMAGE_HEX}", IMAGE_HEX, ("image", "digest"), id="no-prefix"),
        pytest.param(
            f"sha256:{IMAGE_HEX}", f"sha512:{IMAGE_HEX}", ("image", "digest"), id="prefix"
        ),
        pytest.param(
            f"sha256:{IMAGE_HEX}", f"sha256:{IMAGE_HEX[:-1]}", ("image", "digest"), id="short"
        ),
        pytest.param(f"sha256:{IMAGE_HEX}", f"sha256:{IMAGE_HEX}0", ("image", "digest"), id="long"),
        pytest.param(
            f"sha256:{IMAGE_HEX}", f"sha256:{IMAGE_HEX.upper()}", ("image", "digest"), id="upper"
        ),
        pytest.param(
            f"sha256:{IMAGE_HEX}", f"sha256:{IMAGE_HEX}\\n", ("image", "digest"), id="newline"
        ),
        pytest.param(f"sha256:{IMAGE_HEX}", "sha256:", ("image", "digest"), id="empty-hex"),
        pytest.param(
            BINARY_HEX,
            f"sha256:{BINARY_HEX}",
            ("tools", "runpodctl", "sha256"),
            id="binary-prefixed",
        ),
        pytest.param(
            BINARY_HEX, BINARY_HEX[:-1], ("tools", "runpodctl", "sha256"), id="binary-short"
        ),
        pytest.param(
            BINARY_HEX, BINARY_HEX.upper(), ("tools", "runpodctl", "sha256"), id="binary-upper"
        ),
        pytest.param(
            "registry.example/team/app",
            "registry.example/team/app@x",
            ("image", "reference"),
            id="reference-carries-a-digest-separator",
        ),
        pytest.param(
            "runpodctl 1.2.3-abc123",
            "1.2.3-abc123",
            ("tools", "runpodctl", "version"),
            id="version-no-name",
        ),
        pytest.param("9.8.7", "v9.8.7", ("tools", "pysbd", "version"), id="package-version"),
    ],
)
def test_a_pin_of_the_wrong_shape_is_refused_by_the_kernels_one_error(
    old: str, new: str, path: tuple[str, ...]
) -> None:
    refusal = refusal_of(edit(old, new))
    assert refusal.reason is Reason.SHAPE
    assert refusal.key_path == path
    assert refusal.file == FILE
    assert load(TEXT) is not None


def test_the_family_and_versions_are_the_ones_the_kernel_is_given() -> None:
    assert re.fullmatch(r"[a-z]+-[a-z]+-v[0-9]+", schema.FAMILY)
    assert schema.VERSIONS == (1,)
    assert (
        refusal_of(edit("spec_version = 1", "spec_version = 2")).reason is Reason.UNLISTED_VERSION
    )


def test_the_digest_is_bare_lowercase_hex_and_moves_with_every_value() -> None:
    spec = load(TEXT)
    digest = schema.digest(spec)
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    other_hex = hashlib.sha256(b"another image").hexdigest()
    changed = load(edit(IMAGE_HEX, other_hex))
    assert schema.digest(changed) != digest


def test_the_digest_ignores_spacing_comments_and_order_in_the_file() -> None:
    reordered = f"""\
spec_version   =   1 # a top-level key precedes every table

# a comment
[tools.pysbd]
version   =   "9.8.7"   # trailing note

[tools.runpodctl]
sha256 = "{BINARY_HEX}"
version = "runpodctl 1.2.3-abc123"

[image]
digest = "sha256:{IMAGE_HEX}"
reference = "registry.example/team/app"
"""
    assert schema.digest(load(reordered)) == schema.digest(load(TEXT))


def test_the_digested_value_holds_no_path_and_no_digest_of_its_own() -> None:
    spec = load(TEXT)
    assert '"file"' not in canonical_json(spec)
    assert FILE not in canonical_json(spec)


def test_the_loader_is_the_kernels_and_a_refusal_is_the_kernels() -> None:
    assert refusal_of("").reason is Reason.MISSING


def test_the_entrypoint_prints_the_digest_of_the_file_it_is_given(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    named = tmp_path / "named.toml"
    named.write_text(TEXT, encoding="utf-8")
    assert schema.main([str(named)]) == 0
    assert capsys.readouterr().out == schema.digest(load(TEXT)) + "\n"


def test_the_entrypoint_refuses_a_bad_file_with_the_kernels_error(tmp_path: Path) -> None:
    broken = tmp_path / "broken.toml"
    broken.write_text(edit("spec_version = 1", "spec_version = 2"), encoding="utf-8")
    with pytest.raises(SpecRefusal) as raised:
        schema.main([str(broken)])
    assert raised.value.file == str(broken)
    assert raised.value.reason is Reason.UNLISTED_VERSION
