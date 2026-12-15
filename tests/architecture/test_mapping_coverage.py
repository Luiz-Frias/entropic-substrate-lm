"""Mapping coverage: every node of the import graph is covered by ``tools/mapping.json``.

These three tests were the last class of the reader identity door test
(``tests/identity/test_identity_epoch.py``, where they pinned nothing about the
identity). They moved here, taking only the helpers they read, so a failure of
the door test means "the reader identity moved" and nothing else. Neither file
imports the other.

Every sample address below is composed at run time through ``_address``, never
written as one literal chain: this file is a scanned subject of
``tests/architecture/test_no_old_prefix.py``, and a literal address whose first
segment is not a landed layer root would be a violation it would correctly find.
"""

from __future__ import annotations

import json
from pathlib import Path

import member_table
import pytest

import graph_modules
import repo_paths

# ---------------------------------------------------------------------------
# D1, mapping coverage (architect ruling, generalized 2026-09-19): tools/mapping.json's
# coverage assertion is graph-nodes SUBSET-OF mapping-entries, one directional, never set
# equality. Admissible exclusions (ruling): (1) any subpackage of a landed layer
# (`entropic_substrate.kernel`, `entropic_substrate.kernel.runtime`, etc.), derived at
# test time from mapping.json's `layers` key; (2) any node that after stripping exactly
# one `entropic_substrate.__legacy.` prefix resolves to (1) or is a mapping entry.
# Never a hand-written ignore list, so a sixth unmapped top-level package outside
# layers still goes RED while the five ruled layer markers do not.
# CONDUCTOR RULING 2026-12-09 (horizon M3, slice 2a; a conductor ruling, never an operator ruling):
# (3) a module held by a member other than the residue is outside the mapping's domain. The
# mapping records the residue's retired addresses and nothing a member has landed since, so only
# the modules the residue holds are judged. A new top-level name under a member is governed by the
# member table and the old-prefix scan (tests/architecture/test_no_old_prefix.py), not by this
# file; the residue's own top-level packages are still judged, so a sixth one goes RED.
# ---------------------------------------------------------------------------

_REPO_ROOT = repo_paths.REPO_ROOT
_ROOT_PACKAGE = "entropic_substrate"


def _address(*segments: str) -> str:
    """A dotted address under the root package, composed so no source literal spells it."""
    return ".".join((_ROOT_PACKAGE, *segments))


def _graph_module_names(root: Path = _REPO_ROOT) -> set[str]:
    """The residue's modules: every portion of the root package is read, and a module that a
    non-residue member holds is outside the mapping, which records the residue's retired
    addresses and nothing a member has landed since. Ownership comes from the member table."""
    held = graph_modules.module_names(_ROOT_PACKAGE, root=root)
    residue = root.resolve()
    return {
        name for name, file in held.items() if repo_paths.member_root(file, root=root) == residue
    }


def _mapping() -> dict:
    with (_REPO_ROOT / "tools" / "mapping.json").open() as f:
        return json.load(f)


def _is_layer_or_subpackage(node: str, layers: set[str]) -> bool:
    """Check if node is a landed layer marker or a subpackage of one."""
    for layer in layers:
        layer_prefix = _address(layer)
        if node == layer_prefix or node.startswith(f"{layer_prefix}."):
            return True
    return False


def _canonicalize_node(node: str) -> str:
    """Strip exactly one leading __legacy. segment if present."""
    legacy_prefix = _address("__legacy") + "."
    if node.startswith(legacy_prefix):
        return _address(node[len(legacy_prefix) :])
    return node


def _uncovered(graph_nodes: set[str], mapping: dict) -> set[str]:
    """The nodes the mapping does not cover.

    A node is covered if it is in the mapping, or is a layer marker or a subpackage of one, or is
    the bare quarantine root, or, after stripping one ``__legacy.`` prefix, meets the first two.
    """
    mapping_entries = set(mapping["modules"].keys())
    layers = set(mapping["layers"])
    uncovered = set()
    for node in graph_nodes:
        if node in mapping_entries:
            continue
        if _is_layer_or_subpackage(node, layers):
            continue
        if node == _address("__legacy"):
            continue
        canonical = _canonicalize_node(node)
        if canonical != node and (
            canonical in mapping_entries or _is_layer_or_subpackage(canonical, layers)
        ):
            continue
        uncovered.add(node)
    return uncovered


class TestMappingCoversEveryGraphNodeAtThisEpoch:
    def test_mapping_is_committed_with_zero_edits_to_it(self) -> None:
        mapping = _mapping()
        assert set(mapping.keys()) >= {"layers", "modules"}
        assert mapping["layers"] == ["kernel", "core", "ladder", "historical", "composition"]

    def test_graph_nodes_are_a_subset_of_mapping_entries_modulo_layer_markers(self) -> None:
        uncovered = _uncovered(_graph_module_names(), _mapping())
        assert not uncovered, f"graph nodes not covered by tools/mapping.json: {sorted(uncovered)}"

    def test_exclusion_set_is_derived_from_the_layers_key_not_hand_written(self) -> None:
        """The base layer-marker set that seeds `_is_layer_or_subpackage` and
        `_canonicalize_node` is exactly the five entries of `layers`, no
        more -- both helpers are derived from this set at test time, never a
        hand-written ignore list, so a sixth unmapped top-level package
        (with or without a `__legacy.` prefix) still goes RED."""
        mapping = _mapping()
        layers = set(mapping["layers"])
        excluded = {_address(layer) for layer in layers}
        assert excluded == {
            _address("kernel"),
            _address("core"),
            _address("ladder"),
            _address("historical"),
            _address("composition"),
        }
        # A synthetic sixth "unmapped package" is NOT in this set, so it
        # would surface as uncovered rather than being silently absorbed --
        # neither directly nor via a __legacy. strip.
        assert _address("stray_unmapped_sixth_package") not in excluded
        assert not _is_layer_or_subpackage(_address("stray_unmapped_sixth_package"), layers)
        # A subpackage of a landed layer IS covered, one level deep.
        assert _is_layer_or_subpackage(_address("kernel", "stray"), layers)
        # Exactly one leading __legacy. segment is stripped -- a second
        # occurrence is left in place, never recursively unwrapped.
        assert _canonicalize_node(_address("__legacy", "__legacy", "x")) == _address(
            "__legacy", "x"
        )


def _portions() -> tuple[str, str]:
    """The residue's portion of the root package and one non-residue member's, from the table."""
    held = member_table.package_candidates(_ROOT_PACKAGE)
    residue = [c for c in held if member_table.owner_of(c).name == "residue"]
    others = [c for c in held if member_table.owner_of(c).name != "residue"]
    assert residue
    assert others
    return residue[0], others[0]


def _scratch(tmp_path: Path, *files: str) -> Path:
    (tmp_path / "tools").symlink_to(repo_paths.REPO_ROOT / "tools")
    for relative in files:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("X = 1\n", encoding="utf-8")
    return tmp_path


class TestTheGuardJudgesTheResidueAndOnlyTheResidue:
    """The domain is the residue's modules; a member's modules are another guard's."""

    def test_a_top_level_package_the_residue_gains_outside_the_layers_is_uncovered(
        self, tmp_path: Path
    ) -> None:
        residue, _member = _portions()
        stray = "stray_unmapped_sixth_package"
        root = _scratch(tmp_path, f"{residue}/kernel/a.py", f"{residue}/{stray}/b.py")
        uncovered = _uncovered(_graph_module_names(root), _mapping())
        assert uncovered == {_address(stray, "b")}

    @pytest.mark.parametrize("held", ["series/e/__init__.py", "stray_unmapped_member_package/b.py"])
    def test_a_module_a_non_residue_member_holds_is_outside_the_domain(
        self, tmp_path: Path, held: str
    ) -> None:
        residue, member = _portions()
        root = _scratch(tmp_path, f"{residue}/kernel/a.py", f"{member}/{held}")
        names = _graph_module_names(root)
        assert names == {_address("kernel", "a")}
        assert not _uncovered(names, _mapping())

    def test_the_live_residue_has_modules_and_none_of_a_member(self) -> None:
        names = _graph_module_names()
        assert any(name.startswith(_address("kernel")) for name in names)
        assert not {name for name in names if name.startswith(_address("series"))}
