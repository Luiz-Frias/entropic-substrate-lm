"""The string-import ban: a layer contract cannot see an import written as a string.

``import_module("entropic_substrate.x")`` is invisible to the layers contract (measured when
the contract was written: a string-only edge from the kernel to the ladder left it KEPT), so
a lower layer could reach up without a single edge for the linter to read. The ban is:

* no ``import_module`` or ``__import__`` call node in any file under ``src/`` outside
  ``src/entropic_substrate/composition/``, the one place allowed to resolve names at run time;
* none under ``tools/``;
* under ``scripts/``, only the three in ``scripts/logger_smoke.py``, a registry-driven smoke
  harness outside ``src`` and outside this horizon's touch set. That exclusion is pinned by
  file, by a count of exactly three and by the enclosing function names, never by line
  numbers, so a fourth call in the same file, or a moved one, fails.

The scan is by AST and follows aliases: ``from importlib import import_module as load``,
``import importlib as il`` and ``fetch = __import__``.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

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


def _is_forbidden_reference(node: ast.expr, aliases: set[str]) -> bool:
    if isinstance(node, ast.Name):
        return node.id in _FORBIDDEN or node.id in aliases
    if isinstance(node, ast.Attribute):
        return node.attr in _FORBIDDEN
    return False


def scan_file(path: Path, relative: str) -> list[Hit]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            aliases.update(
                alias.asname for alias in node.names if alias.asname and alias.name in _FORBIDDEN
            )
        elif isinstance(node, ast.Assign) and _is_forbidden_reference(node.value, aliases):
            aliases.update(target.id for target in node.targets if isinstance(target, ast.Name))
    hits: list[Hit] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = (
                child.name
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                else function
            )
            if isinstance(child, ast.Call) and _is_forbidden_reference(child.func, aliases):
                hits.append(Hit(relative, function))
            visit(child, name)

    visit(tree, "<module>")
    return hits


def _scan_tree(root: Path, skip: Path | None = None) -> list[Hit]:
    hits: list[Hit] = []
    for path in sorted(root.rglob("*.py")):
        if skip is not None and path.is_relative_to(skip):
            continue
        hits.extend(scan_file(path, path.relative_to(root).as_posix()))
    return hits


def violations(src: Path, tools: Path, scripts: Path) -> list[str]:
    found: list[str] = []
    package = src / "entropic_substrate"
    found.extend(
        f"src/{hit.file}:{hit.function}"
        for hit in _scan_tree(package, skip=package / "composition")
    )
    found.extend(f"tools/{hit.file}:{hit.function}" for hit in _scan_tree(tools))
    by_file: dict[str, list[str]] = {}
    for hit in _scan_tree(scripts):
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


def _fake(tmp_path: Path) -> tuple[Path, Path, Path]:
    src, tools, scripts = tmp_path / "src", tmp_path / "tools", tmp_path / "scripts"
    _write(src / "entropic_substrate" / "ladder" / "run.py", "X = 1\n")
    _write(src / "entropic_substrate" / "composition" / "root.py", "X = 1\n")
    _write(tools / "tool.py", "X = 1\n")
    _write(scripts / "logger_smoke.py", _SMOKE)
    return src, tools, scripts


def test_the_live_tree_has_no_string_import_outside_the_composition_root() -> None:
    root = repo_paths.REPO_ROOT
    assert violations(root / "src", root / "tools", root / "scripts") == []


def test_the_live_scripts_exclusion_is_exactly_the_three_named_calls() -> None:
    hits = _scan_tree(repo_paths.REPO_ROOT / "scripts")
    assert sorted((hit.file, hit.function) for hit in hits) == [
        ("logger_smoke.py", "emitter_of"),
        ("logger_smoke.py", "event_of"),
        ("logger_smoke.py", "render_of"),
    ]
    assert SCRIPT_EXCLUSION_REASON


def test_the_fake_tree_is_clean(tmp_path: Path) -> None:
    assert violations(*_fake(tmp_path)) == []


def test_a_string_import_in_a_layer_module_goes_red(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "from importlib import import_module\n\n\ndef reach() -> object:\n"
        "    return import_module('entropic_substrate.core')\n",
    )
    assert violations(src, tools, scripts) == ["src/ladder/run.py:reach"]


def test_the_same_call_inside_the_composition_root_stays_green(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        src / "entropic_substrate" / "composition" / "root.py",
        "import importlib\n\nX = importlib.import_module('entropic_substrate.core')\n",
    )
    assert violations(src, tools, scripts) == []


def test_a_new_string_import_under_scripts_goes_red(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(scripts / "other.py", "import importlib\nX = importlib.import_module('x')\n")
    assert violations(src, tools, scripts) == ["scripts/other.py:<module>"]


def test_a_fourth_call_in_the_excluded_script_goes_red(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        scripts / "logger_smoke.py",
        _SMOKE + "\n\ndef extra() -> object:\n    return importlib.import_module('d')\n",
    )
    assert len(violations(src, tools, scripts)) == 4


def test_a_moved_call_in_the_excluded_script_goes_red(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(scripts / "logger_smoke.py", _SMOKE.replace("def render_of", "def renamed_of"))
    assert violations(src, tools, scripts) != []


def test_a_string_import_under_tools_goes_red(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(tools / "tool.py", "def go() -> object:\n    return __import__('os')\n")
    assert violations(src, tools, scripts) == ["tools/tool.py:go"]


def test_an_alias_of_the_function_is_followed(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        tools / "tool.py",
        "from importlib import import_module as load\n\n\ndef go() -> object:\n"
        "    return load('os')\n",
    )
    assert violations(src, tools, scripts) == ["tools/tool.py:go"]


def test_a_module_alias_and_a_name_alias_are_followed(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        src / "entropic_substrate" / "ladder" / "run.py",
        "import importlib as il\nfetch = __import__\n\n\ndef a() -> object:\n"
        "    return il.import_module('os')\n\n\ndef b() -> object:\n    return fetch('os')\n",
    )
    assert violations(src, tools, scripts) == ["src/ladder/run.py:a", "src/ladder/run.py:b"]


def test_a_plain_attribute_access_is_not_a_call(tmp_path: Path) -> None:
    src, tools, scripts = _fake(tmp_path)
    _write(
        tools / "tool.py",
        "import importlib\nfrom importlib import metadata\nX = metadata.version('x')\n"
        "Y = importlib.util\n",
    )
    assert violations(src, tools, scripts) == []
