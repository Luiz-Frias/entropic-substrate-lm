"""The reader manifest value module: canonical bytes, validation, regime isolation.

Golden vectors state the canonical byte string explicitly as a template whose member
digests come from hashlib over labels; the test hashes that string. No 64-hex literal
appears here, so the secrets hook has nothing to flag and a reader can reproduce the
encoding from this file alone.
"""

from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from entropic_substrate.kernel.identity import reader_manifest as rm

_SRC = Path(rm.__file__).resolve().parents[2]
_CHECKPOINT = "reader-identity-checkpoint-v1"
_SOURCE = "reader-identity-source-v1"
_MANIFEST = "reader-manifest-v1"


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _layers() -> tuple[rm.LayerDigests, ...]:
    return (
        rm.LayerDigests(
            "alpha",
            (
                rm.MemberDigest("alpha.one", _sha("alpha.one"), rm.BOTH_FAMILIES),
                rm.MemberDigest("alpha.two", _sha("alpha.two"), rm.CHECKPOINT_ONLY),
            ),
        ),
        rm.LayerDigests(
            "beta", (rm.MemberDigest("beta.three", _sha("beta.three"), rm.BOTH_FAMILIES),)
        ),
    )


def test_family_labels_are_the_three_ruled_names() -> None:
    assert (rm.MANIFEST_FAMILY, rm.CHECKPOINT_FAMILY, rm.SOURCE_FAMILY) == (
        _MANIFEST,
        _CHECKPOINT,
        _SOURCE,
    )
    assert rm.FAMILIES == (_CHECKPOINT, _SOURCE)


def test_manifest_digest_golden_vector() -> None:
    both = f'["{_CHECKPOINT}","{_SOURCE}"]'
    only = f'["{_CHECKPOINT}"]'
    template = (
        f'["{_MANIFEST}",[["alpha",[["alpha.one","{_sha("alpha.one")}",{both}],'
        f'["alpha.two","{_sha("alpha.two")}",{only}]]],'
        f'["beta",[["beta.three","{_sha("beta.three")}",{both}]]]]]'
    )
    assert rm.manifest_digest(_layers()) == _text_sha256(template)


def test_checkpoint_id_golden_vector() -> None:
    template = (
        f'["{_CHECKPOINT}","3.12.1","2.0.0",'
        f'[["alpha.one","{_sha("alpha.one")}"],["alpha.two","{_sha("alpha.two")}"],'
        f'["beta.three","{_sha("beta.three")}"]]]'
    )
    assert rm.checkpoint_id(_layers(), python="3.12.1", torch="2.0.0") == _text_sha256(template)


def test_source_id_golden_vector() -> None:
    template = (
        f'["{_SOURCE}","3.12.1","0.3.4",'
        f'[["alpha.one","{_sha("alpha.one")}"],["beta.three","{_sha("beta.three")}"]]]'
    )
    assert rm.source_id(_layers(), python="3.12.1", pysbd="0.3.4") == _text_sha256(template)


def test_encoding_is_compact_ascii_and_keeps_declared_order() -> None:
    assert rm.encode(["b", ["a", "é"]]) == b'["b",["a","\\u00e9"]]'
    with pytest.raises(ValueError, match="Out of range float"):
        rm.encode([float("nan")])


def test_regime_strings_move_only_their_own_id() -> None:
    base = rm.compose_identity(_layers(), python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    torch_moved = rm.compose_identity(_layers(), python="3.12.1", torch="2.0.1", pysbd="0.3.4")
    pysbd_moved = rm.compose_identity(_layers(), python="3.12.1", torch="2.0.0", pysbd="0.3.5")
    python_moved = rm.compose_identity(_layers(), python="3.12.2", torch="2.0.0", pysbd="0.3.4")
    assert torch_moved.manifest_digest == base.manifest_digest
    assert torch_moved.source_id == base.source_id
    assert torch_moved.checkpoint_id != base.checkpoint_id
    assert pysbd_moved.manifest_digest == base.manifest_digest
    assert pysbd_moved.checkpoint_id == base.checkpoint_id
    assert pysbd_moved.source_id != base.source_id
    assert python_moved.manifest_digest == base.manifest_digest
    assert python_moved.checkpoint_id != base.checkpoint_id
    assert python_moved.source_id != base.source_id


def test_a_checkpoint_only_member_edit_moves_the_checkpoint_id_not_the_source_id() -> None:
    base = rm.compose_identity(_layers(), python="3", torch="2", pysbd="1")
    edited = list(_layers())
    edited[0] = rm.LayerDigests(
        "alpha",
        (edited[0].members[0], replace(edited[0].members[1], sha256=_sha("edited"))),
    )
    moved = rm.compose_identity(edited, python="3", torch="2", pysbd="1")
    assert moved.manifest_digest != base.manifest_digest
    assert moved.checkpoint_id != base.checkpoint_id
    assert moved.source_id == base.source_id


def test_a_both_family_member_edit_moves_every_value() -> None:
    base = rm.compose_identity(_layers(), python="3", torch="2", pysbd="1")
    edited = list(_layers())
    edited[1] = rm.LayerDigests("beta", (replace(edited[1].members[0], sha256=_sha("edited")),))
    moved = rm.compose_identity(edited, python="3", torch="2", pysbd="1")
    assert moved.manifest_digest != base.manifest_digest
    assert moved.checkpoint_id != base.checkpoint_id
    assert moved.source_id != base.source_id


def test_a_family_change_moves_the_manifest_digest_and_the_affected_id() -> None:
    base = rm.compose_identity(_layers(), python="3", torch="2", pysbd="1")
    edited = list(_layers())
    edited[0] = rm.LayerDigests(
        "alpha",
        (replace(edited[0].members[0], families=rm.CHECKPOINT_ONLY), edited[0].members[1]),
    )
    moved = rm.compose_identity(edited, python="3", torch="2", pysbd="1")
    assert moved.manifest_digest != base.manifest_digest
    assert moved.source_id != base.source_id
    assert moved.checkpoint_id == base.checkpoint_id


def test_dropping_a_row_moves_the_manifest_digest() -> None:
    base = rm.manifest_digest(_layers())
    layers = list(_layers())
    layers[0] = rm.LayerDigests("alpha", layers[0].members[:1])
    assert rm.manifest_digest(layers) != base


def test_swapping_two_layers_moves_the_manifest_digest_because_nothing_sorts() -> None:
    layers = _layers()
    assert rm.manifest_digest(layers[::-1]) != rm.manifest_digest(layers)
    assert rm.checkpoint_id(layers[::-1], python="3", torch="2") != rm.checkpoint_id(
        layers, python="3", torch="2"
    )


def test_out_of_order_rows_are_refused_by_name() -> None:
    members = _layers()[0].members
    with pytest.raises(ValueError, match=r"alpha.*ascending"):
        rm.LayerDigests("alpha", members[::-1])
    rows = (
        rm.MemberRow("b.py", rm.BOTH_FAMILIES),
        rm.MemberRow("a.py", rm.BOTH_FAMILIES),
    )
    with pytest.raises(ValueError, match=r"alpha.*ascending"):
        rm.LayerManifest("alpha", Path("/x"), rows)


def test_derived_names_strip_suffix_map_package_init_and_prefix_the_layer() -> None:
    assert rm.derive_member_name("core", "sentence/__init__.py") == "core.sentence"
    assert rm.derive_member_name("core", "sentence/records.py") == "core.sentence.records"
    assert rm.derive_member_name("kernel", "artifacts.py") == "kernel.artifacts"
    with pytest.raises(ValueError, match="layer package itself"):
        rm.derive_member_name("core", "__init__.py")


@pytest.mark.parametrize(
    "path",
    ["", " ", "/abs/x.py", "../x.py", "a/../x.py", "a//x.py", "./x.py", "a\\x.py", "x.txt", "x"],
)
def test_member_paths_must_be_normalized_relative_python_files(path: str) -> None:
    with pytest.raises(ValueError, match="member path"):
        rm.validate_member_path(path)
    with pytest.raises(ValueError, match="member path"):
        rm.MemberRow(path, rm.BOTH_FAMILIES)


def test_a_member_path_must_be_a_string() -> None:
    with pytest.raises(ValueError, match="nonblank string"):
        rm.validate_member_path(None)


@pytest.mark.parametrize(
    "families",
    [(), ("other-family",), (_SOURCE, _CHECKPOINT), (_CHECKPOINT, _CHECKPOINT)],
)
def test_families_must_be_a_nonempty_ordered_subset(families: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="families"):
        rm.MemberRow("x.py", families)


def test_families_must_be_a_tuple() -> None:
    with pytest.raises(TypeError, match="tuple"):
        rm.MemberRow("x.py", [_CHECKPOINT])  # type: ignore[arg-type]  # the guard under test


def test_duplicate_or_double_listed_rows_are_refused() -> None:
    row = rm.MemberRow("x.py", rm.BOTH_FAMILIES)
    with pytest.raises(ValueError, match="twice"):
        rm.LayerManifest("alpha", Path("/x"), (row, row))
    exclusion = rm.ExclusionRow("x.py", "port", "a port", names=("A",))
    with pytest.raises(ValueError, match="both member and exclusion"):
        rm.LayerManifest("alpha", Path("/x"), (row,), (exclusion,))
    with pytest.raises(ValueError, match="excludes a module twice"):
        rm.LayerManifest("alpha", Path("/x"), (), (exclusion, exclusion))


def test_exclusion_rows_need_a_closed_category_and_a_reason() -> None:
    with pytest.raises(ValueError, match="closed six"):
        rm.ExclusionRow("x.py", "convenience", "because", names=("A",))
    with pytest.raises(ValueError, match="reason"):
        rm.ExclusionRow("x.py", "port", "  ", names=("A",))
    assert len(rm.EXCLUSION_CATEGORIES) == 6


def test_a_layer_directory_must_be_a_path() -> None:
    with pytest.raises(TypeError, match="Path"):
        rm.LayerManifest("alpha", "/x", ())  # type: ignore[arg-type]  # the guard under test


def test_digests_must_be_sixty_four_lowercase_hex() -> None:
    for bad in ("", "abc", "G" * 64, _sha("x").upper(), _sha("x") + "0"):
        with pytest.raises(ValueError, match="64 lowercase hex"):
            rm.MemberDigest("alpha.one", bad, rm.BOTH_FAMILIES)
    with pytest.raises(ValueError, match="64 lowercase hex"):
        rm.ReaderIdentity("x", _sha("a"), _sha("b"))


def test_a_layer_cannot_hold_another_layers_member_or_a_repeat() -> None:
    other = rm.MemberDigest("beta.one", _sha("beta.one"), rm.BOTH_FAMILIES)
    with pytest.raises(ValueError, match="another layer"):
        rm.LayerDigests("alpha", (other,))
    one = _layers()[0].members[0]
    with pytest.raises(ValueError, match="twice"):
        rm.LayerDigests("alpha", (one, one))


def test_a_composition_refuses_empty_repeated_and_untyped_input() -> None:
    with pytest.raises(TypeError, match="LayerDigests"):
        rm.manifest_digest(())
    with pytest.raises(TypeError, match="LayerDigests"):
        rm.manifest_digest(["alpha"])  # type: ignore[list-item]  # the guard under test
    layers = _layers()
    with pytest.raises(ValueError, match="layer appears twice"):
        rm.manifest_digest((layers[0], layers[0]))
    clash = rm.LayerDigests("alpha2", (rm.MemberDigest("alpha2.x", _sha("x"), rm.BOTH_FAMILIES),))
    assert rm.manifest_digest((layers[0], clash))


def test_an_empty_family_is_refused_not_hashed() -> None:
    only_checkpoint = (
        rm.LayerDigests("alpha", (rm.MemberDigest("alpha.one", _sha("one"), rm.CHECKPOINT_ONLY),)),
    )
    with pytest.raises(ValueError, match="source family has no members"):
        rm.source_id(only_checkpoint, python="3", pysbd="1")
    only_source = (
        rm.LayerDigests("alpha", (rm.MemberDigest("alpha.one", _sha("one"), (rm.SOURCE_FAMILY,)),)),
    )
    with pytest.raises(ValueError, match="checkpoint family has no members"):
        rm.checkpoint_id(only_source, python="3", torch="2")
    with pytest.raises(ValueError, match="python string"):
        rm.checkpoint_id(_layers(), python="", torch="2")
    with pytest.raises(ValueError, match="torch string"):
        rm.checkpoint_id(_layers(), python="3", torch=" ")
    with pytest.raises(ValueError, match="pysbd string"):
        rm.source_id(_layers(), python="3", pysbd="")


def test_the_identity_is_frozen_and_typed() -> None:
    identity = rm.compose_identity(_layers(), python="3", torch="2", pysbd="1")
    with pytest.raises(FrozenInstanceError):
        identity.source_id = _sha("other")  # type: ignore[misc]  # the guard under test
    assert rm.admit_readers(identity, parameter="readers") is identity


@pytest.mark.parametrize("value", [None, "a" * 64, (), object()])
def test_the_requirement_refuses_anything_but_the_value_and_names_the_parameter(
    value: object,
) -> None:
    with pytest.raises(TypeError, match="readers must be a ReaderIdentity"):
        rm.admit_readers(value, parameter="readers")


def test_the_requirement_refuses_a_subclass_of_the_value() -> None:
    class Lookalike(rm.ReaderIdentity):
        pass

    base = rm.compose_identity(_layers(), python="3", torch="2", pysbd="1")
    lookalike = Lookalike(base.manifest_digest, base.checkpoint_id, base.source_id)
    with pytest.raises(TypeError, match="readers must be a ReaderIdentity"):
        rm.admit_readers(lookalike, parameter="readers")


def _imports(path: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path} uses a relative import"
            found.append(node.module or "")
    return found


def test_the_value_module_imports_without_torch_or_pysbd_even_transitively() -> None:
    # The AST check above sees direct imports only; this one blocks both packages in a
    # fresh interpreter, so a kernel import that drags torch in is refused too.
    program = (
        "import sys\n"
        "sys.modules['torch'] = None\n"
        "sys.modules['pysbd'] = None\n"
        "import entropic_substrate.kernel.identity.reader_manifest\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", program], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr


def test_the_identity_package_imports_only_the_standard_library_and_the_kernel() -> None:
    folder = Path(rm.__file__).parent
    files = sorted(folder.glob("*.py"))
    assert rm.__file__ in {str(file) for file in files}
    for file in files:
        for module in _imports(file):
            top = module.split(".")[0]
            assert top in sys.stdlib_module_names or module.startswith(
                "entropic_substrate.kernel"
            ), f"{file.name} imports {module}"
            assert top not in {"torch", "pysbd"}, f"{file.name} imports {module}"


def _label_literal_counts(*roots: Path) -> dict[str, dict[str, int]]:
    """Where each family label is written as a quoted literal, by file, under the roots."""
    found: dict[str, dict[str, int]] = {_MANIFEST: {}, _CHECKPOINT: {}, _SOURCE: {}}
    for root in roots:
        for file in sorted(root.rglob("*.py")):
            text = file.read_text(encoding="utf-8")
            for label, by_file in found.items():
                count = text.count(f'"{label}"') + text.count(f"'{label}'")
                if count:
                    by_file[file.as_posix()] = count
    return found


def test_each_family_label_is_defined_exactly_once_under_src_tools_and_scripts() -> None:
    # A tool or a script that writes a label a second time is a second definition too: it can
    # drift from the kernel's, so the count runs over all three roots and names the one home.
    repo = _SRC.parents[1]
    home = Path(rm.__file__).resolve().as_posix()
    assert (repo / "tools").is_dir() and (repo / "scripts").is_dir(), repo
    found = _label_literal_counts(_SRC, repo / "tools", repo / "scripts")
    assert found == {_MANIFEST: {home: 1}, _CHECKPOINT: {home: 1}, _SOURCE: {home: 1}}


def test_a_second_label_literal_outside_src_is_counted(tmp_path: Path) -> None:
    (tmp_path / "second.py").write_text(f'LABEL = "{_MANIFEST}"\n', encoding="utf-8")
    (tmp_path / "clean.py").write_text("LABEL = 'something-else-v1'\n", encoding="utf-8")
    found = _label_literal_counts(tmp_path)
    assert found[_MANIFEST] == {(tmp_path / "second.py").as_posix(): 1}
    assert found[_CHECKPOINT] == {}
    assert found[_SOURCE] == {}


def test_the_module_defines_no_module_level_sentinel_object() -> None:
    tree = ast.parse(Path(rm.__file__).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call):
            func = node.value.func
            assert not (isinstance(func, ast.Name) and func.id == "object")


def test_exclusions_must_be_in_ascending_order_too() -> None:
    rows = (
        rm.ExclusionRow("b.py", "port", "a port", names=("A",)),
        rm.ExclusionRow("a.py", "port", "a port", names=("A",)),
    )
    with pytest.raises(ValueError, match=r"alpha.*exclusions.*ascending"):
        rm.LayerManifest("alpha", Path("/x"), (), rows)


def test_an_exclusion_row_must_declare_its_use_surface() -> None:
    with pytest.raises(TypeError):
        rm.ExclusionRow("x.py", "port", "a port")  # type: ignore[call-arg]  # names is required


def test_the_use_surface_must_be_a_nonempty_strictly_ascending_tuple_of_identifiers() -> None:
    for bad in ((), ("B", "A"), ("A", "A"), ("A", ""), ("not an identifier",), ("A", "1x")):
        with pytest.raises(ValueError, match="names"):
            rm.ExclusionRow("x.py", "port", "a port", names=bad)
    with pytest.raises(TypeError, match="names"):
        rm.ExclusionRow("x.py", "port", "a port", names=["A"])  # type: ignore[arg-type]  # the guard under test
    assert rm.ExclusionRow("x.py", "port", "a port", names=("A", "B")).names == ("A", "B")


def test_a_reviewed_digest_is_absent_or_sixty_four_lowercase_hex() -> None:
    assert rm.ExclusionRow("x.py", "port", "a port", names=("A",)).reviewed_digest is None
    good = _sha("reviewed")
    row = rm.ExclusionRow("x.py", "port", "a port", names=("A",), reviewed_digest=good)
    assert row.reviewed_digest == good
    for bad in ("", "abc", good.upper(), good + "0"):
        with pytest.raises(ValueError, match="reviewed digest"):
            rm.ExclusionRow("x.py", "port", "a port", names=("A",), reviewed_digest=bad)


def test_a_member_name_claimed_by_two_nested_layers_is_refused_by_the_composition() -> None:
    # Reachable only through layer names that nest: each layer's own check (a name starts with
    # its layer plus a dot, and is unique inside the layer) passes for both, so only the
    # composition-level check in ``_checked`` can see that "outer.inner.x" is declared twice.
    shared = "outer.inner.x"
    outer = rm.LayerDigests("outer", (rm.MemberDigest(shared, _sha("a"), rm.BOTH_FAMILIES),))
    inner = rm.LayerDigests("outer.inner", (rm.MemberDigest(shared, _sha("b"), rm.BOTH_FAMILIES),))
    with pytest.raises(ValueError, match="member name appears twice"):
        rm.manifest_digest((outer, inner))
    with pytest.raises(ValueError, match="member name appears twice"):
        rm.compose_identity((outer, inner), python="3", torch="2", pysbd="1")


def test_importing_the_value_module_leaves_torch_and_pysbd_out_of_sys_modules() -> None:
    # The sibling test blocks both packages and would stay green if an import were swallowed;
    # this one asks the stronger question, whether either was ever loaded.
    program = (
        "import sys\n"
        "import entropic_substrate.kernel.identity.reader_manifest\n"
        "loaded = sorted(name for name in ('torch', 'pysbd') if name in sys.modules)\n"
        "print(loaded)\n"
        "raise SystemExit(1 if loaded else 0)\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", program], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr
