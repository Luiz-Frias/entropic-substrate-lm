"""The digest of the committed ``platform.toml`` moves with every value and with nothing else.

Three arms, over the committed file:

* equal across seeded key permutations and reformatting (order of tables and keys, dotted or
  headed tables, quoting, spacing, comments, blank lines);
* different after a single-value edit of every key, one arm per key, all digests distinct;
* different after a type edit of every key (``1`` for ``"1"``, ``true`` for ``1``): the loader
  refuses such a file by type, so the difference is shown at the scheme, over the plain value,
  and the refusal is shown at the loader.

The permutations come from the standard library with a fixed seed: the property is what binds,
and ``hypothesis`` is not a dependency of this repository (brief ruling 8).
"""

from __future__ import annotations

import dataclasses
import json
import random
import tomllib

import pytest

import entropic_kernel.spec.canonical as scheme
import repo_paths
from entropic_kernel.spec.refusal import Reason, SpecRefusal
from entropic_platform.spec import schema

SPEC_FILE = repo_paths.REPO_ROOT / "platform.toml"
SEED = 20261210
PERMUTATIONS = 60

Plain = dict[str, object]


def committed() -> schema.PlatformSpec:
    return schema.load(SPEC_FILE)


def plain_of(spec: schema.PlatformSpec) -> Plain:
    value = scheme.to_plain(spec)
    assert isinstance(value, dict)
    return value  # type: ignore[return-value]  # to_plain of a dataclass is a dict


def leaves(value: object, prefix: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    if isinstance(value, dict):
        return [path for key, item in value.items() for path in leaves(item, (*prefix, key))]
    return [prefix]


def read(value: object, path: tuple[str, ...]) -> object:
    for key in path:
        value = value[key]  # type: ignore[index]
    return value


def write(value: Plain, path: tuple[str, ...], new: object) -> Plain:
    copy: Plain = json.loads(json.dumps(value))
    cursor = copy
    for key in path[:-1]:
        cursor = cursor[key]  # type: ignore[assignment]
    cursor[path[-1]] = new
    return copy


def token(value: object, rng: random.Random) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    assert isinstance(value, str)
    if "'" not in value and "\\" not in value and rng.random() < 0.5:
        return f"'{value}'"
    return json.dumps(value)


def pad(rng: random.Random) -> str:
    return rng.choice(["", " ", "  ", "\t"])


def render(value: Plain, rng: random.Random) -> str:
    """The plain value as TOML text, in a random but valid arrangement."""
    top = [(key, item) for key, item in value.items() if not isinstance(item, dict)]
    tables = [(key, item) for key, item in value.items() if isinstance(item, dict)]
    flat: list[tuple[tuple[str, ...], dict[str, object]]] = []
    for key, item in tables:
        nested = [(name, sub) for name, sub in item.items() if isinstance(sub, dict)]
        if nested:
            flat.extend(((key, name), sub) for name, sub in nested)  # type: ignore[misc]
        else:
            flat.append(((key,), item))  # type: ignore[arg-type]
    head: list[str] = []
    blocks: list[list[str]] = []
    for key, item in top:
        head.append(f"{key}{pad(rng)}={pad(rng)}{token(item, rng)}")
    rng.shuffle(flat)
    for path, table in flat:
        keys = list(table)
        rng.shuffle(keys)
        if rng.random() < 0.4:
            head.extend(
                f"{'.'.join(path)}.{name}{pad(rng)}={pad(rng)}{token(table[name], rng)}"
                for name in keys
            )
        else:
            lines = [f"[{pad(rng)}{'.'.join(path)}{pad(rng)}]"]
            lines += [f"{name}{pad(rng)}={pad(rng)}{token(table[name], rng)}" for name in keys]
            blocks.append(lines)
    rng.shuffle(head)
    # A top-level key precedes every table in TOML, so the head is always first.
    lines = [*head]
    for block in blocks:
        lines.append("")
        lines.extend(block)
    noisy: list[str] = []
    for line in lines:
        if rng.random() < 0.3:
            noisy.append(f"# a comment {rng.randrange(1000)}")
        if rng.random() < 0.2:
            noisy.append("")
        noisy.append(line + (f"{pad(rng)}# trailing" if rng.random() < 0.3 else pad(rng)))
    return "\n".join(noisy) + ("\n" if rng.random() < 0.8 else "\n\n")


def test_the_committed_file_is_the_plain_value_the_renderer_starts_from() -> None:
    plain = plain_of(committed())
    assert sorted(".".join(path) for path in leaves(plain)) == [
        "image.digest",
        "image.reference",
        "spec_version",
        "tools.pysbd.version",
        "tools.runpodctl.sha256",
        "tools.runpodctl.version",
    ]
    rendered = render(plain, random.Random(SEED))
    assert schema.load_text(rendered, file="rendered.toml") == committed()


def test_the_digest_is_equal_across_seeded_permutations_and_reformatting() -> None:
    plain = plain_of(committed())
    base = schema.digest(committed())
    rng = random.Random(SEED)
    texts = {render(plain, rng) for _ in range(PERMUTATIONS)}
    assert len(texts) > PERMUTATIONS // 2, "the permutations must actually differ"
    differing = [
        text for text in texts if schema.digest(schema.load_text(text, file="p.toml")) != base
    ]
    assert differing == []
    # The scheme itself, over the parser's raw mapping in FILE order, agrees: the bytes sort keys,
    # so no arrangement of the text reaches them.
    in_file_order = [
        text for text in texts if scheme.spec_digest(schema.FAMILY, tomllib.loads(text)) != base
    ]
    assert in_file_order == []


def test_the_committed_text_itself_reformatted_in_place_keeps_the_digest() -> None:
    text = SPEC_FILE.read_text(encoding="utf-8")
    reformatted = text.replace(" = ", "=").replace("\n\n", "\n\n\n\n") + "\n# end\n"
    assert reformatted != text
    assert schema.digest(schema.load_text(reformatted, file="r.toml")) == schema.digest(committed())


def _edited_string(old: str) -> str:
    return old[:-1] + ("1" if old.endswith("0") else "0")


def _edited(spec: schema.PlatformSpec, path: tuple[str, ...]) -> schema.PlatformSpec:
    """The spec with the one leaf at ``path`` changed by one value, rebuilt through ``replace``."""

    def go(node: object, rest: tuple[str, ...]) -> object:
        if not rest:
            assert isinstance(node, (str, int))
            return _edited_string(node) if isinstance(node, str) else node + 1
        assert dataclasses.is_dataclass(node)
        child = getattr(node, rest[0])
        return dataclasses.replace(node, **{rest[0]: go(child, rest[1:])})  # type: ignore[arg-type]

    result = go(spec, path)
    assert isinstance(result, schema.PlatformSpec)
    return result


def test_a_single_value_edit_of_every_key_changes_the_digest_and_no_two_agree() -> None:
    spec = committed()
    base = schema.digest(spec)
    paths = leaves(plain_of(spec))
    digests = {".".join(path): schema.digest(_edited(spec, path)) for path in paths}
    assert len(paths) == 6
    assert all(value != base for value in digests.values()), digests
    assert len(set(digests.values())) == len(digests)
    assert base not in digests.values()


@pytest.mark.parametrize("path", leaves(plain_of(committed())), ids=".".join)
def test_a_text_edit_of_a_key_in_the_committed_file_moves_the_digest_or_is_refused(
    path: tuple[str, ...],
) -> None:
    plain = plain_of(committed())
    old = read(plain, path)
    new = old + 1 if isinstance(old, int) else _edited_string(str(old))
    text = render(write(plain, path, new), random.Random(SEED))
    if path == ("spec_version",):
        with pytest.raises(SpecRefusal) as refused:
            schema.load_text(text, file="edited.toml")
        assert refused.value.reason is Reason.UNLISTED_VERSION
    else:
        assert schema.digest(schema.load_text(text, file="edited.toml")) != schema.digest(
            committed()
        )


@pytest.mark.parametrize("path", leaves(plain_of(committed())), ids=".".join)
def test_a_type_edit_of_a_key_is_refused_by_the_loader_and_differs_at_the_scheme(
    path: tuple[str, ...],
) -> None:
    plain = plain_of(committed())
    old = read(plain, path)
    base = scheme.spec_digest(schema.FAMILY, plain)
    assert base == schema.digest(committed())
    variants: list[object] = [True, str(old)] if isinstance(old, int) else [1, True, [old]]
    for variant in variants:
        edited = write(plain, path, variant)
        assert scheme.spec_digest(schema.FAMILY, edited) != base
        if isinstance(variant, list):
            continue
        with pytest.raises(SpecRefusal) as refused:
            schema.load_text(render(edited, random.Random(SEED)), file="typed.toml")
        assert refused.value.reason is Reason.TYPE
        assert refused.value.key_path == path
