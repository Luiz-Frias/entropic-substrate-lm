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
from pathlib import Path

import path_ref_checks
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


def _live() -> list[Path]:
    """Tracked files that are code or config, not prose records (docs, briefs)."""
    return [p for p in _tracked() if p.parts[0] not in ("docs", ".claude")]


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
