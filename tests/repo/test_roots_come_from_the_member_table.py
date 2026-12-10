"""No test or script spells a source root or a tests root: they come from the member table.

A guard that scans "all source" or "all tests" with its own spelling of the root goes on
reading the residue after a module moves, and a file planted under a member is invisible to
it. A guard that walks a directory that has gone quiet does not fail: it passes on nothing. So
the rule is a standing test at zero: every file under any member's tests root, ``scripts`` and
``tools`` is read, and one that spells a root and is not in ``ALLOWLIST`` fails.

What counts as spelling a root. The spellings are DERIVED from ``scripts/member_table.py``
(each source root, each ``<source root>/<import root>``, each tests root), so a member added
there extends this test without an edit here. A site is one of:

* a string constant equal to a spelling (a trailing slash is ignored), or a glob pathspec that
  starts with one (``"src/entropic_substrate/**"``): the spelling of a scan;
* a string with no whitespace that starts with a spelling and ``/`` and names a DIRECTORY (its
  last segment, before any ``::``, has no suffix): ``"src/entropic_substrate/kernel"``,
  ``"tests/unit"``. A scan of one directory under a root is a scan with its own spelling of the
  root, and it goes quiet the same way when that directory moves;
* a walker rooted at an imported module's own file location, which derives a root from where a
  module happened to load: ``Path(kernel.__file__).resolve().parents[1]``, or two ``.parent``
  steps up from ``<module>.__file__``. One ``.parent`` is that module's own directory and is not
  a root. ``Path(__file__)`` is a file's own location, which ``tests/repo/test_repo_paths.py``
  forbids under the member tests separately;
* a path join whose leading string parts, taken from its first, equal a spelling:
  ``root / "src"``, ``root / "src" / "entropic_substrate" / "kernel"``; a part after the
  first that is not a string stands for any one segment, so ``root / "packages" / name / "src"``
  (a hand-rolled walk over the members) is a site, while a join that starts at a name is not;
* the name ``TESTS_ROOT`` (the residue's tests root, ``tests/support/repo_paths.py``).

A one-segment spelling (``"src"``, ``"tests"``) used as a subscript or a dict key is a field
name and not a path (``edge["src"]``), so it is not a site. A longer path string that names one
file (``"src/entropic_substrate/ladder/run/runner.py"``, or a pytest node id that ends in one) is
not a root either: it names a thing and does not scan one. The textual pattern the recon used, which also matches those and
docstrings, is wider by design; this one is the AST form a scan takes.

The allowlist is exact-match: a repo-relative path, never a glob and never a directory, each with
its reason. It can only shrink: a row whose file is gone, or no longer spells a root, fails. A
member's own tests (``packages/*/tests``) hold no row at all.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from pathlib import Path

import member_table
import pytest

import repo_paths

BARE_NAME = "TESTS_ROOT"


def spellings(members: Sequence[member_table.Member] | None = None) -> frozenset[str]:
    """Every root spelling the table gives: source roots, package directories, tests roots."""
    table = member_table.MEMBERS if members is None else members
    found: set[str] = set()
    for member in table:
        found |= {member.source_root, member.tests_root}
        found |= {f"{member.source_root}/{root}" for root in member.import_roots}
    return frozenset(found)


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def _names_a_directory(text: str, spelled: frozenset[str]) -> bool:
    """A path string below a spelling whose last segment (before any ``::``) has no suffix."""
    if any(character.isspace() for character in text) or "*" in text:
        return False
    if not any(text.startswith(f"{value}/") for value in spelled):
        return False
    last = text.split("::", 1)[0].rstrip("/").rsplit("/", 1)[-1]
    return "." not in last


def _glob_forms(spelled: frozenset[str]) -> frozenset[str]:
    """``packages/*/<rest>`` for each spelling under a member package: the glob spelling of a root."""
    return frozenset(
        f"packages/*/{value.split('/', 2)[2]}"
        for value in spelled
        if value.startswith("packages/") and value.count("/") >= 2
    )


def _is_glob_spelling(text: str, globs: frozenset[str]) -> bool:
    return "*" in text and any(text.startswith(glob) for glob in globs)


def _is_pathspec(text: str, spelled: frozenset[str], globs: frozenset[str]) -> bool:
    """A glob that starts at a spelling (``src/entropic_substrate/**``, ``tests/**/*.py``) or at
    its ``packages/*`` form; one predicate for a bare constant and for the right side of a join."""
    return "*" in text and (
        any(text.startswith(f"{value}/") for value in spelled) or _is_glob_spelling(text, globs)
    )


def _join_right_site(text: str, spelled: frozenset[str], globs: frozenset[str]) -> str | None:
    """A multi-segment string that is the RIGHT operand of a path join: judged by its own text.

    ``Path(".") / "src/entropic_substrate/kernel"`` spells a root as surely as the joined form.
    A one-segment right operand is a join part, judged by the join's prefixes instead.
    """
    if "/" not in text:
        return None
    if text.rstrip("/") in spelled:
        return f"join {text!r}"
    if _names_a_directory(text, spelled):
        return f"directory {text!r}"
    if _is_pathspec(text, spelled, globs):
        return f"pathspec {text!r}"
    return None


def _fragment_site(text: str, spelled: frozenset[str]) -> str | None:
    """A literal fragment of an f-string that carries a spelling at a ``/`` boundary."""
    stripped = text.rstrip("/")
    for value in spelled:
        if stripped == value:
            return f"fragment {text!r}"
        if "/" not in value:
            continue  # a one-segment name at a boundary is a field or a path part, not a root
        if text.startswith(f"{value}/") or stripped.endswith(f"/{value}") or f"/{value}/" in text:
            return f"fragment {text!r}"
    return None


def _is_module_file_walk(node: ast.AST) -> bool:
    """``<module>.__file__`` walked up by ``parents[n]`` or by two or more ``.parent`` steps."""

    def rooted_at_a_module_file(chain: ast.expr) -> bool:
        return any(
            isinstance(part, ast.Attribute) and part.attr == "__file__" for part in ast.walk(chain)
        )

    if isinstance(node, ast.Subscript):
        value = node.value
        return (
            isinstance(value, ast.Attribute)
            and value.attr == "parents"
            and rooted_at_a_module_file(value)
        )
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        inner = node.value
        return (
            isinstance(inner, ast.Attribute)
            and inner.attr == "parent"
            and rooted_at_a_module_file(inner)
        )
    return False


def _join_parts(node: ast.BinOp) -> list[str | None]:
    """The parts of a ``/`` path join, left to right: a string constant, or ``None`` for any
    operand that is not one (a name, a call). The leftmost operand is not a part."""
    parts: list[str | None] = []
    current: ast.expr = node
    while isinstance(current, ast.BinOp) and isinstance(current.op, ast.Div):
        right = current.right
        parts.append(
            right.value
            if isinstance(right, ast.Constant) and isinstance(right.value, str)
            else None
        )
        current = current.left
    parts.reverse()
    return parts


def _join_prefixes(node: ast.BinOp) -> list[str]:
    """The ``/``-joined leading string parts of a path join, shortest first."""
    prefixes: list[str] = []
    joined: list[str] = []
    for part in _join_parts(node):
        if part is None:
            break
        joined.append(part)
        prefixes.append("/".join(joined))
    return prefixes


def _wildcard_join_hit(node: ast.BinOp, spelled: frozenset[str]) -> str | None:
    """A join whose leading parts equal a spelling segment by segment, a non-constant part
    standing for any one segment after the first: ``root / "packages" / name / "src"`` iterates
    the members without the table. The first part must be a constant, so a join that starts at
    a name is not a site. Returned as the form, with ``*`` for each wildcard part."""
    parts = _join_parts(node)
    for value in spelled:
        segments = value.split("/")
        head = parts[: len(segments)]
        if len(head) != len(segments) or head[0] is None:
            continue
        if all(
            part is None or part == segment for part, segment in zip(head, segments, strict=True)
        ):
            return "/".join("*" if part is None else part for part in head)
    return None


def spelled_roots(source: str, spelled: frozenset[str]) -> list[tuple[int, str]]:
    """``(line, form)`` of every root spelling in ``source``. A syntax error is raised, never read
    as clean: a file this scan cannot parse is a file it cannot vouch for."""
    tree = ast.parse(source)
    parents = _parents(tree)
    globs = _glob_forms(spelled)
    bare = {value for value in spelled if "/" not in value}
    found: set[tuple[int, str]] = set()
    for node in ast.walk(tree):
        parent = parents.get(node)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if isinstance(parent, ast.Expr):
                continue  # a docstring
            text = node.value
            if (
                isinstance(parent, ast.BinOp)
                and isinstance(parent.op, ast.Div)
                and parent.right is node
            ):
                site = _join_right_site(text, spelled, globs)
                if site is not None:
                    found.add((node.lineno, site))
                continue  # a one-segment part of a path join: the join is judged whole
            if isinstance(parent, ast.JoinedStr):
                site = _fragment_site(text, spelled)
                if site is not None:
                    found.add((node.lineno, site))  # and the plain checks below still run
            if text.rstrip("/") in spelled:
                is_field = text in bare and (
                    (isinstance(parent, ast.Subscript) and parent.slice is node)
                    or (isinstance(parent, ast.Dict) and node in parent.keys)
                )
                if not is_field:
                    found.add((node.lineno, f"string {text!r}"))
            elif _is_pathspec(text, spelled, globs):
                found.add((node.lineno, f"pathspec {text!r}"))
            elif _names_a_directory(text, spelled):
                found.add((node.lineno, f"directory {text!r}"))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            if (
                isinstance(parent, ast.BinOp)
                and isinstance(parent.op, ast.Div)
                and parent.left is node
            ):
                continue  # only the outermost join of a chain
            hit = next((prefix for prefix in _join_prefixes(node) if prefix in spelled), None)
            if hit is None:
                hit = _wildcard_join_hit(node, spelled)
            if hit is not None:
                found.add((node.lineno, f"join {hit!r}"))
        elif _is_module_file_walk(node):
            found.add((node.lineno, "module file walk"))
        elif isinstance(node, ast.Name) and node.id == BARE_NAME:
            found.add((node.lineno, BARE_NAME))
        elif isinstance(node, ast.Attribute) and node.attr == BARE_NAME:
            found.add((node.lineno, BARE_NAME))
    return sorted(found)


def scanned_files(
    root: Path = repo_paths.REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> list[Path]:
    """Every Python file of every member's tests root, plus ``scripts`` and ``tools``."""
    roots = [*repo_paths.tests_roots(root=root, members=members), root / "scripts", root / "tools"]
    return repo_paths.python_files(roots)


def judge(
    allowlist: Mapping[str, str],
    *,
    root: Path = repo_paths.REPO_ROOT,
    members: Sequence[member_table.Member] | None = None,
) -> tuple[dict[str, list[tuple[int, str]]], list[str]]:
    """``(unlisted sites by file, stale allowlist rows)`` for the tree at ``root``."""
    spelled = spellings(members)
    spelling: dict[str, list[tuple[int, str]]] = {}
    for path in scanned_files(root, members):
        sites = spelled_roots(path.read_text(encoding="utf-8"), spelled)
        if sites:
            spelling[path.relative_to(root).as_posix()] = sites
    unlisted = {file: sites for file, sites in spelling.items() if file not in allowlist}
    stale = sorted(row for row in allowlist if row not in spelling)
    return unlisted, stale


# Repo-relative path to why it may spell a root. Exact match only; it can only shrink.
_SAMPLE_TREE = "builds scratch trees for the code under test; the roots are sample text"
ALLOWLIST: dict[str, str] = {
    "tests/architecture/test_shared_namespace_under_each_tool.py": (
        "builds a scratch project that copies a member's layout and tells each tool its own `src`"
    ),
    "tests/architecture/test_string_import_ban.py": f"{_SAMPLE_TREE}; the live scan takes the table",
    "tests/architecture/test_string_patch_targets.py": (
        "hands the code under test a hypothetical one-member table"
    ),
    "tests/conftest.py": (
        "the path bootstrap that runs before any plugin can import the table, so it spells its own "
        "source and scripts entries. RETRACTED 2026-12-10 (FOR-1898): \"its source and scripts "
        "entries are slice 2b's decision\" as an open decision. The ruling was to repair the child "
        "fall-through in the stage runner, which gives an export stage an interpreter whose only "
        "owned source roots are the export's (scripts/suite_stages.py); this bootstrap still "
        "prunes the pytest process itself and is unchanged"
    ),
    "tests/live/test_h_worker_live_logs.py": (
        "an object-store key prefix of the live run, not a filesystem path"
    ),
    "tests/repo/test_coderabbit_config.py": "reads a schema fixture shipped in the residue's tests",
    "tests/repo/test_collected_floor.py": (
        "the floor's tier folders are its keys: names of counted tiers, never a scan root; the "
        "table itself is the conductor's"
    ),
    "tests/repo/test_dead_code_report.py": _SAMPLE_TREE,
    "tests/repo/test_graph_modules.py": _SAMPLE_TREE,
    "tests/repo/test_image_context.py": "sample COPY lines for the image-context parser under test",
    "tests/repo/test_image_install_resolution.py": (
        "tells the residue's row from a member's by its source root, in the one member loop"
    ),
    "tests/repo/test_image_member_import_gap.py": "hypothetical member rows for the gap check",
    "tests/repo/test_import_isolation.py": f"{_SAMPLE_TREE}; also names the two bootstrap files",
    "tests/repo/test_logger_smoke.py": (
        "pins the smoke script's own-location derivation of the roots it allows: an independent "
        "oracle that must not read the table it checks"
    ),
    "tests/repo/test_member_projects.py": "pins the simple src layout every member project states",
    "tests/repo/test_member_table.py": "pins the table's own rows and the helpers' outputs",
    "tests/repo/test_namespace_root.py": f"{_SAMPLE_TREE}; its live readers take the table",
    "tests/repo/test_pin_compose_provider.py": "reads one named file of the residue's live tier",
    "tests/repo/test_repo_paths.py": "tests the helper that holds the residue's roots",
    "tests/repo/test_rewrite_path_refs.py": "sample trees and sample paths for the rewriter",
    "tests/repo/test_scope_patterns.py": "reads the tool tables of pyproject.toml it pins",
    "tests/repo/test_ship_scope.py": _SAMPLE_TREE,
    "tests/repo/test_stage_table_travels.py": "foreign sample tables for the stage driver",
    "tests/repo/test_subprocess_env_hygiene.py": f"{_SAMPLE_TREE}; plants sample test files",
    "tests/repo/test_suite_lock.py": "names the one plugin file the lock tests drive",
    "tests/repo/test_suite_plugin.py": f"{_SAMPLE_TREE}; names the two bootstrap files it pins",
    "tests/repo/test_suite_stages.py": (
        f"{_SAMPLE_TREE}; the identity folder is spelled out on purpose as an independent oracle"
    ),
    "tests/repo/test_suite_tiers.py": "sample stage trees; parses one named residue test file",
    "tests/repo/test_wire_family_catalog.py": (
        "pins the roots the standalone catalog script restates, which cannot import the table"
    ),
    "tests/suite_plugin.py": (
        "the origin probe: byte-identical to its pinned tip, conductor-owned; its bare-module "
        "folders are not scan roots"
    ),
    "tests/support/repo_paths.py": "the one helper that holds the residue's tests root",
    "tests/unit/composition/entrypoints/test_cli_surface.py": (
        "a sample path key in a golden table of module addresses"
    ),
    "tests/unit/core/sentence/test_h_solver_preflight.py": "reads a fixture file of the residue",
    "tests/unit/core/sentence/test_segmentation_golden.py": "reads a fixture file of the residue",
    "tests/unit/historical/d_ladder/test_h_probe_bootstrap.py": (
        "sample inventories for the standalone bootstrap under test"
    ),
    "tests/unit/historical/d_ladder/test_worker_source_anchor.py": _SAMPLE_TREE,
    "tests/unit/kernel/identity/test_sha256_caller_audit.py": (
        "a scratch source tree that controls the scanner itself"
    ),
    "tests/unit/kernel/runtime/test_h_worker_process_logs.py": (
        "puts the helper folders of the residue's tests on a child's path"
    ),
    "tests/unit/ladder/run/provider/test_d1_git_provenance_adapter.py": (
        "the pathspecs of a fake git command"
    ),
    "tests/unit/ladder/run/test_h_pair_request.py": "resolves a test file that a note cites",
    "tests/unit/ladder/run/test_h_run_admission_sites.py": "a sample source root patched in",
    "tests/unit/ladder/run/worker/test_h_probe_log_events.py": (
        "puts the helper folders of the residue's tests on a child's path"
    ),
    "tests/unit/ladder/run/worker/test_source_attestation.py": (
        "the attested prefix table of the code under test, with a sample file under each"
    ),
    "scripts/download_enwik8.py": "a standalone script that puts the residue's source on its path",
    "scripts/h_probe_bootstrap.py": (
        "standalone, and its table is the attestation: it cannot import the member table"
    ),
    "scripts/member_table.py": "the table itself: it states every source root and tests root once",
    "scripts/wire_family_catalog.py": (
        "run as `python -I`, so it cannot import a sibling; its restated roots are pinned "
        "against the table in tests/repo/test_wire_family_catalog.py"
    ),
    "tools/blast_radius.py": "an edge record's field named src, not a path",
    "tools/remap_check.py": "an edge record's field named src, not a path",
}


def test_no_file_spells_a_root_outside_the_allowlist() -> None:
    unlisted, _stale = judge(ALLOWLIST)
    assert unlisted == {}, (
        "these files spell a source root or a tests root; take it from the member table "
        "(tests/support/repo_paths.py), or add an exact-match row with its reason:\n"
        + "\n".join(f"{file}: {sites}" for file, sites in unlisted.items())
    )


def test_every_allowlist_row_names_a_file_that_still_spells_a_root() -> None:
    _unlisted, stale = judge(ALLOWLIST)
    assert stale == [], f"rows that no longer need to be there (remove them): {stale}"


def test_every_allowlist_row_is_an_exact_path_with_a_reason() -> None:
    for relative, reason in ALLOWLIST.items():
        assert relative.endswith(".py"), f"{relative}: a row names one file, not a directory"
        assert not set("*?[]{}") & set(relative), f"{relative}: no glob in a key"
        assert (repo_paths.REPO_ROOT / relative).is_file(), relative
        assert len(reason) >= 20, f"{relative}: a row carries its reason"


def test_no_member_test_holds_a_row_and_no_row_is_a_member_test() -> None:
    members = [m for m in member_table.MEMBERS if m.name != "residue"]
    prefixes = tuple(f"{member.tests_root}/" for member in members)
    assert [row for row in ALLOWLIST if row.startswith(prefixes)] == []


# --- teeth: the detector, on snippets -------------------------------------------------------


def _forms(source: str, members: Sequence[member_table.Member] | None = None) -> list[str]:
    return [form for _line, form in spelled_roots(source, spellings(members))]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('ROOT = "src/entropic_substrate"\n', "string 'src/entropic_substrate'"),
        ('ROOT = "src/entropic_substrate/"\n', "string 'src/entropic_substrate/'"),
        ('P = REPO / "src" / "entropic_substrate"\n', "join 'src'"),
        ('P = REPO / "src" / "entropic_substrate" / "kernel"\n', "join 'src'"),
        ('P = REPO / "tests" / "unit"\n', "join 'tests'"),
        ('DIRS = ("src", "tests", "tools")\n', "string 'src'"),
        ('SPEC = "src/entropic_substrate/**/*.py"\n', "pathspec 'src/entropic_substrate/**/*.py'"),
        ('FILES = sorted(repo_paths.TESTS_ROOT.rglob("*.py"))\n', "TESTS_ROOT"),
        ('PKG = "packages/entropic-kernel/src/entropic_kernel"\n', "string"),
        ('DIR = "src/entropic_substrate/kernel"\n', "directory 'src/entropic_substrate/kernel'"),
        ('DIR = "src/entropic_substrate/kernel/"\n', "directory 'src/entropic_substrate/kernel/'"),
        ('UNIT = "tests/unit"\n', "directory 'tests/unit'"),
        ('UNIT = "packages/entropic-kernel/tests/unit"\n', "directory"),
        (
            'P = Path(".") / "src/entropic_substrate/kernel"\n',
            "directory 'src/entropic_substrate/kernel'",
        ),
        ('P = Path(".") / "src/entropic_substrate"\n', "join 'src/entropic_substrate'"),
        ('P = f"/src/entropic_substrate/{name}"\n', "fragment '/src/entropic_substrate/'"),
        (
            'P = f"src/entropic_substrate/kernel/{name}.py"\n',
            "fragment 'src/entropic_substrate/kernel/'",
        ),
        (
            'G = "packages/*/src/entropic_kernel/**"\n',
            "pathspec 'packages/*/src/entropic_kernel/**'",
        ),
        (
            'G = ROOT / "src/entropic_substrate/**/*.py"\n',
            "pathspec 'src/entropic_substrate/**/*.py'",
        ),
        ('G = ROOT / "tests/**/*.py"\n', "pathspec 'tests/**/*.py'"),
        (
            'G = ROOT / "packages/entropic-kernel/src/**/*.py"\n',
            "pathspec 'packages/entropic-kernel/src/**/*.py'",
        ),
        ("PKG = Path(kernel.__file__).resolve().parents[1]\n", "module file walk"),
        ("PKG = Path(kernel.__file__).parent.parent\n", "module file walk"),
        ('SRC = Path(a.b.__file__).resolve().parents[2] / "ladder"\n', "module file walk"),
        ('P = ROOT / "packages" / name / "src"\n', "join 'packages/*/src'"),
        ('P = ROOT / "packages" / name / "tests" / "unit"\n', "join 'packages/*/tests'"),
        (
            'FILES = (ROOT / "packages" / name / "src").rglob("*.py")\n',
            "join 'packages/*/src'",
        ),
    ],
)
def test_each_form_a_scan_takes_is_detected(source: str, expected: str) -> None:
    assert any(form.startswith(expected) for form in _forms(source)), _forms(source)


@pytest.mark.parametrize(
    "source",
    [
        'edge = {"src": a, "dst": b}\n',
        'x = edge["src"]\n',
        '"""A docstring that mentions src/entropic_substrate and tests."""\n',
        'NAME = "src_root"\nOTHER = "tests_data"\nMORE = "srcs"\n',
        'FILE = "src/entropic_substrate/ladder/run/runner.py"\n',
        'NODE = "tests/unit/test_x.py::test_a"\n',
        'NODE = "tests/unit/test_x.py::TestA::test_a"\n',
        'CMD = "git diff src/entropic_substrate/kernel"\n',
        'OTHER = "docs/tests/unit"\n',
        "HERE = Path(kernel.__file__).parent\n",
        "HERE = Path(__file__).resolve().parents[1]\n",
        "P = REPO / name / other\n",
        'P = REPO / "docs" / "src"\n',
        'P = REPO / "packages" / name / "docs"\n',
        'P = REPO / name / "src" / other\n',
        'P = REPO / member.source_root / "entropic_substrate" / "core"\n',
        'FILE = Path(".") / "src/entropic_substrate/ladder/run/runner.py"\n',
        'LABEL = f"{name}: src/entropic_substrate ran"\n',
        'G = ROOT / "docs/**/*.md"\n',
        'G = ROOT / "tests_data/**"\n',
        'G = ROOT / "srcs/**/*.py"\n',
    ],
)
def test_a_field_name_a_docstring_a_named_file_and_a_foreign_path_are_not_sites(
    source: str,
) -> None:
    assert _forms(source) == []


def test_the_spellings_follow_the_table_so_a_new_member_extends_the_test() -> None:
    ghost = member_table.Member("g", "packages/g/src", ("g",), "packages/g/tests", ("unit",))
    snippet = (
        'A = "packages/g/src"\nB = "packages/g/src/g"\nC = root / "packages" / "g" / "tests"\n'
    )
    assert _forms(snippet) == []
    both = _forms(snippet, (*member_table.MEMBERS, ghost))
    assert both == [
        "string 'packages/g/src'",
        "string 'packages/g/src/g'",
        "join 'packages/g/tests'",
    ]


def test_a_file_that_cannot_be_parsed_is_an_error_and_never_a_clean_read() -> None:
    with pytest.raises(SyntaxError):
        spelled_roots("def broken(:\n", spellings())


# --- teeth: the judgment, on a scratch tree -------------------------------------------------


def _tree(tmp_path: Path, files: Mapping[str, str]) -> Path:
    for relative, text in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def test_a_new_file_that_spells_the_residue_source_root_is_refused(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"tests/repo/test_new.py": 'SRC = "src/entropic_substrate"\n'})
    unlisted, stale = judge({}, root=root)
    assert list(unlisted) == ["tests/repo/test_new.py"]
    assert stale == []


def test_a_new_file_in_a_member_that_spells_a_root_is_refused_with_no_way_to_list_it(
    tmp_path: Path,
) -> None:
    root = _tree(tmp_path, {"packages/entropic-kernel/tests/unit/test_new.py": 'S = "src"\n'})
    unlisted, _ = judge({}, root=root)
    assert list(unlisted) == ["packages/entropic-kernel/tests/unit/test_new.py"]


def test_an_allowlist_row_for_a_file_that_no_longer_spells_a_root_is_refused(
    tmp_path: Path,
) -> None:
    root = _tree(
        tmp_path,
        {"tests/repo/test_old.py": "X = 1\n", "scripts/tool.py": 'S = "src/entropic_substrate"\n'},
    )
    rows = {"tests/repo/test_old.py": "once spelled a root", "scripts/tool.py": "the table, say"}
    unlisted, stale = judge(rows, root=root)
    assert unlisted == {}
    assert stale == ["tests/repo/test_old.py"]


def test_an_allowlist_row_for_a_missing_file_is_refused(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"tests/repo/test_a.py": "X = 1\n"})
    assert judge({"tests/repo/test_gone.py": "gone"}, root=root)[1] == ["tests/repo/test_gone.py"]


def test_a_row_exempts_exactly_its_file_and_not_a_same_named_one(tmp_path: Path) -> None:
    text = 'S = "src/entropic_substrate"\n'
    root = _tree(
        tmp_path, {"tests/repo/test_same.py": text, "packages/g/tests/repo/test_same.py": text}
    )
    ghost = member_table.Member("g", "packages/g/src", ("g",), "packages/g/tests", ("unit",))
    unlisted, stale = judge(
        {"tests/repo/test_same.py": "listed"}, root=root, members=(member_table.MEMBERS[0], ghost)
    )
    assert list(unlisted) == ["packages/g/tests/repo/test_same.py"]
    assert stale == []


def test_a_new_file_that_scans_a_directory_under_a_root_is_refused(tmp_path: Path) -> None:
    text = 'KERNEL = "src/entropic_substrate/kernel"\n'
    root = _tree(tmp_path, {"packages/entropic-kernel/tests/unit/test_new.py": text})
    unlisted, _ = judge({}, root=root)
    assert list(unlisted) == ["packages/entropic-kernel/tests/unit/test_new.py"]
    assert [form for _line, form in next(iter(unlisted.values()))] == [
        "directory 'src/entropic_substrate/kernel'"
    ]


def test_a_new_file_that_derives_a_root_from_a_module_location_is_refused(tmp_path: Path) -> None:
    text = "from pathlib import Path\nPKG = Path(kernel.__file__).resolve().parents[1]\n"
    root = _tree(tmp_path, {"tests/unit/test_new.py": text})
    unlisted, _ = judge({}, root=root)
    assert list(unlisted) == ["tests/unit/test_new.py"]
    assert [form for _line, form in unlisted["tests/unit/test_new.py"]] == ["module file walk"]
