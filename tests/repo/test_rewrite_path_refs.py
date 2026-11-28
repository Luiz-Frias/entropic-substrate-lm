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
import os
import re
import shutil
import subprocess
from pathlib import Path

import path_ref_imports
import pytest
import rewrite_path_refs as tool

import repo_paths

pytestmark = pytest.mark.unit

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


def test_form_a_import_is_rewritten_with_and_without_alias(tmp_path: Path) -> None:
    report, after = _sweep(
        tmp_path,
        {
            "user.py": (
                f"import {OLD_RUNNER} as r  # noqa: F401\n"
                f"import os, {OLD_RUNNER} as r2\n"
                f"import {OLD_RUNNER}\n"
                f"{OLD_RUNNER}.go()\n"
                "import entropic_substrate\n"
            )
        },
        RUNNER_MAP,
    )
    assert after["user.py"] == (
        f"import {NEW_RUNNER} as r  # noqa: F401\n"
        f"import os, {NEW_RUNNER} as r2\n"
        f"import {NEW_RUNNER}\n"
        f"{NEW_RUNNER}.go()\n"
        "import entropic_substrate\n"
    )
    assert report.forms["user.py"] == {"import": 3, "dotted": 1}


def test_bare_package_root_import_follows_only_when_the_root_itself_is_mapped(
    tmp_path: Path,
) -> None:
    root_map = {"src/entropic_substrate/__init__.py": f"{KERNEL_ROOT}/entropic_kernel/__init__.py"}
    assert _rewritten(tmp_path, "import entropic_substrate\n", root_map) == (
        "import entropic_kernel\n"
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


def test_an_unparseable_python_file_is_reported_and_still_token_rewritten(
    tmp_path: Path,
) -> None:
    report, after = _sweep(tmp_path, {"bad.py": f"def (:\n# {OLD_RUNNER}\n"}, RUNNER_MAP)
    assert after["bad.py"] == f"def (:\n# {NEW_RUNNER}\n"
    assert report.unresolved == ["bad.py: does not parse, import statements not examined"]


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
    source = 'P = "src/entropic_substrate/ladder/x.py"\nimport entropic_substrate\n'
    assert _rewritten(tmp_path, source, root_map) == (
        'P = "src/entropic_substrate/ladder/x.py"\nimport entropic_kernel\n'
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
]
EXPORT_IS_THE_SUBMODULE = [
    "",
    "from . import worker\n",
    "from entropic_substrate.ladder.legacy import worker\n",
    "import entropic_substrate.ladder.legacy.worker as worker\n",
    "def broken(:\n",  # an initializer that cannot be read is not ambiguous by itself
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


OLD_WORKER = "entropic_substrate.ladder.legacy.worker"


def test_an_unaliased_import_that_changes_its_root_binding_is_not_rewritten_if_the_root_is_used(
    tmp_path: Path,
) -> None:
    source = f"import {OLD_WORKER}\npackage = entropic_substrate\n{OLD_WORKER}.go()\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source  # the body chain is not rewritten either
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")
    assert "line 2" in report.unresolved[0]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (  # aliased: the alias keeps the binding
            f"import {OLD_WORKER} as w\npackage = entropic_substrate\n",
            "import entropic_kernel.worker as w\npackage = entropic_substrate\n",
        ),
        (  # nothing but covered chains is left behind
            f"import {OLD_WORKER}\n{OLD_WORKER}.go()\n",
            "import entropic_kernel.worker\nentropic_kernel.worker.go()\n",
        ),
        (  # another import still binds the old root
            f"import {OLD_WORKER}\nimport entropic_substrate.ladder.other\npackage = entropic_substrate\n",
            "import entropic_kernel.worker\nimport entropic_substrate.ladder.other\npackage = entropic_substrate\n",
        ),
    ],
)
def test_an_import_that_cannot_strand_a_root_reference_is_still_rewritten(
    tmp_path: Path, source: str, expected: str
) -> None:
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == expected
    assert report.unresolved == []


PEER_IMPORT_ELSEWHERE = [
    "def unrelated():\n    import entropic_substrate.ladder.other\n",
    "class Holder:\n    import entropic_substrate.ladder.other\n",
    "if FLAG:\n    import entropic_substrate.ladder.other\n",
    "try:\n    import entropic_substrate.ladder.other\nexcept ImportError:\n    pass\n",
]


@pytest.mark.parametrize("peer", PEER_IMPORT_ELSEWHERE)
def test_a_peer_import_that_is_not_a_module_level_statement_does_not_keep_the_root(
    tmp_path: Path, peer: str
) -> None:
    """Only an unconditional import at module level is known to bind the root there."""
    source = f"import {OLD_WORKER}\n{peer}package = entropic_substrate\n"
    report, after = _sweep(tmp_path, {"user.py": source}, WORKER_MAP)
    assert after["user.py"] == source
    assert len(report.unresolved) == 1
    assert report.unresolved[0].startswith("user.py:1")


def test_an_unaliased_import_that_keeps_its_root_binding_is_rewritten(tmp_path: Path) -> None:
    within = {f"{OLD_PKG}/worker.py": "src/entropic_substrate/ladder/fresh/worker.py"}
    source = f"import {OLD_WORKER}\npackage = entropic_substrate\n"
    report, after = _sweep(tmp_path, {"user.py": source}, within)
    assert (
        after["user.py"]
        == "import entropic_substrate.ladder.fresh.worker\npackage = entropic_substrate\n"
    )
    assert report.unresolved == []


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


@pytest.mark.parametrize("leaf", ["class", "a-b", "9lives", "with space"])
def test_a_new_module_name_that_cannot_be_imported_is_refused_by_name(leaf: str) -> None:
    with pytest.raises(tool.InvalidModuleNameError, match=re.escape(leaf)):
        tool.compile_rules({"src/pkg/worker.py": f"src/pkg/{leaf}.py"}, dotted=True)


def test_a_valid_new_name_and_an_unimportable_old_name_are_not_refused() -> None:
    assert tool.compile_rules({"src/pkg/worker.py": "src/pkg/worker_impl.py"}, dotted=True)
    assert tool.compile_rules({"src/pkg/a-b.py": "src/pkg/c.py"}, dotted=True)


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
    assert forms == {"import": 1, "from": 6, "from-submodule": 2, "dotted": 3}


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
