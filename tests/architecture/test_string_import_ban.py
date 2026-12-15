"""The string-import ban: a layer contract cannot see an import written as a string.

``import_module("entropic_substrate.x")`` is invisible to the layers contract (measured when
the contract was written: a string-only edge from the kernel to the ladder left it KEPT), so
a lower layer could reach up without a single edge for the linter to read. The ban is:

* no ``import_module`` or ``__import__`` call node in any file under any member's source
  root (``scripts/member_table.py``) outside ``entropic_substrate.composition``, the one place
  allowed to resolve names at run time;
* none under ``tools/``;
* under ``scripts/``, only the three in ``scripts/logger_smoke.py``, a registry-driven smoke
  harness outside ``src`` and outside this horizon's touch set. That exclusion is pinned by
  file, by a count of exactly three and by the enclosing function names, never by line
  numbers, so a fourth call in the same file, or a moved one, fails.

The scan is by AST and follows aliases: ``from importlib import import_module as load``,
``import importlib as il`` and ``fetch = __import__``.

It binds the SPELLING as well as the call (tightened 2026-12-03, review round 2): outside
composition, any ``Name`` or ``Attribute`` spelled ``import_module`` or ``__import__`` and any
string constant equal to either is a hit, which closes ``getattr(importlib, 'import_module')(...)``
and ``importlib.__dict__['import_module']``. A hit is one node, so ``importlib.import_module(x)``
counts once.

ACCEPTED RESIDUE, recorded and not scanned: ``exec``, ``eval`` and ``runpy`` can still build a
string import out of text this scan never reads as a name. So can ``pkgutil.resolve_name``,
``importlib.util.spec_from_file_location`` with ``exec_module``, ``importlib.reload``, and a name
rebuilt by concatenation such as ``vars(importlib)["im" + "port_module"]``; each was measured
green on the live tree by a review lens on 2026-12-03. The ban is a guard against an honest edge
the layers contract cannot see, not against code written to evade it.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import member_table

import ban_contracts
import repo_paths

_FORBIDDEN = frozenset({"import_module", "__import__"})

# Named exclusion, with its reason. Keyed by path relative to the scripts folder.
SCRIPT_EXCLUSIONS: dict[str, tuple[str, ...]] = {
    "logger_smoke.py": ("emitter_of", "event_of", "render_of"),
}
SCRIPT_EXCLUSION_REASON = (
    "a registry-driven smoke harness outside src, outside this horizon's touch set: it resolves "
    "each registered vocabulary module by name from a table"
)


@dataclass(frozen=True)
class Hit:
    file: str
    function: str


def _is_forbidden_reference(node: ast.AST, aliases: set[str]) -> bool:
    """A name, an attribute or a string spelling one of the two functions, or an alias of one."""
    if isinstance(node, ast.Name):
        # an alias counts where it is USED; binding it is the Assign's own spelling
        return node.id in _FORBIDDEN or (node.id in aliases and isinstance(node.ctx, ast.Load))
    if isinstance(node, ast.Attribute):
        return node.attr in _FORBIDDEN
    return isinstance(node, ast.Constant) and node.value in _FORBIDDEN


def scan_file(path: Path, relative: str) -> list[Hit]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            aliases.update(
                alias.asname for alias in node.names if alias.asname and alias.name in _FORBIDDEN
            )
        elif (
            isinstance(node, ast.Assign)
            and isinstance(node.value, (ast.Name, ast.Attribute))
            and _is_forbidden_reference(node.value, aliases)
        ):
            aliases.update(target.id for target in node.targets if isinstance(target, ast.Name))
    hits: list[Hit] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = (
                child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                else function
            )
            if _is_forbidden_reference(child, aliases):
                hits.append(Hit(relative, function))
            visit(child, name)

    visit(tree, "<module>")
    return hits


def _scan_tree(root: Path, *, base: Path, skip: Sequence[Path] = ()) -> list[Hit]:
    """Every hit under ``root``, labelled by path relative to ``base``; ``skip`` by directory."""
    hits: list[Hit] = []
    for path in sorted(root.rglob("*.py")):
        if any(path.is_relative_to(directory) for directory in skip):
            continue
        hits.extend(scan_file(path, path.relative_to(base).as_posix()))
    return hits


def violations(root: Path, sources: Sequence[Path], skip: Sequence[Path] = ()) -> list[str]:
    """Hits under every source root, then ``tools/``, then ``scripts/``, labelled repo-relative.

    ``skip`` holds the directories allowed to resolve names at run time. They are given as
    directories, never as names relative to a root: a scan that spans several members would
    otherwise exempt a same-named folder in a member that has no right to one.
    """
    found: list[str] = []
    for source in sources:
        found.extend(
            f"{hit.file}:{hit.function}" for hit in _scan_tree(source, base=root, skip=skip)
        )
    found.extend(f"{hit.file}:{hit.function}" for hit in _scan_tree(root / "tools", base=root))
    by_file: dict[str, list[str]] = {}
    for hit in _scan_tree(root / "scripts", base=root / "scripts"):
        by_file.setdefault(hit.file, []).append(hit.function)
    for file, functions in sorted(by_file.items()):
        if file in SCRIPT_EXCLUSIONS and tuple(sorted(functions)) == SCRIPT_EXCLUSIONS[file]:
            continue
        found.extend(f"scripts/{file}:{function}" for function in functions)
    return found


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_SMOKE = (
    "import importlib\n\n\n"
    "def event_of() -> object:\n    return importlib.import_module('a')\n\n\n"
    "def render_of() -> object:\n    return importlib.import_module('b')\n\n\n"
    "def emitter_of() -> object:\n    return importlib.import_module('c')\n"
)


COMPOSITION = "entropic_substrate.composition"


def _fake(tmp_path: Path) -> Path:
    src, tools, scripts = tmp_path / "src", tmp_path / "tools", tmp_path / "scripts"
    _write(src / "entropic_substrate" / "ladder" / "run.py", "X = 1\n")
    _write(src / "entropic_substrate" / "composition" / "root.py", "X = 1\n")
    _write(tools / "tool.py", "X = 1\n")
    _write(scripts / "logger_smoke.py", _SMOKE)
    return tmp_path


def _check(root: Path) -> list[str]:
    """The live rule, applied to a fake tree holding the residue's one source root."""
    return violations(
        root, [root / "src"], skip=[root / "src" / "entropic_substrate" / "composition"]
    )


def _live(
    root: Path = repo_paths.REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> list[str]:
    return violations(
        root,
        repo_paths.source_roots(root=root, members=members),
        skip=repo_paths.package_dirs(COMPOSITION, root=root, members=members),
    )


def test_the_live_tree_has_no_string_import_outside_the_composition_root() -> None:
    assert _live() == []


def test_the_live_scan_goes_red_on_a_planted_import_in_a_ghost_member(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    members = (member_table.MEMBERS[0], _GHOST)
    assert _live(root, members) == []
    _write(root / "packages" / "ghost" / "src" / "ghost" / "planted.py", _REACH)
    assert _live(root, members) == ["packages/ghost/src/ghost/planted.py:reach"]


def test_the_live_scan_reads_every_members_source_root_and_skips_one_directory() -> None:
    roots = repo_paths.source_roots()
    assert len(roots) == len(member_table.MEMBERS) == 8
    skipped = repo_paths.package_dirs(COMPOSITION)
    assert [path.relative_to(repo_paths.REPO_ROOT).as_posix() for path in skipped] == [
        "src/entropic_substrate/composition"
    ]
    assert any(path.is_relative_to(skipped[0]) for path in repo_paths.python_files(roots))


def test_the_live_scripts_exclusion_is_exactly_the_three_named_calls() -> None:
    scripts = repo_paths.REPO_ROOT / "scripts"
    hits = _scan_tree(scripts, base=scripts)
    assert sorted((hit.file, hit.function) for hit in hits) == [
        ("logger_smoke.py", "emitter_of"),
        ("logger_smoke.py", "event_of"),
        ("logger_smoke.py", "render_of"),
    ]
    assert SCRIPT_EXCLUSION_REASON


def test_the_fake_tree_is_clean(tmp_path: Path) -> None:
    assert _check(_fake(tmp_path)) == []


def test_a_string_import_in_a_layer_module_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "from importlib import import_module\n\n\ndef reach() -> object:\n"
        "    return import_module('entropic_substrate.core')\n",
    )
    assert _check(root) == ["src/entropic_substrate/ladder/run.py:reach"]


def test_the_same_call_inside_the_composition_root_stays_green(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "composition" / "root.py",
        "import importlib\n\nX = importlib.import_module('entropic_substrate.core')\n",
    )
    assert _check(root) == []


def test_a_new_string_import_under_scripts_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    scripts = root / "scripts"
    _write(scripts / "other.py", "import importlib\nX = importlib.import_module('x')\n")
    assert _check(root) == ["scripts/other.py:<module>"]


def test_a_fourth_call_in_the_excluded_script_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    scripts = root / "scripts"
    _write(
        scripts / "logger_smoke.py",
        _SMOKE + "\n\ndef extra() -> object:\n    return importlib.import_module('d')\n",
    )
    assert len(_check(root)) == 4


def test_a_moved_call_in_the_excluded_script_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    scripts = root / "scripts"
    _write(scripts / "logger_smoke.py", _SMOKE.replace("def render_of", "def renamed_of"))
    assert _check(root) != []


def test_a_string_import_under_tools_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(tools / "tool.py", "def go() -> object:\n    return __import__('os')\n")
    assert _check(root) == ["tools/tool.py:go"]


def test_an_alias_of_the_function_is_followed(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(
        tools / "tool.py",
        "from importlib import import_module as load\n\n\ndef go() -> object:\n"
        "    return load('os')\n",
    )
    assert _check(root) == ["tools/tool.py:go"]


def test_a_module_alias_and_a_name_alias_are_followed(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "import importlib as il\nfetch = __import__\n\n\ndef a() -> object:\n"
        "    return il.import_module('os')\n\n\ndef b() -> object:\n    return fetch('os')\n",
    )
    # ``fetch = __import__`` is itself a spelling now, so the module-level binding is a hit too
    assert _check(root) == [
        "src/entropic_substrate/ladder/run.py:<module>",
        "src/entropic_substrate/ladder/run.py:a",
        "src/entropic_substrate/ladder/run.py:b",
    ]


def test_a_plain_attribute_access_is_not_a_call(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(
        tools / "tool.py",
        "import importlib\nfrom importlib import metadata\nX = metadata.version('x')\n"
        "Y = importlib.util\n",
    )
    assert _check(root) == []


# --- the ban binds the spelling too, not only the call --------------------------------------


def test_a_getattr_lookup_of_the_function_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "import importlib\n\n\ndef reach() -> object:\n"
        "    return getattr(importlib, 'import_module')('os')\n",
    )
    assert _check(root) == ["src/entropic_substrate/ladder/run.py:reach"]


def test_a_dict_lookup_of_the_function_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(
        tools / "tool.py",
        "import importlib\n\n\ndef go() -> object:\n"
        "    return importlib.__dict__['import_module']('os')\n",
    )
    assert _check(root) == ["tools/tool.py:go"]


def test_a_dunder_import_spelled_as_a_string_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(
        tools / "tool.py",
        "import builtins\n\n\ndef go() -> object:\n    return getattr(builtins, '__import__')('os')\n",
    )
    assert _check(root) == ["tools/tool.py:go"]


def test_a_bare_reference_that_is_never_called_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "from importlib import import_module\nHANDLE = import_module\n",
    )
    assert _check(root) != []


def test_a_string_spelling_inside_composition_stays_green(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    src = root / "src"
    _write(
        src / "entropic_substrate" / "composition" / "root.py",
        "import importlib\nX = getattr(importlib, 'import_module')\n",
    )
    assert _check(root) == []


def test_an_extra_spelling_in_the_excluded_script_goes_red(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    scripts = root / "scripts"
    _write(
        scripts / "logger_smoke.py",
        _SMOKE + "\n\ndef extra() -> object:\n    return getattr(importlib, 'import_module')\n",
    )
    assert _check(root) != []


def test_a_name_that_merely_contains_the_word_is_not_a_hit(tmp_path: Path) -> None:
    root = _fake(tmp_path)
    tools = root / "tools"
    _write(
        tools / "tool.py",
        "def import_module_names() -> str:\n    return 'the import_module family'\n",
    )
    assert _check(root) == []


# --- the scan reads every member's source root, not only the residue's -----------------------

_GHOST = member_table.Member(
    "ghost", "packages/ghost/src", ("ghost",), "packages/ghost/tests", ("unit",)
)
_REACH = "import importlib\n\n\ndef reach() -> object:\n    return importlib.import_module('os')\n"


def _check_members(root: Path) -> list[str]:
    members = (member_table.MEMBERS[0], _GHOST)
    return violations(
        root,
        repo_paths.source_roots(root=root, members=members),
        skip=[root / "src" / "entropic_substrate" / "composition"],
    )


def test_a_string_import_planted_under_another_members_source_root_goes_red(
    tmp_path: Path,
) -> None:
    root = _fake(tmp_path)
    assert _check_members(root) == []
    _write(root / "packages" / "ghost" / "src" / "ghost" / "planted.py", _REACH)
    assert _check_members(root) == ["packages/ghost/src/ghost/planted.py:reach"]


def test_a_same_named_composition_folder_in_another_member_is_not_exempt(tmp_path: Path) -> None:
    """The exemption is one resolved directory, not the name ``composition`` under any root."""
    root = _fake(tmp_path)
    _write(root / "packages" / "ghost" / "src" / "ghost" / "composition" / "x.py", _REACH)
    assert _check_members(root) == ["packages/ghost/src/ghost/composition/x.py:reach"]


# --- the boundary of the liftable roots is held by two instruments together --------------------


def test_a_string_import_of_the_shared_namespace_in_a_liftable_root_is_seen_by_this_scan_alone(
    tmp_path: Path,
) -> None:
    """The import contracts cannot see the string form; this scan can. Together they close it.

    On a scratch project that carries the committed contract text, the same import of the shared
    namespace is written three ways in the kernel's root: as a string (the import contracts stay
    KEPT, this scan names the file), and, as the control that the file is in the analysed graph,
    as a static import (the kernel's ban goes BROKEN). A KEPT without the control could not tell
    "the contracts cannot see a string" from "the contracts never read the file".
    """
    found = ban_contracts.bans(ban_contracts.parse(ban_contracts.committed_text()))
    kernel = ban_contracts.root_of("entropic-kernel")
    ban = ban_contracts.ban_for(kernel, found)
    scratch = ban_contracts.build_scratch(tmp_path)
    planted = scratch.root_file(kernel).relative_to(scratch.root).as_posix()
    assert _live(scratch.root) == []
    ban_contracts.assert_kept(ban_contracts.lint(scratch, found), found)

    ban_contracts.plant(
        scratch,
        kernel,
        "\n\ndef reach() -> object:\n"
        "    import importlib\n\n"
        "    return importlib.import_module('entropic_substrate.kernel')\n",
    )
    ban_contracts.assert_kept(ban_contracts.lint(scratch, found), found)
    assert _live(scratch.root) == [f"{planted}:reach"]

    ban_contracts.plant(scratch, kernel, "\nimport entropic_substrate.kernel\n")
    done = ban_contracts.lint(scratch, found)
    ban_contracts.assert_broken(done, ban, [f"{kernel} -> entropic_substrate.kernel"])
