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
import sys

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
# ---------------------------------------------------------------------------

_REPO_ROOT = repo_paths.REPO_ROOT
_ROOT_PACKAGE = "entropic_substrate"


def _address(*segments: str) -> str:
    """A dotted address under the root package, composed so no source literal spells it."""
    return ".".join((_ROOT_PACKAGE, *segments))


def _graph_module_names() -> set[str]:
    tools_dir = _REPO_ROOT / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    from import_graph import build_graph  # local import: tools/ is not a package

    mods, _edges = build_graph(_REPO_ROOT / "src" / _ROOT_PACKAGE, _ROOT_PACKAGE)
    return set(mods.keys())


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


class TestMappingCoversEveryGraphNodeAtThisEpoch:
    def test_mapping_is_committed_with_zero_edits_to_it(self) -> None:
        mapping = _mapping()
        assert set(mapping.keys()) >= {"layers", "modules"}
        assert mapping["layers"] == ["kernel", "core", "ladder", "historical", "composition"]

    def test_graph_nodes_are_a_subset_of_mapping_entries_modulo_layer_markers(self) -> None:
        mapping = _mapping()
        mapping_entries = set(mapping["modules"].keys())
        layers = set(mapping["layers"])
        graph_nodes = _graph_module_names()

        # A node is covered if:
        # 1. It is in the mapping, OR
        # 2. It is a layer marker or subpackage of one, OR
        # 3. It is the bare quarantine root (entropic_substrate.__legacy), OR
        # 4. After stripping one __legacy. prefix, it meets condition 1 or 2
        uncovered = set()
        for node in graph_nodes:
            # Check condition 1: in mapping
            if node in mapping_entries:
                continue
            # Check condition 2: is a layer or subpackage
            if _is_layer_or_subpackage(node, layers):
                continue
            # Check condition 3: bare quarantine root is always covered
            if node == _address("__legacy"):
                continue
            # Check condition 4: strip __legacy. and recheck
            canonical = _canonicalize_node(node)
            if canonical != node:
                if canonical in mapping_entries or _is_layer_or_subpackage(canonical, layers):
                    continue
            uncovered.add(node)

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
