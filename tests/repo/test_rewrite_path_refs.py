"""Teeth for ``scripts/rewrite_path_refs.py``, the bulk path-reference rewriter.

The tool exists because a file move leaves prose behind: after the tests/
tree was split into folders, 159 references under ``docs/`` still named the
old flat paths. Every case below pins one way a bulk rewrite goes wrong:
touching a longer token that merely contains a moved path, writing in
dry-run, rewriting an excluded file, or reporting success over an empty map.
"""

from __future__ import annotations

import ast
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import tokenize
from collections.abc import Callable
from pathlib import Path

import path_ref_checks
import path_ref_clock
import path_ref_imports
import pytest
import rewrite_path_refs as tool

import repo_paths

MAPPING = {
    "tests/test_a.py": "tests/unit/core/test_a.py",
    "tests/test_ab.py": "tests/repo/test_ab.py",
}


def test_path_references_are_rewritten_and_counted() -> None:
    text, count = tool.rewrite_text(
        "see tests/test_a.py and `tests/test_ab.py`.", tool.compile_rules(MAPPING)
    )
    assert text == "see tests/unit/core/test_a.py and `tests/repo/test_ab.py`."
    assert count == 2


@pytest.mark.parametrize(
    "untouched",
    [
        "xtests/test_a.py",  # a longer path that ends with a moved one
        "src/tests/test_a.py",
        "tests/test_a.pyc",  # a longer token that starts with a moved one
        "tests/test_a.py.bak",
        "tests/test_abc.py",  # a different file sharing a prefix
        "tests/unit/core/test_a.py",  # already rewritten
    ],
)
def test_tokens_that_only_contain_a_moved_path_are_left_alone(untouched: str) -> None:
    text, count = tool.rewrite_text(f"({untouched})", tool.compile_rules(MAPPING))
    assert (text, count) == (f"({untouched})", 0)


def test_a_node_id_suffix_survives_the_rewrite() -> None:
    text, _ = tool.rewrite_text("tests/test_a.py::test_x[case]", tool.compile_rules(MAPPING))
    assert text == "tests/unit/core/test_a.py::test_x[case]"


def test_rewrite_is_idempotent() -> None:
    rules = tool.compile_rules(MAPPING)
    once, _ = tool.rewrite_text("tests/test_a.py", rules)
    assert tool.rewrite_text(once, rules) == (once, 0)


def test_dotted_module_references_are_rewritten_only_on_request() -> None:
    source = "from tests.test_a import helper  # tests.test_abx stays"
    assert tool.rewrite_text(source, tool.compile_rules(MAPPING))[1] == 0
    text, count = tool.rewrite_text(source, tool.compile_rules(MAPPING, dotted=True))
    assert text == "from tests.unit.core.test_a import helper  # tests.test_abx stays"
    assert count == 1


def test_an_empty_mapping_is_refused_not_reported_clean() -> None:
    with pytest.raises(tool.EmptyMappingError):
        tool.compile_rules({})


def _tree(root: Path) -> None:
    (root / "docs" / "verdicts").mkdir(parents=True)
    (root / "docs" / "guide.md").write_text("run tests/test_a.py\n")
    (root / "docs" / "verdicts" / "filed.md").write_text("cited tests/test_a.py\n")
    (root / "docs" / "clean.md").write_text("nothing here\n")
    (root / "docs" / "blob.bin").write_bytes(b"\xff\xfe tests/test_a.py")


def test_dry_run_reports_without_writing(tmp_path: Path) -> None:
    _tree(tmp_path)
    report = tool.run(
        tmp_path, [Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=False
    )
    assert report.total == 2
    assert (tmp_path / "docs" / "guide.md").read_text() == "run tests/test_a.py\n"


def test_apply_writes_and_honours_excludes_and_skips_binary(tmp_path: Path) -> None:
    _tree(tmp_path)
    report = tool.run(
        tmp_path,
        [Path("docs")],
        tool.compile_rules(MAPPING),
        excludes=("docs/verdicts/*",),
        apply=True,
    )
    assert report.rewritten == {"docs/guide.md": 1}
    assert report.excluded == {"docs/verdicts/filed.md": 1}
    assert (tmp_path / "docs" / "guide.md").read_text() == "run tests/unit/core/test_a.py\n"
    assert (tmp_path / "docs" / "verdicts" / "filed.md").read_text() == "cited tests/test_a.py\n"
    assert (tmp_path / "docs" / "blob.bin").read_bytes() == b"\xff\xfe tests/test_a.py"


def _git(repo: Path, *args: str) -> str:
    env = {
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
    }
    identity = [
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "-c",
        "commit.gpgsign=false",
    ]
    done = subprocess.run(
        ["git", *identity, *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def test_mapping_is_derived_from_git_renames_between_two_revisions(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n" * 5)
    (tmp_path / "keep.txt").write_text("unmoved\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    base = _git(tmp_path, "rev-parse", "HEAD")
    (tmp_path / "tests" / "unit").mkdir()
    _git(tmp_path, "mv", "tests/test_a.py", "tests/unit/test_a.py")
    _git(tmp_path, "commit", "-q", "-m", "move")
    assert tool.mapping_from_git(tmp_path, base, "HEAD") == {
        "tests/test_a.py": "tests/unit/test_a.py"
    }


def test_cli_check_mode_exits_nonzero_while_stale_references_remain(tmp_path: Path) -> None:
    _tree(tmp_path)
    mapping = tmp_path / "map.json"
    mapping.write_text('{"tests/test_a.py": "tests/unit/core/test_a.py"}')
    common = [
        "--root",
        str(tmp_path),
        "--mapping-json",
        str(mapping),
        "--exclude",
        "docs/verdicts/*",
        "docs",
    ]
    assert tool.main(["--check", *common]) == 1
    assert tool.main(["--apply", *common]) == 0
    assert tool.main(["--check", *common]) == 0


@pytest.mark.parametrize("revision", ["--output=/tmp/x", "-M", ""])
def test_a_revision_that_git_would_read_as_an_option_is_refused(
    tmp_path: Path, revision: str
) -> None:
    with pytest.raises(ValueError, match="revision"):
        tool.mapping_from_git(tmp_path, revision, "HEAD")


# --- import forms and string targets, derived from the one path mapping ------------

KERNEL_ROOT = "kernel/src"  # a source root the member table does not know yet
RUNNER_OLD = "src/entropic_substrate/ladder/run/runner.py"
RUNNER_NEW = f"{KERNEL_ROOT}/entropic_kernel/run/runner.py"
RUNNER_MAP = {RUNNER_OLD: RUNNER_NEW}
OLD_RUNNER = "entropic_substrate.ladder.run.runner"
NEW_RUNNER = "entropic_kernel.run.runner"


def _sweep(
    root: Path,
    files: dict[str, str],
    mapping: dict[str, str],
    *,
    apply: bool = True,
    excludes: tuple[str, ...] = (),
) -> tuple[tool.Report, dict[str, str]]:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    rules = tool.compile_rules(mapping, dotted=True, source_roots=(KERNEL_ROOT,), root=root)
    report = tool.run(root, [Path(name) for name in files], rules, excludes=excludes, apply=apply)
    return report, {name: (root / name).read_text(encoding="utf-8") for name in files}


def _rewritten(tmp_path: Path, source: str, mapping: dict[str, str] = RUNNER_MAP) -> str:
    return _sweep(tmp_path, {"user.py": source}, mapping)[1]["user.py"]


def test_form_a_aliased_import_is_rewritten_and_keeps_its_alias(tmp_path: Path) -> None:
    report, after = _sweep(
        tmp_path,
        {
            "user.py": (
                f"import {OLD_RUNNER} as r  # noqa: F401\n"
                f"import os, {OLD_RUNNER} as r2\n"
                "import entropic_substrate\n"
            )
        },
        RUNNER_MAP,
    )
    assert after["user.py"] == (
        f"import {NEW_RUNNER} as r  # noqa: F401\n"
        f"import os, {NEW_RUNNER} as r2\n"
        "import entropic_substrate\n"
    )
    assert report.forms["user.py"] == {"import": 2}
    assert report.unresolved == []


def test_an_aliased_import_of_a_mapped_package_root_follows_it(tmp_path: Path) -> None:
    root_map = {"src/entropic_substrate/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/__init__.py"}
    assert _rewritten(tmp_path, "import entropic_substrate as es\n", root_map) == (
        "import entropic_kernel as es\n"
    )


def test_form_b_from_import_keeps_names_aliases_comments_and_layout(tmp_path: Path) -> None:
    source = (
        f"from {OLD_RUNNER} import train_step as step, evaluate  # noqa: E402\n"
        f"from {OLD_RUNNER} import (\n"
        "    a,\n"
        "    b as c,  # keep me\n"
        ")\n"
        "\n"
        "\n"
        "def f():\n"
        f"    from {OLD_RUNNER} import local_fn\n"
        "    return local_fn\n"
    )
    report, after = _sweep(tmp_path, {"user.py": source}, RUNNER_MAP)
    assert after["user.py"] == source.replace(OLD_RUNNER, NEW_RUNNER)
    assert report.forms["user.py"] == {"from": 3}  # the count is what tells B from a dotted token


def test_form_b_star_import_follows_its_module(tmp_path: Path) -> None:
    assert _rewritten(tmp_path, f"from {OLD_RUNNER} import *\n") == (
        f"from {NEW_RUNNER} import *\n"
    )


def test_submodule_import_moves_with_its_module(tmp_path: Path) -> None:
    source = "from entropic_substrate.ladder.run import runner\n"
    assert _rewritten(tmp_path, source) == "from entropic_kernel.run import runner\n"


def test_submodule_import_of_a_renamed_leaf_keeps_the_old_local_name_bound(
    tmp_path: Path,
) -> None:
    renamed = {RUNNER_OLD: f"{KERNEL_ROOT}/entropic_kernel/run/engine.py"}
    assert _rewritten(tmp_path, "from entropic_substrate.ladder.run import runner\n", renamed) == (
        "from entropic_kernel.run import engine as runner\n"
    )
    assert _rewritten(
        tmp_path, "from entropic_substrate.ladder.run import runner as r\n", renamed
    ) == ("from entropic_kernel.run import engine as r\n")


def test_submodule_import_is_split_when_only_some_names_move(tmp_path: Path) -> None:
    source = (
        "from entropic_substrate.ladder.run import runner, helper as h  # noqa: F401\n"
        "from entropic_substrate.ladder.run import train_step\n"
    )
    assert _rewritten(tmp_path, source) == (
        "from entropic_kernel.run import runner  # noqa: F401\n"
        "from entropic_substrate.ladder.run import helper as h  # noqa: F401\n"
        "from entropic_substrate.ladder.run import train_step\n"
    )


def test_submodule_import_is_split_when_names_land_in_different_packages(
    tmp_path: Path,
) -> None:
    two = {
        **RUNNER_MAP,
        "src/entropic_substrate/ladder/run/helper.py": (
            f"{KERNEL_ROOT}/entropic_kernel/util/helper.py"
        ),
    }
    source = "from entropic_substrate.ladder.run import runner, helper as h\n"
    assert _rewritten(tmp_path, source, two) == (
        "from entropic_kernel.run import runner\nfrom entropic_kernel.util import helper as h\n"
    )


def test_a_split_parenthesised_function_local_import_keeps_its_indent(tmp_path: Path) -> None:
    source = (
        "def f():\n"
        "    from entropic_substrate.ladder.run import (\n"
        "        runner,\n"
        "        helper as h,\n"
        "        attr,\n"
        "    )  # noqa: F401\n"
        "    return runner, h, attr\n"
    )
    assert _rewritten(tmp_path, source) == (
        "def f():\n"
        "    from entropic_kernel.run import runner  # noqa: F401\n"
        "    from entropic_substrate.ladder.run import helper as h, attr  # noqa: F401\n"
        "    return runner, h, attr\n"
    )


def test_a_split_keeps_the_order_the_names_were_imported_in(tmp_path: Path) -> None:
    """Imports run top to bottom, and a module may rely on one imported before it.

    Found in review of pull request 463: names were grouped by destination, so
    ``runner, helper, tail`` with ``runner`` and ``tail`` moving came out as
    ``runner, tail`` then ``helper``. Each CONTIGUOUS run of one destination is
    one statement instead, in the original order.
    """
    mapping = {
        RUNNER_OLD: RUNNER_NEW,
        RUNNER_OLD.replace("runner.py", "tail.py"): RUNNER_NEW.replace("runner.py", "tail.py"),
    }
    source = "from entropic_substrate.ladder.run import runner, helper, tail as t, last\n"
    _report, after = _sweep(tmp_path, {"user.py": source}, mapping)
    assert after["user.py"] == (
        "from entropic_kernel.run import runner\n"
        "from entropic_substrate.ladder.run import helper\n"
        "from entropic_kernel.run import tail as t\n"
        "from entropic_substrate.ladder.run import last\n"
    )


def test_adjacent_names_with_one_destination_still_share_a_statement(tmp_path: Path) -> None:
    mapping = {
        RUNNER_OLD: RUNNER_NEW,
        RUNNER_OLD.replace("runner.py", "tail.py"): RUNNER_NEW.replace("runner.py", "tail.py"),
    }
    source = "from entropic_substrate.ladder.run import runner, tail, helper, last\n"
    _report, after = _sweep(tmp_path, {"user.py": source}, mapping)
    assert after["user.py"] == (
        "from entropic_kernel.run import runner, tail\n"
        "from entropic_substrate.ladder.run import helper, last\n"
    )


def test_a_split_that_would_drop_an_inner_comment_is_reported_not_guessed(
    tmp_path: Path,
) -> None:
    source = (
        "from entropic_substrate.ladder.run import (\n"
        "    runner,\n"
        "    helper,  # keep this note\n"
        ")\n"
    )
    report, after = _sweep(tmp_path, {"user.py": source}, RUNNER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")


def test_a_split_of_an_import_that_shares_its_line_is_reported_not_guessed(
    tmp_path: Path,
) -> None:
    # The split writes each new statement on its own line at the statement's
    # indent. When code precedes the import on its line, that "indent" is code.
    source = "if True: from entropic_substrate.ladder.run import runner, helper\n"
    report, after = _sweep(tmp_path, {"user.py": source}, RUNNER_MAP)
    assert after["user.py"] == source
    assert report.unresolved == ["user.py:1 split would repeat the code before the import"]


def test_an_attribute_that_is_not_a_mapped_module_stays_with_its_package(
    tmp_path: Path,
) -> None:
    source = "from entropic_substrate.ladder.run import train_step, runner_extra\n"
    assert _rewritten(tmp_path, source) == source


def test_a_package_move_carries_attributes_of_its_init_and_submodule_imports(
    tmp_path: Path,
) -> None:
    package = {
        "src/entropic_substrate/ladder/run/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/run/__init__.py",
        **RUNNER_MAP,
    }
    # The initializer the mapping moves must exist somewhere: one found at neither path
    # is reported (FOR-1783, pinned by
    # test_a_moved_initializer_found_at_neither_path_is_reported_not_guessed).
    _seed(tmp_path, {"src/entropic_substrate/ladder/run/__init__.py": ""})
    source = (
        "from entropic_substrate.ladder.run import setup_logging\n"
        "from entropic_substrate.ladder import run\n"
        "from entropic_substrate.ladder.run import runner\n"
    )
    assert _rewritten(tmp_path, source, package) == (
        "from entropic_kernel.run import setup_logging\n"
        "from entropic_kernel import run\n"
        "from entropic_kernel.run import runner\n"
    )


def test_a_string_patch_target_follows_its_module_and_keeps_the_attribute(
    tmp_path: Path,
) -> None:
    source = (
        f'monkeypatch.setattr("{OLD_RUNNER}.train_step", fake)\n'
        f'monkeypatch.setattr("{OLD_RUNNER}_extra.train_step", fake)\n'
        f'monkeypatch.setattr("{OLD_RUNNER}.Klass.method", fake)\n'
    )
    assert _rewritten(tmp_path, source) == (
        f'monkeypatch.setattr("{NEW_RUNNER}.train_step", fake)\n'
        f'monkeypatch.setattr("{OLD_RUNNER}_extra.train_step", fake)\n'
        f'monkeypatch.setattr("{NEW_RUNNER}.Klass.method", fake)\n'
    )


@pytest.mark.parametrize(
    ("name", "template"),
    [
        ("justfile", "run:\n    python -m {m} serve\n"),
        ("entrypoints.env", "ENTRYPOINT={m}\n"),
        ("importlinter.cfg", "source_modules = {m}\n"),
        ("doc.md", "See `{m}.train_step`.\n"),
        ("map.json", '{{"{m}": 1}}\n'),
        ("run.sh", "python -m {m}\n"),
        ("conf.yaml", "target: {m}:main\n"),
    ],
)
def test_dotted_names_in_non_python_files_are_rewritten_as_whole_tokens(
    tmp_path: Path, name: str, template: str
) -> None:
    _, after = _sweep(tmp_path, {name: template.format(m=OLD_RUNNER)}, RUNNER_MAP)
    assert after[name] == template.format(m=NEW_RUNNER)


def test_a_mapped_python_path_under_no_source_root_is_refused_by_name() -> None:
    with pytest.raises(tool.UnknownSourceRootError, match=r"scripts/x\.py"):
        tool.compile_rules({"scripts/x.py": "scripts/y.py"}, dotted=True)
    with pytest.raises(tool.UnknownSourceRootError, match=r"elsewhere/x\.py"):
        tool.compile_rules({RUNNER_OLD: "elsewhere/x.py"}, dotted=True)
    assert tool.compile_rules({"scripts/x.py": "scripts/y.py"}, dotted=False)
    assert tool.compile_rules(
        {"scripts/x.py": "scripts/y.py"}, dotted=True, source_roots=("scripts",)
    )


def test_a_dry_run_reports_each_form_and_writes_nothing(tmp_path: Path) -> None:
    files = {
        "a.py": (
            f"import {OLD_RUNNER} as r\n"
            f"from {OLD_RUNNER} import go\n"
            "from entropic_substrate.ladder.run import runner\n"
            f'T = "{OLD_RUNNER}.go"\n'
        ),
        "notes.md": f"{OLD_RUNNER} and {RUNNER_OLD}\n",
    }

    def fingerprint() -> str:
        digest = hashlib.sha256()
        for name in sorted(files):
            digest.update((tmp_path / name).read_bytes())
        return digest.hexdigest()

    for name, text in files.items():
        (tmp_path / name).write_text(text)
    before = fingerprint()
    report, _ = _sweep(tmp_path, files, RUNNER_MAP, apply=False)
    assert fingerprint() == before
    assert report.forms == {
        "a.py": {"import": 1, "from": 1, "from-submodule": 1, "dotted": 1},
        "notes.md": {"dotted": 1, "path": 1},
    }
    assert report.rewritten == {"a.py": 4, "notes.md": 2}


def test_apply_is_idempotent_and_leaves_python_parseable(tmp_path: Path) -> None:
    files = {
        "a.py": (
            "from entropic_substrate.ladder.run import (\n"
            "    runner,\n"
            "    helper as h,\n"
            ")\n"
            f"import {OLD_RUNNER}\n"
            f"from {OLD_RUNNER} import go  # noqa: E402\n"
        ),
    }
    _sweep(tmp_path, files, RUNNER_MAP)
    ast.parse((tmp_path / "a.py").read_text())
    once = (tmp_path / "a.py").read_text()
    report, after = _sweep(tmp_path, {"a.py": once}, RUNNER_MAP)
    assert (report.total, after["a.py"]) == (0, once)


UNPARSEABLE = "does not parse: nothing in it was examined or rewritten"


def test_an_unparseable_python_file_is_reported_and_left_alone(tmp_path: Path) -> None:
    """RETRACTED 2026-11-28 (round 5): "reported and still token-rewritten".

    A file that does not parse has no strings or comments the tool can tell from
    code, and the tool edits nothing else. It is left as it was and reported.
    """
    source = f"def (:\n# {OLD_RUNNER}\nP = '{RUNNER_OLD}'\n"
    report, after = _sweep(tmp_path, {"bad.py": source}, RUNNER_MAP)
    assert after["bad.py"] == source
    assert report.unresolved == [f"bad.py: {UNPARSEABLE}"]
    assert report.rewritten == {}


def test_an_unparseable_python_file_is_left_alone_by_the_path_form_too(tmp_path: Path) -> None:
    source = "def (:\n# tests/test_a.py\n"
    (tmp_path / "bad.py").write_text(source)
    report = tool.run(
        tmp_path, [Path("bad.py")], tool.compile_rules(MAPPING), excludes=(), apply=True
    )
    assert (tmp_path / "bad.py").read_text() == source
    assert report.unresolved == [f"bad.py: {UNPARSEABLE}"]
    assert report.rewritten == {}


def test_a_token_the_tokenizer_misplaces_leaves_the_file_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A span that is off by one would edit code. The spans are checked against the source."""
    real = path_ref_checks.tokenize.generate_tokens

    def shifted(readline: object) -> list[tokenize.TokenInfo]:
        return [
            tok._replace(start=(tok.start[0], tok.start[1] + 1))
            if tok.type == tokenize.STRING
            else tok
            for tok in real(readline)  # type: ignore[arg-type]  # the stub passes readline through
        ]

    monkeypatch.setattr(path_ref_checks.tokenize, "generate_tokens", shifted)
    source = f'T = "{OLD_RUNNER}.go"\n'
    report, after = _sweep(tmp_path, {"user.py": source}, RUNNER_MAP)
    assert after["user.py"] == source
    assert report.unresolved == [f"user.py: {path_ref_imports.UNLOCATED}"]


def test_imports_the_tool_rewrote_into_something_unparseable_are_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(text: str, *_args: object, **_kwargs: object) -> path_ref_imports.ImportResult:
        return path_ref_imports.ImportResult(f"def (:\n{text}")

    monkeypatch.setattr(path_ref_imports, "rewrite_imports", broken)
    source = f'T = "{OLD_RUNNER}.go"\n'
    report, after = _sweep(tmp_path, {"user.py": source}, RUNNER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert "a defect in this tool" in report.unresolved[0]


# --- FOR-1788: a Python file's final text is read again before it is written ------------
#
# A path can hold characters a dotted name cannot. Written into a string literal, a quote
# ends it early, a backslash starts an escape, and a brace in an f-string opens an
# expression. MEASURED at the FOR-1787 tip: only the first of the four destinations
# below stops the file parsing; the other three parse and change what the code is.

TEXT_BECOMES_CODE = [
    ({"docs/team.md": "docs/team's.md"}, "P = 'docs/team.md'\n"),  # does not parse
    ({"docs/a.md": "docs/a' + 'b.md"}, "P = 'docs/a.md'\n"),  # a string becomes an expression
    ({"docs/c.md": "docs/{c}.md"}, "Q = f'see docs/c.md'\n"),  # an f-string gains a field
    ({"docs/n.md": "docs/te\\nam.md"}, "R = 'docs/n.md'\n"),  # an escape changes the value
    # a comment gains a line of code: no string value changes, only the shape shows it
    ({"docs/a.md": "docs/a.md\nimport os"}, "# docs/a.md\nP = 1\n"),
    # the string value is untouched and the code changes only in a field that is not a node:
    # a name in a declaration, a constant `==` calls equal, a `**` entry's place in a dict
    ({"docs/a.md": "docs/a.md'; global x; #"}, "def f():\n    P = 'docs/a.md'; global y\n"),
    ({"docs/a.md": "docs/a.md'; x = True; #"}, "P = 'docs/a.md'; x = 1\n"),
    ({"docs/a.md": "docs/a.md', a: a, **a}; #"}, "P = {'k': 'docs/a.md', **a, a: a}\n"),
]


@pytest.mark.parametrize(("mapping", "source"), TEXT_BECOMES_CODE)
def test_a_string_rewrite_that_would_change_the_code_leaves_the_file_alone(
    tmp_path: Path, mapping: dict[str, str], source: str
) -> None:
    report, after = _sweep(tmp_path, {"src/user.py": source}, mapping)
    assert after["src/user.py"] == source
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("src/user.py: ")


@pytest.mark.parametrize(
    ("mapping", "source", "expected"),
    [
        (  # the control the issue names: the same destination inside double quotes
            {"docs/team.md": "docs/team's.md"},
            'P = "docs/team.md"\n',
            'P = "docs/team\'s.md"\n',
        ),
        ({"docs/c.md": "docs/d.md"}, "Q = f'see docs/c.md {x}'\n", "Q = f'see docs/d.md {x}'\n"),
        (
            {"docs/c.md": "docs/d.md"},
            "# docs/c.md\nb = b'docs/c.md'\n",
            "# docs/d.md\nb = b'docs/d.md'\n",
        ),
    ],
)
def test_a_string_rewrite_that_stays_text_is_written(
    tmp_path: Path, mapping: dict[str, str], source: str, expected: str
) -> None:
    report, after = _sweep(tmp_path, {"src/user.py": source}, mapping)
    assert after["src/user.py"] == expected
    assert report.unresolved == []


def test_a_bytes_value_the_rewrite_cannot_encode_is_refused_not_a_crash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Codex P2 on pull request 475, MEASURED at d5e3aaef: a bytes literal that spells one
    reference through an escape and one directly, with a non-Latin-1 destination, raised
    UnicodeEncodeError in the value check and aborted the whole sweep. It is refused and
    reported like any other value the rewrite would change, and the sweep goes on."""
    mapping = {"docs/a.md": "docs/\u65e5\u672c.md", "docs/b.md": "docs/c.md"}
    source = "P = b'\\x64ocs/a.md docs/b.md'\n"
    files = {"src/user.py": source, "src/other.py": "Q = 'docs/b.md'\n"}
    report, after = _sweep(tmp_path, files, mapping)
    assert after["src/user.py"] == source
    assert after["src/other.py"] == "Q = 'docs/c.md'\n"
    assert [note.split(" ")[0] for note in report.unresolved] == ["src/user.py:"]


def test_a_deep_expression_does_not_abort_the_sweep(tmp_path: Path) -> None:
    """Codex P2 on pull request 475, MEASURED on Python 3.12.15 at 7e9a8848: a file whose
    expression nests about 500 deep raised RecursionError in the recursive literal check and
    aborted the sweep; the trunk rewrote it. The check walks the tree iteratively."""
    deep = "x = " + "+".join(["1"] * 1000) + "\n"
    files = {"src/user.py": "# docs/a.md\n" + deep, "src/other.py": "Q = 'docs/a.md'\n"}
    report, after = _sweep(tmp_path, files, {"docs/a.md": "docs/b.md"})
    assert after["src/user.py"] == "# docs/b.md\n" + deep
    assert after["src/other.py"] == "Q = 'docs/b.md'\n"
    assert report.unresolved == []


# The shape walk is checked against ``ast.dump``, the definition of "the same code". It is a
# test-time oracle only: it recurses, so the tool cannot call it on a deep file. Each pair
# differs in one thing; pairs ``ast.dump`` calls equal must stay equal to the walk too.
SHAPE_PAIRS: list[tuple[str, str]] = [
    # identifiers and identifier lists
    ("x\n", "y\n"),
    ("a.b\n", "a.c\n"),
    ("def f(): pass\n", "def g(): pass\n"),
    ("async def f(): pass\n", "async def g(): pass\n"),
    ("class C: pass\n", "class D: pass\n"),
    ("global y\n", "global x\n"),
    ("global x, y\n", "global x\n"),
    ("nonlocal y\n", "nonlocal x\n"),
    ("def f[T](): pass\n", "def f[U](): pass\n"),
    ("def f[**P](): pass\n", "def f[**Q](): pass\n"),
    ("def f[*Ts](): pass\n", "def f[*Us](): pass\n"),
    ("import a\n", "import b\n"),
    ("import a\n", "import a as b\n"),
    ("def f(a): pass\n", "def f(b): pass\n"),
    ("f(a=x)\n", "f(**x)\n"),
    ("try: pass\nexcept E as e: pass\n", "try: pass\nexcept E: pass\n"),
    ("match x:\n    case a: pass\n", "match x:\n    case b: pass\n"),
    ("match x:\n    case [*a]: pass\n", "match x:\n    case [*_]: pass\n"),
    ("match x:\n    case {**r}: pass\n", "match x:\n    case {}: pass\n"),
    ("match x:\n    case C(a=1): pass\n", "match x:\n    case C(b=1): pass\n"),
    ("from . import a\n", "from .m import a\n"),
    # integers that are not values
    ("from .m import a\n", "from ..m import a\n"),
    ("f'{x!r}'\n", "f'{x!s}'\n"),
    ("x: int\n", "(x): int\n"),
    ("async def f():\n    [a for a in b]\n", "async def f():\n    [a async for a in b]\n"),
    # constants: ``==`` holds across these types, ``repr`` and ``ast.dump`` do not
    ("x = 1\n", "x = True\n"),
    ("x = 0\n", "x = False\n"),
    ("x = 1\n", "x = 1.0\n"),
    ("x = 0\n", "x = 0j\n"),
    ("x = None\n", "x = ...\n"),
    ("x = 'a'\n", "x = b'a'\n"),
    ("x = 'a'\n", "x = 'b'\n"),
    ("x = u'a'\n", "x = 'a'\n"),
    ("match x:\n    case None: pass\n", "match x:\n    case True: pass\n"),
    # ``==`` across the non-int numbers: an int is spelled in hex, so it cannot stand for them
    ("x = True\n", "x = 1.0\n"),
    ("x = False\n", "x = 0.0\n"),
    ("x = 0.0\n", "x = 0j\n"),
    # optional nodes, present on one side only
    ("def f[T](): pass\n", "def f[T: int](): pass\n"),
    ("def f(a): pass\n", "def f(a: int): pass\n"),
    ("def f(): pass\n", "def f(*a): pass\n"),
    ("def f(): pass\n", "def f(**k): pass\n"),
    ("def f(): pass\n", "def f() -> a: pass\n"),
    ("async def f(): pass\n", "async def f() -> a: pass\n"),
    ("try: pass\nexcept: pass\n", "try: pass\nexcept E: pass\n"),
    ("match x:\n    case a: pass\n", "match x:\n    case (1 as a): pass\n"),
    ("match x:\n    case a: pass\n", "match x:\n    case a if a: pass\n"),
    ("f'{x}'\n", "f'{x:>3}'\n"),
    ("x: int\n", "x: int = 1\n"),
    ("assert a\n", "assert a, b\n"),
    ("raise\n", "raise E\n"),
    ("raise E\n", "raise E from c\n"),
    ("def f():\n    return\n", "def f():\n    return a\n"),
    ("def f():\n    yield\n", "def f():\n    yield a\n"),
    ("a[:]\n", "a[b:]\n"),
    ("a[:]\n", "a[:b]\n"),
    ("a[:]\n", "a[::b]\n"),
    ("with a: pass\n", "with a as b: pass\n"),
    # lists that hold None: the walk visits only the nodes, so the position is recorded
    ("x = {**a, a: a}\n", "x = {a: a, **a}\n"),
    ("def f(*, a, b=1): pass\n", "def f(*, a=1, b): pass\n"),
    # the same code spelled differently: equal to the oracle, so equal to the walk
    ("x=1\n", "x = 1\n"),
    ("x = 1\n", "x = 0x1\n"),
    ("x = 1e999\n", "x = 2e999\n"),
    ("x = 'a'\n", 'x = "a"\n'),
    ("x = (a)\n", "x = a\n"),
    ("# docs/a.md\nx\n", "x\n"),
]


def _blanked_dump(source: str) -> str:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
            node.value = f"<{type(node.value).__name__}>"
    return ast.dump(tree)


@pytest.mark.parametrize(("before", "after"), SHAPE_PAIRS)
def test_the_shape_walk_is_equal_exactly_when_ast_dump_is(before: str, after: str) -> None:
    """CodeRabbit on pull request 475, MEASURED at 922dbebf: the walk recorded a list of
    names by its length, so ``global y`` and ``global x`` had one shape and a rewrite that
    turned a string into ``global x`` was written. ``ast.dump`` is the reference in both
    directions: for the whole tree, and for the shape alone with string values blanked."""
    old, new = tool._shape(ast.parse(before)), tool._shape(ast.parse(after))
    assert (old == new) == (ast.dump(ast.parse(before)) == ast.dump(ast.parse(after)))
    assert (old[0] == new[0]) == (_blanked_dump(before) == _blanked_dump(after))


# Fields ``ast.parse`` fills only when asked for type comments, which the tool never asks.
TYPE_COMMENT_FIELDS = frozenset({"type_comment"})
TYPE_COMMENT_NODES = frozenset({"TypeIgnore"})
# Lists the ASDL types as ``expr*`` whose entries may be None (``ast`` documentation).
NONE_HOLDING_LISTS = frozenset({"Dict.keys[None]", "arguments.kw_defaults[None]"})
VALUE_KINDS = {
    "Constant.value": ("int", "bool", "float", "complex", "NoneType", "ellipsis", "bytes", "str"),
    "MatchSingleton.value": ("NoneType", "bool"),
}
_SIGNATURE = re.compile(r"^(\w+)\((.*)\)$")


def _fields_that_are_not_child_nodes() -> set[str]:
    """Every field whose ASDL type is not a required node, read from ``ast`` itself."""
    found: set[str] = set()
    for name in dir(ast):
        node = getattr(ast, name)
        if not (isinstance(node, type) and issubclass(node, ast.AST) and node._fields):
            continue
        if name in TYPE_COMMENT_NODES:
            continue
        signature = _SIGNATURE.match((node.__doc__ or "").splitlines()[0])
        assert signature is not None, f"no ASDL signature for ast.{name}"
        for part in signature.group(2).split(", "):
            kind, field = part.rsplit(" ", 1)
            scalar = kind.rstrip("?*") in {"identifier", "int", "string", "constant"}
            if (scalar or kind.endswith("?")) and field not in TYPE_COMMENT_FIELDS:
                found.add(f"{name}.{field}")
    return found


def _differences(was: object, now: object, key: str, out: set[str], *, entry: bool) -> None:
    if isinstance(was, ast.AST) and isinstance(now, ast.AST):
        if type(was) is type(now):
            for field, value in ast.iter_fields(was):
                name = f"{type(was).__name__}.{field}"
                _differences(value, getattr(now, field), name, out, entry=False)
        return
    if isinstance(was, list) and isinstance(now, list):
        if len(was) != len(now):
            out.add(key)
        for a, b in zip(was, now, strict=False):
            _differences(a, b, key, out, entry=True)
        return
    if isinstance(was, ast.AST) or isinstance(now, ast.AST):  # a node on one side only
        out.add(f"{key}[None]" if entry else key)
        return
    if repr(was) != repr(now):
        out.add(key)
        if key in VALUE_KINDS:
            out |= {f"{key}:{type(was).__name__}", f"{key}:{type(now).__name__}"}


def test_the_shape_pairs_cover_every_field_that_is_not_a_child_node() -> None:
    """The list of fields comes from ``ast``, so a field no pair varies fails here."""
    required = _fields_that_are_not_child_nodes() | NONE_HOLDING_LISTS
    required |= {f"{key}:{kind}" for key, kinds in VALUE_KINDS.items() for kind in kinds}
    covered: set[str] = set()
    for before, after in SHAPE_PAIRS:
        _differences(ast.parse(before), ast.parse(after), "Module", covered, entry=False)
    assert sorted(required - covered) == []


def test_type_comment_fields_hold_nothing_unless_asked_for() -> None:
    """Why the corpus leaves them out; the control is the same source asked for them."""
    source = "x = 1  # type: int\nfor a in b:  # type: int\n    pass\ny = 2  # type: ignore\n"
    plain, asked = ast.parse(source), ast.parse(source, type_comments=True)
    assert [getattr(n, "type_comment", None) for n in ast.walk(plain)] == [None] * len(
        list(ast.walk(plain))
    )
    assert plain.type_ignores == []
    assert any(getattr(n, "type_comment", None) for n in ast.walk(asked))
    assert asked.type_ignores != []


def test_a_refused_file_keeps_its_other_notes(tmp_path: Path) -> None:
    """CodeRabbit on pull request 475: when the text guard refuses a file, the notes the
    import pass already raised for it (an expression naming a moved module) were dropped."""
    source = "import pkg\nP = 'docs/team.md'\nx = pkg.a.f\n"
    mapping = {**PKG_MAP, "docs/team.md": "docs/a' + 'b.md"}
    report, after = _sweep(tmp_path, {"user.py": source}, mapping)
    assert after["user.py"] == source
    assert any("named in an expression" in note for note in report.unresolved)
    assert any(tool.TEXT_BECAME_CODE in note for note in report.unresolved)


def test_the_cli_leaves_a_file_whose_rewritten_text_does_not_parse(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1788, through the command line."""
    _seed(tmp_path, {"src/user.py": "P = 'docs/team.md'\n"})
    (tmp_path / "m.json").write_text('{"docs/team.md": "docs/team\'s.md"}')
    argv = ["--root", str(tmp_path), "--mapping-json", str(tmp_path / "m.json"), "--dotted"]
    assert tool.main([*argv, "--apply", "src"]) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_bytes() == b"P = 'docs/team.md'\n"
    assert capsys.readouterr().err.count("needs a human") == 1


def _three_file_sweep(tmp_path: Path, middle: str) -> tuple[int, dict[str, str]]:
    files = {"src/a_first.py": "Q = 'docs/a.md'\n", "src/user.py": middle}
    _seed(tmp_path, {**files, "src/z_last.py": "R = 'docs/a.md'\n"})
    (tmp_path / "m.json").write_text(json.dumps({"docs/a.md": "docs/b.md"}))
    argv = ["--root", str(tmp_path), "--mapping-json", str(tmp_path / "m.json")]
    code = tool.main([*argv, "--apply", "src"])
    names = ("src/a_first.py", "src/user.py", "src/z_last.py")
    return code, {name: (tmp_path / name).read_text() for name in names}


HUGE_HEX = "0x" + "f" * 4000  # more than 4300 decimal digits: ``repr`` of it raises ValueError


def test_the_cli_sweeps_a_file_holding_an_integer_too_long_for_decimal(
    tmp_path: Path,
) -> None:
    """Codex P2 on pull request 475, MEASURED on Python 3.12.15 at 8fb8e8cb: ``repr`` of the
    integer raised ValueError in the shape walk and aborted ``--apply`` after the first file,
    leaving the rest stale. The trunk and 922dbebf rewrite all three; so does this."""
    code, after = _three_file_sweep(tmp_path, f"# docs/a.md\nx = {HUGE_HEX}\n")
    assert code == 0
    assert after == {
        "src/a_first.py": "Q = 'docs/b.md'\n",
        "src/user.py": f"# docs/b.md\nx = {HUGE_HEX}\n",
        "src/z_last.py": "R = 'docs/b.md'\n",
    }


def test_a_decimal_literal_too_long_to_parse_is_refused_and_the_sweep_goes_on(
    tmp_path: Path,
) -> None:
    """MEASURED on Python 3.12.15 at cda23aeb: a decimal literal over the conversion limit is a
    SyntaxError, so the file is reported as unparseable and left alone; it never crashes."""
    middle = "# docs/a.md\nx = " + "9" * 5000 + "\n"
    code, after = _three_file_sweep(tmp_path, middle)
    assert code == tool.UNRESOLVED_EXIT
    assert after == {
        "src/a_first.py": "Q = 'docs/b.md'\n",
        "src/user.py": middle,
        "src/z_last.py": "R = 'docs/b.md'\n",
    }


def test_integers_too_long_for_decimal_spell_by_value() -> None:
    """``ast.dump`` raises on these, so the oracle corpus cannot hold them; pinned here. Two
    different values differ, one value spelled two ways does not. ``1`` against ``True`` is
    the corpus pair ``("x = 1\\n", "x = True\\n")``."""

    def shape(source: str) -> object:
        return tool._shape(ast.parse(source))

    other = "0x1" + "f" * 3999
    assert shape(f"x = {HUGE_HEX}\n") != shape(f"x = {other}\n")
    assert shape(f"x = {HUGE_HEX}\n") == shape(f"x = {HUGE_HEX.upper().replace('0X', '0x')}\n")


def test_the_cli_leaves_a_file_whose_rewrite_would_rename_a_global_declaration(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CodeRabbit's case on pull request 475, MEASURED at 922dbebf: ``--apply`` wrote
    ``global x`` over ``global y`` and made ``y`` local to ``f``; 7e9a8848 refused it."""
    source = "y = 0\ndef f():\n    P = 'docs/a.md'; global y\n    y = 1\n"
    _seed(tmp_path, {"src/user.py": source})
    (tmp_path / "m.json").write_text(json.dumps({"docs/a.md": "docs/a.md'; global x; #"}))
    argv = ["--root", str(tmp_path), "--mapping-json", str(tmp_path / "m.json")]
    assert tool.main([*argv, "--apply", "src"]) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_text() == source
    assert capsys.readouterr().err.count("needs a human") == 1


def test_the_cli_takes_extra_source_roots_and_prints_each_form(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "a.py").write_text(f"import {OLD_RUNNER} as r\nfrom {OLD_RUNNER} import go\n")
    mapping = tmp_path / "map.json"
    mapping.write_text(f'{{"{RUNNER_OLD}": "{RUNNER_NEW}"}}')
    common = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "a.py"]
    assert tool.main(common) == 2  # the root is refused by name, not by traceback
    assert RUNNER_OLD.rsplit("/", 1)[0] not in capsys.readouterr().out
    assert tool.main(["--check", "--source-root", KERNEL_ROOT, *common]) == 1
    out = capsys.readouterr().out
    assert "(from 1, import 1)" in out
    assert (tmp_path / "a.py").read_text().startswith(f"import {OLD_RUNNER}")


def test_an_import_of_only_an_unmoved_sibling_is_not_counted_as_a_rewrite(tmp_path: Path) -> None:
    """Found in review of pull request 463. The statement is left alone on purpose, but it
    was still counted, so ``--apply`` reported a rewrite of an unchanged file and
    ``--check`` kept exiting 1 over a tree with nothing left to rewrite."""
    package = {
        "src/entropic_substrate/ladder/run/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/run/__init__.py",
    }
    user = "from entropic_substrate.ladder.run import stayer\n"
    files = {
        "src/entropic_substrate/ladder/run/__init__.py": "",
        "src/entropic_substrate/ladder/run/stayer.py": "",
        "user.py": user,
    }
    report, after = _sweep(tmp_path, files, package)
    assert after["user.py"] == user
    assert "user.py" not in report.rewritten, report.rewritten
    assert report.unresolved == []


def test_a_moved_package_does_not_carry_an_unmoved_sibling(tmp_path: Path) -> None:
    package = {
        "src/entropic_substrate/ladder/run/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/run/__init__.py",
        **RUNNER_MAP,
    }
    user = (
        "from entropic_substrate.ladder.run.stayer import x\n"
        "from entropic_substrate.ladder.run import stayer, setup\n"
        "import entropic_substrate.ladder.run.stayer as s\n"
        'T = "entropic_substrate.ladder.run.stayer.f"\n'
        f"from {OLD_RUNNER} import go\n"
    )
    _, after = _sweep(
        tmp_path,
        {
            "src/entropic_substrate/ladder/run/__init__.py": "",
            "src/entropic_substrate/ladder/run/runner.py": "",
            "src/entropic_substrate/ladder/run/stayer.py": "",
            "user.py": user,
        },
        package,
    )
    assert after["user.py"] == (
        "from entropic_substrate.ladder.run.stayer import x\n"
        "from entropic_substrate.ladder.run import stayer\n"
        "from entropic_kernel.run import setup\n"
        "import entropic_substrate.ladder.run.stayer as s\n"
        'T = "entropic_substrate.ladder.run.stayer.f"\n'
        f"from {NEW_RUNNER} import go\n"
    )


def test_a_mapped_package_root_is_not_matched_inside_a_path_string(tmp_path: Path) -> None:
    root_map = {"src/entropic_substrate/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/__init__.py"}
    source = 'P = "src/entropic_substrate/ladder/x.py"\nimport entropic_substrate as es\n'
    assert _rewritten(tmp_path, source, root_map) == (
        'P = "src/entropic_substrate/ladder/x.py"\nimport entropic_kernel as es\n'
    )


def test_git_pairing_empty_inits_across_packages_is_refused_not_followed() -> None:
    # MEASURED: git pairs identical empty __init__.py blobs arbitrarily when several
    # packages move at once; here a's init is paired with z1 while a's module went to z6.
    crossed = {
        "src/entropic_substrate/a/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/z1/__init__.py",
        "src/entropic_substrate/a/m.py": f"{KERNEL_ROOT}/entropic_kernel/z6/m.py",
    }
    with pytest.raises(tool.AmbiguousPackageMoveError, match=r"a/__init__\.py"):
        tool.compile_rules(crossed, dotted=True, source_roots=(KERNEL_ROOT,))
    alone = {
        "src/entropic_substrate/a/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/z1/__init__.py"
    }
    assert tool.compile_rules(alone, dotted=True, source_roots=(KERNEL_ROOT,))


# --- round 3: cases the rewriter must report or protect, not guess ---------------------

OLD_PKG = "src/entropic_substrate/ladder/legacy"
NEW_PKG = f"{KERNEL_ROOT}/entropic_kernel"
WORKER_MAP = {f"{OLD_PKG}/worker.py": f"{NEW_PKG}/worker.py"}


def _seed(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")


def test_an_excluded_file_adds_nothing_to_unresolved_or_the_exit_code(tmp_path: Path) -> None:
    sealed = (
        "from entropic_substrate.ladder.run import (\n"
        "    runner,\n"
        "    helper,  # keep this note\n"
        ")\n"
    )
    report, _ = _sweep(tmp_path, {"sealed.py": sealed}, RUNNER_MAP, excludes=("sealed.py",))
    assert report.unresolved == []
    mapping = tmp_path / "map.json"
    mapping.write_text(f'{{"{RUNNER_OLD}": "{RUNNER_NEW}"}}')
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted"]
    argv += ["--source-root", KERNEL_ROOT, "--exclude", "sealed.py", "sealed.py"]
    assert tool.main(["--check", *argv]) == 0


def test_a_shorter_mapped_prefix_does_not_rewrite_a_kept_descendant(tmp_path: Path) -> None:
    ladder = "src/entropic_substrate/ladder"
    mapping = {
        f"{ladder}/__init__.py": f"{NEW_PKG}/ladder/__init__.py",
        f"{ladder}/run/__init__.py": f"{NEW_PKG}/ladder/run/__init__.py",
        f"{ladder}/run/runner.py": f"{NEW_PKG}/ladder/run/runner.py",
    }
    seed = {f"{ladder}/__init__.py": "", f"{ladder}/run/__init__.py": ""}
    seed |= {f"{ladder}/run/runner.py": "", f"{ladder}/run/stayer.py": ""}
    seed["user.py"] = (
        'A = "entropic_substrate.ladder.run.stayer.f"\n'
        'B = "entropic_substrate.ladder.run.runner.f"\n'
    )
    _, after = _sweep(tmp_path, seed, mapping)
    assert after["user.py"] == (
        'A = "entropic_substrate.ladder.run.stayer.f"\nB = "entropic_kernel.ladder.run.runner.f"\n'
    )


EXPORT_BOUND_ELSEWHERE = [
    "from entropic_substrate.ladder.legacy.worker import run as worker\n",
    "def worker(): ...\n",
    "class worker: ...\n",
    "worker = 1\n",
    "worker: int = 1\n",
    "if True:\n    worker = 1\n",
    # a star import may bind the name to anything: what it binds cannot be read here
    "from .exports import *\n",
    "from entropic_substrate.ladder.legacy.exports import *\n",
    "from . import worker\nfrom .exports import *\n",
    "from .exports import *\nfrom . import worker\n",
    # round 5: wherever the binding sits and whatever statement makes it
    "match FLAG:\n    case 1:\n        from .exports import *\n",
    "try:\n    pass\nexcept* ValueError:\n    from .exports import *\n",
    "match FLAG:\n    case 1:\n        worker = 1\n",
    "match FLAG:\n    case worker:\n        pass\n",
    "for worker in ():\n    pass\n",
    "with open(PATH) as worker:\n    pass\n",
    "try:\n    pass\nexcept OSError as worker:\n    pass\n",
    "if (worker := 1):\n    pass\n",
    "def setup():\n    global worker\n    worker = 1\n",
    "import os as worker\n",
    "import worker\n",
    "globals().update(worker=1)\n",
    "import sys\nsys.modules[__name__].worker = 1\n",
    # a module-level __getattr__ answers for any name the package does not hold yet
    "def __getattr__(name):\n    raise AttributeError(name)\n",
    "from ._lazy import __getattr__\n",
]
EXPORT_IS_THE_SUBMODULE = [
    "",
    "from . import worker\n",
    "from entropic_substrate.ladder.legacy import worker\n",
    "import entropic_substrate.ladder.legacy.worker as worker\n",
    # round 5: mentions of the name that bind nothing at module level
    "from .worker import go\n",
    "from . import worker as w\n",
    '__all__ = ["worker"]\n',
    "from . import worker\nrun = worker.go\n",
    "def run(worker):\n    return worker\n",
    "class Holder:\n    def __getattr__(self, name):\n        raise AttributeError(name)\n",
]


@pytest.mark.parametrize("init", EXPORT_BOUND_ELSEWHERE)
def test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected(
    tmp_path: Path, init: str
) -> None:
    _seed(tmp_path, {f"{OLD_PKG}/__init__.py": init, f"{OLD_PKG}/worker.py": ""})
    source = "from entropic_substrate.ladder.legacy import worker\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")
    assert "worker" in report.unresolved[0]


def test_an_initializer_in_its_declared_encoding_is_read_for_its_bindings(
    tmp_path: Path,
) -> None:
    """FOR-1790 and CodeRabbit (Major) on pull request 472, MEASURED at trunk 7b578301 and
    stack tip a8cfd9f8 alike: a Latin-1 initializer with a non-ASCII comment failed the
    UTF-8 read, was skipped, and its `worker = 1` went unseen, so the import was redirected.
    Parsed from bytes, its coding line is honoured and the binding is read."""
    _seed(tmp_path, {f"{OLD_PKG}/worker.py": ""})
    init = tmp_path / OLD_PKG / "__init__.py"
    init.write_bytes(b"# -*- coding: latin-1 -*-\n# caf\xe9\nworker = 1\n")
    source = "from entropic_substrate.ladder.legacy import worker\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert "binds it to something other than the submodule" in report.unresolved[0]


@pytest.mark.parametrize(
    "init",
    [
        b"def broken(:\n",  # does not parse
        b"# -*- coding: no-such-codec -*-\nworker = 1\n",  # declares an encoding Python lacks
    ],
)
def test_an_initializer_that_exists_but_cannot_be_read_is_reported(
    tmp_path: Path, init: bytes
) -> None:
    """FOR-1790 and CodeRabbit (Major) on pull request 472: a read or parse failure does not
    show the initializer binds nothing. RETRACTED 2026-12-01: "an initializer that cannot be
    read is not ambiguous by itself", which this list pinned with `def broken(:`. The
    import is kept and the uncertainty reported."""
    _seed(tmp_path, {f"{OLD_PKG}/worker.py": ""})
    (tmp_path / OLD_PKG / "__init__.py").write_bytes(init)
    source = "from entropic_substrate.ladder.legacy import worker\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert "cannot be read or parsed" in report.unresolved[0]


def test_a_missing_initializer_still_takes_the_redirect(tmp_path: Path) -> None:
    """No initializer on disk and none the mapping moves: the import system binds the
    submodule, so the redirect stands (pinned beside the unreadable case above)."""
    _seed(tmp_path, {f"{OLD_PKG}/worker.py": ""})
    report, after = _sweep(
        tmp_path, {"user.py": "from entropic_substrate.ladder.legacy import worker\n"}, WORKER_MAP
    )
    assert after["user.py"] == "from entropic_kernel import worker\n"
    assert report.unresolved == []


@pytest.mark.parametrize("init", EXPORT_IS_THE_SUBMODULE)
def test_a_name_that_demonstrably_is_the_submodule_is_still_redirected(
    tmp_path: Path, init: str
) -> None:
    _seed(tmp_path, {f"{OLD_PKG}/__init__.py": init, f"{OLD_PKG}/worker.py": ""})
    report, after = _sweep(
        tmp_path, {"user.py": "from entropic_substrate.ladder.legacy import worker\n"}, WORKER_MAP
    )
    assert after["user.py"] == "from entropic_kernel import worker\n"
    assert report.unresolved == []


# --- FOR-1783: after a move, the initializer is where the mapping put it ----------------
#
# The sweep runs after a move as well as before it. A package initializer the mapping
# moved is found at its destination then, and nothing is left at the old path.

MOVED_PKG = f"{KERNEL_ROOT}/entropic_kernel/legacy"
MOVED_INIT_MAP = {
    f"{OLD_PKG}/__init__.py": f"{MOVED_PKG}/__init__.py",
    f"{OLD_PKG}/worker.py": f"{MOVED_PKG}/worker.py",
}
LEGACY_WORKER_IMPORT = "from entropic_substrate.ladder.legacy import worker\n"


@pytest.mark.parametrize("init", EXPORT_BOUND_ELSEWHERE)
def test_a_moved_initializer_binding_the_name_elsewhere_is_read_at_its_destination(
    tmp_path: Path, init: str
) -> None:
    _seed(tmp_path, {f"{MOVED_PKG}/__init__.py": init, f"{MOVED_PKG}/worker.py": ""})
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, MOVED_INIT_MAP)
    assert after["user.py"] == LEGACY_WORKER_IMPORT
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")
    assert "worker" in report.unresolved[0]


@pytest.mark.parametrize(
    "init",
    [
        *EXPORT_IS_THE_SUBMODULE,
        # the moved initializer already spells its package the new way
        "from entropic_kernel.legacy import worker\n",
        "import entropic_kernel.legacy.worker as worker\n",
    ],
)
def test_a_moved_initializer_that_binds_only_the_submodule_still_takes_the_redirect(
    tmp_path: Path, init: str
) -> None:
    """Read at its destination, an initializer may spell the package by either name."""
    _seed(tmp_path, {f"{MOVED_PKG}/__init__.py": init, f"{MOVED_PKG}/worker.py": ""})
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, MOVED_INIT_MAP)
    assert after["user.py"] == "from entropic_kernel.legacy import worker\n"
    assert report.unresolved == []


def test_a_moved_initializer_found_at_neither_path_is_reported_not_guessed(
    tmp_path: Path,
) -> None:
    """The mapping says the initializer moved and no file holds it: what it binds is unknown."""
    _seed(tmp_path, {f"{MOVED_PKG}/worker.py": ""})
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, MOVED_INIT_MAP)
    assert after["user.py"] == LEGACY_WORKER_IMPORT
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")
    assert "neither its old nor its new path holds it" in report.unresolved[0]


def test_a_module_split_into_a_package_is_no_moved_initializer(tmp_path: Path) -> None:
    """MEASURED in review of the stack: `pkg/worker.py` and `pkg/worker/__init__.py` share
    the dotted name `pkg.worker`, so a module that becomes a package read as a moved
    initializer found at neither path. Whether an initializer moves is a fact of the
    path pairs, an `__init__.py` on either side, not of the dotted names."""
    layout = path_ref_checks.Layout(tmp_path, path_ref_imports.source_roots())
    split = {"pkg.worker": "pkg.worker.core"}
    assert not path_ref_checks.ambiguous_export(layout, "pkg.worker", "core", split)
    _seed(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/worker.py": ""})
    source = "from pkg import worker\nimport pkg.worker as w\n"
    report, after = _sweep(
        tmp_path, {"src/user.py": source}, {"src/pkg/worker.py": "src/pkg/worker/core.py"}
    )
    assert (
        after["src/user.py"]
        == "from pkg.worker import core as worker\nimport pkg.worker.core as w\n"
    )
    assert report.unresolved == []


def test_another_spelling_is_accepted_only_where_it_names_the_same_submodule(
    tmp_path: Path,
) -> None:
    """Codex P2 on pull request 472, MEASURED at 12ee6c8a: the old initializer imports an
    UNRELATED `newpkg.worker` while the mapped submodule becomes `newpkg.other`. Accepting
    the `newpkg` spelling for `worker` read that as the submodule and redirected silently."""
    mapping = {
        "src/pkg/__init__.py": "src/newpkg/__init__.py",
        "src/pkg/worker.py": "src/newpkg/other.py",
    }
    _seed(tmp_path, {"src/pkg/__init__.py": "from newpkg import worker\n", "src/pkg/worker.py": ""})
    _seed(tmp_path, {"src/newpkg/worker.py": ""})
    report, after = _sweep(tmp_path, {"src/user.py": "from pkg import worker\n"}, mapping)
    assert after["src/user.py"] == "from pkg import worker\n"
    assert len(report.unresolved) == 1


def test_an_aliased_import_of_an_unrelated_module_under_the_new_name_is_reported(
    tmp_path: Path,
) -> None:
    """CodeRabbit on pull request 472, the same class: `pkg.a` becomes `newpkg.b`, and the
    old initializer's `import newpkg.a as a` names an unrelated `newpkg.a`. MEASURED: the
    published head e963b163 redirected it; the trunk reported it."""
    mapping = {"src/pkg/__init__.py": "src/newpkg/__init__.py", "src/pkg/a.py": "src/newpkg/b.py"}
    _seed(tmp_path, {"src/pkg/__init__.py": "import newpkg.a as a\n", "src/pkg/a.py": ""})
    _seed(tmp_path, {"src/newpkg/a.py": ""})
    report, after = _sweep(tmp_path, {"src/user.py": "from pkg import a\n"}, mapping)
    assert after["src/user.py"] == "from pkg import a\n"
    assert len(report.unresolved) == 1


FLATTENED = {"src/pkg/__init__.py": "src/newpkg.py", "src/pkg/worker.py": "src/newworker.py"}


@pytest.mark.parametrize(
    ("initializer", "expected", "stale"),
    [
        ("", "import newworker as worker\n", False),  # binds nothing: the redirect stands
        ("worker = 1\n", "from pkg import worker\n", True),  # binds it: reported
    ],
)
def test_an_initializer_flattened_into_a_module_is_read_where_the_pair_put_it(
    tmp_path: Path, initializer: str, expected: str, stale: bool
) -> None:
    """Codex P2 on pull request 472, MEASURED at 12ee6c8a: `pkg/__init__.py` mapped to the
    plain module `newpkg.py` was looked for only as `newpkg/__init__.py`, so the import was
    reported where the trunk redirected it. The pair names the file; read it there."""
    _seed(tmp_path, {"src/newpkg.py": initializer, "src/newworker.py": ""})
    report, after = _sweep(tmp_path, {"src/user.py": "from pkg import worker\n"}, FLATTENED)
    assert after["src/user.py"] == expected
    assert len(report.unresolved) == int(stale)


def test_the_cli_reports_an_export_of_a_moved_initializer_and_leaves_the_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1783, through the command line, after the move."""
    _seed(tmp_path, {"src/newpkg/__init__.py": "a = 42\n", "src/newpkg/b.py": ""})
    _seed(tmp_path, {"src/user.py": "from pkg import a\n"})
    mapping = tmp_path / "m.json"
    mapping.write_text(
        '{"src/pkg/__init__.py": "src/newpkg/__init__.py", "src/pkg/a.py": "src/newpkg/b.py"}'
    )
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_text() == "from pkg import a\n"
    assert capsys.readouterr().err.count("needs a human") == 1


# --- FOR-1786: the destination package's own exports, before `from new import leaf` ------
#
# `from new import leaf` yields the attribute `leaf` of `new` when its initializer binds
# one, and loads the submodule only when it does not. The emitted leaf is what is checked.

DEST_PKG = f"{KERNEL_ROOT}/entropic_kernel/dest"
INTO_DEST_MAP = {f"{OLD_PKG}/worker.py": f"{DEST_PKG}/worker.py"}
RENAMED_INTO_DEST_MAP = {f"{OLD_PKG}/worker.py": f"{DEST_PKG}/newleaf.py"}


@pytest.mark.parametrize("init", EXPORT_BOUND_ELSEWHERE)
def test_a_destination_package_that_exports_the_name_is_reported_not_redirected(
    tmp_path: Path, init: str
) -> None:
    _seed(tmp_path, {f"{OLD_PKG}/__init__.py": "", f"{OLD_PKG}/worker.py": ""})
    _seed(tmp_path, {f"{DEST_PKG}/__init__.py": init})
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, INTO_DEST_MAP)
    assert after["user.py"] == LEGACY_WORKER_IMPORT
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")
    assert "entropic_kernel.dest" in report.unresolved[0]


@pytest.mark.parametrize(
    ("dest_init", "stale"),
    [
        ("newleaf = 1\n", True),  # the EMITTED leaf is bound to something else
        ("worker = 1\n", False),  # the old local name is not what is imported
        ("", False),
    ],
)
def test_a_renamed_leaf_is_checked_in_the_destination_by_the_name_emitted(
    tmp_path: Path, dest_init: str, stale: bool
) -> None:
    _seed(tmp_path, {f"{OLD_PKG}/__init__.py": "", f"{OLD_PKG}/worker.py": ""})
    _seed(tmp_path, {f"{DEST_PKG}/__init__.py": dest_init})
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, RENAMED_INTO_DEST_MAP)
    expected = (
        LEGACY_WORKER_IMPORT if stale else "from entropic_kernel.dest import newleaf as worker\n"
    )
    assert after["user.py"] == expected
    assert len(report.unresolved) == int(stale)


@pytest.mark.parametrize("init", EXPORT_IS_THE_SUBMODULE)
def test_a_destination_that_binds_nothing_conflicting_still_takes_the_redirect(
    tmp_path: Path, init: str
) -> None:
    _seed(tmp_path, {f"{OLD_PKG}/__init__.py": "", f"{OLD_PKG}/worker.py": ""})
    _seed(
        tmp_path,
        {
            f"{DEST_PKG}/__init__.py": init.replace(
                "entropic_substrate.ladder.legacy", "entropic_kernel.dest"
            )
        },
    )
    report, after = _sweep(tmp_path, {"user.py": LEGACY_WORKER_IMPORT}, INTO_DEST_MAP)
    assert after["user.py"] == "from entropic_kernel.dest import worker\n"
    assert report.unresolved == []


def test_a_destination_initializer_not_moved_yet_is_read_where_it_still_is(
    tmp_path: Path,
) -> None:
    """Before a whole-package move that renames a leaf, the destination's initializer is
    still at the old path; it binds the emitted leaf, so the redirect would change it."""
    mapping = {
        "src/pkg/__init__.py": "src/newpkg/__init__.py",
        "src/pkg/a.py": "src/newpkg/b.py",
    }
    _seed(tmp_path, {"src/pkg/__init__.py": "b = 1\n", "src/pkg/a.py": ""})
    report, after = _sweep(tmp_path, {"user.py": "from pkg import a\n"}, mapping)
    assert after["user.py"] == "from pkg import a\n"
    assert len(report.unresolved) == 1


def test_two_sources_into_one_destination_leave_a_forwarding_caller_alone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """CodeRabbit on pull request 473, thread 4763665749, MEASURED at 8fb8e8cb: with
    `a/worker.py` and `b/worker.py` both mapped to `new/worker.py`, and `new/__init__.py`
    forwarding `from b import worker` while `b/__init__.py` binds `worker = 1`, the caller
    became `from new import worker`, which binds 1. The round-3 tip 922dbebf refused it;
    ruling 8 reverted the round-4 change that let it through. The trunk 7b578301 writes it."""
    caller = "from a import worker\n"
    files = {
        "src/a/__init__.py": "",
        "src/b/__init__.py": "worker = 1\n",
        "src/new/__init__.py": "from b import worker\n",
        "src/new/worker.py": "",
        "src/user.py": caller,
    }
    _seed(tmp_path, files)
    mapping = tmp_path / "m.json"
    mapping.write_text(
        '{"src/a/worker.py": "src/new/worker.py", "src/b/worker.py": "src/new/worker.py"}'
    )
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_text() == caller
    assert "src/user.py:1 `worker` is ambiguous" in capsys.readouterr().err


def test_the_cli_reports_a_destination_export_and_leaves_the_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1786, through the command line."""
    _seed(tmp_path, {"src/old/__init__.py": "", "src/old/worker.py": ""})
    _seed(
        tmp_path, {"src/new/__init__.py": "worker = 1\n", "src/user.py": "from old import worker\n"}
    )
    mapping = tmp_path / "m.json"
    mapping.write_text('{"src/old/worker.py": "src/new/worker.py"}')
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_text() == "from old import worker\n"
    assert capsys.readouterr().err.count("needs a human") == 1


# --- FOR-1787: a package moved under itself ------------------------------------------
#
# `pkg` to `pkg.new`: every reference to the new home still starts with the old name.
# A name that lies under one of the mapping's own destinations names the new home and
# is not matched again. The trees here hold no `src/pkg/new/` on disk on purpose: once
# it exists, `kept_modules` holds `pkg.new` and the kept guard hides this defect.

UNDER_ITSELF_MAP = {
    "src/pkg/__init__.py": "src/pkg/new/__init__.py",
    "src/pkg/api.py": "src/pkg/new/api.py",
}


def test_a_package_moved_under_itself_is_not_matched_inside_its_destination(
    tmp_path: Path,
) -> None:
    source = 'A = "pkg.new.api.run"\nB = "pkg.api.run"\n'
    report, after = _sweep(tmp_path, {"src/user.py": source}, UNDER_ITSELF_MAP)
    assert after["src/user.py"] == 'A = "pkg.new.api.run"\nB = "pkg.new.api.run"\n'
    assert report.unresolved == []


def test_a_package_moved_under_itself_sweeps_to_zero_the_second_time(tmp_path: Path) -> None:
    source = 'A = "pkg.new.api.run"\nB = "pkg.api.run"\nC = "pkg.helper"\n'
    first, _ = _sweep(tmp_path, {"src/user.py": source}, UNDER_ITSELF_MAP)
    assert first.total == 2
    rules = tool.compile_rules(UNDER_ITSELF_MAP, dotted=True, root=tmp_path)
    again = tool.run(tmp_path, [Path("src/user.py")], rules, excludes=(), apply=True)
    assert again.total == 0


def test_code_and_imports_naming_the_destination_are_left_and_not_reported(
    tmp_path: Path,
) -> None:
    """The import forms go through ``ast`` by exact name; the expression check shares the
    token pattern, and reported `pkg` in front of `.new.api` before the guard."""
    source = (
        "from pkg.new.api import run\n"
        "from pkg.new import api\n"
        "import pkg.new.api as m\n"
        "x = pkg.new.api.run\n"
    )
    report, after = _sweep(tmp_path, {"src/user.py": source}, UNDER_ITSELF_MAP)
    assert after["src/user.py"] == source
    assert report.unresolved == []


@pytest.mark.parametrize(
    ("seed", "stale"),
    [
        ({"src/pkg/__init__.py": ""}, False),  # before the move, binding nothing called `new`
        ({"src/pkg/new/__init__.py": ""}, False),  # after it: `new` is the moved package
        ({"src/pkg/__init__.py": "new = 1\n"}, True),  # the attribute, or the new package?
        ({}, True),  # the initializer the mapping moves is at neither path
    ],
)
def test_an_import_of_the_destination_from_the_moved_package_is_not_redirected_into_itself(
    tmp_path: Path, seed: dict[str, str], stale: bool
) -> None:
    """MEASURED at 7b578301: `from pkg import new` became `from pkg.new import new`."""
    _seed(tmp_path, seed)
    source = "from pkg import new\n"
    report, after = _sweep(tmp_path, {"src/user.py": source}, UNDER_ITSELF_MAP)
    assert after["src/user.py"] == source
    assert len(report.unresolved) == int(stale)


def test_a_moved_name_inside_a_package_moved_under_itself_is_refused_by_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`pkg.new` is a module that moves AND where `pkg` moves to: either reading is a guess."""
    mapping = {**UNDER_ITSELF_MAP, "src/pkg/new.py": "src/pkg/old_new.py"}
    with pytest.raises(tool.AmbiguousDestinationError, match=re.escape("'pkg.new'")):
        tool.compile_rules(mapping, dotted=True, root=tmp_path)
    (tmp_path / "m.json").write_text(json.dumps(mapping))
    _seed(tmp_path, {"src/user.py": 'S = "pkg.new.f"\n'})
    argv = ["--root", str(tmp_path), "--mapping-json", str(tmp_path / "m.json"), "--dotted"]
    assert tool.main([*argv, "--apply", "src"]) == 2
    assert "pkg.new" in capsys.readouterr().err
    assert (tmp_path / "src/user.py").read_text() == 'S = "pkg.new.f"\n'


def test_a_move_into_a_namespace_another_package_left_is_not_self_nesting(
    tmp_path: Path,
) -> None:
    """Codex P2 on pull request 474, MEASURED at 12ee6c8a: `pkg` moves to `other` and an
    unrelated `incoming` moves to `pkg.new`. No package moves under itself, yet the
    refusal compared each destination with every source key and exited 2."""
    mapping = {
        "src/pkg/__init__.py": "src/other/__init__.py",
        "src/pkg/new.py": "src/other/renamed.py",
        "src/incoming.py": "src/pkg/new.py",
    }
    assert tool.compile_rules(mapping, dotted=True, root=tmp_path)


# --- FOR-1814: a PLAIN MODULE moved beneath its own name -----------------------------
#
# `src/pkg.py` to `src/pkg/new.py` gives the same dotted pair as the package above,
# `pkg` to `pkg.new`, and means something else. A plain module has no submodules, so
# `from pkg import new` written before the move can only be its attribute `new`, now
# `pkg.new.new`; written after it, the same statement is the destination module. The
# sweep runs on either side of the move and cannot tell which it reads.

MODULE_UNDER_ITSELF_MAP = {"src/pkg.py": "src/pkg/new.py"}
MOVED_MODULE = "def new():\n    return 42\n"


@pytest.mark.parametrize(
    "seed",
    [
        {"src/pkg.py": MOVED_MODULE},  # before the move
        {"src/pkg/__init__.py": "", "src/pkg/new.py": MOVED_MODULE},  # after it
        {"src/pkg/new.py": MOVED_MODULE},  # after it, as a namespace package
        {},  # neither path on disk
    ],
)
def test_an_import_from_a_module_moved_beneath_its_own_name_is_reported(
    tmp_path: Path, seed: dict[str, str]
) -> None:
    """Codex P2 on pull request 474, MEASURED at bc948588: the statement was left as it
    was with exit 0 and no report, and `new()` then raised TypeError on the destination
    module. The trunk before FOR-1787, 7b578301, wrote `from pkg.new import new`."""
    _seed(tmp_path, seed)
    source = "from pkg import new\n"
    report, after = _sweep(tmp_path, {"src/user.py": source}, MODULE_UNDER_ITSELF_MAP)
    assert after["src/user.py"] == source
    assert len(report.unresolved) == 1
    assert "plain module" in report.unresolved[0]


def test_a_package_two_levels_beneath_the_moved_module_is_reported_too(tmp_path: Path) -> None:
    """`pkg.py` to `pkg/sub/new.py`: `sub` was an attribute and is a package now."""
    source = "from pkg import sub\n"
    mapping = {"src/pkg.py": "src/pkg/sub/new.py"}
    report, after = _sweep(tmp_path, {"src/user.py": source}, mapping)
    assert after["src/user.py"] == source
    assert len(report.unresolved) == 1


def test_another_name_from_a_module_moved_beneath_its_own_name_follows_it(
    tmp_path: Path,
) -> None:
    """The control: a name that is no destination can only be the module's attribute."""
    source = "from pkg import other\n"
    report, after = _sweep(tmp_path, {"src/user.py": source}, MODULE_UNDER_ITSELF_MAP)
    assert after["src/user.py"] == "from pkg.new import other\n"
    assert report.unresolved == []


def test_a_module_moved_elsewhere_still_takes_the_redirect(tmp_path: Path) -> None:
    """The control: the same module and import, moved outside its own name."""
    source = "from pkg import new\n"
    mapping = {"src/pkg.py": "src/other/new.py"}
    report, after = _sweep(tmp_path, {"src/user.py": source}, mapping)
    assert after["src/user.py"] == "from other.new import new\n"
    assert report.unresolved == []


def test_the_cli_reports_a_module_moved_beneath_its_own_name_and_leaves_the_import(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1814, through the command line."""
    _seed(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/new.py": MOVED_MODULE})
    _seed(tmp_path, {"src/user.py": "from pkg import new\nprint(new())\n"})
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/user.py").read_text() == "from pkg import new\nprint(new())\n"
    assert capsys.readouterr().err.count("needs a human") == 1


# --- FOR-1815: the same shapes in strings, comments and other files ------------------
#
# `T = "pkg.new"` written before `pkg.py` moved to `pkg/new.py` is the module's attribute
# and belongs at `pkg.new.new`; written after the move it is the destination and is right
# as it stands. One tree and one mapping cannot say which. Only "before" can be shown from
# a repository, and it is shown for a whole FILE: the tree the move started from is read
# from git, the parent of the one commit that introduced the destination, or HEAD when no
# commit ever held it. A file that is that tree's copy of it has every such name
# rewritten; a file that is that copy swept is left, which keeps a second sweep a no-op;
# in any other file each such name is reported and left. MEASURED at ea7de7d4, before
# this section: every case below that expects a rewrite or a report left the file as it
# was with exit 0 and no report, and the package-above-the-destination case rewrote on
# both sides of the move.
#
# Two things this section does on purpose, each MEASURED 2026-12-02 on an earlier cut
# and reproduced by an independent review before anything was published:
# * nothing is left in silence because a commit after the move holds it. A line written
#   before the move on another branch and rebased onto it is committed after it, and was
#   left stale with exit 0;
# * no line is judged apart from its file. Telling lines apart by text, by count or by
#   alignment wrote `pkg.new.new` twice on a second sweep, took half of a name from a
#   line written after the move, and left a rebased line as "the sweep's own output".

NESTED_TEXT = 'T = "pkg.new"\n# see pkg.new for the helper\n'
NESTED_SWEPT = 'T = "pkg.new.new"\n# see pkg.new.new for the helper\n'
MODULE_MOVE: dict[str, str | None] = {
    "src/pkg.py": None,
    "src/pkg/__init__.py": "",
    "src/pkg/new.py": MOVED_MODULE,
}
MOVE_BACK: dict[str, str | None] = {
    "src/pkg/new.py": None,
    "src/pkg/__init__.py": None,
    "src/pkg.py": MOVED_MODULE,
}


def _commit(repo: Path, files: dict[str, str | None]) -> str:
    """Write the files (None removes one), commit everything, return the commit."""
    for name, text in files.items():
        path = repo / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--allow-empty", "-m", "step")
    return _git(repo, "rev-parse", "HEAD")


def _repo(tmp_path: Path, files: dict[str, str | None]) -> tuple[Path, str]:
    """A repository beside its mapping file, with one commit holding the files."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    return repo, _commit(repo, files)


def _module_repo(tmp_path: Path, caller: str = NESTED_TEXT) -> tuple[Path, str]:
    return _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/caller.py": caller})


def _nested(repo: Path, *flags: str, mapping: dict[str, str] | None = None) -> int:
    """Sweep `src` with a mapping file through the command line; the exit code."""
    table = repo.parent / "m.json"
    table.write_text(json.dumps(mapping or MODULE_UNDER_ITSELF_MAP))
    return tool.main(["--root", str(repo), "--mapping-json", str(table), "--dotted", *flags, "src"])


def _needs_a_human(capsys: pytest.CaptureFixture[str]) -> int:
    return capsys.readouterr().err.count("needs a human")


def test_the_cli_rewrites_text_written_before_a_module_moved_beneath_its_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1815, through the command line: a string, a
    comment and a file that is not Python."""
    repo, base = _module_repo(tmp_path)
    _commit(repo, {"src/conf.yaml": "handler: pkg.new\n"})
    _commit(repo, MODULE_MOVE)
    argv = ["--root", str(repo), "--git-renames", base, "HEAD", "--dotted", "--apply", "src"]
    assert tool.main(argv) == 0
    assert (repo / "src/caller.py").read_text() == NESTED_SWEPT
    assert (repo / "src/conf.yaml").read_text() == "handler: pkg.new.new\n"
    assert _needs_a_human(capsys) == 0


@pytest.mark.parametrize("committed", [True, False])
def test_a_second_sweep_of_the_same_move_changes_and_reports_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], committed: bool
) -> None:
    """What FOR-1787 closed stays closed: the file is the pre-move copy, swept."""
    repo, _ = _module_repo(tmp_path)
    _commit(repo, MODULE_MOVE)
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == NESTED_SWEPT
    if committed:
        _commit(repo, {})
    assert _nested(repo, "--check") == 0
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == NESTED_SWEPT
    assert _needs_a_human(capsys) == 0


def test_a_second_sweep_does_not_take_its_own_output_for_another_old_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The first sweep turns `"pkg",` into `"pkg.new",`, byte for byte the line that stood
    below it before the move. MEASURED 2026-12-02 on a first cut that told lines by their
    text: the second sweep took it for that old line and wrote `"pkg.new.new",` twice."""
    names = 'PATCHED = [\n    "pkg",\n    "pkg.new",\n]\n'
    swept = 'PATCHED = [\n    "pkg.new",\n    "pkg.new.new",\n]\n'
    repo, _ = _module_repo(tmp_path, names)
    _commit(repo, MODULE_MOVE)
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == swept
    _commit(repo, {})
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == swept
    assert _needs_a_human(capsys) == 0


@pytest.mark.parametrize("swept_first", [False, True])
def test_in_a_file_changed_since_the_move_each_such_name_is_reported_and_the_rest_rewritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], swept_first: bool
) -> None:
    """`U` was committed after the move and is right as it stands; the lines above it are
    from before. The file is no longer the copy the tree holds, nor that copy swept, so
    which line is which is not told: all are reported, none is touched, and `W`, which
    reads one way only, is rewritten. What the sweep writes there reads two ways from
    then on, so it says so in one line; the second sweep reports `W` by name, writes
    nothing and exits the same."""
    start = NESTED_TEXT + 'W = "pkg.helper"\n'
    repo, _ = _module_repo(tmp_path, start)
    _commit(repo, MODULE_MOVE)
    held = start
    if swept_first:
        assert _nested(repo, "--apply") == 0
        held = NESTED_SWEPT + 'W = "pkg.new.helper"\n'
        assert (repo / "src/caller.py").read_text() == held
    # The later commit edits the destination too: the commit that INTRODUCED it is the
    # move, not the newest one to touch it.
    later = {"src/caller.py": held + 'U = "pkg.new"\n', "src/pkg/new.py": MOVED_MODULE + "X = 1\n"}
    _commit(repo, later)
    after = held.replace('"pkg.helper"', '"pkg.new.helper"') + 'U = "pkg.new"\n'
    for _sweep_number in (1, 2):
        reports = 4  # three names and the line for `W`, then four names
        assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
        assert (repo / "src/caller.py").read_text() == after
        assert _needs_a_human(capsys) == reports


def test_a_line_written_before_the_move_and_rebased_onto_it_is_not_taken_for_a_new_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Commit order is not writing order. MEASURED 2026-12-02 on a first cut that left a
    line in silence when a commit on top of the move held it: this line, the attribute,
    was left stale with exit 0."""
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/notes.txt": "intro\n"})
    _git(repo, "checkout", "-q", "-b", "feature")
    _commit(repo, {"src/notes.txt": "intro\nread the value from pkg.new\n"})
    _git(repo, "checkout", "-q", "-")
    _commit(repo, MODULE_MOVE)
    _git(repo, "checkout", "-q", "feature")
    _git(repo, "rebase", "-q", "-")
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/notes.txt").read_text() == "intro\nread the value from pkg.new\n"
    assert _needs_a_human(capsys) == 1


def test_a_line_about_the_destination_committed_before_the_move_reads_as_the_attribute(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A known limit, pinned so it is not mistaken for a guarantee: the tree before the
    move shows that a file was there, not what its author meant. Text that names the
    destination ahead of the move is rewritten, as 7b578301 rewrote it."""
    repo, _ = _module_repo(tmp_path, "# soon: the module moves to pkg.new\n")
    _commit(repo, MODULE_MOVE)
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == "# soon: the module moves to pkg.new.new\n"
    assert _needs_a_human(capsys) == 0


def test_a_file_changed_back_to_its_old_copy_reads_as_from_before_the_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same limit from the other side: a tree is compared, not a history. The line was
    removed after the move and typed again byte for byte."""
    repo, _ = _module_repo(tmp_path, 'T = "pkg.new"\n')
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": "A = 1\n"})
    _commit(repo, {"src/caller.py": 'T = "pkg.new"\n'})
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == 'T = "pkg.new.new"\n'
    assert _needs_a_human(capsys) == 0


def test_with_no_tree_to_ask_each_name_is_reported_and_the_rest_rewritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Not a git checkout."""
    _seed(tmp_path, {"src/caller.py": NESTED_TEXT + 'W = "pkg.helper"\n'})
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert (tmp_path / "src/caller.py").read_text() == NESTED_TEXT + 'W = "pkg.new.helper"\n'
    assert _needs_a_human(capsys) == 3  # the two names, and the line for what was written


def test_the_control_moved_elsewhere_is_rewritten_with_no_tree_to_ask(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control: the same text and module, moved outside its own name. No git."""
    _seed(tmp_path, {"src/caller.py": NESTED_TEXT})
    mapping = tmp_path / "m.json"
    mapping.write_text(json.dumps({"src/pkg.py": "src/other/new.py"}))
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "--apply", "src"]
    assert tool.main(argv) == 0
    swept = 'T = "other.new.new"\n# see other.new.new for the helper\n'
    assert (tmp_path / "src/caller.py").read_text() == swept
    assert _needs_a_human(capsys) == 0


@pytest.mark.parametrize("moved_on_disk", [False, True])
def test_a_move_that_is_not_committed_has_no_tree_yet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], moved_on_disk: bool
) -> None:
    """The sweep runs before a move as well as after it, and for this one shape it then
    only reports. MEASURED 2026-12-02 on an earlier cut that took HEAD for the tree:
    sweep, commit the references, commit the move, sweep again, and the tree before the
    move held the first sweep's output: `"pkg.new"` ended as `"pkg.new.new.new"`, exit 0."""
    repo, _ = _module_repo(tmp_path)
    if moved_on_disk:
        (repo / "src/pkg").mkdir()
        _git(repo, "mv", "src/pkg.py", "src/pkg/new.py")
    for _sweep_number in (1, 2):
        assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
        assert (repo / "src/caller.py").read_text() == NESTED_TEXT
        assert _needs_a_human(capsys) == 2


def test_a_sweep_never_writes_what_a_second_sweep_would_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`X` was edited after the move and names the package. A plain rewrite of `pkg` makes
    the file, byte for byte, its copy from before the move. MEASURED 2026-12-02 on an
    earlier cut: the second sweep took it for that copy and wrote `"pkg.new.new"`, exit 0,
    and with the file listed twice the dry run and `--apply` disagreed. The sweep now
    runs once more over its own output before it writes, and refuses a file that moves."""
    repo, _ = _module_repo(tmp_path, 'X = "pkg.new"\n')
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": 'X = "pkg"\n'})
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(repo), "--mapping-json", str(table), "--dotted"]
    assert tool.main([*argv, "src", "src/caller.py"]) == tool.UNRESOLVED_EXIT
    for _sweep_number in (1, 2):
        assert tool.main([*argv, "--apply", "src", "src/caller.py"]) == tool.UNRESOLVED_EXIT
        assert (repo / "src/caller.py").read_text() == 'X = "pkg"\n'
    assert capsys.readouterr().err.count("a second sweep would change") == 6


def test_a_file_committed_between_the_base_revision_and_the_move_is_from_before_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The tree asked is the move's own parent, not BASE: BASE holds this file without
    `E`, and `E` was still written before the move."""
    repo, base = _module_repo(tmp_path, "A = 1\n")
    _commit(repo, {"src/caller.py": 'A = 1\nE = "pkg.new"\n'})
    _commit(repo, MODULE_MOVE)
    argv = ["--root", str(repo), "--git-renames", base, "HEAD", "--dotted", "--apply", "src"]
    assert tool.main(argv) == 0
    assert (repo / "src/caller.py").read_text() == 'A = 1\nE = "pkg.new.new"\n'
    assert _needs_a_human(capsys) == 0


def test_the_same_token_twice_on_one_line_is_rewritten_twice(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _module_repo(tmp_path, 'T = ("pkg.new", "pkg.new.helper")\n')
    _commit(repo, MODULE_MOVE)
    assert _nested(repo) == 0
    assert "would rewrite    2  src/caller.py  (dotted 2)" in capsys.readouterr().out
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == 'T = ("pkg.new.new", "pkg.new.new.helper")\n'


@pytest.mark.parametrize(("grown", "code", "reports"), [("", 0, 0), ("A = 1\n", 3, 2)])
def test_the_dry_run_decides_as_apply_does_and_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], grown: str, code: int, reports: int
) -> None:
    repo, _ = _module_repo(tmp_path)
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": NESTED_TEXT + grown})
    assert _nested(repo) == code
    out = capsys.readouterr()
    assert ("would rewrite    2  src/caller.py  (dotted 2)" in out.out) == (not reports)
    assert out.err.count("needs a human") == reports
    assert (repo / "src/caller.py").read_text() == NESTED_TEXT + grown
    assert _nested(repo, "--check") == (code or 1)
    assert _nested(repo, "--apply") == code
    assert _needs_a_human(capsys) == 2 * reports


def test_a_file_swept_twice_in_one_run_ends_as_the_dry_run_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Overlapping targets visit a file twice, and the second visit reads what the first
    wrote. MEASURED 2026-12-02 on a first cut that asked whether a commit held each line:
    the dry run exited 0 and `--apply` exited 3 over its own uncommitted output."""
    repo, _ = _module_repo(tmp_path)
    _commit(repo, MODULE_MOVE)
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(repo), "--mapping-json", str(table), "--dotted"]
    assert tool.main([*argv, "src", "src/caller.py"]) == 0
    assert tool.main([*argv, "--apply", "src", "src/caller.py"]) == 0
    assert (repo / "src/caller.py").read_text() == NESTED_SWEPT
    assert _needs_a_human(capsys) == 0


def test_a_file_that_did_not_decode_before_the_move_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE})
    (repo / "src/caller.py").write_bytes(b'# caf\xe9\nT = "pkg.new"\n')
    _commit(repo, {})
    """Read with its bad bytes replaced it would be reported all the same, as a file that
    changed. The report says what is true: the copy could not be read."""
    now = '# cafe\nT = "pkg.new"\n'
    _commit(repo, {**MODULE_MOVE, "src/caller.py": now})
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == now
    err = capsys.readouterr().err
    assert err.count("needs a human") == 1
    assert "does not decode as UTF-8" in err


def test_an_old_copy_that_python_cannot_parse_at_all_does_not_end_the_sweep(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The copy in the tree is swept to see whether the file is that copy swept, and this
    one overflows the parser. MEASURED 2026-12-02 on an earlier cut: MemoryError, exit 1,
    with the file before it in the sweep already rewritten. ea7de7d4 never read old blobs."""
    deep = 'T = "pkg.new"\nY = ' + "-" * 200_000 + "1\n"
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/z.py": deep})
    _commit(repo, {"src/a.txt": "see pkg.new\n"})
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/z.py": 'T = "pkg.new"\nY = 1\n'})
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/a.txt").read_text() == "see pkg.new.new\n"
    assert (repo / "src/z.py").read_text() == 'T = "pkg.new"\nY = 1\n'
    assert _needs_a_human(capsys) == 1


@pytest.mark.parametrize(
    "history",
    [
        # the first commit already holds the destination: no tree before the move
        [{"src/pkg/new.py": MOVED_MODULE, "src/caller.py": 'T = "pkg.new"\n'}],
        # the commit before the destination's never held the source the mapping names
        [{"src/caller.py": 'T = "pkg.new"\n'}, {"src/pkg/new.py": MOVED_MODULE}],
        # made, reverted, and made again
        [
            {"src/pkg.py": MOVED_MODULE, "src/caller.py": 'T = "pkg.new"\n'},
            MODULE_MOVE,
            MOVE_BACK,
            MODULE_MOVE,
        ],
        # made and reverted, and now asked about before it is made again
        [
            {"src/pkg.py": MOVED_MODULE, "src/caller.py": 'T = "pkg.new"\n'},
            MODULE_MOVE,
            MOVE_BACK,
        ],
    ],
)
def test_a_history_with_no_one_tree_from_before_the_move_gives_no_clock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], history: list[dict[str, str | None]]
) -> None:
    """A revision is asked only if it holds the old path and not the new one, and only if
    the new path was introduced once: a line written while an earlier move stood names
    the destination, and the tree before the later move holds it."""
    repo, _ = _repo(tmp_path, history[0])
    for step in history[1:]:
        _commit(repo, step)
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'T = "pkg.new"\n'
    assert _needs_a_human(capsys) == 1


def test_a_move_made_and_reverted_on_a_merged_branch_still_counts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git's default history of a path follows one side of a merge that left the path as
    that side had it, so the branch that made and reverted the move is never listed.
    MEASURED 2026-12-02 on an earlier cut: `D`, written while the first move stood, was in
    "the tree before the move" and became `pkg.new.new`, exit 0."""
    repo, _ = _module_repo(tmp_path, "A = 1\n")
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": 'A = 1\nD = "pkg.new"\n'})
    _commit(repo, MOVE_BACK)
    _git(repo, "checkout", "-q", "-")
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    _commit(repo, MODULE_MOVE)
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'A = 1\nD = "pkg.new"\n'
    assert _needs_a_human(capsys) == 1


def test_a_move_merged_from_its_branch_was_still_introduced_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for reading every side of a merge: the merge commit holds the new path
    and so does one of its parents, so it introduces nothing. This is how a horizon's
    move reaches the trunk."""
    repo, _ = _module_repo(tmp_path)
    _git(repo, "checkout", "-q", "-b", "side")
    _commit(repo, MODULE_MOVE)
    _git(repo, "checkout", "-q", "-")
    _commit(repo, {"src/other.txt": "x\n"})
    _git(repo, "merge", "-q", "--no-ff", "-m", "merge", "side")
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == NESTED_SWEPT
    assert _needs_a_human(capsys) == 0


def test_a_sweep_fetches_nothing_into_a_partial_clone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A clone made without its blobs fetches each one the moment git is asked for it.
    MEASURED 2026-12-02 on an earlier cut: a dry run ran `git fetch` and the clone's pack
    files went from 8 to 16. A blob the clone does not hold is no copy, and is reported."""
    origin, _ = _module_repo(tmp_path)
    _git(origin, "config", "uploadpack.allowFilter", "true")
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    _commit(origin, MODULE_MOVE)
    _commit(origin, {"src/caller.py": NESTED_TEXT + "A = 1\n"})
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--filter=blob:none", f"file://{origin}", str(clone))
    packs = sorted(path.name for path in (clone / ".git/objects/pack").iterdir())
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(clone), "--mapping-json", str(table), "--dotted", "src"]
    assert tool.main(argv) == tool.UNRESOLVED_EXIT
    assert sorted(path.name for path in (clone / ".git/objects/pack").iterdir()) == packs
    # Said as it is: read as an empty copy, the file would be reported as one that changed.
    assert capsys.readouterr().err.count("is listed, and this clone does not hold it") == 2


@pytest.mark.parametrize("stayed", ["a module", "a submodule link"])
def test_what_a_tree_holds_is_read_from_the_tree_and_not_from_the_objects_at_hand(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], stayed: str
) -> None:
    """`pkg/new.py` stood beside the initializer until the package moved to `pkg/new/`, so
    `pkg.new` named a real module. MEASURED 2026-12-03 on an earlier cut that asked git
    whether the OBJECT at that path exists: a clone made without its old blobs, and a
    path that held a submodule link, both answered no, and `pkg.new` became `pkg.new.new`
    with exit 0 where a full clone reports it."""
    files = {"src/pkg/__init__.py": "new = None\n", "src/notes.txt": "see pkg.new here\n"}
    origin, _ = _repo(tmp_path, files)
    if stayed == "a module":
        _commit(origin, {"src/pkg/new.py": "x = 1\n"})
        _commit(
            origin,
            {
                "src/pkg/new.py": None,
                "src/pkg/__init__.py": None,
                "src/pkg/new/__init__.py": "new = None\n",
            },
        )
    else:
        elsewhere = hashlib.sha1(b"a commit of another repository").hexdigest()
        _git(origin, "update-index", "--add", "--cacheinfo", f"160000,{elsewhere},src/pkg/new")
        _git(origin, "commit", "-q", "-m", "link")
        _git(origin, "rm", "-q", "--cached", "src/pkg/new")
        _commit(origin, {"src/pkg/__init__.py": None, "src/pkg/new/__init__.py": "new = None\n"})
    _git(origin, "config", "uploadpack.allowFilter", "true")
    _git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--filter=blob:none", f"file://{origin}", str(clone))
    mapping = {"src/pkg/__init__.py": "src/pkg/new/__init__.py"}
    for root in (origin, clone):
        table = tmp_path / "m.json"
        table.write_text(json.dumps(mapping))
        argv = ["--root", str(root), "--mapping-json", str(table), "--dotted", "--apply", "src"]
        assert tool.main(argv) == tool.UNRESOLVED_EXIT
        assert (root / "src/notes.txt").read_text() == "see pkg.new here\n"
        assert _needs_a_human(capsys) == 1


@pytest.mark.parametrize("both_moves", [True, False])
def test_a_folder_beside_a_plain_module_before_its_move_held_real_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], both_moves: bool
) -> None:
    """`src/other.py` landed at `src/pkg/sub/extra.py` one commit before `src/pkg.py` moved
    to `src/pkg/sub/new.py`. In the tree before that move `pkg.sub` named a real folder and
    `pkg.sub.extra` the file in it: a plain module holds nothing else under its name only
    while no folder of that name stands beside it. MEASURED 2026-12-03 at 00e360de (the
    fifth independent review): `pkg.sub.extra` became `pkg.sub.new.sub.extra` with exit 0
    and no report, where ea7de7d4 with both moves in the mapping left it right."""
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/other.py": "v = 1\n"})
    _commit(
        repo,
        {
            "src/other.py": None,
            "src/pkg/sub/extra.py": "v = 1\n",
            "src/n.txt": "call pkg.sub.extra and pkg.helper\n",
            "src/c.py": 'T = "pkg.sub.extra"\n',
        },
    )
    _commit(repo, {"src/pkg.py": None, "src/pkg/sub/new.py": MOVED_MODULE})
    mapping = {"src/pkg.py": "src/pkg/sub/new.py"}
    if both_moves:
        mapping["src/other.py"] = "src/pkg/sub/extra.py"
    for _ in range(2):
        assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
        assert (repo / "src/n.txt").read_text() == "call pkg.sub.extra and pkg.sub.new.helper\n"
        assert (repo / "src/c.py").read_text() == 'T = "pkg.sub.extra"\n'
    assert "whether pkg.sub was an attribute of pkg" in capsys.readouterr().err


def test_a_shallow_clone_has_no_tree_before_a_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A shallow clone's history ends at its boundary, and an earlier introduction of the
    destination may lie beyond it. MEASURED 2026-12-03 at 00e360de (CodeRabbit on pull
    request 478): a move made, reverted and made again read as introduced once in a
    `--depth 2` clone, and `pkg.new`, written while the first move stood, became
    `pkg.new.new` with exit 0 where the full clone reports it."""
    origin, _ = _module_repo(tmp_path, "A = 1\n")
    _commit(origin, MODULE_MOVE)
    _commit(origin, {"src/caller.py": 'D = "pkg.new"\n'})
    _commit(origin, MOVE_BACK)
    _commit(origin, {"src/other.txt": "x\n"})
    _commit(origin, MODULE_MOVE)
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "-q", "--depth", "2", f"file://{origin}", str(clone))
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    for root in (origin, clone):
        argv = ["--root", str(root), "--mapping-json", str(table), "--dotted", "--apply", "src"]
        assert tool.main(argv) == tool.UNRESOLVED_EXIT
        assert (root / "src/caller.py").read_text() == 'D = "pkg.new"\n'
        err = capsys.readouterr().err
        assert err.count("needs a human") == 1
        assert ("the checkout is shallow" in err) == (root == clone)
        assert ("introduced 2 times" in err) == (root == origin)


def test_a_folder_that_stood_at_the_destination_is_not_the_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A folder named `new.py` stood at `src/pkg/new.py` before the module moved there. Only
    a commit that puts a regular FILE at the destination, where no parent holds one,
    introduces it. MEASURED 2026-12-03 at 00e360de (CodeRabbit on pull request 478): the
    folder's commit was taken for the move, the tree before it was two commits too old,
    and `pkg.new`, written after the move in a file that read as it did back then, became
    `pkg.new.new` with exit 0."""
    repo, _ = _repo(
        tmp_path,
        {"src/pkg.py": MOVED_MODULE, "src/caller.py": 'T = "pkg.new"\n', "src/a.txt": "pkg.new\n"},
    )
    _commit(repo, {"src/pkg/new.py/keep.txt": "k\n"})
    _commit(repo, {"src/caller.py": "T = 0\n"})
    (repo / "src/pkg/new.py/keep.txt").unlink()
    (repo / "src/pkg/new.py").rmdir()
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": 'T = "pkg.new"\n'})
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'T = "pkg.new"\n'
    # The true move was found, once: the tree before it holds a folder under `pkg`, so
    # what `pkg.new` named there is not told, and the name is reported in both files.
    assert (repo / "src/a.txt").read_text() == "pkg.new\n"
    err = capsys.readouterr().err
    assert err.count("whether pkg.new was an attribute of pkg before the move") == 2
    assert "introduced" not in err


def test_the_tree_is_read_without_replacement_refs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`git replace` makes git answer for one object with another, in this checkout only.
    The tree before the move is what the commit holds, not what a local ref says of it.
    MEASURED 2026-12-03 at 00e360de (CodeRabbit on pull request 478): with the old copy of
    a file replaced by today's, `pkg.new` written after the move became `pkg.new.new`."""
    repo, _ = _module_repo(tmp_path, 'T = "pkg"\n')
    old = _git(repo, "rev-parse", "HEAD:src/caller.py")
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": 'T = "pkg.new"\n'})
    _git(repo, "replace", old, _git(repo, "rev-parse", "HEAD:src/caller.py"))
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/caller.py").read_text() == 'T = "pkg.new"\n'
    assert _needs_a_human(capsys) == 0


def test_a_name_a_mapped_path_wrote_is_not_judged_as_text_from_before_the_move(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`docs/old.txt` moves to a file named `pkg.new` at the top, so the path rule writes
    `pkg.new` into a file that is the pre-move copy. That name is the mapping's own
    destination whatever the file's age; the `pkg.new` that stood there before is the
    module's attribute. MEASURED 2026-12-03 at 00e360de (CodeRabbit on pull request 478):
    both became `pkg.new.new` with exit 0, where ea7de7d4 left the written one alone."""
    repo, _ = _repo(
        tmp_path,
        {
            "src/pkg.py": MOVED_MODULE,
            "docs/old.txt": "x\n",
            "src/notes.md": "see docs/old.txt and pkg.new here\n",
            "src/use.py": 'P = "docs/old.txt"\nT = "pkg.new"\n',
        },
    )
    _commit(repo, {**MODULE_MOVE, "docs/old.txt": None, "pkg.new": "x\n"})
    mapping = {**MODULE_UNDER_ITSELF_MAP, "docs/old.txt": "pkg.new"}
    for _ in range(2):
        assert _nested(repo, "--apply", mapping=mapping) == 0
        assert (repo / "src/notes.md").read_text() == "see pkg.new and pkg.new.new here\n"
        assert (repo / "src/use.py").read_text() == 'P = "pkg.new"\nT = "pkg.new.new"\n'
    assert _needs_a_human(capsys) == 0


def test_a_sweep_that_writes_a_name_the_next_one_reports_says_so_and_exits_the_same(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`use pkg here` was written after the move. Its rewrite, `pkg.new`, reads two ways to
    the next sweep in a file that is no copy the tree knows. MEASURED 2026-12-03 on an
    earlier cut: `--apply` exited 0 and the `--check` after it exited 3, and with the file
    listed twice the dry run exited 0 and `--apply` exited 3."""
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/a.txt": "old line\n"})
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/a.txt": "old line\nuse pkg here\n"})
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    argv = ["--root", str(repo), "--mapping-json", str(table), "--dotted"]
    assert tool.main([*argv, "src", "src/a.txt"]) == tool.UNRESOLVED_EXIT
    assert tool.main([*argv, "--apply", "src", "src/a.txt"]) == tool.UNRESOLVED_EXIT
    assert (repo / "src/a.txt").read_text() == "old line\nuse pkg.new here\n"
    for flag in ("--check", "--apply"):
        assert tool.main([*argv, flag, "src"]) == tool.UNRESOLVED_EXIT
        assert (repo / "src/a.txt").read_text() == "old line\nuse pkg.new here\n"
    assert "needs a human" in capsys.readouterr().err


def test_a_chain_in_the_same_mapping_is_written_as_it_was_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`a` to `b` and `b` to `c` is not the same twice over, and never was: a second sweep
    turns the new `b` into `c`. The sweep's check of its own output asks only whether a
    name that reads two ways would be rewritten again. MEASURED 2026-12-03 on an earlier
    cut that compared the two texts: with a self-nested move in the mapping this file was
    refused, where ea7de7d4 and the same mapping without that move write it."""
    files = {"src/pkg.py": MOVED_MODULE, "src/a.py": "v = 1\n", "src/b.py": "w = 1\n"}
    repo, _ = _repo(tmp_path, {**files, "src/x.txt": "see a and b\n"})
    _commit(repo, {**MODULE_MOVE, "src/a.py": None, "src/b.py": "v = 1\n", "src/c.py": "w = 1\n"})
    mapping = {**MODULE_UNDER_ITSELF_MAP, "src/a.py": "src/b.py", "src/b.py": "src/c.py"}
    assert _nested(repo, "--apply", mapping=mapping) == 0
    assert (repo / "src/x.txt").read_text() == "see b and c\n"
    assert _needs_a_human(capsys) == 0


def test_git_is_asked_a_bounded_number_of_times_however_many_files_are_swept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every file here holds a plain `pkg`, which the sweep rewrites and then checks
    against its copy from before the move: each is that copy swept, so nothing is
    reported. MEASURED 2026-12-03 on an earlier cut that started git twice for each such
    file: 300 files took 28 s where ea7de7d4 takes 0.7 s."""
    files = {f"src/app/m{number}.txt": f"module {number} uses pkg\n" for number in range(40)}
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, **files})
    _commit(repo, MODULE_MOVE)
    started: list[object] = []
    real_run, real_popen = path_ref_clock.subprocess.run, path_ref_clock.subprocess.Popen

    def run(*args: object, **kwargs: object) -> object:
        started.append(args)
        return real_run(*args, **kwargs)  # type: ignore[arg-type]  # a pass-through spy

    def popen(*args: object, **kwargs: object) -> object:
        started.append(args)
        return real_popen(*args, **kwargs)  # type: ignore[arg-type]  # a pass-through spy

    monkeypatch.setattr(path_ref_clock.subprocess, "run", run)
    monkeypatch.setattr(path_ref_clock.subprocess, "Popen", popen)
    assert _nested(repo, "--apply") == 0
    assert (repo / "src/app/m7.txt").read_text() == "module 7 uses pkg.new\n"
    assert len(started) < 20


def test_a_symbolic_link_where_the_initializer_was_is_not_read_as_python(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Git holds a link as its target's path, `impl.py`, which parses as an expression that
    binds nothing. MEASURED 2026-12-03 on an earlier cut: `pkg.new` was left with exit 0."""
    repo, _ = _repo(tmp_path, {"src/pkg/impl.py": "new = 1\n", "src/notes.txt": "see pkg.new\n"})
    (repo / "src/pkg/__init__.py").symlink_to("impl.py")
    _commit(repo, {})
    (repo / "src/pkg/__init__.py").unlink()
    _commit(repo, {"src/pkg/new/__init__.py": "new = 1\n"})
    mapping = {"src/pkg/__init__.py": "src/pkg/new/__init__.py"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/notes.txt").read_text() == "see pkg.new\n"
    assert _needs_a_human(capsys) == 1


def test_a_mapped_path_no_program_can_be_given_does_not_end_the_sweep(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A NUL in a mapped path cannot be an argument to any program. MEASURED 2026-12-03 on
    an earlier cut that asked git about each such path: ValueError, exit 1, with the file
    before it already rewritten. The tree is listed once and paths are looked up in the
    listing, so the path that cannot exist is simply not there, and `b.txt` is its own copy."""
    files = {"src/pkg.py": MOVED_MODULE, "src/a.txt": "a pkg\n", "src/b.txt": "see pkg.new\n"}
    repo, _ = _repo(tmp_path, files)
    _commit(repo, MODULE_MOVE)
    mapping = {**MODULE_UNDER_ITSELF_MAP, "src/x\x00.txt": "src/b.txt"}
    assert _nested(repo, "--apply", mapping=mapping) == 0
    assert (repo / "src/a.txt").read_text() == "a pkg.new\n"
    assert (repo / "src/b.txt").read_text() == "see pkg.new.new\n"
    assert "needs a human" not in capsys.readouterr().err


def test_an_initializer_too_deep_to_parse_is_reported_with_no_tree_to_ask(tmp_path: Path) -> None:
    """With no tree the initializers on disk are read, and this one overflows the parser.
    MEASURED 2026-12-03 on the report-only cut: RecursionError, exit 1, mid sweep."""
    _seed(tmp_path, {"src/pkg/__init__.py": "x = 1" + "+1" * 200_000 + "\n"})
    report, after = _sweep(tmp_path, {"src/notes.txt": "see pkg.new\n"}, UNDER_ITSELF_MAP)
    assert after["src/notes.txt"] == "see pkg.new\n"
    assert len(report.unresolved) == 1


def test_a_swept_file_below_the_top_of_its_checkout_gets_no_clock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`--root` is a folder inside a repository: its paths are not that repository's. The
    top holds the same paths here and made the same move, and its copy of the file from
    before the move is, byte for byte, what the inner file only became after it."""
    top = {"src/pkg.py": MOVED_MODULE, "src/caller.py": NESTED_TEXT}
    inner = {"inner/src/pkg.py": MOVED_MODULE, "inner/src/caller.py": "A = 1\n"}
    repo, _ = _repo(tmp_path, {**top, **inner})
    _commit(repo, {**MODULE_MOVE, **{f"inner/{path}": text for path, text in MODULE_MOVE.items()}})
    _commit(repo, {"inner/src/caller.py": NESTED_TEXT})
    assert _nested(repo / "inner", "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "inner/src/caller.py").read_text() == NESTED_TEXT
    assert _needs_a_human(capsys) == 2


@pytest.mark.parametrize("tracked", [False, True])
def test_a_file_the_pre_move_tree_does_not_hold_is_not_from_before(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], tracked: bool
) -> None:
    """Never tracked, as an ignored `.env` is, or renamed since the move with no pair in
    the mapping: its lines may be as old as any. MEASURED 2026-12-02 on a first cut that
    took a committed file the tree lacks for a new one: the renamed file was left stale."""
    repo, _ = _repo(tmp_path, {"src/pkg.py": MOVED_MODULE, "src/a.txt": "see pkg.new\n"})
    _commit(repo, MODULE_MOVE)
    if tracked:
        _git(repo, "mv", "src/a.txt", "src/b.txt")
        _commit(repo, {})
    else:
        (repo / "src/a.txt").rename(repo / "src/b.txt")
        _git(repo, "rm", "-q", "--cached", "src/a.txt")
        _git(repo, "commit", "-q", "-m", "untrack")
    assert _nested(repo, "--apply") == tool.UNRESOLVED_EXIT
    assert (repo / "src/b.txt").read_text() == "see pkg.new\n"
    # Said as it is: rewritten here, the check of the sweep's own output would refuse it.
    assert capsys.readouterr().err.count("the tree before the move, does not hold this file") == 1


def test_a_source_root_git_also_reads_as_a_pattern_is_found_all_the_same(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`we[i]rd` as a pattern matches a folder named `weird`. MEASURED, git 2.56.0: a
    pathspec is matched as written before it is read as a pattern, and with no option to
    force that the destination's history was still found."""
    root = "we[i]rd"
    repo, _ = _repo(tmp_path, {f"{root}/pkg.py": MOVED_MODULE, f"{root}/caller.py": NESTED_TEXT})
    _commit(repo, {f"{root}/pkg.py": None, f"{root}/pkg/new.py": MOVED_MODULE})
    table = tmp_path / "m.json"
    table.write_text(json.dumps({f"{root}/pkg.py": f"{root}/pkg/new.py"}))
    argv = ["--root", str(repo), "--mapping-json", str(table), "--dotted", "--source-root", root]
    assert tool.main([*argv, "--apply", root]) == 0
    assert (repo / root / "caller.py").read_text() == NESTED_SWEPT
    assert _needs_a_human(capsys) == 0


def test_a_swept_file_that_moved_too_is_compared_at_its_old_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo, _ = _module_repo(tmp_path)
    _commit(repo, {**MODULE_MOVE, "src/caller.py": None, "src/app/caller.py": NESTED_TEXT})
    mapping = {**MODULE_UNDER_ITSELF_MAP, "src/caller.py": "src/app/caller.py"}
    assert _nested(repo, "--apply", mapping=mapping) == 0
    assert (repo / "src/app/caller.py").read_text() == NESTED_SWEPT
    assert _needs_a_human(capsys) == 0


def test_a_swept_file_the_pre_move_tree_holds_at_two_paths_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The mapping says it came from one path and the tree also holds a file at its own:
    which of the two it is compared with would be a guess."""
    files = {"src/pkg.py": MOVED_MODULE, "src/was.py": NESTED_TEXT, "src/caller.py": "A = 1\n"}
    repo, _ = _repo(tmp_path, files)
    _commit(repo, {**MODULE_MOVE, "src/was.py": None, "src/caller.py": NESTED_TEXT})
    mapping = {**MODULE_UNDER_ITSELF_MAP, "src/was.py": "src/caller.py"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == NESTED_TEXT
    assert _needs_a_human(capsys) == 2


def test_a_dotted_name_two_mapped_files_answer_to_is_judged_by_neither(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`pkg.py` and `pkg/__init__.py` are both `pkg`: the tree is found from one file's
    move, and here that would be a pick."""
    repo, _ = _module_repo(tmp_path)
    _commit(repo, MODULE_MOVE)
    mapping = {"src/pkg/__init__.py": "src/other/__init__.py", **MODULE_UNDER_ITSELF_MAP}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == NESTED_TEXT
    assert _needs_a_human(capsys) == 2


def test_a_name_another_moved_file_lands_on_is_not_judged_by_one_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`pkg.py` leaves for `other/new.py` and `incoming.py` lands at `pkg/extra.py`:
    `pkg.extra` was an attribute until the first move and is a module since the second.
    MEASURED at ea7de7d4: left as it was, exit 0, no report."""
    files = {"src/pkg.py": MOVED_MODULE, "src/incoming.py": "Y = 1\n"}
    repo, _ = _repo(tmp_path, {**files, "src/caller.py": 'E = "pkg.extra"\n'})
    moved = {"src/other/new.py": MOVED_MODULE, "src/pkg/extra.py": "Y = 1\n"}
    _commit(repo, {"src/pkg.py": None, "src/incoming.py": None, **moved})
    mapping = {"src/pkg.py": "src/other/new.py", "src/incoming.py": "src/pkg/extra.py"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'E = "pkg.extra"\n'
    assert _needs_a_human(capsys) == 1


SPLIT_MAP = {**MODULE_UNDER_ITSELF_MAP, "src/lib/a.py": "src/lib2/a.py"}


def test_a_file_whose_imports_the_sweep_rewrites_and_splits_is_still_its_old_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The file is compared as it is on disk, before any import in it is rewritten; a split
    repeats the trailing comment on each statement it writes. The second sweep finds the
    old copy swept and leaves it."""
    source = "from lib import a, b  # beside pkg.new\nfrom pkg import other\nT = 'pkg.new'\n"
    repo, _ = _module_repo(tmp_path, source)
    _commit(repo, MODULE_MOVE)
    swept = (
        "from lib2 import a  # beside pkg.new.new\nfrom lib import b  # beside pkg.new.new\n"
        "from pkg.new import other\nT = 'pkg.new.new'\n"
    )
    for _sweep_number in (1, 2):
        assert _nested(repo, "--apply", mapping=SPLIT_MAP) == 0
        assert (repo / "src/caller.py").read_text() == swept
    assert _needs_a_human(capsys) == 0


def test_a_report_names_the_line_the_file_has_the_name_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The split adds a line above, so the text the names are read from is one line longer
    than the file. MEASURED without the line map: `T` was reported at line 3. The comment
    the split repeats stands on two lines that were one, and `D` on a line the file holds
    twice: each is reported with no line, since its text does not say which."""
    source = 'from lib import a, b  # as pkg.new\nT = "pkg.new"\nD = "pkg.new"\nD = "pkg.new"\n'
    repo, _ = _module_repo(tmp_path, "A = 1\n")
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": source})
    assert _nested(repo, "--apply", mapping=SPLIT_MAP) == tool.UNRESOLVED_EXIT
    swept = "from lib2 import a  # as pkg.new\nfrom lib import b  # as pkg.new\n" + source[35:]
    assert (repo / "src/caller.py").read_text() == swept
    err = capsys.readouterr().err
    assert err.count("src/caller.py:2 `pkg.new`") == 1
    assert err.count("src/caller.py `pkg.new`") == 4  # the comment twice, and the line held twice


@pytest.mark.parametrize(
    "source",
    [
        'T = ("pkg." "new.helper")\n',  # no one piece spells `pkg.new`
        'T = ("pkg"\n     ".new.helper")\n',  # nor does any one line
        'T = "pkg\\\n.new.helper"\n',  # one literal, continued
    ],
)
@pytest.mark.parametrize("written", ["before", "after"])
def test_a_name_spelled_across_the_pieces_of_a_literal_is_judged_by_its_value(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], source: str, written: str
) -> None:
    """The token rules see a plain `pkg` and rewrite it; ea7de7d4 then refused the file by
    its value, either way. Written before the move, the value is right rewritten. MEASURED
    2026-12-02 on two earlier cuts: written AFTER the move it became `pkg.new.new.helper`
    with exit 0, first by taking either spelling in a value, then by asking only the
    line that spells `pkg` when the `.new` under it was the new one."""
    repo, _ = _module_repo(tmp_path, source if written == "before" else "A = 1\n")
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": source})
    code = 0 if written == "before" else tool.UNRESOLVED_EXIT
    assert _nested(repo, "--apply") == code
    swept = source.replace("pkg", "pkg.new", 1) if written == "before" else source
    assert (repo / "src/caller.py").read_text() == swept
    assert ("would not leave them text" in capsys.readouterr().err) == (written == "after")


def test_a_two_sided_name_does_not_excuse_a_value_the_rewrite_would_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """FOR-1788 holds beside it. Here a mapped path writes an escape into the same
    literal, so its value gains a line break."""
    source = "R = 'docs/n.md and pkg.new'\n"
    repo, _ = _module_repo(tmp_path, source)
    _commit(repo, MODULE_MOVE)
    mapping = {**MODULE_UNDER_ITSELF_MAP, "docs/n.md": "docs/te\\nam.md"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == source
    assert "would not leave them text" in capsys.readouterr().err


def test_a_mapped_path_holding_a_line_break_gives_no_clock(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rewriting such a path moves every later name to another line number, and a report
    would name the wrong line."""
    repo, _ = _module_repo(tmp_path)
    _commit(repo, MODULE_MOVE)
    mapping = {**MODULE_UNDER_ITSELF_MAP, "docs/a\nb.md": "docs/c.md"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == NESTED_TEXT
    assert _needs_a_human(capsys) == 2


def test_the_clock_is_a_port_any_reader_of_a_tree_fits(tmp_path: Path) -> None:
    """No git here: the tree "before the move" is a stand-in that hands the file over."""

    class Told:
        def started(self, moved: tuple[str, str]) -> path_ref_clock.Started:
            return path_ref_clock.Started("tree", MOVED_MODULE.encode())

        def copy(self, revision: str, relative: str, former: object) -> str:
            return NESTED_TEXT

        def holds(self, revision: str, path: str) -> bool:
            return False

    _seed(tmp_path, {"src/caller.py": NESTED_TEXT})
    rules = tool.compile_rules(MODULE_UNDER_ITSELF_MAP, dotted=True, root=tmp_path)
    report = tool.run(
        tmp_path, [Path("src/caller.py")], rules, excludes=(), apply=True, clock=Told()
    )
    assert report.unresolved == []
    assert (tmp_path / "src/caller.py").read_text() == NESTED_SWEPT


PACKAGE_MOVE: dict[str, str | None] = {"src/pkg/__init__.py": None, "src/pkg/api.py": None}


@pytest.mark.parametrize(
    ("init", "moved_init", "swept"),
    [
        ("new = 1\n", "new = 1\n", 'T = "pkg.new.new"\n'),  # `new` was its attribute
        ("", "", 'T = "pkg.new"\n'),  # it bound none: only the new home (FOR-1787)
        # the move itself edited the initializer: what it bound BEFORE is what the text meant
        ("new = 1\n", "", 'T = "pkg.new.new"\n'),
        ("", "new = 1\n", 'T = "pkg.new"\n'),
    ],
)
def test_text_under_a_package_moved_under_itself_follows_what_its_initializer_bound(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], init: str, moved_init: str, swept: str
) -> None:
    """The destination is on disk here, so `kept_modules` holds `pkg.new`: the name is
    judged all the same, by the initializer the tree before the move holds. MEASURED
    2026-12-02 on an earlier cut that read the one on disk: the third row was left stale."""
    files = {"src/pkg/__init__.py": init, "src/pkg/api.py": "X = 1\n"}
    repo, _ = _repo(tmp_path, {**files, "src/caller.py": 'T = "pkg.new"\n'})
    moved = {"src/pkg/new/__init__.py": moved_init, "src/pkg/new/api.py": "X = 1\n"}
    _commit(repo, {**PACKAGE_MOVE, **moved})
    assert _nested(repo, "--apply", mapping=UNDER_ITSELF_MAP) == 0
    assert (repo / "src/caller.py").read_text() == swept
    assert _needs_a_human(capsys) == 0


@pytest.mark.parametrize(
    ("init", "code", "reports"),
    [
        ("def __getattr__(name):\n    raise AttributeError(name)\n", 3, 3),  # may bind anything
        ("core = 1\n", 3, 3),  # binds the name, over a subpackage of the same name
        ("", 0, 0),  # binds nothing: the name is the subpackage, as at ea7de7d4
    ],
)
def test_a_subpackage_that_stayed_is_never_taken_for_an_attribute(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], init: str, code: int, reports: int
) -> None:
    """`pkg/__init__.py` moves to `pkg/core/legacy/__init__.py` and `pkg/core/` stays where
    it was: `pkg.core` named that subpackage before the move and names it now. MEASURED
    2026-12-02 on an earlier cut that asked only what the initializer MAY bind: with a
    module-level `__getattr__` all three names became `pkg.core.legacy.core`, exit 0,
    while `import pkg.core` still found the subpackage."""
    files = {"src/pkg/__init__.py": init, "src/pkg/core/__init__.py": "X = 1\n"}
    text = {
        "src/caller.py": 'T = "pkg.core"\n# docs: see pkg.core.X\n',
        "src/c.yaml": "h: pkg.core.X\n",
    }
    repo, _ = _repo(tmp_path, {**files, **text})
    _commit(repo, {"src/pkg/__init__.py": None, "src/pkg/core/legacy/__init__.py": init})
    mapping = {"src/pkg/__init__.py": "src/pkg/core/legacy/__init__.py"}
    assert _nested(repo, "--apply", mapping=mapping) == code
    assert (repo / "src/caller.py").read_text() == text["src/caller.py"]
    assert (repo / "src/c.yaml").read_text() == text["src/c.yaml"]
    assert _needs_a_human(capsys) == reports


TWO_MOVES = {**MODULE_UNDER_ITSELF_MAP, "src/lib.py": "src/lib/x.py"}


@pytest.mark.parametrize("source", ['T = "pkg.new lib.x"\n', 'T = "pkg.new"\nU = "lib.x"\n'])
def test_each_move_in_a_mapping_is_judged_by_its_own_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], source: str
) -> None:
    """`pkg` moves in one commit and `lib` in a later one; the file is `pkg`'s old copy
    and changed before `lib` moved. MEASURED 2026-12-02 on an earlier cut: with both
    names in one literal the whole file was refused, and a second sweep reported the
    first one's own `pkg.new.new`, because the old copy was swept for every move at once."""
    files = {"src/pkg.py": MOVED_MODULE, "src/lib.py": "x = 1\n", "src/caller.py": "A = 1\n"}
    repo, _ = _repo(tmp_path, files)
    _commit(repo, {"src/caller.py": source})
    _commit(repo, MODULE_MOVE)
    _commit(repo, {"src/caller.py": source + "B = 1\n"})
    _commit(repo, {"src/lib.py": None, "src/lib/x.py": "x = 1\n"})
    _commit(repo, {"src/caller.py": source})
    swept = source.replace("pkg.new", "pkg.new.new")
    for _sweep_number in (1, 2):
        assert _nested(repo, "--apply", mapping=TWO_MOVES) == tool.UNRESOLVED_EXIT
        assert (repo / "src/caller.py").read_text() == swept
        err = capsys.readouterr().err
        assert err.count("needs a human") == 1
        # The copy from before `lib` moved is swept to see whether the file is that; the
        # sweep of it asks nothing further, where the two moves would ask about each
        # other until the interpreter gave up and the copy read as one that cannot be read.
        assert "holds this file otherwise than it is now" in err


def test_two_moves_do_not_ask_about_each_other_for_ever(tmp_path: Path) -> None:
    """The copy from before one move is swept to see whether the file is that copy swept,
    and that sweep meets the other move's names. MEASURED 2026-12-02 without the stop:
    each sweep of one copy swept the other's, until the interpreter's recursion limit
    ended it and the answer came out the same, hundreds of reads later."""
    source = 'T = "pkg.new"\nU = "lib.x"\n'

    class Counting:
        reads = 0

        def started(self, moved: tuple[str, str]) -> path_ref_clock.Started:
            return path_ref_clock.Started(moved[0], b"")

        def copy(self, revision: str, relative: str, former: object) -> str:
            self.reads += 1
            return source if revision == "src/pkg.py" else source + "B = 1\n"

        def holds(self, revision: str, path: str) -> bool:
            return False

    clock = Counting()
    _seed(tmp_path, {"src/caller.py": source})
    rules = tool.compile_rules(TWO_MOVES, dotted=True, root=tmp_path)
    report = tool.run(
        tmp_path, [Path("src/caller.py")], rules, excludes=(), apply=True, clock=clock
    )
    assert (tmp_path / "src/caller.py").read_text() == 'T = "pkg.new.new"\nU = "lib.x"\n'
    assert len(report.unresolved) == 1
    assert clock.reads < 20


def test_an_initializer_that_did_not_parse_before_the_move_says_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {"src/pkg/__init__.py": "def (:\n", "src/pkg/api.py": "X = 1\n"}
    repo, _ = _repo(tmp_path, {**files, "src/caller.py": 'T = "pkg.new"\n'})
    moved = {"src/pkg/new/__init__.py": "", "src/pkg/new/api.py": "X = 1\n"}
    _commit(repo, {**PACKAGE_MOVE, **moved})
    assert _nested(repo, "--apply", mapping=UNDER_ITSELF_MAP) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'T = "pkg.new"\n'
    assert _needs_a_human(capsys) == 1


def test_the_old_initializer_is_asked_even_when_the_swept_file_cannot_be_compared(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """What the package bound is a fact about the move; whether this file can be compared
    is a fact about the file. MEASURED 2026-12-02 on an earlier cut that folded the two:
    a file the tree held at two paths fell back to the initializer on disk, which the move
    had emptied, and `pkg.new` was left stale with exit 0."""
    files = {"src/pkg/__init__.py": "new = 1\n", "src/pkg/api.py": "X = 1\n"}
    repo, _ = _repo(tmp_path, {**files, "src/a.txt": "uses pkg.new\n", "src/b.txt": "old\n"})
    moved = {"src/pkg/new/__init__.py": "", "src/pkg/new/api.py": "X = 1\n"}
    _commit(repo, {**PACKAGE_MOVE, **moved, "src/a.txt": None, "src/b.txt": "uses pkg.new\n"})
    mapping = {**UNDER_ITSELF_MAP, "src/a.txt": "src/b.txt"}
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/b.txt").read_text() == "uses pkg.new\n"
    assert _needs_a_human(capsys) == 1


def test_text_is_left_unreported_when_a_moved_initializer_is_at_neither_path(
    tmp_path: Path,
) -> None:
    """A limit kept on purpose, not a guarantee: with no tree to ask, the two FOR-1787 pins
    above sweep such a directory and expect no report. The import of the same name is
    reported there (FOR-1783). A real sweep holds the initializer at one of the two paths."""
    source = 'T = "pkg.new"\n'
    report, after = _sweep(tmp_path, {"src/user.py": source}, UNDER_ITSELF_MAP)
    assert after["src/user.py"] == source
    assert report.unresolved == []
    _, imported = _sweep(tmp_path, {"src/importer.py": "from pkg import new\n"}, UNDER_ITSELF_MAP)
    assert imported["src/importer.py"] == "from pkg import new\n"


def test_a_package_above_the_destination_is_judged_the_same_way(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`pkg.py` to `pkg/sub/new.py`: `pkg.sub` was an attribute and is a package now.
    MEASURED at ea7de7d4: a line from before the move and one written after it both
    became `pkg.sub.new.sub`, exit 0."""
    mapping = {"src/pkg.py": "src/pkg/sub/new.py"}
    repo, _ = _module_repo(tmp_path, 'A = "pkg.sub"\n')
    _commit(repo, {"src/pkg.py": None, "src/pkg/sub/new.py": MOVED_MODULE})
    assert _nested(repo, "--apply", mapping=mapping) == 0
    assert (repo / "src/caller.py").read_text() == 'A = "pkg.sub.new.sub"\n'
    _commit(repo, {"src/caller.py": 'A = "pkg.sub.new.sub"\nB = "pkg.sub"\n'})
    assert _nested(repo, "--apply", mapping=mapping) == tool.UNRESOLVED_EXIT
    assert (repo / "src/caller.py").read_text() == 'A = "pkg.sub.new.sub"\nB = "pkg.sub"\n'
    assert _needs_a_human(capsys) == 2


def test_a_package_above_the_destination_is_reported_with_no_tree_to_ask(tmp_path: Path) -> None:
    source = 'A = "pkg.sub"\n'
    mapping = {"src/pkg.py": "src/pkg/sub/new.py"}
    report, after = _sweep(tmp_path, {"src/user.py": source}, mapping)
    assert after["src/user.py"] == source
    assert len(report.unresolved) == 1


OLD_WORKER = "entropic_substrate.ladder.legacy.worker"


# --- round 5: imports the tool can keep bound, strings and comments; nothing else -------
#
# RETRACTED 2026-11-28 (round 5, operator ruling 9): the rules of rounds 3 and 4 that
# rewrote an unaliased `import old.mod` when the old root was "not stranded" (no bare
# use, a peer import keeping it bound, a root that did not change) and rewrote the
# attribute chains read off it. Each rule read part of what the file binds, and two
# review rounds in a row found a case just past the part read. The tool now edits no
# expression at all and reports every one that names a moved module.

SAME_ROOT_MAP = {f"{OLD_PKG}/worker.py": "src/entropic_substrate/ladder/fresh/worker.py"}
ROOT_MAP = {"src/entropic_substrate/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/__init__.py"}


@pytest.mark.parametrize(
    ("mapping", "source"),
    [
        (WORKER_MAP, f"import {OLD_WORKER}\n"),  # the top-level package changes
        (SAME_ROOT_MAP, f"import {OLD_WORKER}\n"),  # it does not
        (ROOT_MAP, "import entropic_substrate\n"),  # the root itself moves
        (WORKER_MAP, f"import os, {OLD_WORKER}\n"),
        (  # a peer import after the use kept the root "bound" in round 4
            WORKER_MAP,
            f"import {OLD_WORKER}\npackage = entropic_substrate\n"
            "import entropic_substrate.ladder.other\n",
        ),
        (  # and so did one before it
            WORKER_MAP,
            f"import {OLD_WORKER}\nimport entropic_substrate.ladder.other\n"
            "package = entropic_substrate\n",
        ),
    ],
)
def test_an_unaliased_import_of_a_moved_module_is_reported_never_rewritten(
    tmp_path: Path, mapping: dict[str, str], source: str
) -> None:
    """It binds the top-level name, and every use of that is an expression."""
    report, after = _sweep(tmp_path, {"user.py": source}, mapping)
    assert after["user.py"] == source
    assert report.rewritten == {}
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1 `import ")


def test_an_unaliased_import_inside_a_function_is_reported_at_its_own_line(
    tmp_path: Path,
) -> None:
    source = f"def f():\n    import {OLD_WORKER}\n    return {OLD_WORKER}.go()\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source
    assert [note.split(" ")[0] for note in report.unresolved] == ["user.py:2", "user.py:3"]


def test_an_aliased_import_is_rewritten_beside_an_unaliased_one_that_is_not(
    tmp_path: Path,
) -> None:
    source = f"import {OLD_WORKER} as w, {OLD_WORKER}\npackage = entropic_substrate\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == (
        f"import entropic_kernel.worker as w, {OLD_WORKER}\npackage = entropic_substrate\n"
    )
    assert report.forms["user.py"] == {"import": 1}
    assert len(report.unresolved) == 1


PKG_MAP = {"src/pkg/a.py": "src/newpkg/a.py"}
FROM_NEW = "import pkg\nfrom newpkg import a\n"


@pytest.mark.parametrize(
    ("source", "expected", "lines"),
    [
        # found in review of the round 4 push: `newpkg` was bound by nothing
        ("import pkg\nfrom pkg import a\nprint(pkg.a)\n", FROM_NEW + "print(pkg.a)\n", [3]),
        # found in the same review: the dots may be spelled apart
        ("import pkg.a\nprint(pkg . a)\n", None, [1, 2]),
        # nothing in the file spells the name in one piece: it is still found
        ("import pkg\nprint(pkg . a)\n", None, [2]),
        ("import pkg\nprint(pkg.\\\n    a)\n", None, [2]),
        ("import pkg.a\nprint(pkg.\\\n    a)\n", None, [1, 2]),
        ("import pkg\nx = pkg.a.go()\n", None, [2]),
        ("import pkg\n\n\n@pkg.a.decorator\ndef f(): ...\n", None, [4]),
        ("import pkg\n\n\ndef f(x: pkg.a.T) -> pkg.a.T: ...\n", None, [4]),
        ('import pkg\ns = f"{pkg.a.name}"\n', None, [2]),
        ("import pkg\npkg.a.flag = True\ndel pkg.a.flag\n", None, [2, 3]),
        # a name that only looks like the package cannot be told apart: reported too
        ("def f(pkg):\n    return pkg.a\n", None, [2]),
        # a quoted annotation is an expression Python evaluates later, not text
        ('import pkg\n\n\ndef f(x: "pkg.a.T") -> "list[pkg.a.T]": ...\n', None, [4]),
        ('import pkg\nx: "pkg.a.T"\ny: É = 1; z: "pkg.a.T" = y\n', None, [2, 3]),
        ('import pkg\ntype Alias = "pkg.a.T"\n', None, [2]),
        ('import pkg\n\n\ndef f[T: "pkg.a.T"](x: T) -> T: ...\n', None, [4]),
        # two adjacent literals are one string to Python: the name is still spelled
        ('import pkg\nx: (\n    "pkg."\n    "a.T"\n)\n', None, [3]),
    ],
)
def test_an_expression_that_names_a_moved_module_is_reported_never_rewritten(
    tmp_path: Path, source: str, expected: str | None, lines: list[int]
) -> None:
    report, after = _sweep(tmp_path, {"user.py": source}, PKG_MAP)
    assert after["user.py"] == (source if expected is None else expected)
    reported = [int(note.split(":")[1].split(" ")[0]) for note in report.unresolved]
    assert reported == lines, report.unresolved
    assert all(note.startswith("user.py:") for note in report.unresolved)


def test_an_expression_under_a_kept_sibling_is_not_reported(tmp_path: Path) -> None:
    package = {"src/pkg/__init__.py": "src/newpkg/__init__.py"}
    seed = {"src/pkg/__init__.py": "", "src/pkg/stayer.py": ""}
    seed["user.py"] = "import pkg\nx = pkg.stayer.go()\ny = pkg.setup()\n"
    report, after = _sweep(tmp_path, seed, package)
    assert after["user.py"] == seed["user.py"]
    # line 1 is the unaliased import of the moved package; line 2 reads an unmoved sibling
    assert [note.split(" ")[0] for note in report.unresolved] == ["user.py:1", "user.py:3"]


def test_strings_and_comments_in_a_python_file_are_rewritten_as_text(tmp_path: Path) -> None:
    source = (
        '"""Doc: pkg.a is the worker."""\n'
        "import pkg\n"
        'T = "pkg.a.go"  # see pkg.a\n'
        "B = b'pkg.a'\n"
        'F = f"pkg.a.{name} and {pkg.a.name} tail pkg.a"\n'
        "x = pkg.a.go()  # pkg.a again\n"
        'É = "é"; U = "pkg.a"  # é pkg.a\n'
    )
    report, after = _sweep(tmp_path, {"user.py": source}, PKG_MAP)
    assert after["user.py"] == (
        '"""Doc: newpkg.a is the worker."""\n'
        "import pkg\n"
        'T = "newpkg.a.go"  # see newpkg.a\n'
        "B = b'newpkg.a'\n"
        'F = f"newpkg.a.{name} and {pkg.a.name} tail newpkg.a"\n'
        "x = pkg.a.go()  # newpkg.a again\n"
        'É = "é"; U = "newpkg.a"  # é newpkg.a\n'
    )
    assert report.forms["user.py"] == {"dotted": 9}
    assert [note.split(" ")[0] for note in report.unresolved] == ["user.py:5", "user.py:6"]


def test_a_string_beside_a_quoted_annotation_is_still_text(tmp_path: Path) -> None:
    source = 'import pkg\n\n\ndef f(x: "pkg.a.T" = "pkg.a") -> None:  # pkg.a\n    """pkg.a"""\n'
    report, after = _sweep(tmp_path, {"user.py": source}, PKG_MAP)
    assert after["user.py"] == (
        'import pkg\n\n\ndef f(x: "pkg.a.T" = "newpkg.a") -> None:  # newpkg.a\n    """newpkg.a"""\n'
    )
    assert [note.split(" ")[0] for note in report.unresolved] == ["user.py:4"]


def test_a_comment_inside_a_rewritten_import_statement_is_text_as_well(tmp_path: Path) -> None:
    source = "from pkg.a import (\n    go,  # pkg.a.go is the entry\n)\n"
    assert _rewritten(tmp_path, source, PKG_MAP) == (
        "from newpkg.a import (\n    go,  # newpkg.a.go is the entry\n)\n"
    )


def test_a_path_in_a_python_string_is_rewritten_and_one_spelled_as_code_is_not(
    tmp_path: Path,
) -> None:
    source = 'P = "tests/test_a.py"  # tests/test_a.py\nq = tests/test_a.py\n'
    (tmp_path / "user.py").write_text(source)
    tool.run(tmp_path, [Path("user.py")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert (tmp_path / "user.py").read_text() == (
        'P = "tests/unit/core/test_a.py"  # tests/unit/core/test_a.py\nq = tests/test_a.py\n'
    )


def test_a_report_only_sweep_exits_three_and_check_does_not_call_it_pending(
    tmp_path: Path,
) -> None:
    (tmp_path / "user.py").write_text("import pkg\nx = pkg.a.go()\n")
    mapping = tmp_path / "map.json"
    mapping.write_text('{"src/pkg/a.py": "src/newpkg/a.py"}')
    argv = ["--root", str(tmp_path), "--mapping-json", str(mapping), "--dotted", "user.py"]
    assert tool.main(argv) == 3
    assert tool.main(["--check", *argv]) == 3
    assert tool.main(["--apply", *argv]) == 3
    assert (tmp_path / "user.py").read_text() == "import pkg\nx = pkg.a.go()\n"


RELATIVE = "from . import worker\n"


@pytest.mark.parametrize(
    ("mapping", "source", "stale"),
    [
        ({"src/pkg/worker.py": "src/other/worker.py"}, "from . import worker\n", True),
        ({"src/pkg/worker.py": "src/other/worker.py"}, "from .worker import go\n", True),
        ({"src/pkg/client.py": "src/other/client.py"}, "from . import worker\n", True),
        ({"src/pkg/client.py": "src/other/client.py"}, "from .worker import go\n", True),
        (
            {
                "src/pkg/client.py": "src/other/client.py",
                "src/pkg/worker.py": "src/other/worker.py",
            },
            "from . import worker\n",
            False,
        ),
        (
            {
                "src/pkg/client.py": "src/other/client.py",
                "src/pkg/worker.py": "src/other/worker.py",
            },
            "from .worker import go\n",
            False,
        ),
        ({"src/pkg/unrelated.py": "src/other/unrelated.py"}, "from . import worker\n", False),
    ],
)
def test_a_relative_import_is_reported_only_when_it_stops_resolving(
    tmp_path: Path, mapping: dict[str, str], source: str, stale: bool
) -> None:
    report, after = _sweep(tmp_path, {"src/pkg/client.py": source}, mapping)
    assert after["src/pkg/client.py"] == source  # relative imports are never rewritten
    assert bool(report.unresolved) is stale
    if stale:
        assert report.unresolved[0].startswith("src/pkg/client.py:1")


BOTH_MOVED = {
    "src/pkg/client.py": "src/other/client.py",
    "src/pkg/worker.py": "src/other/worker.py",
}


@pytest.mark.parametrize(
    ("mapping", "source", "stale"),
    [
        # the importing file moved and its sibling stayed behind
        ({"src/pkg/client.py": "src/other/client.py"}, "from . import worker\n", True),
        ({"src/pkg/client.py": "src/other/client.py"}, "from .worker import go\n", True),
        # both moved together
        (BOTH_MOVED, "from . import worker\n", False),
        (BOTH_MOVED, "from .worker import go\n", False),
        # a file that has always been at this path
        ({"src/pkg/unrelated.py": "src/elsewhere/unrelated.py"}, "from . import worker\n", False),
    ],
)
def test_a_moved_file_swept_at_its_new_path_is_judged_by_where_it_came_from(
    tmp_path: Path, mapping: dict[str, str], source: str, stale: bool
) -> None:
    """The sweep runs after the move: the importing file is found at its destination."""
    report, after = _sweep(tmp_path, {"src/other/client.py": source}, mapping)
    assert after["src/other/client.py"] == source
    assert bool(report.unresolved) is stale
    if stale:
        assert report.unresolved[0].startswith("src/other/client.py:1")


def test_a_path_that_is_both_a_source_and_a_destination_is_judged_both_ways(
    tmp_path: Path,
) -> None:
    """`b.py` may be the old `a.py` or a file about to leave: report if either reading breaks."""
    chain = {"src/pkg/a.py": "src/pkg/b.py", "src/pkg/b.py": "src/other/c.py"}
    report, _ = _sweep(tmp_path, {"src/pkg/b.py": "from . import worker\n"}, chain)
    assert len(report.unresolved) == 1
    harmless = {"src/pkg/a.py": "src/pkg/b.py", "src/pkg/b.py": "src/pkg/c.py"}
    report, _ = _sweep(tmp_path, {"src/pkg/b.py": "from . import worker\n"}, harmless)
    assert report.unresolved == []


def test_an_unmoved_namespace_subpackage_is_kept_with_its_old_package(tmp_path: Path) -> None:
    mapping = {
        f"{OLD_PKG}/__init__.py": f"{NEW_PKG}/__init__.py",
        f"{OLD_PKG}/ns2/t.py": f"{NEW_PKG}/ns2/t.py",
    }
    seed = {f"{OLD_PKG}/__init__.py": "", f"{OLD_PKG}/plugins/tool.py": ""}
    seed |= {f"{OLD_PKG}/ns2/t.py": ""}
    seed["user.py"] = (
        "from entropic_substrate.ladder.legacy import plugins\n"
        "from entropic_substrate.ladder.legacy import ns2\n"
        'T = "entropic_substrate.ladder.legacy.plugins.tool.f"\n'
    )
    _, after = _sweep(tmp_path, seed, mapping)
    assert after["user.py"] == (
        "from entropic_substrate.ladder.legacy import plugins\n"
        "from entropic_kernel import ns2\n"
        'T = "entropic_substrate.ladder.legacy.plugins.tool.f"\n'
    )


@pytest.mark.parametrize(
    "leaf",
    [
        "class",
        "a-b",
        "9lives",
        "with space",
        # FOR-1789: each path component is one module name; a dot inside one is not a
        # package boundary (`worker.v2.py` is not `worker/v2.py`)
        "worker.v2",
        "v2.d/worker",
    ],
)
def test_a_new_module_name_that_cannot_be_imported_is_refused_by_name(leaf: str) -> None:
    with pytest.raises(tool.InvalidModuleNameError, match=re.escape(leaf)):
        tool.compile_rules({"src/pkg/worker.py": f"src/pkg/{leaf}.py"}, dotted=True)


def test_a_valid_new_name_and_an_unimportable_old_name_are_not_refused() -> None:
    assert tool.compile_rules({"src/pkg/worker.py": "src/pkg/worker_impl.py"}, dotted=True)
    assert tool.compile_rules({"src/pkg/a-b.py": "src/pkg/c.py"}, dotted=True)


def test_a_dotted_path_component_is_judged_per_component_on_both_sides() -> None:
    """`pkg/worker/v2.py` IS `pkg.worker.v2`; an old `worker.v1.py` names nothing an
    import could spell, so no reference follows it and it is skipped, not refused."""
    rules = tool.compile_rules({"src/pkg/worker.py": "src/pkg/worker/v2.py"}, dotted=True)
    assert rules[-1].replacements == {"pkg.worker": "pkg.worker.v2"}
    rules = tool.compile_rules({"src/pkg/worker.v1.py": "src/pkg/worker.py"}, dotted=True)
    assert all(rule.form != tool.FORM_DOTTED for rule in rules)


def test_the_cli_refuses_a_destination_file_name_holding_a_dot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The measured reproduction of FOR-1789, through the command line."""
    source = "from pkg import worker\nimport pkg.worker as w\n"
    _seed(tmp_path, {"src/pkg/__init__.py": "", "src/pkg/worker.py": "", "src/user.py": source})
    (tmp_path / "m.json").write_text('{"src/pkg/worker.py": "src/pkg/worker.v2.py"}')
    argv = ["--root", str(tmp_path), "--mapping-json", str(tmp_path / "m.json"), "--dotted"]
    assert tool.main([*argv, "--apply", "src"]) == 2
    assert "src/pkg/worker.v2.py" in capsys.readouterr().err
    assert (tmp_path / "src/user.py").read_text() == source


# --- proofs on the real tree (dry run through the Python API, nothing written) ---------

REPO_ROOT = repo_paths.REPO_ROOT
PLATFORM_ROOT = "packages/entropic-platform/src"


@functools.cache
def _tracked() -> tuple[Path, ...]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    listed = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return tuple(Path(name) for name in listed.split("\0") if name)


# The wire-family catalog names every file that writes a family, so a sweep that moves one of
# those files would find a stale path in it. It is GENERATED, never rewritten: the moving change
# regenerates it (python scripts/wire_family_catalog.py) and its drift test fails until it does.
# MEASURED 2026-12-03 (FOR-1820): with the catalog swept, the worker-command proof below counted
# 9 files, not the 8 it pins.
GENERATED_CATALOG = "scripts/wire_family_catalog.json"


def _live() -> list[Path]:
    """Tracked files that are code or config, not prose records (docs, briefs) or generated."""
    return [
        p
        for p in _tracked()
        if p.parts[0] not in ("docs", ".claude") and p.as_posix() != GENERATED_CATALOG
    ]


@functools.cache
def _live_dry_run(old: str, new: str) -> tool.Report:
    return _dry_run({old: new}, _live())


def _dry_run(mapping: dict[str, str], targets: list[Path]) -> tool.Report:
    rules = tool.compile_rules(mapping, dotted=True, source_roots=(PLATFORM_ROOT,), root=REPO_ROOT)
    return tool.run(REPO_ROOT, targets, rules, excludes=(), apply=False)


def _by_form(report: tool.Report) -> dict[str, int]:
    total: dict[str, int] = {}
    for counts in report.forms.values():
        for form, count in counts.items():
            total[form] = total.get(form, 0) + count
    return total


# Spelt in two halves so this file does not itself hold the token it counts.
WORKER_LEAF = "d_ladder_" + "worker_command"
WORKER_OLD = f"src/entropic_substrate/historical/d_ladder/{WORKER_LEAF}.py"
WORKER_NEW = f"{PLATFORM_ROOT}/entropic_platform/worker/{WORKER_LEAF}.py"


def test_p1_moving_the_worker_command_finds_every_live_reference() -> None:
    """Q35: the 14 live lines in 8 files, string sites and import sites alike."""
    assert (REPO_ROOT / WORKER_OLD).is_file()
    report = _live_dry_run(WORKER_OLD, WORKER_NEW)
    assert report.unresolved == []
    assert sorted(report.rewritten) == [
        "scripts/entrypoints.env",
        "src/entropic_substrate/ladder/run/provider/provider_launch.py",
        "tests/repo/test_observability_conformance.py",
        "tests/support/observability_conformance_config.py",
        "tests/unit/composition/entrypoints/test_cli_surface.py",
        "tests/unit/historical/d_ladder/test_d_ladder_remote.py",
        "tests/unit/historical/d_ladder/test_d_ladder_worker_command.py",
        "tests/unit/ladder/run/provider/test_provider_launch_request.py",
    ]
    assert _by_form(report) == {"dotted": 10, "import": 3, "from": 1}
    assert report.total == 14


# Also spelt in two halves, for the same reason.
MOVED_LEAF = "embedding_" + "geometry"
MOVED_OLD = f"src/entropic_substrate/ladder/analyze/{MOVED_LEAF}.py"
MOVED_NEW = f"{PLATFORM_ROOT}/entropic_platform/analysis/{MOVED_LEAF}.py"
MOVED_DOTTED = f"entropic_substrate.ladder.analyze.{MOVED_LEAF}"


def test_p2_one_module_in_all_three_import_forms_and_a_patch_target_is_found() -> None:
    report = _live_dry_run(MOVED_OLD, MOVED_NEW)
    assert report.unresolved == []
    forms = _by_form(report)
    # RE-MEASURED 2026-11-28: "from" was 6 until the D22 deletions removed one importer
    # (the test of a deleted analysis module).
    assert forms == {"import": 1, "from": 5, "from-submodule": 2, "dotted": 3}


def test_p2_applying_to_a_copy_of_the_referencing_files_leaves_no_old_name(
    tmp_path: Path,
) -> None:
    referencing = sorted(_live_dry_run(MOVED_OLD, MOVED_NEW).rewritten)
    for name in referencing:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / name, tmp_path / name)
    rules = tool.compile_rules(
        {MOVED_OLD: MOVED_NEW}, dotted=True, source_roots=(PLATFORM_ROOT,), root=REPO_ROOT
    )
    tool.run(tmp_path, [Path(name) for name in referencing], rules, excludes=(), apply=True)
    old_name = re.compile(rf"(?<![\w.]){re.escape(MOVED_DOTTED)}(?!\w)")
    for name in referencing:
        text = (tmp_path / name).read_text(encoding="utf-8")
        tree = ast.parse(text)
        assert not old_name.search(text), name
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == MOVED_DOTTED.rpartition(".")[0]:
                assert "embedding_geometry" not in [a.name for a in node.names], name
    again = tool.run(
        tmp_path, [Path(name) for name in referencing], rules, excludes=(), apply=False
    )
    assert again.total == 0


# --- a whole-package move over the real tree: three packages, two new roots -----------

KERNEL_PKG_ROOT = "packages/entropic-kernel/src"
LADDER = "src/entropic_substrate/ladder/"
PACKAGE_MOVES = {
    "run": f"{PLATFORM_ROOT}/entropic_platform/run/",
    "analyze": f"{PLATFORM_ROOT}/entropic_platform/analysis/",
    "review": f"{KERNEL_PKG_ROOT}/entropic_kernel/review/",
}


def _package_mapping() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for path in _tracked():
        name = path.as_posix()
        for old, new in PACKAGE_MOVES.items():
            if name.endswith(".py") and name.startswith(f"{LADDER}{old}/"):
                mapping[name] = new + name[len(f"{LADDER}{old}/") :]
    return mapping


def _resolved_imports(tree: ast.AST) -> set[str]:
    """Every dotted module or ``module.name`` an import statement can mean."""
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def test_a_three_package_move_rewrites_the_whole_tree_and_leaves_no_old_import(
    tmp_path: Path,
) -> None:
    mapping = _package_mapping()
    roots = (PLATFORM_ROOT, KERNEL_PKG_ROOT)
    rules = tool.compile_rules(mapping, dotted=True, source_roots=roots, root=REPO_ROOT)
    report = tool.run(REPO_ROOT, _live(), rules, excludes=(), apply=False)
    forms = _by_form(report)
    assert report.unresolved == []
    # floors measured at this tree (169 mapped files, 432 files touched); an import
    # form that stopped matching would fall to zero, the others would not mask it
    assert forms["import"] >= 50
    assert forms["from"] >= 1500
    assert forms["from-submodule"] >= 100
    assert forms["dotted"] >= 300
    touched = sorted(report.rewritten)
    for name in touched:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / name, tmp_path / name)
    copy_rules = tool.compile_rules(mapping, dotted=True, source_roots=roots)
    applied = tool.run(tmp_path, [Path(n) for n in touched], copy_rules, excludes=(), apply=True)
    assert applied.unresolved == []
    moved = set(path_ref_imports.module_map(mapping, roots))
    for name in touched:
        if name.endswith(".py"):
            tree = ast.parse((tmp_path / name).read_text(encoding="utf-8"))
            assert not moved & _resolved_imports(tree), name
    again = tool.run(tmp_path, [Path(n) for n in touched], copy_rules, excludes=(), apply=False)
    assert again.total == 0
    cli = (tmp_path / "src/entropic_substrate/composition/entrypoints/cli.py").read_text()
    assert "    from entropic_platform.analysis import charts as chart_fns\n" in cli


def test_a_five_name_submodule_import_splits_where_only_some_names_move(tmp_path: Path) -> None:
    site = "tests/unit/ladder/run/test_h_run_admission_sites.py"
    moves = {
        f"{LADDER}run/runner.py": f"{PLATFORM_ROOT}/entropic_platform/run/runner.py",
        f"{LADDER}run/h_probe_launch.py": f"{PLATFORM_ROOT}/entropic_platform/run/h_probe_launch.py",
    }
    (tmp_path / site).parent.mkdir(parents=True)
    shutil.copy(REPO_ROOT / site, tmp_path / site)
    rules = tool.compile_rules(moves, dotted=True, source_roots=(PLATFORM_ROOT,))
    tool.run(tmp_path, [Path(site)], rules, excludes=(), apply=True)
    text = (tmp_path / site).read_text(encoding="utf-8")
    assert (
        "from entropic_platform.run import h_probe_launch, runner\n"
        "from entropic_substrate.ladder.run import worker_command, worker_completion, worker_execution\n"
    ) in text
    ast.parse(text)


# --- git metadata is never swept (FOR-1834) ----------------------------------------
#
# MEASURED 2026-12-03 at ``1adcfc7b``, Python 3.12.15, git 2.56.0: after ``src/pkg.py`` moved
# to ``src/pkg/new.py`` on a branch named ``pkg``, ``--dotted --apply .`` rewrote
# ``.git/COMMIT_EDITMSG``, ``.git/config``, ``.git/logs/HEAD`` and ``.git/logs/refs/heads/pkg``,
# listed all four and left ``[branch "pkg.new"]`` in the config; the same sweep of ``src docs``
# left ``.git`` alone. A path is git metadata under either name it has, as spelled or as
# resolved: ``docs/cfg`` linked to ``../.git/config`` wrote the config as well, and so did
# the target ``.GIT/config`` on a filesystem that ignores case.

GIT_STALE = "run tests/test_a.py\n"
GIT_SWEPT = "run tests/unit/core/test_a.py\n"
# Each case: its name, the files beside the control, links as name to target, the extra
# sweep target, and the file that must stay as it was. Paths start at the folder above the
# root swept, which is ``repo``.
GIT_METADATA: list[tuple[str, dict[str, str], dict[str, str], str, str]] = [
    (
        "the top one, swept from the root",
        {"repo/.git/config": GIT_STALE},
        {},
        ".",
        "repo/.git/config",
    ),
    (
        "a nested one at depth",
        {"repo/vendor/lib/.git/logs/HEAD": GIT_STALE},
        {},
        "vendor",
        "repo/vendor/lib/.git/logs/HEAD",
    ),
    # MEASURED at ``1adcfc7b``: a real linked worktree's pointer was not rewritten, since
    # the name in it follows a slash; a pointer the rules do match was (``gitdir: pkg``).
    (
        "a file, as a linked worktree and a submodule hold",
        {"repo/sub/.git": GIT_STALE},
        {},
        "sub",
        "repo/sub/.git",
    ),
    (
        "a file inside it, named as the target",
        {"repo/.git/config": GIT_STALE},
        {},
        ".git/config",
        "repo/.git/config",
    ),
    (
        "the directory, named as the target",
        {"repo/.git/config": GIT_STALE},
        {},
        ".git",
        "repo/.git/config",
    ),
    (
        "a folder inside it, named as the target",
        {"repo/.git/logs/HEAD": GIT_STALE},
        {},
        ".git/logs",
        "repo/.git/logs/HEAD",
    ),
    (
        "a target spelled around another folder",
        {"repo/.git/config": GIT_STALE},
        {},
        "docs/../.git/config",
        "repo/.git/config",
    ),
    ("spelled in another case", {"repo/.GIT/config": GIT_STALE}, {}, ".", "repo/.GIT/config"),
    (
        "a link to a file inside it",
        {"repo/.git/config": GIT_STALE},
        {"repo/docs/cfg": "../.git/config"},
        "docs",
        "repo/.git/config",
    ),
    (
        "a link to the directory, named as the target",
        {"repo/.git/config": GIT_STALE},
        {"repo/meta": ".git"},
        "meta",
        "repo/.git/config",
    ),
    (
        "a link out of the root into another checkout's",
        {"other/.git/config": GIT_STALE},
        {"repo/docs/cfg": "../../other/.git/config"},
        "docs",
        "other/.git/config",
    ),
    (
        "a link to the directory, inside a swept folder",
        {"repo/.git/config": GIT_STALE},
        {"repo/docs/meta": "../.git"},
        "docs",
        "repo/.git/config",
    ),
    (
        "a link through one that is itself a link to a folder of another name",
        {"store/config": GIT_STALE},
        {"repo/.git": "../store", "repo/docs/cfg": "../.git/config"},
        "docs",
        "store/config",
    ),
    (
        "a link named through another folder and back",
        {"repo/.git/config": GIT_STALE, "repo/docs/sub/keep.md": "nothing here\n"},
        {"repo/docs/cfg": "../.git/config"},
        "docs/sub/../cfg",
        "repo/.git/config",
    ),
    (
        "one that is itself a link to a folder of another name",
        {"store/config": GIT_STALE},
        {"repo/.git": "../store"},
        ".git/config",
        "store/config",
    ),
]


def _git_fixture(top: Path, files: dict[str, str], links: dict[str, str]) -> Path:
    """Write the files and links under ``top``; the root swept is ``top/repo``, with a control."""
    for name, text in {"repo/docs/guide.md": GIT_STALE, **files}.items():
        path = top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    for name, target in links.items():
        (top / name).parent.mkdir(parents=True, exist_ok=True)
        (top / name).symlink_to(target)
    return top / "repo"


@pytest.mark.parametrize("apply", [True, False], ids=["apply", "dry-run"])
@pytest.mark.parametrize(
    ("files", "links", "target", "protected"),
    [case[1:] for case in GIT_METADATA],
    ids=[case[0] for case in GIT_METADATA],
)
def test_git_metadata_is_neither_listed_nor_written(
    tmp_path: Path,
    files: dict[str, str],
    links: dict[str, str],
    target: str,
    protected: str,
    apply: bool,
) -> None:
    root = _git_fixture(tmp_path, files, links)
    report = tool.run(
        root, [Path(target), Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=apply
    )
    assert report.rewritten == {"docs/guide.md": 1}  # the control: the sweep ran, and saw only it
    assert (tmp_path / protected).read_text(encoding="utf-8") == GIT_STALE
    assert (root / "docs" / "guide.md").read_text(encoding="utf-8") == (
        GIT_SWEPT if apply else GIT_STALE
    )


# A name that only holds the letters is an ordinary file; so is one reached through ``.git``
# and back out. Each case: the file, then the sweep target that reaches it.
NOT_GIT_METADATA = [
    ("docs/.gitignore-notes.md", "docs"),
    ("src/git/mod.py", "src"),
    (".gitignore", ".gitignore"),
    (".gitmodules", ".gitmodules"),
    (".gitattributes", ".gitattributes"),
    (".github/workflows/ci.yml", ".github"),
    ("docs/remote.git/readme.md", "docs"),
    ("docs/git/notes.md", "docs"),
    ("docs/a.md", ".git/../docs/a.md"),
]


@pytest.mark.parametrize(
    ("name", "target"), NOT_GIT_METADATA, ids=[name for name, _ in NOT_GIT_METADATA]
)
def test_a_name_that_only_looks_like_git_metadata_is_still_swept(
    tmp_path: Path, name: str, target: str
) -> None:
    lead = "# " if name.endswith(".py") else ""  # prose is no Python; a comment is
    root = _git_fixture(
        tmp_path, {f"repo/{name}": lead + GIT_STALE, "repo/.git/config": GIT_STALE}, {}
    )
    tool.run(root, [Path(target)], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert (root / name).read_text(encoding="utf-8") == lead + GIT_SWEPT
    assert (root / ".git" / "config").read_text(encoding="utf-8") == GIT_STALE


@pytest.mark.parametrize("through_a_link", [False, True], ids=["spelled", "through-a-link"])
def test_a_root_beneath_a_folder_named_as_git_metadata_is_still_swept(
    tmp_path: Path, through_a_link: bool
) -> None:
    """A worktree kept under ``.git/`` is a tree like any other: only what is below the root counts."""
    kept = _git_fixture(tmp_path / ".git" / "wt", {}, {})
    root = tmp_path / "link" if through_a_link else kept
    if through_a_link:
        root.symlink_to(kept, target_is_directory=True)
    report = tool.run(root, [Path(".")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == {"docs/guide.md": 1}
    assert (kept / "docs" / "guide.md").read_text(encoding="utf-8") == GIT_SWEPT


def test_a_git_directory_under_another_name_is_not_recognised(tmp_path: Path) -> None:
    """A folder only NAMED like a bare repository is no git directory to git, and is swept."""
    root = _git_fixture(tmp_path, {"repo/fixtures/remote.git/config": GIT_STALE}, {})
    report = tool.run(
        root, [Path("fixtures")], tool.compile_rules(MAPPING), excludes=(), apply=False
    )
    assert report.rewritten == {"fixtures/remote.git/config": 1}


def _branch_named_as_the_module(top: Path) -> Path:
    """The fixture of FOR-1834: ``src/pkg.py`` moved to ``src/pkg/new.py`` on a branch ``pkg``.

    The branch tracks the one it was cut from, which is how a ``[branch "pkg"]`` section
    comes to stand in ``.git/config``; the reflog names the branch as well.
    """
    top.mkdir()
    repo, _ = _repo(top, {"src/pkg.py": MOVED_MODULE, "docs/guide.md": "see src/pkg.py and pkg\n"})
    _git(repo, "checkout", "-q", "--track", "-b", "pkg", _git(repo, "branch", "--show-current"))
    _commit(repo, MODULE_MOVE)
    return repo


def _bytes_under(top: Path) -> dict[str, bytes]:
    return {p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()}


def _swept_from(repo: Path, *argv: str) -> int:
    table = repo.parent / "m.json"
    table.write_text(json.dumps(MODULE_UNDER_ITSELF_MAP))
    return tool.main(["--root", str(repo), "--mapping-json", str(table), "--dotted", *argv])


@pytest.mark.parametrize("flags", [("--apply",), ()], ids=["apply", "dry-run"])
def test_a_sweep_of_the_root_treats_git_metadata_as_a_sweep_of_the_named_trees_does(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flags: tuple[str, ...]
) -> None:
    whole = _branch_named_as_the_module(tmp_path / "whole")
    trees = _branch_named_as_the_module(tmp_path / "trees")
    before = _bytes_under(whole / ".git")
    assert b'[branch "pkg"]' in before["config"]  # the fixture names the module in its metadata
    assert b"to pkg" in before["logs/HEAD"]
    code = _swept_from(whole, *flags, ".")
    said = capsys.readouterr()
    assert _swept_from(trees, *flags, "src", "docs") == code == 0
    assert capsys.readouterr() == said
    assert ".git" not in said.out + said.err
    assert "docs/guide.md" in said.out  # the control: the root sweep did reach the trees
    assert _bytes_under(whole / ".git") == before
    assert (whole / "docs" / "guide.md").read_text() == (trees / "docs" / "guide.md").read_text()


def test_a_target_named_inside_git_metadata_is_refused_in_one_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _git_fixture(tmp_path, {"repo/.git/config": GIT_STALE}, {})
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MAPPING))
    argv = ["--root", str(root), "--mapping-json", str(table), "--apply"]
    assert tool.main([*argv, ".git/config", "docs"]) == 0  # the exit code says nothing new
    said = capsys.readouterr()
    assert said.err == "rewrite_path_refs: .git/config: git metadata is never swept\n"
    assert "rewrote    1  docs/guide.md" in said.out
    assert (root / ".git" / "config").read_text(encoding="utf-8") == GIT_STALE
    (root / "docs" / "guide.md").write_text(GIT_STALE, encoding="utf-8")
    assert tool.main([*argv, "."]) == 0
    assert capsys.readouterr().err == ""  # a walk that passes over one says nothing
    (root / "meta").symlink_to(".git", target_is_directory=True)
    assert tool.main([*argv, "meta/.."]) == 0  # the root itself, reached through the link
    assert capsys.readouterr().err == ""


# --- a root inside a git directory holds only git metadata (FOR-1837) ----------------
#
# Each case: its name, the root as a path below the checkout, how the root comes to be,
# and whether git places it inside a git directory. MEASURED 2026-12-03 at ``1adcfc7b`` and
# on the FOR-1834 fix alike: a root of ``.git`` swept ``config`` and ``logs/HEAD`` with exit
# 0 and no line, and ``--root`` is the current folder when it is not given. Git is asked,
# never imitated: a cut that read ``HEAD``, ``objects`` and ``refs`` by hand got the two
# last shapes wrong, one in each direction.
ROOTS_BY_GIT = [
    ("the checkout", ".", "", True, False),
    ("its git directory", ".git", "", True, True),
    ("its git directory, with HEAD a link as old repositories hold it", ".git", "link", True, True),
    ("a folder of its git directory", ".git/logs", "", True, True),
    ("a plain folder made inside its git directory", ".git/plain", "mkdir", True, True),
    ("a linked worktree kept inside its git directory", ".git/wt", "worktree", True, False),
    ("a plain folder that holds a file named HEAD", "docs", "head", True, False),
    (
        "a folder in its git directory that holds an empty folder named so",
        ".git/odd",
        "odd",
        True,
        True,
    ),
    ("the folder a crashed init leaves inside its git directory", ".git/y", "crashed", True, True),
    (
        "a folder that only looks like a git directory, in no repository",
        "fake/plain",
        "fake",
        False,
        False,
    ),
]


@pytest.mark.parametrize(
    ("below", "made", "repository", "inside"),
    [case[1:] for case in ROOTS_BY_GIT],
    ids=[case[0] for case in ROOTS_BY_GIT],
)
def test_a_root_inside_a_git_directory_is_git_metadata_as_git_itself_reads_it(
    tmp_path: Path, below: str, made: str, repository: bool, inside: bool
) -> None:
    repo = tmp_path / "repo"
    if repository:
        repo, _ = _repo(tmp_path, {"docs/guide.md": GIT_STALE})
    root = repo / below
    if made == "mkdir":
        root.mkdir()
    if made == "link":
        branch = _git(repo, "branch", "--show-current")
        (root / "HEAD").unlink()
        (root / "HEAD").symlink_to(f"refs/heads/{branch}")
    if made == "worktree":
        _git(repo, "worktree", "add", "-q", str(root))
    if made == "head":
        (root / "HEAD").write_text("ref: refs/heads/none\n", encoding="utf-8")
    if made == "odd":
        (root / ".git").mkdir(parents=True)
    if made == "crashed":  # an empty HEAD beside its two folders: no git directory, to git
        for folder in ("objects", "refs"):
            (root / ".git" / folder).mkdir(parents=True)
        (root / ".git" / "HEAD").write_text("", encoding="utf-8")
    if made == "fake":  # a HEAD that names no ref: git finds no repository at all
        for folder in ("objects", "refs", "plain"):
            (root.parent / folder).mkdir(parents=True)
        (root.parent / "HEAD").write_text("hello\n", encoding="utf-8")
    try:  # the oracle: git's own reading of the same folder
        said = _git(root, "rev-parse", "--is-inside-git-dir")
    except subprocess.CalledProcessError:
        said = "no repository"
    assert said == ("true" if inside else "false" if repository else "no repository")
    (root / "note.md").write_text(GIT_STALE, encoding="utf-8")
    report = tool.run(root, [Path("note.md")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == ({} if inside else {"note.md": 1})
    assert (root / "note.md").read_text(encoding="utf-8") == (GIT_STALE if inside else GIT_SWEPT)


def test_the_current_folder_inside_a_git_directory_is_refused_as_git_metadata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, _ = _repo(tmp_path, {"docs/guide.md": GIT_STALE})
    (repo / ".git" / "note.md").write_text(GIT_STALE, encoding="utf-8")
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MAPPING))
    monkeypatch.chdir(repo / ".git")
    assert tool.main(["--mapping-json", str(table), "--apply", "."]) == 0
    said = capsys.readouterr()
    assert said.err == "rewrite_path_refs: .: git metadata is never swept\n"
    assert "0 references in 0 files" in said.out
    assert (repo / ".git" / "note.md").read_text(encoding="utf-8") == GIT_STALE


def test_git_metadata_is_read_at_the_root_whatever_a_hook_exports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hook exports ``GIT_DIR``; the git directory asked about is the one at the root."""
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    repo, _ = _repo(tmp_path / "one", {"docs/guide.md": GIT_STALE})
    other, _ = _repo(tmp_path / "two", {"docs/guide.md": GIT_STALE})
    (repo / ".git" / "note.md").write_text(GIT_STALE, encoding="utf-8")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    report = tool.run(
        repo / ".git", [Path(".")], tool.compile_rules(MAPPING), excludes=(), apply=True
    )
    assert report.rewritten == {}
    assert (repo / ".git" / "note.md").read_text(encoding="utf-8") == GIT_STALE


def test_an_ordinary_sweep_starts_no_git_process_to_look_for_git_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No folder at or above an ordinary root holds a ``HEAD``, so git is never asked."""
    root = _git_fixture(tmp_path, {"repo/.git/config": GIT_STALE}, {})

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"git was started: {args}")

    monkeypatch.setattr(path_ref_clock.subprocess, "run", refuse)
    report = tool.run(root, [Path(".")], tool.compile_rules(MAPPING), excludes=(), apply=False)
    assert report.rewritten == {"docs/guide.md": 1}


# MEASURED 2026-12-03 at ``a35f3a89``, by an independent review of a cut that asked git once,
# for the root: a work tree kept inside a git directory was refused when named from it (a bare
# clone with its worktrees inside, the likeliest), a target outside such a root was refused,
# a FIFO named ``HEAD`` above an ordinary tree hung the sweep, and a refusal from git read as
# "no". Git is now asked for each FOLDER swept, where a ``HEAD`` it would read stands above.
def _bare_with_a_worktree(top: Path) -> tuple[Path, str]:
    source, _ = _repo(top, {"docs/guide.md": GIT_STALE})
    _git(top, "clone", "-q", "--bare", str(source), "proj.git")
    _git(top / "proj.git", "worktree", "add", "-q", "--detach", "main")
    return top / "proj.git", "main"


def _checkout_with_a_worktree_in_its_git_directory(top: Path) -> tuple[Path, str]:
    repo, _ = _repo(top, {"docs/guide.md": GIT_STALE})
    _git(repo, "worktree", "add", "-q", "--detach", str(repo / ".git" / "wt"))
    return repo / ".git", "wt"


@pytest.mark.parametrize(
    "layout",
    [_bare_with_a_worktree, _checkout_with_a_worktree_in_its_git_directory],
    ids=["a-bare-clone-with-its-worktree-inside", "a-worktree-in-a-checkouts-git-directory"],
)
def test_a_work_tree_kept_inside_a_git_directory_is_swept_when_named_from_it(
    tmp_path: Path, layout: Callable[[Path], tuple[Path, str]]
) -> None:
    root, tree = layout(tmp_path)
    (root / "description").write_text(GIT_STALE, encoding="utf-8")
    report = tool.run(
        root,
        [Path(tree) / "docs", Path("description")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {f"{tree}/docs/guide.md": 1}
    assert (root / "description").read_text(encoding="utf-8") == GIT_STALE


def test_a_target_outside_a_root_inside_a_git_directory_is_swept_as_git_metadata_is_not(
    tmp_path: Path,
) -> None:
    repo, _ = _repo(tmp_path, {"docs/guide.md": GIT_STALE})
    (repo / ".git" / "description").write_text(GIT_STALE, encoding="utf-8")
    report = tool.run(
        repo / ".git",
        [Path("../docs"), Path("description")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {"../docs/guide.md": 1}
    assert (repo / ".git" / "description").read_text(encoding="utf-8") == GIT_STALE


@pytest.mark.parametrize("kind", ["fifo", "folder"])
def test_a_head_git_reads_nothing_from_starts_no_git_process_for_git_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Git reads ``HEAD`` from a file or a link; opening a FIFO of that name blocks for ever."""
    root = _git_fixture(tmp_path / "top", {}, {})
    if kind == "fifo":
        os.mkfifo(tmp_path / "top" / "HEAD")
    else:
        (tmp_path / "top" / "HEAD").mkdir()

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"git was started: {args}")

    monkeypatch.setattr(path_ref_clock.subprocess, "run", refuse)
    report = tool.run(root, [Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=False)
    assert report.rewritten == {"docs/guide.md": 1}


REFUSALS = [
    ("another owner's repository", False, {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"}),
    (
        "a bare repository where only named ones are allowed",
        True,
        {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.bareRepository",
            "GIT_CONFIG_VALUE_0": "explicit",
        },
    ),
    ("a trace printed over the answer", False, {"GIT_TRACE": "/dev/stdout"}),
    ("no git to ask", False, {"PATH": "/nonexistent"}),
]


@pytest.mark.parametrize(
    ("bare", "exported"), [case[1:] for case in REFUSALS], ids=[case[0] for case in REFUSALS]
)
def test_no_answer_from_git_about_a_git_directory_is_read_as_git_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bare: bool, exported: dict[str, str]
) -> None:
    """A refusal is not a "no": where a ``HEAD`` stands and git will not say, nothing is swept."""
    if bare:
        _git(tmp_path, "init", "-q", "--bare", "bare.git")
        root = tmp_path / "bare.git"
    else:
        repo, _ = _repo(tmp_path, {"docs/guide.md": GIT_STALE})
        root = repo / ".git"
    (root / "note.md").write_text(GIT_STALE, encoding="utf-8")
    for name, value in exported.items():
        monkeypatch.setenv(name, value)
    report = tool.run(root, [Path("note.md")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == {}
    assert (root / "note.md").read_text(encoding="utf-8") == GIT_STALE


def test_a_real_git_directory_kept_in_the_tree_under_another_name_is_git_metadata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _git_fixture(tmp_path, {"repo/fixtures/notes.md": GIT_STALE}, {})
    _git(root / "fixtures", "init", "-q", "--bare", "remote.git")
    kept = root / "fixtures" / "remote.git" / "description"
    kept.write_text(GIT_STALE, encoding="utf-8")
    (root / "docs" / "cfg").symlink_to("../fixtures/remote.git/description")
    (root / "meta").symlink_to("fixtures/remote.git", target_is_directory=True)
    report = tool.run(
        root,
        [Path("fixtures"), Path("docs"), Path("meta")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {"docs/guide.md": 1, "fixtures/notes.md": 1}
    assert kept.read_text(encoding="utf-8") == GIT_STALE
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MAPPING))
    assert tool.main(["--root", str(root), "--mapping-json", str(table), "meta", "docs/cfg"]) == 0
    assert capsys.readouterr().err == (
        "rewrite_path_refs: meta: git metadata is never swept\n"
        "rewrite_path_refs: docs/cfg: git metadata is never swept\n"
    )


# Each case: where a regular file named ``HEAD`` stands, and where the FIFO of that name does.
# Git opens every ``HEAD`` and ``.git/HEAD`` it passes on its way up, so either order blocks it.
BLOCKING_HEADS = [
    ("a fifo nearer than a file of that name", "top/HEAD", "top/repo/docs/HEAD"),
    ("a fifo above a file of that name", "top/repo/HEAD", "top/HEAD"),
    ("a fifo in a folder named as git metadata on the way up", "top/repo/HEAD", "top/.git/HEAD"),
]


@pytest.mark.parametrize(
    ("file", "fifo"),
    [case[1:] for case in BLOCKING_HEADS],
    ids=[case[0] for case in BLOCKING_HEADS],
)
def test_git_is_not_started_where_a_head_on_its_way_up_would_block_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, file: str, fifo: str
) -> None:
    """MEASURED 2026-12-03 at ``d0bbb416``, Codex on pull request 483: with a file named
    ``HEAD`` above and a FIFO of that name in the folder swept, the sweep hung, since git
    was started and opened the FIFO. No answer can be had, so it is read as metadata."""
    root = _git_fixture(tmp_path / "top", {}, {})
    (tmp_path / file).write_text("stray\n", encoding="utf-8")
    (tmp_path / fifo).parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(tmp_path / fifo)

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"git was started: {args}")

    monkeypatch.setattr(path_ref_clock.subprocess, "run", refuse)
    report = tool.run(root, [Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == {}
    assert (root / "docs" / "guide.md").read_text(encoding="utf-8") == GIT_STALE


def test_a_folder_reached_through_a_link_is_put_to_git_where_it_really_is(tmp_path: Path) -> None:
    """MEASURED 2026-12-03 at ``c2511068``, CodeRabbit on pull request 483: the search for a
    ``HEAD`` climbed the folder's spelled ancestors, so a link into the depths of a bare
    repository (``docs/meta`` to ``../fixtures/remote.git/info``) met none, git was never
    asked, and a file under it was rewritten. Git finds the repository from where the
    folder really is."""
    root = _git_fixture(tmp_path, {}, {})
    (root / "fixtures").mkdir()
    _git(root / "fixtures", "init", "-q", "--bare", "remote.git")
    kept = root / "fixtures" / "remote.git" / "info" / "note.md"
    kept.write_text(GIT_STALE, encoding="utf-8")
    (root / "docs" / "meta").symlink_to("../fixtures/remote.git/info", target_is_directory=True)
    report = tool.run(
        root,
        [Path("docs/meta"), Path("docs/meta/note.md"), Path("docs")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {"docs/guide.md": 1}
    assert kept.read_text(encoding="utf-8") == GIT_STALE


def test_a_refusal_that_only_quotes_the_words_of_no_repository_is_still_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MEASURED 2026-12-03 at ``c2511068``, CodeRabbit on pull request 483: the words were
    looked for anywhere in what git said, and a refusal quotes the path it refuses."""
    _git(tmp_path, "init", "-q", "--bare", "not a git repository")
    root = tmp_path / "not a git repository"
    (root / "note.md").write_text(GIT_STALE, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "safe.bareRepository")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "explicit")
    report = tool.run(root, [Path("note.md")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == {}
    assert (root / "note.md").read_text(encoding="utf-8") == GIT_STALE


def test_a_ceiling_a_hook_exports_hides_no_git_directory_from_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MEASURED 2026-12-04 at ``f5df6898``, Codex on pull request 483 (FOR-1854): with
    ``GIT_CEILING_DIRECTORIES`` naming a bare repository kept in the tree, git asked in a
    folder of it could not climb to it, said "no repository", and a file there was
    rewritten. A ceiling says where git may look, as ``GIT_DIR`` does."""
    root = _git_fixture(tmp_path, {}, {})
    (root / "fixtures").mkdir()
    _git(root / "fixtures", "init", "-q", "--bare", "remote.git")
    kept = root / "fixtures" / "remote.git" / "info" / "note.md"
    kept.parent.mkdir(exist_ok=True)
    kept.write_text(GIT_STALE, encoding="utf-8")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(root / "fixtures" / "remote.git"))
    report = tool.run(
        root,
        [Path("fixtures/remote.git/info"), Path("fixtures"), Path("docs")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {"docs/guide.md": 1}
    assert kept.read_text(encoding="utf-8") == GIT_STALE


@pytest.mark.parametrize(
    "exported", [{}, {"GIT_TRACE2": "1"}], ids=["as git prints it", "with a trace of the refusal"]
)
def test_a_refusal_whose_quoted_path_breaks_the_line_before_those_words_is_still_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exported: dict[str, str]
) -> None:
    """MEASURED 2026-12-04 at ``f5df6898``, CodeRabbit on pull request 483 (FOR-1855): a
    refusal quotes the path it refuses and a path may hold a line break, so a LINE of the
    refusal began with the words of "no repository" and the file was rewritten. Nor is the
    first line that begins ``fatal:`` git's own: MEASURED the same day, git 2.56.0, a trace
    of the refusal quotes the path above it. Git says "no repository" first or not at all."""
    name = "remote\nfatal: not a git repository"
    _git(tmp_path, "init", "-q", "--bare", name)
    root = tmp_path / name
    (root / "note.md").write_text(GIT_STALE, encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "safe.bareRepository")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "explicit")
    for variable, value in exported.items():
        monkeypatch.setenv(variable, value)
    report = tool.run(root, [Path("note.md")], tool.compile_rules(MAPPING), excludes=(), apply=True)
    assert report.rewritten == {}
    assert (root / "note.md").read_text(encoding="utf-8") == GIT_STALE


def test_a_no_from_git_behind_a_trace_is_left_unread_so_nothing_is_swept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other side of reading only the first line git prints, MEASURED 2026-12-04: with
    a trace on stderr ahead of it, "no repository" is not that line, and an ordinary tree
    below a stray file named ``HEAD`` is left alone, on the safe side, where without the
    trace it is swept."""
    root = _git_fixture(tmp_path / "top", {"HEAD": "stray\n"}, {})
    rules = tool.compile_rules(MAPPING)
    with monkeypatch.context() as traced:
        traced.setenv("GIT_TRACE", "1")
        assert tool.run(root, [Path("docs")], rules, excludes=(), apply=True).rewritten == {}
    report = tool.run(root, [Path("docs")], rules, excludes=(), apply=True)
    assert report.rewritten == {"docs/guide.md": 1}


def test_a_fifo_git_never_opens_from_a_linked_worktree_keeps_no_tree_from_the_sweep(
    tmp_path: Path,
) -> None:
    """MEASURED 2026-12-04 at ``f5df6898``, CodeRabbit on pull request 483 (FOR-1857): the
    search for a ``HEAD`` that would block git climbed to the top, past the ``.git`` FILE
    of a linked worktree, where git stops. A FIFO named ``HEAD`` above a bare clone then
    had that clone's worktree read as metadata, which ``d0bbb416`` swept. Nor does git open
    a ``HEAD`` beside that file (measured the same day, git 2.56.0)."""
    (tmp_path / "top").mkdir()
    root, tree = _bare_with_a_worktree(tmp_path / "top")
    os.mkfifo(tmp_path / "top" / "HEAD")
    os.mkfifo(root / tree / "HEAD")
    report = tool.run(
        tmp_path / "top",
        [Path("proj.git") / tree / "docs"],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {f"proj.git/{tree}/docs/guide.md": 1}


# Each case: what the ``.git`` file of the root swept says, with ``{store}`` for the folder
# whose ``HEAD`` is a FIFO, and whether git can be asked. A file named ``HEAD`` stands above
# the root, so git would be asked about every folder in it. Each is tried with the file in
# place and with a link to it there, which git follows, taking the path from the root.
GIT_FILES_BY_A_FIFO = [
    ("a pointer at the folder", "gitdir: ../store\n", False),
    ("a pointer by its full path", "gitdir: {store}\n", False),
    ("a pointer with the line ending of another system", "gitdir: ../store\r\n", False),
    ("a pointer with no line ending", "gitdir: ../store", False),
    ("a file that is no pointer, which git refuses unfollowed", "gitdir= ../store\n", True),
    ("a pointer at a folder that holds no HEAD", "gitdir: ../other\n", True),
]


@pytest.mark.parametrize("linked", [False, True], ids=["in place", "behind a link"])
@pytest.mark.parametrize(
    ("says", "asked"),
    [case[1:] for case in GIT_FILES_BY_A_FIFO],
    ids=[case[0] for case in GIT_FILES_BY_A_FIFO],
)
def test_git_is_not_started_where_a_git_file_points_at_a_head_that_would_block_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, says: str, asked: bool, linked: bool
) -> None:
    """MEASURED 2026-12-04 at ``f5df6898``, CodeRabbit on pull request 483 (FOR-1856): with
    ``.git`` a file that names a folder whose ``HEAD`` is a FIFO, git was started, followed
    the pointer and opened the FIFO, and the sweep hung. Where git can be asked it refuses
    the folder, so nothing is swept either way."""
    root = _git_fixture(tmp_path / "top", {"HEAD": "stray\n"}, {})
    for folder in ("store", "other"):
        (tmp_path / "top" / folder).mkdir()
    os.mkfifo(tmp_path / "top" / "store" / "HEAD")
    pointer = root / ".git"
    if linked:
        pointer = tmp_path / "top" / "kept" / "deeper" / "pointer"
        pointer.parent.mkdir(parents=True)
        (root / ".git").symlink_to(pointer)
    pointer.write_text(says.format(store=tmp_path / "top" / "store"), encoding="utf-8")

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"git was started: {args}")

    def sweep() -> dict[str, int]:
        rules = tool.compile_rules(MAPPING)
        return tool.run(root, [Path("docs")], rules, excludes=(), apply=True).rewritten

    with monkeypatch.context() as patched:
        patched.setattr(path_ref_clock.subprocess, "run", refuse)
        if asked:
            with pytest.raises(AssertionError, match="git was started"):
                sweep()
        else:
            assert sweep() == {}
    if asked:
        assert sweep() == {}
    assert (root / "docs" / "guide.md").read_text(encoding="utf-8") == GIT_STALE


def test_a_root_past_the_kernels_link_limit_is_no_error_for_git_metadata(tmp_path: Path) -> None:
    """MEASURED 2026-12-03 on a cut that resolved it: RecursionError, where ``1adcfc7b`` found no file."""
    _git_fixture(tmp_path, {}, {"l0": "repo"})
    for index in range(1, 1100):
        (tmp_path / f"l{index}").symlink_to(f"l{index - 1}")
    report = tool.run(
        tmp_path / "l1099", [Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=True
    )
    assert report.rewritten == {}


def test_a_relative_root_keeps_git_metadata_out_of_the_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _git_fixture(tmp_path, {"repo/.git/config": GIT_STALE}, {})
    monkeypatch.chdir(root)
    report = tool.run(
        Path("."),
        [Path("."), Path(".git/config")],
        tool.compile_rules(MAPPING),
        excludes=(),
        apply=True,
    )
    assert report.rewritten == {"docs/guide.md": 1}
    assert (root / ".git" / "config").read_text(encoding="utf-8") == GIT_STALE


def test_a_named_link_chain_past_the_kernels_limit_is_no_error_for_git_metadata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """MEASURED 2026-12-03 on the first cut: 994 links in a row raised RecursionError in ``main``."""
    root = _git_fixture(tmp_path, {}, {"repo/chain/l0": "../docs/guide.md"})
    for index in range(1, 1100):
        (root / "chain" / f"l{index}").symlink_to(f"l{index - 1}")
    table = tmp_path / "m.json"
    table.write_text(json.dumps(MAPPING))
    argv = ["--root", str(root), "--mapping-json", str(table), "--apply"]
    assert tool.main([*argv, "docs", "chain/l1099"]) == 0
    assert capsys.readouterr().err == ""
    assert (root / "docs" / "guide.md").read_text(encoding="utf-8") == GIT_SWEPT


def test_a_root_beneath_git_metadata_is_swept_under_another_spelling_of_itself(
    tmp_path: Path,
) -> None:
    """Where the filesystem ignores letter case, ``.git/WT`` is the root ``.git/wt`` again.

    MEASURED 2026-12-03 on the first cut, on a volume that ignores case: a link spelled
    through ``.git/WT`` was dropped from the sweep and the target ``../WT/docs`` was refused
    as git metadata, where ``1adcfc7b`` swept both. Where case matters the other spelling
    names nothing, and the pin holds only that the tree itself is swept.
    """
    kept = tmp_path / ".git" / "wt"
    root = _git_fixture(kept, {"repo/docs/b.md": GIT_STALE}, {})
    other = tmp_path / ".git" / "WT" / "repo"
    aliased = other.exists()
    (root / "docs" / "a.md").symlink_to(other / "docs" / "b.md")
    rules = tool.compile_rules(MAPPING)
    seen = tool.run(root, [Path("docs")], rules, excludes=(), apply=False)
    assert set(seen.rewritten) == {"docs/b.md", "docs/guide.md"} | (
        {"docs/a.md"} if aliased else set()
    )
    around = tool.run(root, [Path("../../WT/repo/docs")], rules, excludes=(), apply=False)
    assert len(around.rewritten) == (3 if aliased else 0)


def test_the_walk_resolves_a_folder_once_and_not_every_file_for_git_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MEASURED 2026-12-03 on the first cut: resolving each of 20,000 files took 3.0 s, 0.2 s before."""
    files = {
        f"repo/docs/d{folder}/f{index}.md": GIT_STALE for folder in range(3) for index in range(30)
    }
    root = _git_fixture(tmp_path, files, {})
    resolved: list[str] = []
    read = os.readlink

    def counted(path: str | os.PathLike[str]) -> str:
        resolved.append(os.fspath(path))
        return read(path)

    monkeypatch.setattr(os, "readlink", counted)
    report = tool.run(root, [Path("docs")], tool.compile_rules(MAPPING), excludes=(), apply=False)
    monkeypatch.undo()
    assert len(report.rewritten) == 91
    below = [each for each in resolved if each.startswith(str(root) + os.sep)]
    assert len(below) == 1 + 3 * 2  # `docs` once for itself, then with each of its three folders


def test_a_loop_of_links_ends_the_reading_of_names_for_git_metadata(tmp_path: Path) -> None:
    """The kernel gives up on a loop; so does the walk, at the kernel's own limit."""
    (tmp_path / "a").symlink_to("b")
    (tmp_path / "b").symlink_to("a")
    assert len(list(tool._names_through_links(str(tmp_path / "a")))) == 40
