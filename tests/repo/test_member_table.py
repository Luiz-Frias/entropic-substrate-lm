"""Teeth for ``scripts/member_table.py``: one table of where each member lives.

Four scripts used to spell the layout out themselves: the stage driver
(``tests/<tier>`` and ``src/entropic_substrate``), the ship scope guard (its
path patterns), the dead-code report (its package) and the logger smoke (whose
registry test globbed ``src``). The platform refactor turns one package into a
workspace of members, each with its own source root and tests root. A script
that keeps its own literal then runs, guards or reports on a layout that is
gone, with nothing red.

Two hazards are pinned here. The table must be TRUE (every row names
directories that exist, and no tier folder exists that a row does not
declare), and each script must DERIVE from it: handed a second member, its
table grows by that member's paths. A script that re-hardcodes its constant
still passes every pin on today's one-member layout, so the derivation is
tested with a member that does not exist yet.
"""

from __future__ import annotations

from pathlib import Path

import dead_code_report
import member_table
import pytest
import ship_scope
import suite_stages as stages

import repo_paths

RESIDUE = member_table.MEMBERS[0]
KERNEL = member_table.Member(
    name="entropic-kernel",
    source_root="packages/entropic-kernel/src",
    import_roots=("entropic_kernel",),
    tests_root="packages/entropic-kernel/tests",
    kinds=("unit", "live"),
)
BOTH = (RESIDUE, KERNEL)


# --- the table is true -------------------------------------------------------


def _member(name: str, root: str) -> member_table.Member:
    return member_table.Member(
        name=name,
        source_root=f"packages/{name}/src",
        import_roots=(root,),
        tests_root=f"packages/{name}/tests",
        kinds=("unit",),
    )


def test_the_table_is_the_residue_and_the_seven_members() -> None:
    """Exact: a row added or dropped without this pin is a promise nobody reviewed."""
    assert member_table.MEMBERS == (
        member_table.Member(
            name="residue",
            source_root="src",
            import_roots=("entropic_substrate",),
            tests_root="tests",
            kinds=(
                "unit",
                "repo",
                "integration",
                "architecture",
                "e2e",
                "fault",
                "live",
                "identity",
            ),
        ),
        _member("entropic-kernel", "entropic_kernel"),
        _member("entropic-platform", "entropic_platform"),
        _member("entropic-core", "entropic_substrate"),
        _member("entropic-series-e", "entropic_substrate"),
        _member("entropic-series-d", "entropic_substrate"),
        _member("entropic-series-h", "entropic_substrate"),
        _member("entropic-cli", "entropic_substrate"),
    )


def test_the_workspace_directory_holds_exactly_the_members_the_table_names() -> None:
    held = sorted(
        path.name for path in (repo_paths.REPO_ROOT / "packages").iterdir() if path.is_dir()
    )
    named = sorted(member.name for member in member_table.MEMBERS if member.name != "residue")
    assert held == named


def test_only_the_residue_declares_more_than_the_unit_kind() -> None:
    """``identity_door_folder`` refuses a second member that declares the identity kind."""
    wider = [member.name for member in member_table.MEMBERS if member.kinds != ("unit",)]
    assert wider == ["residue"]


def test_member_names_roots_and_import_roots_are_unique() -> None:
    members = member_table.MEMBERS
    assert len({member.name for member in members}) == len(members)
    assert len({member.tests_root for member in members}) == len(members)
    packages = member_table.package_dirs()
    assert len(set(packages)) == len(packages)


def test_every_declared_directory_exists() -> None:
    declared = [*member_table.package_dirs(), *member_table.tier_paths(*member_table.KINDS)]
    assert [path for path in declared if not (repo_paths.REPO_ROOT / path).is_dir()] == []


def test_every_declared_kind_is_in_the_closed_vocabulary() -> None:
    for member in member_table.MEMBERS:
        assert set(member.kinds) <= set(member_table.KINDS), member.name
        assert len(set(member.kinds)) == len(member.kinds), member.name


def test_no_folder_under_a_tests_root_is_undeclared() -> None:
    """A new tier folder that no row declares is a folder no stage can select."""
    undeclared = [
        f"{member.tests_root}/{folder.name}"
        for member in member_table.MEMBERS
        for folder in sorted((repo_paths.REPO_ROOT / member.tests_root).iterdir())
        if folder.is_dir()
        and not folder.name.startswith((".", "__"))
        and folder.name not in (*member.kinds, *member_table.NON_TEST_DIRS)
    ]
    assert undeclared == []


# --- the pure helpers --------------------------------------------------------


def test_tier_paths_are_ordered_by_member_then_by_the_kinds_asked_for() -> None:
    residue_only = (RESIDUE,)
    assert member_table.tier_paths("unit", "e2e", members=residue_only) == (
        "tests/unit",
        "tests/e2e",
    )
    assert member_table.tier_paths("unit", "e2e") == (
        "tests/unit",
        "tests/e2e",
        *(f"{member.tests_root}/unit" for member in member_table.MEMBERS[1:]),
    )
    assert member_table.tier_paths("unit", "repo", "live", members=BOTH) == (
        "tests/unit",
        "tests/repo",
        "tests/live",
        "packages/entropic-kernel/tests/unit",
        "packages/entropic-kernel/tests/live",
    )


def test_a_kind_outside_the_vocabulary_is_refused_not_dropped() -> None:
    with pytest.raises(ValueError, match=r"^unknown test kind: 'smoke'$"):
        member_table.tier_paths("unit", "smoke")


def test_package_dirs_and_mirrors_pair_each_package_with_its_unit_folder() -> None:
    assert member_table.package_dirs(members=BOTH) == (
        "src/entropic_substrate",
        "packages/entropic-kernel/src/entropic_kernel",
    )
    assert member_table.mirrors(members=BOTH) == (
        ("src/entropic_substrate", "tests/unit"),
        ("packages/entropic-kernel/src/entropic_kernel", "packages/entropic-kernel/tests/unit"),
    )


def test_a_member_without_a_unit_tier_has_no_mirror() -> None:
    bare = member_table.Member(
        "spec-only", "packages/spec/src", ("spec",), "packages/spec/tests", ()
    )
    assert member_table.mirrors(members=(bare,)) == ()


def test_module_files_name_both_spellings_of_a_dotted_module() -> None:
    assert member_table.module_files("entropic_kernel.runtime.logging", members=BOTH) == (
        "packages/entropic-kernel/src/entropic_kernel/runtime/logging.py",
        "packages/entropic-kernel/src/entropic_kernel/runtime/logging/__init__.py",
    )
    # A bare import root can be a module file or a package. The second member's
    # root is used on purpose: tests/architecture/test_no_old_prefix.py reads a
    # string naming the first root followed by a dotted segment as a retired address.
    assert member_table.module_files("entropic_kernel", members=BOTH) == (
        "packages/entropic-kernel/src/entropic_kernel.py",
        "packages/entropic-kernel/src/entropic_kernel/__init__.py",
    )
    assert member_table.module_files("torch.nn", members=BOTH) == ()


# --- each script derives from the table --------------------------------------


def test_the_stage_table_grows_by_a_new_members_tiers() -> None:
    table = stages.stage_table(members=BOTH)
    assert table["pre-commit"] == stages.Stage(
        ("tests/unit", "packages/entropic-kernel/tests/unit"), "not slow"
    )
    assert table["pre-push"].paths == (
        "tests/unit",
        "tests/e2e",
        "tests/identity",
        "packages/entropic-kernel/tests/unit",
    )
    hooked = {path for name in stages.HOOK_STAGES for path in table[name].paths}
    assert "packages/entropic-kernel/tests/live" not in hooked, (
        "no hook stage runs the live tier, for any member: it needs the live stack"
    )
    assert "packages/entropic-kernel/tests/live" in table["check"].paths, (
        "the hermetic gate runs every tier and leaves out only tests marked as needing something"
    )
    assert set(table) == {*stages.HOOK_STAGES, "check", "check-fast"}
    assert stages.STAGES == stages.stage_table()


def test_the_commit_scope_mirrors_a_new_members_package() -> None:
    root = repo_paths.REPO_ROOT
    kernel_file = "packages/entropic-kernel/src/entropic_kernel/codec/x.py"
    # No such folder exists yet, so the scope widens to that member's whole
    # unit tier, never to nothing and never to another member's tests.
    assert stages.unit_scope([kernel_file], root=root, members=BOTH) == (
        "tests/unit",
        "packages/entropic-kernel/tests/unit",
    )
    assert (
        stages.unit_scope(
            ["packages/entropic-kernel/tests/live/test_x.py"], root=root, members=BOTH
        )
        == ()
    )
    assert stages.unit_scope(
        ["src/entropic_substrate/core/sentence/x.py"], root=root, members=BOTH
    ) == ("tests/unit/core/sentence",)


def test_the_commit_scope_narrows_to_a_new_members_own_mirror_folder(tmp_path: Path) -> None:
    """With a mirror folder present the scope is that folder, in that member's tier."""
    (tmp_path / "packages/entropic-kernel/tests/unit/codec").mkdir(parents=True)
    (tmp_path / "tests/unit/codec").mkdir(parents=True)  # a same-named folder in another member
    assert stages.unit_scope(
        ["packages/entropic-kernel/src/entropic_kernel/codec/strict.py"],
        root=tmp_path,
        members=BOTH,
    ) == ("packages/entropic-kernel/tests/unit/codec",)
    assert stages.unit_scope(
        ["packages/entropic-kernel/tests/unit/codec/test_strict.py"], root=tmp_path, members=BOTH
    ) == ("packages/entropic-kernel/tests/unit/codec",)


def test_the_ship_scope_patterns_grow_by_a_new_members_roots() -> None:
    patterns = ship_scope.infra_patterns(members=BOTH)
    assert "packages/entropic-kernel/tests/live/*" in patterns
    assert "packages/entropic-kernel/src/entropic_kernel/*_log_events.py" in patterns
    assert ship_scope.requires_full(
        ["packages/entropic-kernel/tests/live/test_x.py"], patterns=patterns
    ) == ["packages/entropic-kernel/tests/live/test_x.py"]
    assert ship_scope.INFRA_PATTERNS == ship_scope.infra_patterns()


def test_the_ship_scope_patterns_are_unchanged_for_todays_layout() -> None:
    """The move to a derived table must not drop or add one guard."""
    assert set(ship_scope.infra_patterns(members=(RESIDUE,))) == {
        "compose.yaml",
        "Containerfile*",
        ".containerignore",
        ".dockerignore",
        "Caddyfile",
        "pyproject.toml",
        "uv.lock",
        "platform.toml",  # 2026-12-10, spec door (FOR-1895): the image digest and pod tool pins
        "scripts/run_container_test.sh",
        "scripts/derive_compose_project.sh",
        "scripts/pin_compose_provider.sh",
        "scripts/give_it_to_god.sh",
        "scripts/logger_smoke.py",
        "scripts/ship_scope.py",  # 2026-11-30, R26 fix stack ruling (1): the guard lists itself
        "src/entropic_substrate/ladder/capture/adapters/mlflow*.py",
        "src/entropic_substrate/ladder/capture/reader/sinks.py",
        "src/entropic_substrate/kernel/runtime/logging.py",
        "src/entropic_substrate/*_log_events.py",
        "src/entropic_substrate/*_host_log.py",
        "tests/live/*",
    }
    assert len(set(ship_scope.INFRA_PATTERNS)) == len(ship_scope.INFRA_PATTERNS)
    # The members add guards and drop none: every residue pattern is still in the full list.
    assert set(ship_scope.infra_patterns(members=(RESIDUE,))) <= set(ship_scope.INFRA_PATTERNS)


def test_the_dead_code_report_covers_every_members_package() -> None:
    assert dead_code_report.default_packages(members=BOTH) == (
        repo_paths.REPO_ROOT / "src" / "entropic_substrate",
        repo_paths.REPO_ROOT / "packages" / "entropic-kernel" / "src" / "entropic_kernel",
    )
    assert dead_code_report.default_packages(members=(RESIDUE,)) == (
        repo_paths.REPO_ROOT / "src" / "entropic_substrate",
    )
    assert dead_code_report.default_packages() == tuple(
        repo_paths.REPO_ROOT / package for package in member_table.package_dirs()
    )


def test_naming_a_registered_package_reports_exactly_what_the_default_run_reports(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """``--package src/entropic_substrate`` used to equal no flag at all, and must again.

    Found in review of pull request 460: an explicit package was given its own
    parent as the base, so the root files and folders that name entrypoints
    (the justfile, ``scripts/``, ``tools/``) were looked for under ``src/`` and
    two modules with live importers under ``scripts/`` were reported unreached.
    """
    # The relative spelling is resolved against the working directory, as the
    # command line resolves it. Pin that directory: pytest may be started anywhere.
    monkeypatch.chdir(repo_paths.REPO_ROOT)
    assert dead_code_report.main([]) == 0
    default = capsys.readouterr().out
    for spelling in (
        "src/entropic_substrate",
        str(repo_paths.REPO_ROOT / "src" / "entropic_substrate"),
    ):
        assert dead_code_report.main(["--package", spelling]) == 0
        assert capsys.readouterr().out == default, spelling
    assert default.count("\n") >= 1, "the report printed nothing, so the comparison shows nothing"


def test_a_relative_package_named_from_another_directory_is_not_mistaken_for_a_member(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The control for the pin above: the same spelling from elsewhere names another path."""
    (tmp_path / "src" / "entropic_substrate").mkdir(parents=True)
    (tmp_path / "src" / "entropic_substrate" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "entropic_substrate" / "orphan.py").write_text("A = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert dead_code_report.main(["--package", "src/entropic_substrate"]) == 0
    out = capsys.readouterr().out
    # Judged from its own parent: the path is printed relative to it. Judged as
    # the repository's member, the base would be the repository and the path absolute.
    assert out.splitlines()[1:] == ["    entropic_substrate/orphan.py"], out


# --- one statement of each member-derived path --------------------------------


def test_a_members_directory_is_stated_once_and_is_the_parent_of_its_source_root() -> None:
    assert member_table.member_dir(RESIDUE) == "."
    assert member_table.member_dir(KERNEL) == "packages/entropic-kernel"
    for member in member_table.MEMBERS:
        expected = "." if member.name == "residue" else f"packages/{member.name}"
        assert member_table.member_dir(member) == expected


def test_the_residue_directory_joins_to_a_bare_file_name_not_a_dotted_one() -> None:
    """``'.'`` handled as a string would turn ``pyproject.toml`` into ``./pyproject.toml``."""
    from pathlib import PurePosixPath

    joined = PurePosixPath(member_table.member_dir(RESIDUE)).joinpath("pyproject.toml")
    assert joined.as_posix() == "pyproject.toml"


def test_source_roots_and_tests_roots_list_every_row_in_table_order() -> None:
    assert member_table.source_roots() == tuple(m.source_root for m in member_table.MEMBERS)
    assert member_table.tests_roots() == tuple(m.tests_root for m in member_table.MEMBERS)
    assert member_table.source_roots(members=BOTH) == ("src", "packages/entropic-kernel/src")
    assert member_table.tests_roots(members=BOTH) == ("tests", "packages/entropic-kernel/tests")
    assert member_table.source_roots(members=()) == ()


def test_a_dotted_package_resolves_to_the_candidate_directory_of_every_member_holding_it() -> None:
    assert member_table.package_candidates("entropic_kernel.runtime", members=BOTH) == (
        "packages/entropic-kernel/src/entropic_kernel/runtime",
    )
    assert member_table.package_candidates("entropic_kernel", members=BOTH) == (
        "packages/entropic-kernel/src/entropic_kernel",
    )
    shared = member_table.package_candidates("entropic_substrate.core")
    assert shared[0] == "src/entropic_substrate/core"
    assert len(shared) == sum("entropic_substrate" in m.import_roots for m in member_table.MEMBERS)


def test_a_dotted_package_under_no_member_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match=r"no_such_root"):
        member_table.package_candidates("no_such_root.sub", members=BOTH)
    with pytest.raises(ValueError, match=r"^no member holds the import root 'entropic_kernel'"):
        member_table.package_candidates("entropic_kernel", members=(RESIDUE,))


def test_the_owner_of_a_path_is_the_deepest_member_directory_never_the_residue_first() -> None:
    """The residue's ``'.'`` is a prefix of every path: a first match would answer it for all."""
    for member in member_table.MEMBERS:
        for root in (member.source_root, member.tests_root):
            assert member_table.owner_of(f"{root}/x/y.py") == member, root
            assert member_table.owner_of(root) == member, root
    assert member_table.owner_of("scripts/member_table.py") == RESIDUE
    assert member_table.owner_of("packages/entropic-kernelx/src/a.py") == RESIDUE
    assert member_table.owner_of("packages/entropic-kernel/src/a.py", members=BOTH) == KERNEL
    assert member_table.owner_of("packages/entropic-kernel/src/a.py", members=(RESIDUE,)) == RESIDUE


def test_the_owner_of_a_path_refuses_a_path_that_is_not_relative_and_clean() -> None:
    for bad in ("/abs/path.py", "../escape.py", "src/../../x.py", ""):
        with pytest.raises(ValueError, match=r"relative"):
            member_table.owner_of(bad)
