"""No test may hand its subprocess to ``uv`` (FOR-1618, measured 2026-09-28).

A bare ``uv run`` inside a test re-syncs the project ``.venv`` from
``uv.lock`` while the suite is using it. Under pytest-xdist with two workers
that is a race: ``tests/architecture/test_cold_import.py`` children died mid-import with
``ModuleNotFoundError: No module named 'numpy'`` (runs 36489147202,
36489150096) and ``No module named 'torch._opaque_base'`` (run 36489145501)
while ``test_notebooks.py`` was re-installing those very packages on the
other worker. On one worker the same call merely cost 26.57 s / 55.72 s
(runs 36486275734 / 36486548073) against 1.4 s for ``python -m marimo``.

Tests reach tools through ``sys.executable`` so the interpreter that runs
the suite is the interpreter that runs the tool, and nothing rewrites the
environment underneath the other worker.

One exception, by exact match (conductor-ruled design-gate item 2 of the workspace-members
brief, 2026-12-09): ``tests/repo/test_image_install_resolution.py`` reproduces the training
image's project install, whose only instrument is uv. It is admitted for a ``pip install``
argv that carries ``--dry-run``, and for nothing else: never ``run``, ``sync``, ``lock``,
``add`` or ``remove``, never a spelling the pattern below does not see (a wrapped list shows
the guard nothing, so the entry must match one physical line and the standing test fails when
it matches none). The key is the repo-relative path, never a basename: seven files share one
name under ``packages/`` and a basename key would fail open. The base block is unchanged.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Sequence
from pathlib import Path

import member_table
import pytest

import repo_paths

# The guard's own file is skipped by its repo-relative path, never by its name: a same-named
# file under another member's tests root is a different file and is scanned.
_OWN_RELATIVE = Path(__file__).resolve().relative_to(repo_paths.REPO_ROOT).as_posix()

# A subprocess argv list whose first element is uv: ["uv", ...] / ['uv', ...].
_UV_ARGV0 = re.compile(r"""\[\s*["']uv["']\s*,""")

# Repo-relative path to the reason it may hand uv a subprocess. One entry, exact match.
ADMITTED_UV_FILES: dict[str, str] = {
    "tests/repo/test_image_install_resolution.py": (
        "reproduces the image's project install (`pip install --no-deps .`) as an offline dry "
        "run into a scratch target, with a scrubbed environment, so it cannot re-sync .venv"
    ),
}
_NEVER_ADMITTED = frozenset({"run", "sync", "lock", "add", "remove"})


def _literal_tokens(line: str) -> list[str] | None:
    """The string literals of the ``["uv", ...]`` list on one physical line, or ``None``.

    ``None`` when the list does not close on the line: a wrapped list is not admitted.
    """
    match = _UV_ARGV0.search(line)
    if match is None:
        return None
    for end in (
        index + 1 for index, char in enumerate(line) if char == "]" and index > match.start()
    ):
        try:
            expression = ast.parse(line[match.start() : end], mode="eval").body
        except SyntaxError:
            continue
        if isinstance(expression, ast.List):
            return [
                element.value
                for element in expression.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)
            ]
    return None


def admitted(relative: str, line: str) -> bool:
    """Whether ``line`` of the file at repo-relative path ``relative`` may hand uv a subprocess."""
    tokens = _literal_tokens(line)
    return (
        relative in ADMITTED_UV_FILES
        and tokens is not None
        and tokens[:3] == ["uv", "pip", "install"]
        and "--dry-run" in tokens
        and not _NEVER_ADMITTED & set(tokens)
    )


def _scan(
    root: Path = repo_paths.REPO_ROOT, members: Sequence[member_table.Member] | None = None
) -> tuple[list[str], list[str]]:
    """``(refused, admitted)`` sites of every uv argv in every member's tests root.

    Each site is ``path:line: text`` with the path relative to ``root``.
    """
    refused: list[str] = []
    allowed: list[str] = []
    for path in repo_paths.python_files(repo_paths.tests_roots(root=root, members=members)):
        relative = path.relative_to(root).as_posix()
        if relative == _OWN_RELATIVE:
            continue
        for lineno, line in enumerate(path.read_text().splitlines(), start=1):
            if _UV_ARGV0.search(line):
                site = f"{relative}:{lineno}: {line.strip()}"
                (allowed if admitted(relative, line) else refused).append(site)
    return refused, allowed


def _uv_argv_sites() -> list[str]:
    return _scan()[0]


def test_no_test_invokes_uv_as_a_subprocess() -> None:
    sites = _uv_argv_sites()
    assert sites == [], (
        "tests must not shell out to uv (it re-syncs the shared .venv):\n" + "\n".join(sites)
    )


def test_guard_pattern_matches_the_shape_it_guards() -> None:
    # Teeth: the regex must catch both quote styles and survive whitespace.
    assert _UV_ARGV0.search('subprocess.run(["uv", "run", "marimo"])')
    assert _UV_ARGV0.search("subprocess.run([ 'uv' , 'sync'])")
    # and must not fire on strings that merely mention uv, or on sets
    assert not _UV_ARGV0.search('assert "uv run deptry" in text')
    assert not _UV_ARGV0.search('{"uv", "github-actions"}')
    assert not _UV_ARGV0.search('[sys.executable, "-m", "marimo"]')


_ALLOWED = "tests/repo/test_image_install_resolution.py"
_ARGV = 'argv = ["uv", "pip", "install", "--dry-run", "--no-deps", "--target", str(t), "."]'


def test_the_one_admitted_argv_is_admitted_and_each_neighbour_is_refused() -> None:
    assert admitted(_ALLOWED, _ARGV)
    # arm 1: a `uv run` argv in the allowlisted file
    assert not admitted(_ALLOWED, 'subprocess.run(["uv", "run", "pytest"])')
    # arm 2: a uv argv in any other test file, even the admitted shape and a shared basename
    assert not admitted("tests/repo/test_other.py", _ARGV)
    assert not admitted("tests/unit/test_image_install_resolution.py", _ARGV)
    # arm 3: the allowlisted argv without --dry-run
    assert not admitted(_ALLOWED, 'argv = ["uv", "pip", "install", "--no-deps", "."]')


@pytest.mark.parametrize("subcommand", sorted(_NEVER_ADMITTED))
def test_a_dry_run_that_also_names_a_state_changing_subcommand_is_refused(subcommand: str) -> None:
    line = f'argv = ["uv", "pip", "install", "--dry-run", "{subcommand}"]'
    assert not admitted(_ALLOWED, line)
    other = f'argv = ["uv", "{subcommand}", "--dry-run"]'
    assert not admitted(_ALLOWED, other)


def test_a_list_that_does_not_close_on_its_line_is_not_admitted() -> None:
    assert not admitted(_ALLOWED, 'argv = ["uv", "pip", "install", "--dry-run",')


def test_the_admitted_entry_matches_exactly_one_site_in_the_live_tree() -> None:
    """An entry that matches nothing is red: a wrapped list would otherwise hide the call."""
    _, allowed = _scan()
    assert len(allowed) == 1, allowed
    assert allowed[0].startswith(f"{_ALLOWED}:")
    assert set(ADMITTED_UV_FILES) == {_ALLOWED}


def test_the_admitted_file_holds_no_other_uv_argv() -> None:
    text = (repo_paths.REPO_ROOT / _ALLOWED).read_text()
    assert len(_UV_ARGV0.findall(text)) == 1
    assert '"--version"' not in text


# --- the scan covers every member's tests root ----------------------------------------------

_GHOST = member_table.Member(
    "ghost", "packages/ghost/src", ("ghost",), "packages/ghost/tests", ("unit",)
)
_MEMBERS = (member_table.MEMBERS[0], _GHOST)
_UV_RUN = 'import subprocess\nsubprocess.run(["uv", "run", "pytest"])\n'


def _plant(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_the_live_scan_reads_every_members_tests_root() -> None:
    roots = repo_paths.tests_roots()
    assert len(roots) == len(member_table.MEMBERS) == 8
    assert any("packages" in path.parts for path in repo_paths.python_files(roots))


def test_the_default_scan_reads_the_last_members_tests_root(tmp_path: Path) -> None:
    last = repo_paths.tests_roots(root=tmp_path)[-1].relative_to(tmp_path).as_posix()
    _plant(tmp_path, f"{last}/test_zz_planted.py", _UV_RUN)
    refused, allowed = _scan(tmp_path)
    assert [site.split(":")[0] for site in refused] == [f"{last}/test_zz_planted.py"]
    assert allowed == []


def test_a_uv_argv_planted_in_a_members_test_is_refused(tmp_path: Path) -> None:
    _plant(tmp_path, "tests/repo/test_clean.py", "X = 1\n")
    assert _scan(tmp_path, _MEMBERS) == ([], [])
    _plant(tmp_path, "packages/ghost/tests/unit/test_planted.py", _UV_RUN)
    refused, allowed = _scan(tmp_path, _MEMBERS)
    assert [site.split(":")[0] for site in refused] == ["packages/ghost/tests/unit/test_planted.py"]
    assert allowed == []


def test_a_same_named_copy_of_this_file_elsewhere_under_a_scanned_root_is_refused(
    tmp_path: Path,
) -> None:
    _plant(tmp_path, _OWN_RELATIVE, _UV_RUN)  # the one file the skip names: not scanned
    assert _scan(tmp_path, _MEMBERS) == ([], [])
    name = Path(_OWN_RELATIVE).name
    _plant(tmp_path, f"packages/ghost/tests/repo/{name}", _UV_RUN)
    _plant(tmp_path, f"tests/unit/{name}", _UV_RUN)
    refused, _ = _scan(tmp_path, _MEMBERS)
    assert sorted(site.split(":")[0] for site in refused) == [
        f"packages/ghost/tests/repo/{name}",
        f"tests/unit/{name}",
    ]


def test_the_admitted_file_name_under_a_member_is_not_admitted(tmp_path: Path) -> None:
    line = _ARGV + "\n"
    _plant(tmp_path, _ALLOWED, line)
    _plant(tmp_path, "packages/ghost/tests/repo/test_image_install_resolution.py", line)
    refused, allowed = _scan(tmp_path, _MEMBERS)
    assert [site.split(":")[0] for site in allowed] == [_ALLOWED]
    assert [site.split(":")[0] for site in refused] == [
        "packages/ghost/tests/repo/test_image_install_resolution.py"
    ]
