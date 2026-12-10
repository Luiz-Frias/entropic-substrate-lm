"""Each guard that scans all source or all tests still acquires every member's root.

Slice 2a moved the scanning guards onto the member table, and a planted file proved each one sees
a member. Nothing held that reach afterwards: a guard narrowed back to the residue's root alone
goes on passing, because a scan that reads fewer files finds fewer violations. This file is the
standing proof, one parametrized id per site where a guard acquires the roots it scans.

A SITE is a call of ``repo_paths.source_roots`` or ``repo_paths.tests_roots``, or of
``member_table.source_roots`` or ``member_table.tests_roots``, in a file under any member's tests
root, ``scripts`` or ``tools``. The proof reads the guard's own source with ``ast`` (it never
imports a guard, which would add a test-to-test edge), and judges each site:

* the roots are the table's whole answer: a ``members=`` argument is refused unless it is the
  enclosing helper's own ``members`` parameter passed through, and that parameter's default is
  ``None`` or ``member_table.MEMBERS`` (a default cut to part of the table narrows every caller);
* the acquired roots are not indexed, sliced or picked from in the same expression, so
  ``(...)[:1]``, ``list(...)[0]`` and ``[next(iter(...))]`` all fail;
* when the site is bound to a name (``ROOTS = repo_paths.source_roots()``, bare or wrapped in a
  comprehension, tuple or call), every read of that name in its scope is judged the same way, so
  ``scan(ROOTS[:1])`` fails the id even though the acquisition itself is whole. A name bound at
  module level is followed through the whole file; one bound in a function, through that function.
  ``next(...)`` or ``itertools.islice(...)`` applied straight to the name fails too.

The judgement is syntactic. It follows a bound name, not an alias of it (``first = ROOTS``) and
not a parameter a helper receives, so a helper that narrows its own argument is not seen. Every
bound name in the guards today is read whole; ``test_a_bound_name_cut_at_a_read_is_refused`` holds
the shapes the rule refuses.

A guard whose site is narrowed fails its id; one whose site was removed fails the count in
``GUARDS`` (a count that is not stated is not held). A file that holds a site and is neither in
``GUARDS`` nor in ``NOT_A_GUARD`` fails the completeness test, so a new guard must join. Only exact
file rows are allowed, each with its reason, and ``NARROWS_ON_PURPOSE`` names the two self-test sites
that narrow by design.

Out of scope, and why. The mapping-coverage guard judges the residue's modules only (slice 2a
ruling 1) and has no site of this kind: its arm is the residue arm,
``test_mapping_coverage.py::TestTheGuardJudgesTheResidueAndOnlyTheResidue``. The guards that read
one NAMED package through ``repo_paths.package_dirs``, ``package_files`` or ``package_files_keyed``
take a dotted name and are not a scan of all roots. ``member_table.package_dirs`` consumers read a
configuration against the table and are not scans of source either.

A site that narrows on purpose (a guard's own self-test) is counted in ``GUARDS`` and carries no
id: nothing it reads is a scan, so no id could be falsified by narrowing it, and it is held by a
check that it still narrows.

Ids are the guard's label and the site's ordinal in source order, so they carry no series token
and do not move when a line does.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from pathlib import Path

import member_table
import pytest

import name_collector
import repo_paths

ROOT = repo_paths.REPO_ROOT
CALLEES = frozenset({"source_roots", "tests_roots"})
MODULES = frozenset({"repo_paths", "member_table"})
ALLOWED_DEFAULTS = frozenset({"None", "member_table.MEMBERS"})

# label -> (repo-relative file, how many sites it holds). Every site is one id.
GUARDS: dict[str, tuple[str, int]] = {
    "ceiling": ("tests/architecture/test_file_length_ceiling.py", 1),
    "module_identity": ("tests/architecture/test_module_identity.py", 1),
    "namespace_retired": ("tests/architecture/test_namespace_retired.py", 3),
    "old_prefix": ("tests/architecture/test_no_old_prefix.py", 2),
    "door_hygiene": ("tests/architecture/test_reader_door_hygiene.py", 2),
    "residue_count": ("tests/architecture/test_residue_count.py", 1),
    "string_import_ban": ("tests/architecture/test_string_import_ban.py", 3),
    "import_budget": ("tests/architecture/test_test_import_budget.py", 4),
    "observability": ("tests/repo/test_observability_conformance.py", 1),
    "roots_guard": ("tests/repo/test_roots_come_from_the_member_table.py", 1),
    "subprocess_env": ("tests/repo/test_subprocess_env_hygiene.py", 3),
    "suite_stages": ("tests/repo/test_suite_stages.py", 3),
    "suite_tiers": ("tests/repo/test_suite_tiers.py", 1),
    "type_checker_paths": ("tests/repo/test_type_checker_search_paths.py", 3),
    "name_collector": ("tests/support/name_collector.py", 1),
    "wave_monitor": ("tests/unit/composition/entrypoints/test_h_wave_monitor.py", 1),
    "ambient_source": (
        "tests/unit/composition/test_reader_identity_has_no_ambient_source.py",
        2,
    ),
    "sha256_caller_audit": ("tests/unit/kernel/identity/test_sha256_caller_audit.py", 1),
    "process_logs": ("tests/unit/kernel/runtime/test_h_worker_process_logs.py", 1),
    "operator_evidence": ("tests/unit/ladder/run/campaign/test_d1_operator_evidence.py", 1),
    "pair_request": ("tests/unit/ladder/run/test_h_pair_request.py", 1),
    "worker_log_events": ("tests/unit/ladder/run/worker/test_h_probe_log_events.py", 1),
    "source_attestation": ("tests/unit/ladder/run/worker/test_source_attestation.py", 1),
}

# Files that hold a site and scan nothing, each with its reason. Exact paths, never a pattern.
NOT_A_GUARD: dict[str, str] = {
    "tests/support/repo_paths.py": "defines the two functions; its calls delegate to the table",
    "tests/repo/test_repo_paths.py": "pins the helper's own answers, narrowed forms included",
    "tests/repo/test_member_table.py": "pins the table's own answers, narrowed forms included",
}

# (label, ordinal) -> why this site narrows on purpose. Each is a guard's own self-test that builds
# a deliberately small table or picks one root to plant a file in; none of them scans the tree.
# Exact rows, and a row whose site no longer narrows is stale: it can only shrink.
NARROWS_ON_PURPOSE: dict[tuple[str, int], str] = {
    ("string_import_ban", 2): "its self-test scans a scratch tree under a two-member scratch table",
    ("subprocess_env", 2): "its self-test indexes the last member's root to plant a file there",
}


def _sites_in(tree: ast.AST) -> list[ast.Call]:
    sites = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in CALLEES
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id in MODULES
    ]
    return sorted(sites, key=lambda node: (node.lineno, node.col_offset))


def find_sites(source: str) -> list[ast.Call]:
    """Every site in the module, in source order."""
    return _sites_in(ast.parse(source))


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _enclosing_function(
    node: ast.AST, parents: dict[ast.AST, ast.AST]
) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    current = node
    while current in parents:
        current = parents[current]
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return current
    return None


def _default_of(function: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> str:
    """The unparsed default of the parameter ``name``, ``"<none declared>"`` without one."""
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    padding: list[ast.expr | None] = [None] * (len(positional) - len(arguments.defaults))
    pairs = [
        *zip(positional, [*padding, *arguments.defaults], strict=True),
        *zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True),
    ]
    for argument, default in pairs:
        if argument.arg == name:
            return "<none declared>" if default is None else ast.unparse(default)
    raise KeyError(name)


def narrowing(source: str, ordinal: int) -> str | None:
    """Why the ``ordinal``-th site does not acquire the table's whole answer, or ``None``."""
    tree = ast.parse(source)
    parents = _parents(tree)
    site = _sites_in(tree)[ordinal]
    shown = ast.unparse(site)
    if site.args:
        return f"{shown}: the roots take no positional argument"
    for keyword in site.keywords:
        if keyword.arg != "members":
            continue
        function = _enclosing_function(site, parents)
        passes_through = isinstance(keyword.value, ast.Name) and keyword.value.id == "members"
        if not (passes_through and function is not None):
            return f"{shown}: members= is not the helper's own parameter passed through"
        try:
            default = _default_of(function, "members")
        except KeyError:
            return f"{shown}: members= names a parameter the helper does not have"
        if default not in ALLOWED_DEFAULTS | {"<none declared>"}:
            return f"{shown}: the helper's members default is {default}, a part of the table"
    cut = _narrowing_use(site, parents)
    if cut is not None:
        return f"{shown}: the acquired roots are indexed, sliced or picked from ({cut})"
    current: ast.AST = site
    while current in parents and not isinstance(current, ast.stmt):
        current = parents[current]
    for name in _bound_names(current):
        scope = _enclosing_function(site, parents) or tree
        for use in _reads_of(name, scope):
            cut = _narrowing_use(use, parents)
            if cut is not None:
                return f"{shown}: the roots bound to {name} are narrowed at a read ({cut})"
    return None


def _bound_names(statement: ast.AST) -> set[str]:
    """The plain names a statement binds its right-hand side to, nothing for any other statement."""
    if isinstance(statement, ast.Assign):
        targets: list[ast.expr] = statement.targets
    elif isinstance(statement, ast.AnnAssign):
        targets = [statement.target]
    else:
        return set()
    return {
        node.id
        for target in targets
        for node in ast.walk(target)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


def _reads_of(name: str, scope: ast.AST) -> list[ast.Name]:
    return [
        node
        for node in ast.walk(scope)
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)
    ]


def _callee_name(call: ast.Call) -> str:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return ""


def _narrowing_use(use: ast.Name, parents: dict[ast.AST, ast.AST]) -> str | None:
    """The expression that cuts the roots a name holds down to part, or ``None`` for a whole read.

    A subscript on the name, or on anything built from it, cuts. ``next`` and ``islice`` cut only
    while the walk has not passed through a comprehension: ``next(r for r in ROOTS if ...)`` is a
    search over every root, not a first-root pick.
    """
    current: ast.AST = use
    in_comprehension = False
    while current in parents and not isinstance(current, ast.stmt):
        above = parents[current]
        if isinstance(above, ast.Subscript) and above.value is current:
            return ast.unparse(above)
        in_comprehension = in_comprehension or isinstance(above, ast.comprehension)
        if (
            isinstance(above, ast.Call)
            and not in_comprehension
            and _callee_name(above) in {"next", "islice"}
            and above.args
            and above.args[0] is current
        ):
            return ast.unparse(above)
        current = above
    return None


def holds(label: str, ordinal: int) -> str | None:
    """Judge one site of one guard, reading the guard's own file."""
    relative, count = GUARDS[label]
    source = (ROOT / relative).read_text(encoding="utf-8")
    found = len(find_sites(source))
    if found != count:
        return f"{relative} holds {found} sites, the table states {count}"
    return narrowing(source, ordinal)


def site_ids() -> list[pytest.ParameterSet]:
    return [
        pytest.param(label, ordinal, id=f"{label}-{ordinal}")
        for label, (_, count) in GUARDS.items()
        for ordinal in range(count)
        if (label, ordinal) not in NARROWS_ON_PURPOSE
    ]


@pytest.mark.parametrize(("label", "ordinal"), site_ids())
def test_the_guard_still_acquires_every_members_root(label: str, ordinal: int) -> None:
    problem = holds(label, ordinal)
    assert problem is None, problem


def holders(root: Path = ROOT, members: Sequence[member_table.Member] | None = None) -> set[str]:
    """Every file under a tests root, ``scripts`` or ``tools`` that holds at least one site."""
    return {
        path.relative_to(root).as_posix()
        for path in name_collector.scanned_files(root, members)
        if find_sites(path.read_text(encoding="utf-8"))
    }


def test_every_file_that_holds_a_site_is_a_stated_guard_or_a_stated_exception() -> None:
    stated = {relative for relative, _ in GUARDS.values()} | set(NOT_A_GUARD)
    assert holders() == stated


def test_no_exception_row_is_also_a_guard_and_every_row_names_a_file_that_exists() -> None:
    guards = {relative for relative, _ in GUARDS.values()}
    assert not guards & set(NOT_A_GUARD)
    assert [row for row in (*guards, *NOT_A_GUARD) if not (ROOT / row).is_file()] == []
    assert len(guards) == len(GUARDS), "two labels name one file"
    assert all(reason for reason in NOT_A_GUARD.values())


def test_every_purposeful_narrowing_names_a_site_that_exists_and_still_narrows() -> None:
    for (label, ordinal), reason in NARROWS_ON_PURPOSE.items():
        relative, count = GUARDS[label]
        assert ordinal < count, (label, ordinal)
        assert reason
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert len(find_sites(source)) == count, f"{relative} no longer holds {count} sites"
        assert narrowing(source, ordinal) is not None, f"{label}-{ordinal} no longer narrows"


def test_the_guard_labels_and_ids_carry_no_series_token() -> None:
    for label in GUARDS:
        assert name_collector.SERIES_IDENTIFIER.search(label) is None, label
        assert name_collector.SERIES_PREFIXES.search(f"{label}-0") is None, label


def test_the_collected_ids_name_each_guard() -> None:
    assert len(site_ids()) == sum(count for _, count in GUARDS.values()) - len(NARROWS_ON_PURPOSE)
    assert {str(param.values[0]) for param in site_ids()} == set(GUARDS)


# --- the judgement has teeth: each narrowing is refused in a scratch source -------------------


@pytest.mark.parametrize(
    "source",
    [
        "ROOTS = repo_paths.source_roots()[:1]\n",
        "ROOTS = repo_paths.tests_roots()[0]\n",
        "ROOTS = list(repo_paths.source_roots())[:1]\n",
        "ROOTS = tuple(member_table.tests_roots())[1:]\n",
        "ROOTS = repo_paths.source_roots(members=member_table.MEMBERS[:1])\n",
        "ROOTS = repo_paths.source_roots(members=())\n",
        "def helper(members=member_table.MEMBERS[:1]):\n    return repo_paths.source_roots(members=members)\n",
        "def helper(members=(member_table.MEMBERS[0],)):\n    return repo_paths.tests_roots(members=members)\n",
        "def helper():\n    return repo_paths.source_roots(members=members)\n",
        "def helper(other):\n    return repo_paths.source_roots(members=members)\n",
        "ROOTS = (*member_table.source_roots()[:1], 'x')\n",
        "ROOTS = [next(iter(repo_paths.source_roots()))]\n",
        "ROOTS = list(itertools.islice(repo_paths.tests_roots(), 1))\n",
        "ROOTS = tuple(islice(member_table.source_roots(), 1))\n",
    ],
    ids=[
        "slice",
        "index",
        "list_slice",
        "tuple_slice",
        "members_slice",
        "members_empty",
        "helper_default_slice",
        "helper_default_tuple",
        "members_not_a_parameter",
        "members_missing_parameter",
        "starred_slice",
        "next_iter_in_a_list",
        "qualified_islice_in_a_call",
        "islice_in_a_call",
    ],
)
def test_a_narrowed_acquisition_is_refused(source: str) -> None:
    assert narrowing(source, 0) is not None


@pytest.mark.parametrize(
    "source",
    [
        "ROOTS = repo_paths.source_roots()\n",
        "ROOTS = repo_paths.python_files(repo_paths.tests_roots())\n",
        "ROOTS = [str(path) for path in repo_paths.source_roots()]\n",
        "ROOTS = (*member_table.source_roots(), 'extra')\n",
        "def helper(root, members=None):\n    return repo_paths.source_roots(root=root, members=members)\n",
        "def helper(root, members):\n    return repo_paths.tests_roots(root=root, members=members)\n",
        "def helper(*, members=member_table.MEMBERS):\n    return member_table.source_roots(members=members)\n",
        "def helper(root=ROOT):\n    return repo_paths.source_roots(root=root)\n",
        "found = next(r for r in repo_paths.tests_roots() if r.is_dir())\n",
    ],
    ids=[
        "plain",
        "wrapped_by_the_reader",
        "comprehension",
        "starred",
        "helper_default_none",
        "helper_required",
        "helper_default_table",
        "root_only",
        "search_over_every_root",
    ],
)
def test_the_whole_table_acquisition_is_accepted(source: str) -> None:
    assert narrowing(source, 0) is None


@pytest.mark.parametrize(
    "source",
    [
        "ROOTS = repo_paths.source_roots()\nscan(ROOTS[:1])\n",
        "ROOTS = repo_paths.tests_roots()\nfor root in ROOTS[0:1]:\n    scan(root)\n",
        "ROOTS = [str(p) for p in repo_paths.source_roots()]\nscan(ROOTS[0])\n",
        "ROOTS = (*member_table.source_roots(), 'extra')\nscan(list(ROOTS)[:1])\n",
        "ROOTS: tuple = repo_paths.source_roots()\nscan(ROOTS[1:])\n",
        "ROOTS = repo_paths.source_roots()\ndef check():\n    return scan(ROOTS[:1])\n",
        "def helper():\n    roots = repo_paths.tests_roots()\n    return scan(roots[:1])\n",
        "ROOTS = repo_paths.source_roots()\nscan(next(iter(ROOTS)))\n",
        "ROOTS = repo_paths.source_roots()\nscan(islice(ROOTS, 1))\n",
        "ROOTS = repo_paths.source_roots()\nscan(itertools.islice(ROOTS, 1))\n",
        "ROOTS = repo_paths.source_roots()\nscan([r for r in ROOTS][:1])\n",
    ],
    ids=[
        "slice_at_use",
        "loop_slice",
        "index_after_wrapping",
        "list_slice_after_star",
        "annotated_binding",
        "module_name_cut_in_a_function",
        "function_name_cut_in_the_function",
        "next_iter",
        "islice",
        "qualified_islice",
        "slice_of_a_comprehension",
    ],
)
def test_a_bound_name_cut_at_a_read_is_refused(source: str) -> None:
    assert "narrowed at a read" in (narrowing(source, 0) or "")


@pytest.mark.parametrize(
    "source",
    [
        "ROOTS = repo_paths.source_roots()\nscan(ROOTS)\n",
        "ROOTS = [str(p) for p in repo_paths.source_roots()]\nscan([root, *ROOTS, other])\n",
        "ROOTS = repo_paths.tests_roots()\nfound = next(r for r in ROOTS if r.is_dir())\n",
        "ROOTS = repo_paths.tests_roots()\nfound = [r[:1] for r in ROOTS]\n",
        "ROOTS = repo_paths.tests_roots()\nassert len(ROOTS) == 8\n",
        "def helper():\n    roots = repo_paths.tests_roots()\n    return scan(roots)\n"
        "def other():\n    roots = ['a']\n    return roots[:1]\n",
        "ROOTS = repo_paths.source_roots()\nother = ['a']\nscan(other[:1])\n",
    ],
    ids=[
        "whole_read",
        "starred_read",
        "search_not_a_pick",
        "slice_of_each_element",
        "length_only",
        "same_name_in_another_function",
        "another_name_sliced",
    ],
)
def test_a_bound_name_read_whole_is_accepted(source: str) -> None:
    assert narrowing(source, 0) is None


def test_the_live_guards_that_bind_their_roots_to_a_name_are_read_whole() -> None:
    """Every site of every stated guard that binds to a name is judged through its reads."""
    bound = 0
    for label, (relative, _) in GUARDS.items():
        source = (ROOT / relative).read_text(encoding="utf-8")
        tree = ast.parse(source)
        parents = _parents(tree)
        for ordinal, site in enumerate(_sites_in(tree)):
            statement: ast.AST = site
            while statement in parents and not isinstance(statement, ast.stmt):
                statement = parents[statement]
            if _bound_names(statement) and (label, ordinal) not in NARROWS_ON_PURPOSE:
                bound += 1
                assert narrowing(source, ordinal) is None, (label, ordinal)
    assert bound >= 1, "no guard binds its roots to a name; the follow rule has nothing to judge"


def test_a_site_removed_or_added_is_refused_by_the_stated_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relative, count = GUARDS["ceiling"]
    assert holds("ceiling", 0) is None
    monkeypatch.setitem(GUARDS, "ceiling", (relative, count + 1))
    assert "holds 1 sites, the table states 2" in (holds("ceiling", 0) or "")
    monkeypatch.setitem(GUARDS, "ceiling", (relative, count - 1))
    assert "holds 1 sites, the table states 0" in (holds("ceiling", 0) or "")


def test_a_file_that_gains_a_site_outside_the_table_is_found_by_the_completeness_scan(
    tmp_path: Path,
) -> None:
    residue = member_table.MEMBERS[0]
    planted = tmp_path / residue.tests_root / "unit" / "sample.py"
    planted.parent.mkdir(parents=True)
    planted.write_text("ROOTS = repo_paths.source_roots()\n", encoding="utf-8")
    assert holders(tmp_path) == {f"{residue.tests_root}/unit/sample.py"}


# --- no live caller narrows the members a judging helper reads ----------------------------------

# Helpers that take a ``members`` argument and pass it to the table. Matched by callee name, so a
# same-named function elsewhere is judged by the same rule: the rule only fires on a members
# argument, and only a real live call passes one.
MEMBERS_HELPERS = frozenset(
    {"_live", "_scan", "scanned_files", "holders", "scan", "judge", "collect"}
)
# Helpers whose ``members`` is the second positional parameter, so ``f(root, members)`` is checked.
MEMBERS_SECOND_POSITIONAL = frozenset({"_live", "_scan", "scanned_files", "holders"})

# (repo-relative file, enclosing function) -> why that call passes a members argument that is not
# the whole table. Exact rows, each with its reason; a row whose call goes away is stale and fails.
CUT_ON_PURPOSE: dict[tuple[str, str], str] = {
    (
        "tests/architecture/test_residue_count.py",
        "test_a_table_without_a_residue_row_is_refused_by_name",
    ): "asserts the refusal of a table with no residue row; it raises before it reads a file",
    (
        "tests/support/name_collector.py",
        "collect",
    ): "passes table, which is members or the whole table: a derived pass-through, never a cut",
}


def _callee_of(call: ast.Call) -> str:
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return ""


def _parameter_names(function: ast.FunctionDef | ast.AsyncFunctionDef | None) -> set[str]:
    if function is None:
        return set()
    arguments = function.args
    return {
        argument.arg
        for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)
    }


def cut_members_callers(source: str) -> list[tuple[str, str]]:
    """``(enclosing function, members argument)`` of every call that passes a non-pass-through members.

    A members argument is a pass-through only when it is the bare name ``members`` and the enclosing
    function takes ``members`` as a parameter. A scratch-tree self-test (its enclosing function takes
    ``tmp_path``) builds its own table and is not a live judge, so it is not flagged.
    """
    tree = ast.parse(source)
    parents = _parents(tree)
    flagged: list[tuple[str, str]] = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or _callee_of(call) not in MEMBERS_HELPERS:
            continue
        values = [keyword.value for keyword in call.keywords if keyword.arg == "members"]
        if _callee_of(call) in MEMBERS_SECOND_POSITIONAL and len(call.args) > 1:
            values.append(call.args[1])
        function = _enclosing_function(call, parents)
        parameters = _parameter_names(function)
        if "tmp_path" in parameters:
            continue
        for value in values:
            passes_through = (
                isinstance(value, ast.Name) and value.id == "members" and "members" in parameters
            )
            if not passes_through:
                name = function.name if function is not None else "<module>"
                flagged.append((name, ast.unparse(value)))
    return flagged


def _cut_members_in_tree(root: Path = ROOT) -> list[str]:
    offenders: list[str] = []
    for path in name_collector.scanned_files(root):
        relative = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8")
        for function, text in cut_members_callers(source):
            if (relative, function) not in CUT_ON_PURPOSE:
                offenders.append(f"{relative}:{function}: {text}")
    return offenders


def test_no_live_caller_passes_a_cut_members_to_a_judging_helper() -> None:
    assert _cut_members_in_tree() == []


def test_every_cut_on_purpose_row_still_names_a_real_call() -> None:
    present = {
        (path.relative_to(ROOT).as_posix(), function)
        for path in name_collector.scanned_files(ROOT)
        for function, _ in cut_members_callers(path.read_text(encoding="utf-8"))
    }
    assert [row for row in CUT_ON_PURPOSE if row not in present] == []
    assert all(reason for reason in CUT_ON_PURPOSE.values())


def test_a_live_keyword_cut_is_refused() -> None:
    planted = "def test_live_tree_is_clean():\n    assert _live(members=MEMBERS[:1]) == []\n"
    assert cut_members_callers(planted) == [("test_live_tree_is_clean", "MEMBERS[:1]")]


def test_a_live_positional_cut_is_refused() -> None:
    planted = "def test_live_tree_is_clean():\n    assert _live(ROOT, MEMBERS[:1]) == []\n"
    assert cut_members_callers(planted) == [("test_live_tree_is_clean", "MEMBERS[:1]")]


def test_a_members_name_bound_to_a_cut_in_the_test_is_refused() -> None:
    planted = (
        "def test_live_tree_is_clean():\n"
        "    members = MEMBERS[:1]\n"
        "    assert _live(members=members) == []\n"
    )
    assert cut_members_callers(planted) == [("test_live_tree_is_clean", "members")]


def test_a_scratch_tree_self_test_may_pass_its_own_table() -> None:
    planted = "def test_planted(tmp_path):\n    assert _live(tmp_path, MEMBERS[:1])\n"
    assert cut_members_callers(planted) == []


def test_a_helper_that_passes_its_members_parameter_through_is_not_flagged() -> None:
    planted = "def holders(root, members=None):\n    return scanned_files(root, members)\n"
    assert cut_members_callers(planted) == []
