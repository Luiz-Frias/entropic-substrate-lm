"""A staged ``platform.toml`` selects the identity door at commit and the full gate at publish.

The door pins the digest of the file (``tests/identity``), so a hook that ran the unit folders
and not the door would let a changed pin commit green. The commit stage is scoped by path
(``suite_stages.unit_scope``): ``platform.toml`` sits under no mirrored root, so it widens to
every unit folder, and the door's folder rides along only through the rule these tests call.

The scope guard (``ship_scope.requires_full``) sends a change to the file through the full gate,
because it carries the image digest and the pod tool pins the live stack runs.
"""

from __future__ import annotations

import ast

import member_table
import ship_scope
import suite_stages as stages

import repo_paths

ROOT = repo_paths.REPO_ROOT
SPEC = "platform.toml"
DOOR = stages.identity_door_folder()
OTHER_PATHS = (
    "uv.lock",
    "docs/deploy-h100.md",
    "packages/entropic-kernel/src/entropic_kernel/__init__.py",
    "src/entropic_substrate/kernel/runtime/logging.py",
)


def scope(*changed: str) -> tuple[str, ...]:
    return stages.unit_scope(changed, root=ROOT)


def test_the_spec_file_alone_selects_the_identity_door_folder() -> None:
    assert DOOR in scope(SPEC)
    assert (ROOT / SPEC).is_file(), "the pinned spec file must exist, or the rule judges nothing"


def test_the_spec_file_among_other_paths_selects_the_door_whatever_the_order() -> None:
    for position in range(len(OTHER_PATHS) + 1):
        changed = [*OTHER_PATHS[:position], SPEC, *OTHER_PATHS[position:]]
        assert DOOR in scope(*changed), changed
    assert DOOR in scope(SPEC, *OTHER_PATHS)
    assert DOOR in scope(*OTHER_PATHS, SPEC)


def test_without_the_spec_file_the_door_is_not_added_by_these_other_paths() -> None:
    """The control: the same sets minus the spec file do not carry the door."""
    assert DOOR not in scope(*OTHER_PATHS)
    assert DOOR not in scope("docs/deploy-h100.md")


def test_a_lookalike_does_not_select_the_door() -> None:
    for lookalike in ("platform.toml.bak", "docs/platform.toml", "platform.tom", "Platform.toml"):
        assert DOOR not in scope(lookalike), lookalike


def test_the_pinned_spec_files_are_exact_names_and_the_gate_scripts_are_unchanged() -> None:
    assert stages.IDENTITY_SPEC_FILES == (SPEC,)
    assert stages.IDENTITY_GATE_SCRIPTS == ("scripts/suite_stages.py", "scripts/member_table.py")
    assert not any(char in SPEC for char in "*?[")


def test_a_staged_edit_of_each_module_the_digest_depends_on_selects_the_door() -> None:
    """The door's own imports select it: every module the pin test names, found by its AST."""
    door_tests = ROOT / DOOR / "test_platform_spec_pin.py"
    imported = sorted(
        alias.name
        for node in ast.walk(ast.parse(door_tests.read_text(encoding="utf-8")))
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name.startswith(("entropic_kernel", "entropic_platform"))
    )
    assert len(imported) == 6
    paths = [
        path
        for dotted in imported
        for path in member_table.module_files(dotted)
        if (ROOT / path).is_file()
    ]
    assert len(paths) == len(imported)
    for path in paths:
        assert DOOR in scope(path), path


def test_a_change_to_the_spec_file_takes_the_full_gate() -> None:
    assert ship_scope.requires_full([SPEC]) == [SPEC]
    assert ship_scope.requires_full(["docs/deploy-h100.md", SPEC]) == [SPEC]
    code, message = ship_scope.decide([SPEC])
    assert code == ship_scope.EXIT_NEEDS_FULL
    assert SPEC in message


def test_the_scope_guard_pattern_is_an_exact_name() -> None:
    assert SPEC in ship_scope.ROOT_PATTERNS
    assert SPEC in ship_scope.INFRA_PATTERNS
    for lookalike in ("platform.toml.bak", "docs/platform.toml", "platform.tom"):
        assert ship_scope.requires_full([lookalike]) == [], lookalike
