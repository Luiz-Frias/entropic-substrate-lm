"""A string patch target the scanner recognises names something that exists.

``monkeypatch.setattr("pkg.mod.name", ...)`` resolves its string at call time,
so a module move that leaves the string behind fails only when that one test
runs, and only if the test runs. This scan reads the suite statically (``ast``
over git-tracked files only, never an untracked scratch file).

It recognises these call forms and no others; a target passed any other way is
not seen:

* ``<x>.setattr(target, value)`` and ``<x>.delattr(target)``: the string form,
  told from the object form by arity, on any receiver;
* ``patch(target, ...)`` and ``<...>mock.patch(target, ...)``;
* ``patch.dict(target, ...)`` and ``patch.object(target, ...)`` when the first
  argument is string-shaped;
* ``<x>.setitem(sys.modules, name, fake)``.

A call with a starred argument is skipped. Of each target it recognises, the
scan asks what ``pytest`` will ask at run time:

* the longest dotted prefix that is a first-party MODULE file is the module
  (``member_table.module_files``); the next segment must be BOUND at that
  module's top level: a def, class, assignment, ``import x`` or ``from y import
  x [as z]``, also inside top-level ``if``/``try``. "Bound", not "defined": a
  target usually patches a name where it is USED, which is an import binding.
  In a package ``__init__`` a submodule file counts too.
* a target that starts with a member's import root but names no module is a
  stale string left behind by a move, and fails.
* a third-party target only needs its first segment importable
  (``importlib.util.find_spec``, which imports nothing for a top-level name).
* ``monkeypatch.setitem(sys.modules, name, fake)`` injects a stand-in, so a
  third-party name there is exempt (MEASURED: ``anthropic`` is not installed in
  this venv and the tests inject a fake on purpose); a first-party name must
  still be a module.
* a target the scanner cannot evaluate statically fails by file:line unless it
  is in ``UNEVALUABLE_ALLOWED``, with a reason. An allow-listed target is still
  checked as far as it can be: its static prefix must name a module.

The floor at the bottom turns a scanner that quietly stops recognising a call
form into a failure instead of a smaller, still-green count.
"""

from __future__ import annotations

import ast
import functools
import importlib.util
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from member_table import MEMBERS, Member, module_files

import repo_paths

pytestmark = pytest.mark.unit

REPO_ROOT = repo_paths.REPO_ROOT

# (file, source text of the target expression) -> why no static value exists.
UNEVALUABLE_ALLOWED: dict[tuple[str, str], str] = {
    (
        "tests/unit/ladder/run/worker/test_h_probe_command.py",
        "f'entropic_substrate.ladder.run.worker.h_probe_command.{name}'",
    ): "attribute name comes from a loop over a dict of stubs; the module prefix is still checked",
}
# Measured at this tree: first-party targets resolved (calls, not distinct strings).
FIRST_PARTY_FLOOR = 72

_PATCH_ARITY = {"setattr": 2, "delattr": 1}  # positional arguments of the string form
_PATCH_NAMES = set(_PATCH_ARITY)
_SETITEM_ARITY = 3
SETITEM_CALL = "setitem(sys.modules)"


@dataclass(frozen=True)
class Target:
    """One string patch target: where it is, how it was spelt, what it evaluates to."""

    file: str
    line: int
    call: str
    dotted: str | None  # None when the scanner cannot evaluate it
    prefix: str  # the static text before the first dynamic part
    expr: str  # ast.unparse of the target expression, the allow-list key


def _constants(tree: ast.Module) -> dict[str, str]:
    found: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            name, value = stmt.targets[0], stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            name, value = stmt.target, stmt.value
        else:
            continue
        if isinstance(name, ast.Name):
            parts = _parts(value, found)
            if all(part is not None for part in parts) and _string_shaped(value, found):
                found[name.id] = "".join(part or "" for part in parts)
    return found


def _string_shaped(node: ast.expr, consts: dict[str, str]) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.Name):
        return node.id in consts
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _string_shaped(node.left, consts) or _string_shaped(node.right, consts)
    return isinstance(node, ast.JoinedStr)


def _parts(node: ast.expr, consts: dict[str, str]) -> list[str | None]:
    """The pieces of a string expression; ``None`` marks one that is not static."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.Name):
        return [consts[node.id]] if node.id in consts else [None]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [*_parts(node.left, consts), *_parts(node.right, consts)]
    if isinstance(node, ast.JoinedStr):
        pieces: list[str | None] = []
        for value in node.values:
            plain = isinstance(value, ast.FormattedValue) and value.conversion == -1
            if isinstance(value, ast.FormattedValue) and plain and value.format_spec is None:
                pieces.extend(_parts(value.value, consts))
            else:
                pieces.extend(_parts(value, consts) if isinstance(value, ast.Constant) else [None])
        return pieces
    return [None]


def _git_env() -> dict[str, str]:
    """The caller's environment without ``GIT_*``: a hook's ``GIT_DIR`` or
    ``GIT_INDEX_FILE`` must not redirect a scan, or a test repo, to another index."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _is_patch(node: ast.expr) -> bool:
    """``patch`` or ``<...>mock.patch``; not loguru's ``logger.patch(fn)``."""
    return (isinstance(node, ast.Name) and node.id == "patch") or (
        isinstance(node, ast.Attribute)
        and node.attr == "patch"
        and ast.unparse(node.value).endswith("mock")
    )


def _call_kind(call: ast.Call) -> tuple[str, int, bool] | None:
    """``(kind, index of the target argument, always a target)`` for a patch call.

    ``setattr`` and ``delattr`` are told apart by ARITY, not by what the first
    argument looks like: ``setattr(target, value)`` and ``delattr(target)`` are
    pytest's string form (the target may then be any expression, and one the
    scanner cannot evaluate must fail), while ``setattr(obj, "name", value)``
    and ``delattr(obj, "name")`` are the object form. ``patch.dict`` and
    ``patch.object`` take objects as often as strings, so only a string-shaped
    first argument counts there.
    """
    func, args = call.func, call.args
    if any(isinstance(arg, ast.Starred) for arg in args):
        return None
    if isinstance(func, ast.Attribute) and func.attr in _PATCH_NAMES:
        return (func.attr, 0, True) if len(args) == _PATCH_ARITY[func.attr] else None
    if _is_patch(func) and args:
        return "patch", 0, True
    if (
        isinstance(func, ast.Attribute)
        and func.attr in ("dict", "object")
        and _is_patch(func.value)
    ):
        return (f"patch.{func.attr}", 0, False) if args else None
    if (
        isinstance(func, ast.Attribute)
        and func.attr == "setitem"
        and len(args) == _SETITEM_ARITY
        and ast.unparse(args[0]) == "sys.modules"
    ):
        return SETITEM_CALL, 1, True
    return None


def scan(source: str, file: str) -> list[Target]:
    """The string patch targets ``_call_kind`` recognises in one source text, in source order."""
    tree = ast.parse(source)
    consts = _constants(tree)
    found: list[Target] = []
    for node in ast.walk(tree):
        kind = _call_kind(node) if isinstance(node, ast.Call) else None
        if kind is None or not isinstance(node, ast.Call):
            continue
        name, index, always = kind
        argument = node.args[index]
        shaped = _string_shaped(argument, consts)
        if not shaped and not always:
            continue  # the object form: a module or class, not a string
        parts = _parts(argument, consts) if shaped else [None]
        prefix = ""
        for part in parts:
            if part is None:
                break
            prefix += part
        dotted = None if None in parts else "".join(part or "" for part in parts)
        found.append(Target(file, node.lineno, name, dotted, prefix, ast.unparse(argument)))
    return sorted(found, key=lambda t: t.line)


@functools.cache
def _bound(path: Path) -> tuple[frozenset[str], bool]:
    """Names bound at a module's top level, and whether a star import may hide more."""
    names: set[str] = set()
    star = False

    def visit(body: list[ast.stmt]) -> None:
        nonlocal star
        for stmt in body:
            if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                names.add(stmt.name)
            elif isinstance(stmt, ast.Assign | ast.AnnAssign | ast.AugAssign):
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                for target in targets:
                    names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
            elif isinstance(stmt, ast.Import):
                names.update((a.asname or a.name.split(".")[0]) for a in stmt.names)
            elif isinstance(stmt, ast.ImportFrom):
                for alias in stmt.names:
                    star = star or alias.name == "*"
                    names.add(alias.asname or alias.name)
            elif isinstance(stmt, ast.If | ast.For | ast.While | ast.With):
                visit(stmt.body)
                visit(getattr(stmt, "orelse", []))
            elif isinstance(stmt, ast.Try):
                for block in (
                    stmt.body,
                    stmt.orelse,
                    stmt.finalbody,
                    *(h.body for h in stmt.handlers),
                ):
                    visit(block)

    visit(ast.parse(path.read_text(encoding="utf-8")).body)
    return frozenset(names), star


def _module_length(
    parts: list[str], root: Path, members: tuple[Member, ...]
) -> tuple[int, str | None]:
    """How many leading segments form a first-party module, and its file."""
    for length in range(len(parts), 0, -1):
        for candidate in module_files(".".join(parts[:length]), members=members):
            if (root / candidate).is_file():
                return length, candidate
    return 0, None


def _first_party(dotted: str, members: tuple[Member, ...]) -> bool:
    return dotted.split(".")[0] in {r for m in members for r in m.import_roots}


def resolve(dotted: str, root: Path, members: tuple[Member, ...]) -> str | None:
    """None when the target resolves; else why not."""
    parts = dotted.split(".")
    if not _first_party(dotted, members):
        if importlib.util.find_spec(parts[0]) is None:
            return f"third-party root {parts[0]!r} is not importable"
        return None
    length, file = _module_length(parts, root, members)
    if file is None:
        return f"no module under {parts[0]}: nothing is named {dotted!r} up to its first segment"
    if length == len(parts):
        return None
    attribute = parts[length]
    if file.endswith("__init__.py") and any(
        (root / sibling).is_file()
        for sibling in module_files(".".join(parts[: length + 1]), members=members)
    ):
        return None
    bound, star = _bound(root / file)
    if attribute in bound:
        return None
    if star:
        return f"{file} star-imports, so {attribute!r} cannot be shown bound"
    return f"{attribute!r} is not bound at the top level of {file}"


def tracked_test_files(root: Path, members: tuple[Member, ...]) -> list[str]:
    """Tracked ``*.py`` under each member's tests root. Untracked files are invisible."""
    found: list[str] = []
    for member in members:
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", member.tests_root],
            cwd=root,
            env=_git_env(),
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        found += [name for name in listed.split("\0") if name.endswith(".py")]
    return sorted(found)


def check_tree(
    root: Path, members: tuple[Member, ...], *, allow: dict[tuple[str, str], str]
) -> tuple[list[str], int]:
    """``(failures, first-party targets resolved)`` over every tracked test file."""
    failures: list[str] = []
    resolved = 0
    for file in tracked_test_files(root, members):
        for target in scan((root / file).read_text(encoding="utf-8"), file):
            where = f"{file}:{target.line} {target.call}"
            if target.dotted is None:
                module = target.prefix.removesuffix(".")
                whole = module.split(".")
                reason = allow.get((file, target.expr))
                if reason is None:
                    failures.append(f"{where} cannot be evaluated statically: {target.expr}")
                elif not target.prefix.endswith(".") or _module_length(whole, root, members)[
                    0
                ] != len(whole):
                    failures.append(
                        f"{where} is allow-listed but its prefix {module!r} names no module"
                    )
                else:
                    resolved += 1
                continue
            first_party = _first_party(target.dotted, members)
            if target.call == SETITEM_CALL and not first_party:
                continue
            problem = resolve(target.dotted, root, members)
            if problem:
                failures.append(f"{where} {target.dotted}: {problem}")
            elif first_party:
                resolved += 1
    return failures, resolved


# --- the scanner's own teeth, on source text -----------------------------------------


def _found(source: str) -> list[tuple[str | None, str]]:
    return [(t.dotted, t.call) for t in scan(source, "x.py")]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('monkeypatch.setattr("a.b.c", f)', [("a.b.c", "setattr")]),
        ('monkeypatch.delattr("a.b.c")', [("a.b.c", "delattr")]),
        ('monkeypatch.setattr(mod, "name", f)', []),  # object form
        ("monkeypatch.setattr(local, fake)", [(None, "setattr")]),  # string form, unevaluable
        ("monkeypatch.setattr(mod.CONST, fake)", [(None, "setattr")]),
        ("monkeypatch.delattr(local)", [(None, "delattr")]),
        ('monkeypatch.delattr(obj, "name")', []),
        ("logger.patch(fn)", []),
        ('setattr(obj, "name", 1)', []),  # builtin, not a patch
        ('patch("a.b.c")', [("a.b.c", "patch")]),
        ('mock.patch("a.b.c", new=1)', [("a.b.c", "patch")]),
        ('unittest.mock.patch("a.b.c")', [("a.b.c", "patch")]),
        ('patch.dict("a.b.TABLE", {})', [("a.b.TABLE", "patch.dict")]),
        ("patch.object(Klass, 'method')", []),
        ('patch.object("a.b.Klass", "method")', [("a.b.Klass", "patch.object")]),
        (
            'monkeypatch.setitem(sys.modules, "pkg.mod", fake)',
            [("pkg.mod", "setitem(sys.modules)")],
        ),
        ('monkeypatch.setitem(table, "pkg.mod", fake)', []),
        ('T = "a.b"\nmonkeypatch.setattr(T, f)', [("a.b", "setattr")]),
        ('T = "a.b"\nmonkeypatch.setattr(f"{T}.c", f)', [("a.b.c", "setattr")]),
        ('T = "a." + "b"\nmonkeypatch.setattr(T + ".c", f)', [("a.b.c", "setattr")]),
        ('with ctx:\n    monkeypatch.setattr("a.b", f)', [("a.b", "setattr")]),
    ],
)
def test_the_scanner_recognises_each_string_target_form(
    source: str, expected: list[tuple[str, str]]
) -> None:
    assert _found(source) == expected


def test_a_target_the_scanner_cannot_evaluate_is_kept_with_its_static_prefix() -> None:
    (target,) = scan('monkeypatch.setattr(f"pkg.mod.{name}", f)', "x.py")
    assert target.dotted is None
    assert target.prefix == "pkg.mod."
    assert (target.file, target.line) == ("x.py", 1)


def _git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(
        ["git", *identity, *args], cwd=root, env=_git_env(), check=True, capture_output=True
    )


def _tree(root: Path, files: dict[str, str]) -> Member:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return Member("m", "src", ("pkg",), "tests", ("unit",))


def test_a_star_import_hides_an_unbound_name_but_not_a_defined_one(tmp_path: Path) -> None:
    member = _tree(
        tmp_path,
        {"src/pkg/__init__.py": "", "src/pkg/mod.py": "from elsewhere import *\ndef func(): ...\n"},
    )
    assert resolve("pkg.mod.func", tmp_path, (member,)) is None
    assert "star-imports" in str(resolve("pkg.mod.hidden", tmp_path, (member,)))


def test_a_name_bound_by_import_assignment_def_or_class_resolves(tmp_path: Path) -> None:
    member = _tree(
        tmp_path,
        {
            "src/pkg/__init__.py": "",
            "src/pkg/mod.py": (
                "import os\n"
                "from other import thing as renamed\n"
                "VALUE: int = 1\n"
                "def func(): ...\n"
                "class Klass: ...\n"
                "try:\n    import fast\nexcept ImportError:\n    fast = None\n"
                "if True:\n    gated = 1\n"
            ),
        },
    )
    for attr in ("os", "renamed", "VALUE", "func", "Klass", "fast", "gated"):
        assert resolve(f"pkg.mod.{attr}", tmp_path, (member,)) is None, attr


def test_an_unbound_attribute_or_a_missing_module_is_reported(tmp_path: Path) -> None:
    member = _tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/mod.py": "def func(): ...\n"})
    assert "not bound" in str(resolve("pkg.mod.gone", tmp_path, (member,)))
    # the module a move left behind: the longest module prefix is the package
    # itself, which does not bind the stale segment
    assert "'nowhere' is not bound" in str(resolve("pkg.nowhere.func", tmp_path, (member,)))
    bare = _tree(tmp_path / "bare", {"src/readme.txt": ""})
    assert "no module" in str(resolve("pkg.mod.func", tmp_path / "bare", (bare,)))


def test_a_submodule_file_counts_as_bound_in_its_package_init(tmp_path: Path) -> None:
    member = _tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/sub.py": ""})
    assert resolve("pkg.sub", tmp_path, (member,)) is None
    assert "not bound" in str(resolve("pkg.other", tmp_path, (member,)))


def test_a_third_party_target_needs_only_an_importable_first_segment(tmp_path: Path) -> None:
    member = _tree(tmp_path, {"src/pkg/__init__.py": ""})
    assert resolve("os.getpid", tmp_path, (member,)) is None
    assert "not importable" in str(resolve("no_such_dist_xyz.thing", tmp_path, (member,)))


def test_only_git_tracked_test_files_are_scanned(tmp_path: Path) -> None:
    member = _tree(
        tmp_path,
        {
            "tests/unit/test_a.py": "x = 1\n",
            "tests/unit/scratch.py": "x = 2\n",
            "tests/unit/n.txt": "",
        },
    )
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "tests/unit/test_a.py", "tests/unit/n.txt")
    assert tracked_test_files(tmp_path, (member,)) == ["tests/unit/test_a.py"]


def test_an_inherited_git_dir_cannot_redirect_the_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    member = _tree(tmp_path / "t", {"tests/unit/test_a.py": "x = 1\n"})
    _git(tmp_path / "t", "init", "-q")
    _git(tmp_path / "t", "add", "-A")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _git(elsewhere, "init", "-q")
    monkeypatch.setenv("GIT_DIR", str(elsewhere / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(elsewhere / ".git" / "index"))
    assert tracked_test_files(tmp_path / "t", (member,)) == ["tests/unit/test_a.py"]


def test_an_unevaluable_target_fails_unless_it_is_allow_listed(tmp_path: Path) -> None:
    member = _tree(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/mod.py": "def f(): ...\n"})
    source = 'def t(monkeypatch, name):\n    monkeypatch.setattr(f"pkg.mod.{name}", 1)\n'
    (tmp_path / "tests/unit").mkdir(parents=True)
    (tmp_path / "tests/unit/test_x.py").write_text(source)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    failures, resolved = check_tree(tmp_path, (member,), allow={})
    assert [f.split(" ")[0] for f in failures] == ["tests/unit/test_x.py:2"]
    assert resolved == 0
    key = ("tests/unit/test_x.py", "f'pkg.mod.{name}'")
    assert check_tree(tmp_path, (member,), allow={key: "loop over stub names"}) == ([], 1)
    bad = {("tests/unit/test_x.py", "f'pkg.nowhere.{name}'"): "wrong key still fails"}
    assert check_tree(tmp_path, (member,), allow=bad)[0]


def test_a_stale_first_party_string_is_a_failure_not_a_third_party_pass(tmp_path: Path) -> None:
    member = _tree(tmp_path, {"src/pkg/__init__.py": ""})
    assert resolve("pkg.moved.away.func", tmp_path, (member,)) is not None


# --- the live check ---------------------------------------------------------------------


def test_every_string_patch_target_in_the_test_suite_resolves() -> None:
    failures, resolved = check_tree(REPO_ROOT, MEMBERS, allow=UNEVALUABLE_ALLOWED)
    assert resolved > 0, "scanned zero targets: the scanner recognises no call form"
    assert not failures, "string patch targets that resolve to nothing:\n" + "\n".join(failures)
    assert resolved >= FIRST_PARTY_FLOOR, (
        f"resolved {resolved} first-party targets, fewer than the {FIRST_PARTY_FLOOR} measured: "
        "a call form stopped being recognised"
    )
