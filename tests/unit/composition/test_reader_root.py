"""The composition root of the reader identity: one place reads the declared files.

The manifests are data: nothing here imports a member to find out what it is. Every row is
checked against the import system's own view of where the module lives, through
``importlib.util.find_spec``, which resolves a dotted name to a file without executing it.
"""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import platform
from dataclasses import replace
from importlib import metadata
from pathlib import Path

import pytest

from entropic_substrate.composition import reader_root
from entropic_substrate.kernel.artifacts import D1ArtifactSnapshotError
from entropic_substrate.kernel.identity import reader_manifest as rm
from entropic_substrate.ladder.capture.capture import read_prepared_corpus, write_prepared_corpus
from entropic_substrate.ladder.run.checkpoint import (
    checkpoint_metadata,
    load_checkpoint,
    save_checkpoint,
)

_MANIFESTS = reader_root.MANIFESTS


def _plain_digests(manifests: tuple[rm.LayerManifest, ...]) -> tuple[rm.LayerDigests, ...]:
    """Recompute the layer digests with the standard library only, as a control."""
    return tuple(
        rm.LayerDigests(
            manifest.layer,
            tuple(
                rm.MemberDigest(
                    rm.derive_member_name(manifest.layer, row.path),
                    hashlib.sha256((manifest.directory / row.path).read_bytes()).hexdigest(),
                    row.families,
                )
                for row in manifest.members
            ),
        )
        for manifest in manifests
    )


def test_the_layer_order_is_stated_once_at_the_root() -> None:
    assert reader_root.LAYER_ORDER == ("composition", "core", "kernel", "ladder")
    assert tuple(manifest.layer for manifest in _MANIFESTS) == reader_root.LAYER_ORDER


def test_each_manifest_resolves_from_its_own_package_directory() -> None:
    for manifest in _MANIFESTS:
        package = importlib.util.find_spec(f"entropic_substrate.{manifest.layer}")
        assert package is not None and package.origin is not None
        assert manifest.directory == Path(package.origin).parent


def test_every_row_resolves_to_exactly_the_file_it_hashes_without_importing_it() -> None:
    for manifest in _MANIFESTS:
        rows = [*manifest.members, *manifest.exclusions]
        assert rows, manifest.layer
        for row in rows:
            dotted = f"entropic_substrate.{rm.derive_member_name(manifest.layer, row.path)}"
            spec = importlib.util.find_spec(dotted)
            assert spec is not None and spec.origin is not None, (manifest.layer, row.path)
            assert Path(spec.origin) == manifest.directory / row.path, (manifest.layer, row.path)


def test_composition_equals_an_independent_standard_library_recomputation() -> None:
    layers = reader_root.layer_digests(_MANIFESTS)
    assert layers == _plain_digests(_MANIFESTS)
    identity = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    assert identity == rm.compose_identity(
        _plain_digests(_MANIFESTS), python="3.12.1", torch="2.0.0", pysbd="0.3.4"
    )


def test_composition_is_repeatable() -> None:
    first = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    second = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    assert first == second


def test_a_regime_string_moves_only_its_own_written_id() -> None:
    base = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.4")
    torch_moved = reader_root.compose_readers(python="3.12.1", torch="2.0.1", pysbd="0.3.4")
    pysbd_moved = reader_root.compose_readers(python="3.12.1", torch="2.0.0", pysbd="0.3.5")
    assert torch_moved.manifest_digest == base.manifest_digest == pysbd_moved.manifest_digest
    assert torch_moved.checkpoint_id != base.checkpoint_id
    assert torch_moved.source_id == base.source_id
    assert pysbd_moved.source_id != base.source_id
    assert pysbd_moved.checkpoint_id == base.checkpoint_id


def test_swapping_two_layers_at_the_root_changes_the_identity() -> None:
    swapped = (_MANIFESTS[1], _MANIFESTS[0], *_MANIFESTS[2:])
    base = rm.compose_identity(
        reader_root.layer_digests(_MANIFESTS), python="3", torch="2", pysbd="1"
    )
    moved = rm.compose_identity(
        reader_root.layer_digests(swapped), python="3", torch="2", pysbd="1"
    )
    assert moved.manifest_digest != base.manifest_digest
    assert moved.checkpoint_id != base.checkpoint_id


def test_a_row_that_names_a_file_of_another_layer_fails_naming_the_layer_and_the_row(
    tmp_path: Path,
) -> None:
    ladder = next(manifest for manifest in _MANIFESTS if manifest.layer == "ladder")
    wrong = replace(
        ladder,
        members=(rm.MemberRow("sentence/records.py", rm.BOTH_FAMILIES),),
        exclusions=(),
    )
    with pytest.raises(D1ArtifactSnapshotError, match=r"ladder.*sentence/records\.py"):
        reader_root.layer_digests((wrong,))


def test_a_misspelled_row_fails_at_composition_naming_the_layer_and_the_row() -> None:
    kernel = next(manifest for manifest in _MANIFESTS if manifest.layer == "kernel")
    typo = replace(kernel, members=(rm.MemberRow("artifact.py", rm.BOTH_FAMILIES),), exclusions=())
    with pytest.raises(D1ArtifactSnapshotError, match=r"kernel.*artifact\.py"):
        reader_root.layer_digests((typo,))


def test_a_symlinked_row_is_refused(tmp_path: Path) -> None:
    real = tmp_path / "real.py"
    real.write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "link.py").symlink_to(real)
    manifest = rm.LayerManifest("alpha", tmp_path, (rm.MemberRow("link.py", rm.BOTH_FAMILIES),))
    with pytest.raises(D1ArtifactSnapshotError, match=r"alpha.*link\.py"):
        reader_root.layer_digests((manifest,))


def test_a_directory_row_is_refused(tmp_path: Path) -> None:
    (tmp_path / "pkg.py").mkdir()
    manifest = rm.LayerManifest("alpha", tmp_path, (rm.MemberRow("pkg.py", rm.BOTH_FAMILIES),))
    with pytest.raises(D1ArtifactSnapshotError, match=r"alpha.*pkg\.py"):
        reader_root.layer_digests((manifest,))


def test_the_measured_regime_is_what_the_interpreter_and_the_distributions_report() -> None:
    import torch

    regime = reader_root.measure_regime()
    assert regime == reader_root.Regime(
        python=platform.python_version(),
        torch=str(torch.__version__),
        pysbd=metadata.version("pysbd"),
    )


def test_each_regime_string_comes_from_its_own_source_unaltered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Distinct fake values per source: a value hardcoded to this host, a local-version
    # suffix stripped, or the distribution metadata read in place of ``torch.__version__``
    # each fail here, where the host-versus-host comparison above cannot tell them apart.
    import torch

    asked: list[str] = []

    def fake_distribution_version(name: str) -> str:
        asked.append(name)
        return f"dist-{name}-9.9"

    monkeypatch.setattr(platform, "python_version", lambda: "9.8.7")
    monkeypatch.setattr(torch, "__version__", "9.9.9+cpu")
    monkeypatch.setattr(metadata, "version", fake_distribution_version)
    assert reader_root.measure_regime() == reader_root.Regime(
        python="9.8.7", torch="9.9.9+cpu", pysbd="dist-pysbd-9.9"
    )
    assert asked == ["pysbd"]


def test_the_live_identity_is_composed_from_the_measured_regime() -> None:
    regime = reader_root.measure_regime()
    assert reader_root.load_readers() == reader_root.compose_readers(
        python=regime.python, torch=regime.torch, pysbd=regime.pysbd
    )


@pytest.mark.parametrize("field", ["python", "torch", "pysbd"])
def test_a_blank_regime_string_is_refused(field: str) -> None:
    values = {"python": "3.12.1", "torch": "2.0.0", "pysbd": "0.3.4", field: " "}
    with pytest.raises(ValueError, match=field):
        reader_root.compose_readers(**values)


@pytest.mark.parametrize(
    "function",
    [
        save_checkpoint,
        load_checkpoint,
        checkpoint_metadata,
        write_prepared_corpus,
        read_prepared_corpus,
    ],
    ids=lambda function: function.__name__,
)
def test_each_reader_function_requires_the_identity_as_a_keyword_without_a_default(
    function: object,
) -> None:
    # The static arm of "a call without the identity is a type error": a default (even
    # ``None``) would type-check and fall through to the run-time refusal, so the
    # signature itself is pinned, not only the run-time TypeError.
    parameter = inspect.signature(function).parameters["readers"]  # pyright: ignore[reportArgumentType]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty
    assert parameter.annotation in (rm.ReaderIdentity, "ReaderIdentity")
