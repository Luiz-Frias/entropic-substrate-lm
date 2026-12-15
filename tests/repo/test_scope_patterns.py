"""Every path a guard is keyed on must name something that exists.

The tooling is full of path-shaped scope: the ship scope guard's patterns, the
commit stage's deferred roots, the logger smoke's registry of module names,
the dead-code report's roots, and the three configs that tell the type
checker, the linter and the import contracts where first-party code lives.
A pattern that matches nothing guards nothing, and nothing says so: move
``kernel/runtime/logging.py`` and the pattern that sent a logging change
through the live gate keeps passing every test while matching no file.

Each table below is checked against what git TRACKS. A pattern kept for a
file that does not exist today sits in a named allow-list with its reason, so
"matches nothing" is always either a failure or a written decision.
"""

from __future__ import annotations

import configparser
import fnmatch
import re
import subprocess  # nosec B404 -- fixed git argv, no shell
import tomllib
from collections.abc import Iterable, Sequence
from configparser import ConfigParser

import dead_code_report
import logger_smoke
import member_table
import pytest
import ship_scope
import suite_stages as stages
import yaml

import ban_contracts
import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT

# A personal, gitignored recipe file: a root for the dead-code report where it
# exists, and legitimately absent from a clone.
UNTRACKED_ROOT_FILES = {"justfile.local": "personal recipes, gitignored"}

# A member's package directory that holds no Python module on purpose, by directory.
# The entry goes red when the directory gains a tracked module (the reason is then
# false and the entry must go) and when the table no longer has the row.
EMPTY_PACKAGE_DIRS = {
    "packages/entropic-core/src/entropic_substrate": (
        "entropic-core holds no module until horizon M4 moves the residue's core whole: a "
        "regular package's first directory wins whole, so nothing may sit under core/ here"
    ),
}


def _tracked() -> list[str]:
    listing = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", "ls-files", "-z"], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout
    return [name for name in listing.split("\0") if name]


def unmatched(patterns: Iterable[str], tracked: Sequence[str]) -> list[str]:
    """The fnmatch patterns that match no tracked path."""
    return [
        pattern
        for pattern in patterns
        if not any(fnmatch.fnmatchcase(path, pattern) for path in tracked)
    ]


def missing_prefixes(prefixes: Iterable[str], tracked: Sequence[str]) -> list[str]:
    """The directory prefixes under which nothing is tracked."""
    return [prefix for prefix in prefixes if not any(path.startswith(prefix) for path in tracked)]


TRACKED = _tracked()


# --- the two pure helpers have teeth of their own ----------------------------


def test_a_pattern_or_prefix_that_matches_nothing_is_named() -> None:
    tracked = ["src/pkg/a_log_events.py", "docs/x.md"]
    assert unmatched(["src/pkg/*_log_events.py", "src/pkg/moved.py"], tracked) == [
        "src/pkg/moved.py"
    ]
    assert missing_prefixes(["docs/", "notebooks/"], tracked) == ["notebooks/"]


# --- scripts/ship_scope.py ---------------------------------------------------


def test_every_ship_scope_root_pattern_matches_a_tracked_path() -> None:
    assert unmatched(ship_scope.ROOT_PATTERNS, TRACKED) == []


def test_every_ship_scope_package_pattern_matches_inside_some_members_package() -> None:
    """Per TEMPLATE, across members: a member need not hold every guarded file."""
    packages = member_table.package_dirs()
    dead = [
        pattern
        for pattern in ship_scope.PACKAGE_PATTERNS
        if len(unmatched([f"{package}/{pattern}" for package in packages], TRACKED))
        == len(packages)
    ]
    assert dead == [], "a guard pattern no member's package matches: the file moved or was deleted"


def test_some_members_live_tier_is_guarded_and_holds_tests() -> None:
    live = [pattern for pattern in ship_scope.INFRA_PATTERNS if pattern.endswith("/live/*")]
    assert live == [f"{tier}/*" for tier in member_table.tier_paths("live")]
    assert unmatched(live, TRACKED) == []


def test_the_gate_recipe_the_guard_watches_exists() -> None:
    """Every watched recipe, not one string: a renamed second recipe would guard nothing."""
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    assert len(ship_scope.GATE_RECIPES) == len(set(ship_scope.GATE_RECIPES)) >= 2
    missing = [
        name for name in ship_scope.GATE_RECIPES if ship_scope.recipe_text(justfile, name) == ""
    ]
    assert missing == []


# --- scripts/suite_stages.py -------------------------------------------------


def test_every_deferred_root_and_name_is_tracked() -> None:
    assert missing_prefixes(stages.DEFERRED_ROOTS, TRACKED) == []
    assert sorted(stages.DEFERRED_NAMES - set(TRACKED)) == []


def test_every_deferred_prefix_is_a_directory_prefix() -> None:
    """``startswith`` on a prefix without its slash would also defer a sibling path."""
    assert [prefix for prefix in stages.DEFERRED_PREFIXES if not prefix.endswith("/")] == []


# --- scripts/logger_smoke.py -------------------------------------------------


def _module_exists(dotted: str) -> bool:
    return any(path in TRACKED for path in member_table.module_files(dotted))


def test_every_series_path_names_tracked_first_party_modules() -> None:
    missing = [
        f"{entry.name}: {dotted}"
        for entry in logger_smoke.SERIES_PATHS
        for dotted in (
            entry.vocabulary,
            *([entry.emitter.split(":", 1)[0]] if entry.emitter else []),
        )
        if not _module_exists(dotted)
    ]
    assert missing == []


def test_a_module_name_under_no_member_is_not_treated_as_present() -> None:
    # A landed layer root with a made-up leaf: a made-up FIRST segment would read
    # as a retired address to tests/architecture/test_no_old_prefix.py.
    assert not _module_exists("entropic_substrate.kernel.no_such_module")
    assert not _module_exists("torch.nn")
    assert _module_exists("entropic_substrate.kernel.runtime.logging")


def test_the_logger_smoke_image_mounts_every_source_root_it_needs() -> None:
    """The image supplies an interpreter; the tree under test is mounted over it."""
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    recipe = ship_scope.recipe_text(justfile, "logger-smoke-image")
    assert recipe != ""
    for member in member_table.MEMBERS:
        mount = f"/{member.source_root}:/app/{member.source_root}:ro"
        assert mount in recipe, f"logger-smoke-image does not mount {member.source_root}"


# --- scripts/dead_code_report.py ---------------------------------------------


def test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason() -> None:
    files = set(dead_code_report.DEFAULT_ROOT_FILES)
    assert set(UNTRACKED_ROOT_FILES) <= files, "an allow-list entry the report no longer reads"
    assert sorted(files - set(TRACKED) - set(UNTRACKED_ROOT_FILES)) == []
    assert (
        missing_prefixes([f"{name}/" for name in dead_code_report.DEFAULT_ROOT_DIRS], TRACKED) == []
    )
    for package in dead_code_report.default_packages():
        # A namespace root (PEP 420) has no __init__.py; what it must hold is
        # modules the repository tracks, so a root that went missing still fails.
        assert package.is_dir(), package
        relative = package.relative_to(REPO_ROOT).as_posix()
        holds_a_module = any(
            path.startswith(f"{relative}/") and path.endswith(".py") for path in TRACKED
        )
        if relative in EMPTY_PACKAGE_DIRS:
            assert not holds_a_module, f"{relative} holds a module: drop its allow-list entry"
        else:
            assert holds_a_module, package
    registered = {
        path.relative_to(REPO_ROOT).as_posix() for path in dead_code_report.default_packages()
    }
    assert set(EMPTY_PACKAGE_DIRS) <= registered, "an allow-list entry for a row that is gone"


def test_every_entrypoint_directory_exists_in_some_package() -> None:
    packages = member_table.package_dirs()
    for name in dead_code_report.ENTRYPOINT_DIRS:
        assert missing_prefixes([f"{package}/{name}/" for package in packages], TRACKED) != [
            f"{package}/{name}/" for package in packages
        ], f"entrypoint directory {name!r} exists in no member's package"


# --- configs that say where first-party code lives ---------------------------
#
# These are read, never written, here. The hook file is an operator ask; a red
# test below is what tells the next horizon that an ask is due.


def _pyproject() -> dict[str, object]:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _table(config: object, *keys: str) -> dict[str, object]:
    for key in keys:
        assert isinstance(config, dict), keys
        config = config[key]
    assert isinstance(config, dict), keys
    return config


def test_the_type_checker_sees_every_members_source_root() -> None:
    include = _table(_pyproject(), "tool", "basedpyright")["include"]
    assert isinstance(include, list)
    unseen = [
        member.source_root for member in member_table.MEMBERS if member.source_root not in include
    ]
    assert unseen == [], "a member's source root the strict type checker never reads"


def test_the_type_checker_resolves_every_members_source_root_without_an_environment() -> None:
    """``include`` says what is read; ``extraPaths`` says where a first-party import resolves.

    MEASURED 2026-12-08 (integration check of the workspace-members slice): with no
    environment beside it the checker reported 0 errors on a planted cross-member type error,
    and 2 errors in the checkout, where it found the member roots through the environment's
    editable path files. ``reportMissingImports`` is off, so an unresolved member import is
    silent. The search paths therefore name every member's source root themselves.
    """
    extra = _table(_pyproject(), "tool", "basedpyright").get("extraPaths")
    assert isinstance(extra, list), "[tool.basedpyright] extraPaths is missing"
    assert sorted(extra) == sorted(member.source_root for member in member_table.MEMBERS), (
        "the type checker's import search paths are not the member table's source roots"
    )


def test_the_type_check_hook_fires_on_every_members_package() -> None:
    config = yaml.safe_load((REPO_ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [
        hook for repo in config["repos"] for hook in repo["hooks"] if hook["id"] == "basedpyright"
    ]
    assert len(hooks) == 1
    files = re.compile(hooks[0]["files"])
    unseen = [
        package
        for package in member_table.package_dirs()
        if not files.search(f"{package}/module.py")
    ]
    assert unseen == [], "a package whose changes never trigger the type-check hook"


def test_the_linter_and_the_import_contracts_know_every_import_root() -> None:
    roots = {root for member in member_table.MEMBERS for root in member.import_roots}
    first_party = _table(_pyproject(), "tool", "ruff", "lint", "isort")["known-first-party"]
    assert isinstance(first_party, list)
    assert sorted(roots - set(first_party)) == [], "an import root ruff sorts as third-party"
    contracts = ConfigParser()
    contracts.read(REPO_ROOT / ".importlinter", encoding="utf-8")
    declared = set(contracts["importlinter"]["root_packages"].split())
    assert sorted(roots - declared) == [], "an import root the import contracts never analyse"


# --- every import root the table does not share is banned from the shared namespace -----------

_THIRD = member_table.Member(
    name="entropic-third",
    source_root="packages/entropic-third/src",
    import_roots=("entropic_third",),
    tests_root="packages/entropic-third/tests",
    kinds=("unit",),
)
_BAN_TEMPLATE = (
    "[importlinter:contract:third-ban]\n"
    "name = The third root never imports the shared namespace\n"
    "type = forbidden\n"
    "source_modules =\n    {source}\n"
    "forbidden_modules =\n    entropic_substrate\n"
)


def _unbanned(
    text: str, members: tuple[member_table.Member, ...] = member_table.MEMBERS
) -> list[str]:
    return ban_contracts.unbanned_roots(members, ban_contracts.parse(text))


def test_every_liftable_root_has_a_ban_contract_in_the_committed_text() -> None:
    contracts = ConfigParser()
    contracts.read(REPO_ROOT / ".importlinter", encoding="utf-8")
    liftable = ban_contracts.liftable_roots(member_table.MEMBERS)
    assert liftable, "a table with no liftable root has nothing to ban: it is not this table"
    declared = set(contracts["importlinter"]["root_packages"].split())
    assert set(liftable) <= declared, "a liftable root the import contracts never analyse"
    assert ban_contracts.unbanned_roots(member_table.MEMBERS, contracts) == []
    namespace = ban_contracts.shared_roots(member_table.MEMBERS)
    assert not namespace & set(liftable)


def test_a_third_liftable_root_in_a_scratch_table_without_a_contract_is_named() -> None:
    members = (*member_table.MEMBERS, _THIRD)
    text = ban_contracts.committed_text()
    assert _unbanned(text, members) == ["entropic_third"]
    assert _unbanned(text + "\n" + _BAN_TEMPLATE.format(source="entropic_third"), members) == []


@pytest.mark.parametrize(
    "weakening",
    [
        pytest.param(
            "ignore_imports =\n    entropic_third -> entropic_substrate.cli\n", id="ignore"
        ),
        pytest.param("allow_indirect_imports = true\n", id="indirect"),
        pytest.param("as_packages = false\n", id="packages"),
        pytest.param("unmatched_ignore_imports_alerting = none\n", id="alerting"),
    ],
)
def test_a_ban_with_a_weakening_key_counts_as_absent(weakening: str) -> None:
    members = (*member_table.MEMBERS, _THIRD)
    text = _BAN_TEMPLATE.format(source="entropic_third") + weakening
    assert _unbanned(text, members) == ["entropic_kernel", "entropic_platform", "entropic_third"]


@pytest.mark.parametrize(
    "ban",
    [
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third.*"),
            id="wildcard-source",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third\n    entropic_kernel"),
            id="two-sources",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third").replace(
                "entropic_substrate", "entropic_*"
            ),
            id="wildcard-forbidden",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third").replace("entropic_substrate", "mlflow"),
            id="forbids-another-thing",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third").replace("forbidden", "layers", 1),
            id="not-forbidden-type",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third").replace("name =", "label ="),
            id="no-name",
        ),
        pytest.param(
            _BAN_TEMPLATE.format(source="entropic_third").replace("source_modules", "source"),
            id="no-source",
        ),
    ],
)
def test_a_contract_outside_the_closed_ban_shape_counts_as_absent(ban: str) -> None:
    members = (*member_table.MEMBERS, _THIRD)
    assert "entropic_third" in _unbanned(ban, members)


def test_an_unparsable_contract_text_is_an_error_never_an_answer() -> None:
    members = (*member_table.MEMBERS, _THIRD)
    with pytest.raises(configparser.Error):
        _unbanned("source_modules = entropic_third\n", members)  # no section header
    with pytest.raises(configparser.Error):
        _unbanned(_BAN_TEMPLATE.format(source="entropic_third") * 2, members)  # duplicate section
    with pytest.raises(configparser.Error):
        _unbanned(
            _BAN_TEMPLATE.format(source="entropic_third").replace(
                "never imports", "never 100% imports"
            ),
            members,
        )  # a percent sign breaks interpolation: loud, not skipped


def test_a_table_with_no_shared_root_is_refused_by_name() -> None:
    with pytest.raises(ValueError, match="no import root is held by more than one member"):
        ban_contracts.shared_roots(member_table.MEMBERS[:3])


def test_ruff_resolves_every_members_source_and_tests_root() -> None:
    sources = _table(_pyproject(), "tool", "ruff")["src"]
    assert isinstance(sources, list)
    wanted = {
        root for member in member_table.MEMBERS for root in (member.source_root, member.tests_root)
    }
    assert sorted(wanted - set(sources)) == []


def test_pytest_collects_from_every_members_tests_root() -> None:
    testpaths = _table(_pyproject(), "tool", "pytest", "ini_options")["testpaths"]
    assert isinstance(testpaths, list)
    assert sorted({member.tests_root for member in member_table.MEMBERS} - set(testpaths)) == []


@pytest.mark.parametrize(
    "header_key",
    [
        pytest.param("exclude_type_checking_imports = True\n", id="type-checking-guarded"),
        pytest.param("unmatched_ignore_imports_alerting = none\n", id="alerting"),
    ],
)
def test_a_header_key_beyond_the_allow_list_counts_every_ban_as_absent(header_key: str) -> None:
    """A header option reaches every contract, so it must count as a weakening of all of them."""
    text = ban_contracts.committed_text().replace(
        "[importlinter]\n", "[importlinter]\n" + header_key, 1
    )
    assert _unbanned(text) == list(ban_contracts.liftable_roots(member_table.MEMBERS))


def test_the_committed_header_carries_only_the_allow_listed_keys() -> None:
    assert ban_contracts.header_is_closed(ban_contracts.parse(ban_contracts.committed_text()))


def _ci_lint_imports_commands(workflow: str) -> list[str]:
    """The complete ``run`` value of every workflow step that invokes ``lint-imports``.

    The workflow is parsed, never scanned by line: a plain scalar folds its continuation lines
    into the one command the runner executes, so a flag on a later physical line is part of it.
    A document with no ``jobs`` mapping, or a job with no ``steps`` list, raises.
    """
    document = yaml.safe_load(workflow)
    return [
        step["run"]
        for job in document["jobs"].values()
        for step in job["steps"]
        if isinstance(step.get("run"), str) and "lint-imports" in step["run"]
    ]


def test_the_import_gate_runs_every_contract_and_no_narrowed_subset() -> None:
    """A ``--contract`` flag in the gate would run a subset of the bans and report green."""
    justfile = (REPO_ROOT / "justfile").read_text(encoding="utf-8")
    recipe = ship_scope.recipe_text(justfile, "lint-imports")
    assert recipe != ""
    assert "lint-imports" in recipe
    assert "--contract" not in recipe, "the lint-imports recipe runs a subset of the contracts"
    ci = (REPO_ROOT / ".github" / "workflows" / "ci.yaml").read_text(encoding="utf-8")
    commands = _ci_lint_imports_commands(ci)
    assert commands, "the CI workflow has no lint-imports step"
    assert not [command for command in commands if "--contract" in command]


_FOLDED_STEP = (
    "jobs:\n  gate:\n    steps:\n      - name: Import layers\n"
    "        run: uv run --no-sync lint-imports\n          --contract landed-layers\n"
)
_BLOCK_STEP = (
    "jobs:\n  gate:\n    steps:\n      - name: Import layers\n"
    "        run: |\n          uv run --no-sync lint-imports \\\n            --contract landed-layers\n"
)


@pytest.mark.parametrize(
    "step", [pytest.param(_FOLDED_STEP, id="folded"), pytest.param(_BLOCK_STEP, id="block")]
)
def test_a_narrowed_ci_command_is_seen_whole_however_the_yaml_wraps_it(step: str) -> None:
    """The CI check reads each step's complete ``run`` value, not the physical line it starts on.

    A plain scalar folds its continuation lines into one command, so ``--contract`` on the second
    line narrows the gate while the first line (the only one a line scan reads) looks clean.
    """
    first_lines = [line for line in step.splitlines() if "lint-imports" in line and "run:" in line]
    assert not [line for line in first_lines if "--contract" in line], "the line scan is blind here"
    commands = _ci_lint_imports_commands(step)
    assert len(commands) == 1
    assert "--contract landed-layers" in " ".join(commands[0].replace("\\\n", " ").split())
