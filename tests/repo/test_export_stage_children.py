"""A child an export stage starts finds owned code in the export and nowhere else (FOR-1898).

An export stage used to run the checkout's interpreter. Its environment holds editable path
entries that name the checkout, so a module ABSENT from the exported commit loaded from the
checkout in any child a test started, and the stage vouched for code the commit does not hold.
``scripts/suite_stages.py`` now runs an export stage under an interpreter of its own whose only
owned source roots are the export's (the block above ``build_stage_interpreter`` states how and
what it leaves uncovered).

These tests drive the REAL stage runner, with no injected ``run``, on a scratch repository whose
commit holds one owned module (the control) and lacks the others the running environment
provides. A planted test inside that stage starts children with ``sys.executable`` and reports
what each one resolved to. The same planted test, run through the live path
(``run_stage(cwd=repo)``, no export, no mechanism), is the hazard control: it shows the absent
modules DO resolve from outside the export when nothing isolates the child, so a green arm cannot
mean "the hazard never reached the child".

Every root here comes from the member table, never a spelling of its own.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess  # nosec B404 -- fixed git argv in a temporary repository
import sys
import sysconfig
import tempfile
import textwrap
from dataclasses import dataclass
from pathlib import Path

import member_table
import pytest
import suite_stages as stages

import repo_paths

CONTROL = "planted_control"
COMMIT_STAGE_DIR = "commit_stage"
PUSH_STAGE_DIR = "push_stage"
REPORT_DIR_VARIABLE = "PLANTED_REPORT_DIR"

# What the runner's comment must name as not covered, one phrase each. The test reads the
# comment, so a case cannot be dropped from it while this list still names it.
NOT_COVERED = (
    "a tool started by name from ``PATH``",
    "a console script started by path",
    "``export_table``'s read",
    "``sys._base_executable``",
)

# One child. Every placeholder is a name the member table gives; the answer is one JSON line.
CHILD_SOURCE = textwrap.dedent(
    """
    import json, os, subprocess, sys

    answer = {{"executable": sys.executable, "prefix": sys.prefix}}
    try:
        import {absent_root}
        answer["absent_root"] = {{"error": None, "file": {absent_root}.__file__}}
    except ImportError as error:
        answer["absent_root"] = {{"error": type(error).__name__, "name": error.name}}
    try:
        import {namespace}.{absent_sub}
        answer["absent_sub"] = {{"error": None, "file": {namespace}.{absent_sub}.__file__}}
    except ImportError as error:
        answer["absent_sub"] = {{"error": type(error).__name__, "name": error.name}}
    try:
        import {namespace}.{control} as control
        answer["control_file"] = control.__file__
    except ImportError as error:
        answer["control_file"] = None
        answer["control_error"] = repr(error)
    try:
        import pytest
        answer["pytest"] = {{"error": None, "file": pytest.__file__}}
    except ImportError as error:
        answer["pytest"] = {{"error": type(error).__name__, "name": error.name}}
    try:
        import numpy
        answer["numpy"] = {{"error": None, "file": numpy.__file__}}
    except ImportError as error:
        answer["numpy"] = {{"error": type(error).__name__, "name": error.name}}
    if os.environ.get("PLANTED_DEPTH") == "1":
        done = subprocess.run(
            [sys.executable, "-c", os.environ["PLANTED_CHILD_SOURCE"]],
            env={{**os.environ, "PLANTED_DEPTH": "0"}},
            capture_output=True,
            text=True,
        )
        answer["grandchild"] = (
            json.loads(done.stdout) if done.returncode == 0 else {{"failed": done.stderr[-400:]}}
        )
    print(json.dumps(answer))
    """
)

# The test planted in the scratch export. It never asserts: it REPORTS, so the stage verdict
# says the planted test ran, and the outer test judges what the children saw.
PLANTED_TEST = textwrap.dedent(
    """
    import json
    import os
    import subprocess
    import sys
    import sysconfig
    from pathlib import Path

    CHILD_SOURCE = {child_source!r}
    ABSENT_ROOT = {absent_root!r}


    def _ask(flags, extra_env, depth):
        env = {{**os.environ, **extra_env, "PLANTED_DEPTH": str(depth),
               "PLANTED_CHILD_SOURCE": CHILD_SOURCE}}
        done = subprocess.run(
            [sys.executable, *flags, "-c", CHILD_SOURCE], env=env, capture_output=True, text=True
        )
        return {{
            "returncode": done.returncode,
            "answer": json.loads(done.stdout) if done.returncode == 0 else None,
            "stderr": done.stderr[-600:],
        }}


    def test_the_children_report() -> None:
        owned_plus_installed = os.pathsep.join(
            [os.environ["PYTHONPATH"], sysconfig.get_paths()["purelib"], sysconfig.get_paths()["platlib"]]
        )
        plain = subprocess.run(
            [sys.executable, "-c", "import " + ABSENT_ROOT], capture_output=True, text=True
        )
        report = {{
            "cwd": os.getcwd(),
            "stage_executable": sys.executable,
            "stage_prefix": sys.prefix,
            "path": os.environ.get("PATH"),
            "virtual_env": os.environ.get("VIRTUAL_ENV"),
            "pythonpath": os.environ.get("PYTHONPATH"),
            "plain": {{"returncode": plain.returncode, "stderr": plain.stderr[-600:]}},
            "child": _ask([], {{}}, 1),
            "ignore_environment": _ask(["-E"], {{}}, 1),
            "isolated": _ask(["-I"], {{}}, 1),
            "no_site_inherited_path": _ask(["-S"], {{}}, 0),
            "no_site_installed_path": _ask(["-S"], {{"PYTHONPATH": owned_plus_installed}}, 0),
            "own_path_replaced": _ask([], {{"PYTHONPATH": "/nonexistent-planted-path"}}, 1),
        }}
        target = Path(os.environ["{report_dir_variable}"]) / (Path(__file__).stem + ".json")
        target.write_text(json.dumps(report), encoding="utf-8")
    """
)


@dataclass(frozen=True)
class Layout:
    """The names a scratch export is built from, all read from the member table."""

    residue: member_table.Member
    other: member_table.Member
    namespace: str
    absent_root: str
    absent_sub: str

    @property
    def tests_root(self) -> Path:
        return Path(self.residue.tests_root)

    @property
    def source_root(self) -> Path:
        return Path(self.residue.source_root)


def _layout() -> Layout:
    residue = member_table.MEMBERS[0]
    namespace = residue.import_roots[0]
    other = next(member for member in member_table.MEMBERS if member.import_roots[0] != namespace)
    package = repo_paths.REPO_ROOT / residue.source_root / namespace
    subs = sorted(
        entry.name
        for entry in package.iterdir()
        if entry.is_dir() and (entry / "__init__.py").is_file() and entry.name != CONTROL
    )
    assert subs, "the residue's namespace holds no package, so no absent module can be named"
    return Layout(residue, other, namespace, other.import_roots[0], subs[0])


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _table_script(layout: Layout) -> str:
    document = {
        "schema": stages.TABLE_SCHEMA,
        "source_roots": [layout.residue.source_root],
        "stages": {
            "post-commit": {
                "paths": [(layout.tests_root / COMMIT_STAGE_DIR).as_posix()],
                "marker": None,
            },
            "pre-push": {
                "paths": [(layout.tests_root / PUSH_STAGE_DIR).as_posix()],
                "marker": None,
            },
        },
    }
    return (
        "import argparse, json\n"
        "parser = argparse.ArgumentParser()\n"
        "parser.add_argument('command', choices=['table', 'run'])\n"
        "parser.parse_args()\n"
        f"print(json.dumps({document!r}))\n"
    )


def _scratch_repo(root: Path, layout: Layout) -> tuple[Path, str, str]:
    """A repository whose first commit is the one under test and whose second moves HEAD past it."""
    repo = root / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "suite_stages.py").write_text(_table_script(layout), encoding="utf-8")
    package = repo / layout.source_root / layout.namespace
    package.mkdir(parents=True)
    (package / f"{CONTROL}.py").write_text("VALUE = 1\n", encoding="utf-8")
    child = CHILD_SOURCE.format(
        absent_root=layout.absent_root,
        namespace=layout.namespace,
        absent_sub=layout.absent_sub,
        control=CONTROL,
    )
    planted = PLANTED_TEST.format(
        child_source=child,
        absent_root=layout.absent_root,
        report_dir_variable=REPORT_DIR_VARIABLE,
    )
    for folder in (COMMIT_STAGE_DIR, PUSH_STAGE_DIR):
        directory = repo / layout.tests_root / folder
        directory.mkdir(parents=True)
        (directory / f"test_{folder}_children.py").write_text(planted, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "the commit under test")
    below = _git(repo, "rev-parse", "HEAD")
    (repo / "later.txt").write_text("a later commit moves HEAD past the one under test\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a later commit")
    return repo, below, _git(repo, "rev-parse", "HEAD")


def _stage_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, reports: Path) -> Path:
    """A private temporary directory, no PYTEST_* of the outer session, one worker, a report dir."""
    private = tmp_path / "private-tmp"
    private.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(private))
    for key in [key for key in os.environ if key.startswith("PYTEST_")]:
        monkeypatch.delenv(key)
    monkeypatch.setenv("PYTEST_XDIST_AUTO_NUM_WORKERS", "1")
    monkeypatch.setenv(REPORT_DIR_VARIABLE, str(reports))
    return private


def _read(reports: Path, folder: str) -> dict[str, object]:
    return json.loads((reports / f"test_{folder}_children.json").read_text(encoding="utf-8"))


def _root(report: dict[str, object]) -> Path:
    """The tree the planted test ran in: the export of an export stage, the clone of the live one."""
    return Path(str(report["cwd"]))


def _outside(file: object, export: Path) -> bool:
    return isinstance(file, str) and not Path(file).resolve().is_relative_to(export.resolve())


def _under(file: object, export: Path) -> bool:
    return isinstance(file, str) and Path(file).resolve().is_relative_to(export.resolve())


def _host_listing(site: Path | None = None) -> dict[str, str]:
    """The path files of the running interpreter's site directory, by name and bytes.

    Nothing a normal run changes is read: no directory listing, so a bytecode cache directory
    and the scripts directory never move the answer (brief ruling 17).
    """
    directory = Path(sysconfig.get_paths()["purelib"]) if site is None else site
    return {
        path_file.name: hashlib.sha256(path_file.read_bytes()).hexdigest()
        for path_file in sorted(directory.glob("*.pth"))
    }


@dataclass(frozen=True)
class Run:
    layout: Layout
    repo: Path
    below: str
    head: str
    export_stage: tuple[bool | None, str]
    export_record_exists: bool
    export_report: dict[str, object]
    pre_push_passed: bool
    pre_push_report: dict[str, object]
    live_stage: tuple[bool | None, str]
    live_report: dict[str, object]
    private_tmp_left: list[str]
    host_before: dict[str, str]
    host_after: dict[str, str]


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> Run:
    """Three real stages of one scratch repository: post-commit, pre-push, and the live path."""
    monkeypatch = pytest.MonkeyPatch()
    try:
        tmp_path = tmp_path_factory.mktemp("export_children")
        layout = _layout()
        repo, below, head = _scratch_repo(tmp_path, layout)
        reports = tmp_path / "reports"
        reports.mkdir()
        private = _stage_environment(monkeypatch, tmp_path, reports)
        before = _host_listing()

        record = stages.run_in_export(repo, "post-commit", commit=below)
        export_stage = (record.passed, record.summary)
        recorded = stages.read_record(stages._store(repo), record.tree) is not None
        export_report = _read(reports, COMMIT_STAGE_DIR)

        passed = stages.push_gate(repo, [below], full_for=[below])
        pre_push_report = _read(reports, PUSH_STAGE_DIR)

        # The live path: the working tree is the scratch repo itself, no export, no mechanism.
        live_repo = tmp_path / "live"
        subprocess.run(  # nosec B603 B607 -- git from PATH, fixed argv
            ["git", "clone", "-q", str(repo), str(live_repo)], check=True, capture_output=True
        )
        live_stage = stages.run_stage(
            stages.Stage(((layout.tests_root / COMMIT_STAGE_DIR).as_posix(),), None),
            cwd=live_repo,
            sources=(live_repo / layout.source_root,),
        )
        live_report = _read(reports, COMMIT_STAGE_DIR)
        left = sorted(entry.name for entry in private.iterdir())
        return Run(
            layout,
            repo,
            below,
            head,
            export_stage,
            recorded,
            export_report,
            passed,
            pre_push_report,
            live_stage,
            live_report,
            left,
            before,
            _host_listing(),
        )
    finally:
        monkeypatch.undo()


# --- the property: every child resolves owned code only from the export ----------------------


def _answer(arm: object) -> dict[str, object]:
    assert isinstance(arm, dict), arm
    assert arm["returncode"] == 0, arm["stderr"]
    answer = arm["answer"]
    assert isinstance(answer, dict), arm
    return answer


def test_the_post_commit_stage_ran_and_judged_the_scratch_commit(run: Run) -> None:
    assert run.export_stage[0] is True, run.export_stage
    assert run.export_record_exists, "a judged stage writes its record"


@pytest.mark.parametrize("arm", ["child", "ignore_environment", "isolated", "own_path_replaced"])
def test_a_child_cannot_import_an_owned_root_the_export_lacks(run: Run, arm: str) -> None:
    answer = _answer(run.export_report[arm])
    assert answer["absent_root"] == {"error": "ModuleNotFoundError", "name": run.layout.absent_root}
    assert answer["absent_sub"] == {
        "error": "ModuleNotFoundError",
        "name": f"{run.layout.namespace}.{run.layout.absent_sub}",
    }


def test_the_plain_import_the_brief_names_fails_with_a_module_not_found_error(run: Run) -> None:
    plain = run.export_report["plain"]
    assert isinstance(plain, dict)
    assert plain["returncode"] != 0
    assert f"ModuleNotFoundError: No module named '{run.layout.absent_root}'" in str(
        plain["stderr"]
    )


@pytest.mark.parametrize("arm", ["child", "ignore_environment", "isolated", "own_path_replaced"])
def test_the_control_module_the_export_holds_loads_from_the_export(run: Run, arm: str) -> None:
    answer = _answer(run.export_report[arm])
    assert _under(answer["control_file"], _root(run.export_report)), answer


def test_a_grandchild_gives_the_same_two_results(run: Run) -> None:
    for arm in ("child", "ignore_environment", "isolated", "own_path_replaced"):
        grandchild = _answer(run.export_report[arm])["grandchild"]
        assert isinstance(grandchild, dict) and "failed" not in grandchild, grandchild
        assert grandchild["absent_root"]["error"] == "ModuleNotFoundError"
        assert grandchild["absent_sub"]["error"] == "ModuleNotFoundError"
        assert grandchild["absent_root"]["name"] == run.layout.absent_root
        assert _under(grandchild["control_file"], _root(run.export_report))


@pytest.mark.parametrize("arm", ["child", "ignore_environment", "isolated", "own_path_replaced"])
def test_third_party_packages_still_resolve_in_every_child(run: Run, arm: str) -> None:
    answer = _answer(run.export_report[arm])
    for name in ("pytest", "numpy"):
        assert isinstance(answer[name], dict) and answer[name]["error"] is None, answer[name]
    grandchild = answer["grandchild"]
    assert isinstance(grandchild, dict)
    assert grandchild["pytest"]["error"] is None and grandchild["numpy"]["error"] is None


# --- the flags and the cases the mechanism does not cover ------------------------------------


def test_a_child_without_site_finds_the_export_through_the_inherited_path_and_nothing_else(
    run: Run,
) -> None:
    answer = _answer(run.export_report["no_site_inherited_path"])
    assert answer["absent_root"]["error"] == "ModuleNotFoundError"
    assert answer["absent_sub"]["error"] == "ModuleNotFoundError"
    assert _under(answer["control_file"], _root(run.export_report))
    assert answer["pytest"]["error"] == "ModuleNotFoundError", (
        "with no site and no installed path, a third-party package is out of reach: "
        "the case the lone-member helper covers by naming the installed directories"
    )


def test_a_child_without_site_handed_the_installed_directories_still_resolves_packages(
    run: Run,
) -> None:
    answer = _answer(run.export_report["no_site_installed_path"])
    assert answer["absent_root"]["error"] == "ModuleNotFoundError"
    assert answer["absent_sub"]["error"] == "ModuleNotFoundError"
    assert _under(answer["control_file"], _root(run.export_report))
    assert answer["pytest"]["error"] is None and answer["numpy"]["error"] is None


def test_what_the_stage_environment_carries_is_the_callers_not_the_new_interpreters(
    run: Run,
) -> None:
    """PATH, VIRTUAL_ENV and PYTHONPATH in an export stage: the first two inherited unchanged."""
    report = run.export_report
    assert report["path"] == os.environ.get("PATH")
    assert report["virtual_env"] == os.environ.get("VIRTUAL_ENV")
    assert report["pythonpath"] == str(_root(run.export_report) / run.layout.source_root)
    assert Path(str(report["stage_prefix"])).name == stages.ENV_DIR_NAME


def test_the_runner_names_each_case_the_mechanism_does_not_cover() -> None:
    text = Path(stages.__file__).read_text(encoding="utf-8")
    block = text[text.index("# --- an export stage's children") : text.index("def export_run(")]
    for phrase in NOT_COVERED:
        assert phrase in block, f"the runner's comment no longer names: {phrase}"
    for flag in ("``-S``", "``-E``", "``-I``"):
        assert flag in block, f"the runner's comment no longer says what it does for {flag}"


# --- the hazard control: without the mechanism the same children fall through ----------------


def test_without_the_mechanism_the_same_children_load_the_absent_modules_from_outside(
    run: Run,
) -> None:
    assert run.live_stage[0] is True, run.live_stage
    answer = _answer(run.live_report["child"])
    live = _root(run.live_report)
    assert answer["absent_root"]["error"] is None and _outside(answer["absent_root"]["file"], live)
    assert answer["absent_sub"]["error"] is None and _outside(answer["absent_sub"]["file"], live)
    grandchild = answer["grandchild"]
    assert isinstance(grandchild, dict)
    assert grandchild["absent_root"]["error"] is None, (
        "the control reaches the grandchild too, so its arm above is not vacuous"
    )


def test_the_live_stage_is_apart_from_the_export_stage(run: Run) -> None:
    export_prefix = Path(str(run.export_report["stage_prefix"]))
    live_prefix = Path(str(run.live_report["stage_prefix"]))
    assert export_prefix.name == stages.ENV_DIR_NAME
    assert live_prefix.resolve() == Path(sys.prefix).resolve()
    assert live_prefix != export_prefix


# --- every caller that tests an export goes through the mechanism ----------------------------


def test_the_post_commit_caller_runs_its_export_under_the_new_interpreter(run: Run) -> None:
    assert Path(str(run.export_report["stage_executable"])).parts[-2:] == ("bin", "python")
    assert Path(str(run.export_report["stage_prefix"])).name == stages.ENV_DIR_NAME


def test_the_pre_push_caller_below_head_runs_its_export_under_the_new_interpreter(
    run: Run,
) -> None:
    assert run.pre_push_passed is True
    answer = _answer(run.pre_push_report["child"])
    assert answer["absent_root"] == {"error": "ModuleNotFoundError", "name": run.layout.absent_root}
    assert answer["absent_sub"]["error"] == "ModuleNotFoundError"
    assert _under(answer["control_file"], _root(run.pre_push_report))
    grandchild = answer["grandchild"]
    assert isinstance(grandchild, dict)
    assert grandchild["absent_root"]["error"] == "ModuleNotFoundError"
    assert Path(str(run.pre_push_report["stage_prefix"])).name == stages.ENV_DIR_NAME


# --- nothing the mechanism creates is left behind, and the checkout's environment is unchanged -


def test_nothing_the_mechanism_created_is_left_in_the_temporary_directory(run: Run) -> None:
    assert run.private_tmp_left == []


def test_the_running_interpreters_site_and_script_directories_are_unchanged(run: Run) -> None:
    assert run.host_after == run.host_before
    assert any(name.endswith(".pth") for name in run.host_before), (
        "control: the listing really covers the environment's path files"
    )
    site = Path(sysconfig.get_paths()["purelib"])
    assert (site / "numpy").exists(), "a linked target in the host environment still exists"


# --- the environment the mechanism builds: what it carries, what it refuses ------------------


def _host(root: Path, layout: Layout) -> stages.HostEnvironment:
    """A scratch running-interpreter environment: site entries of every kind, and a scripts dir."""
    site = root / "host-site"
    scripts = root / "host-scripts"
    for folder in (site, scripts, site / "legit_pkg", site / "legit_pkg-1.0.dist-info"):
        folder.mkdir(parents=True)
    (site / "legit_pkg" / "__init__.py").write_text("VALUE = 7\n", encoding="utf-8")
    (site / "legit_pkg-1.0.dist-info" / "METADATA").write_text("Name: legit-pkg\n", "utf-8")
    (site / "legit_mod.py").write_text("VALUE = 8\n", encoding="utf-8")
    (site / "innocent.pth").write_text(f"{site / 'legit_pkg'}\n", encoding="utf-8")
    (site / "__editable__.thing-1.pth").write_text(f"{root / 'elsewhere'}\n", encoding="utf-8")
    (site / "__editable___thing_finder.py").write_text("# a finder hook\n", encoding="utf-8")
    (site / "thing.egg-link").write_text(f"{root / 'elsewhere'}\n", encoding="utf-8")
    (site / "__pycache__").mkdir()
    (scripts / "tool").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (scripts / "python").write_text("not an interpreter\n", encoding="utf-8")
    return stages.HostEnvironment(purelib=site, platlib=site, extra_sites=(), scripts=scripts)


def _sources(root: Path, layout: Layout) -> list[Path]:
    present = root / "export" / layout.source_root
    (present / layout.namespace).mkdir(parents=True)
    (present / layout.namespace / f"{CONTROL}.py").write_text("VALUE = 1\n", encoding="utf-8")
    return [present, root / "export" / "an-older-commit-lacks-this-root"]


def _site_of(env: Path) -> Path:
    return next(env.glob("lib/python*/site-packages"))


def test_the_new_environment_carries_every_package_and_no_path_file_of_the_host(
    tmp_path: Path,
) -> None:
    layout = _layout()
    host = _host(tmp_path, layout)
    sources = _sources(tmp_path, layout)
    env = tmp_path / "env"

    interpreter = stages.build_stage_interpreter(env, sources, host=host)

    site = _site_of(env)
    carried = {entry.name for entry in site.iterdir()}
    assert {"legit_pkg", "legit_pkg-1.0.dist-info", "legit_mod.py"} <= carried
    assert (site / "legit_pkg").is_symlink()
    assert (site / "legit_pkg").resolve() == (host.purelib / "legit_pkg").resolve()
    assert not {name for name in carried if name.endswith((".pth", ".egg-link"))} - {
        stages.SOURCE_ROOTS_FILE
    }, "no path file of the host is carried, by pattern or by name"
    assert not {name for name in carried if name.startswith("__editable__")}
    assert "__pycache__" not in carried
    assert (site / stages.SOURCE_ROOTS_FILE).read_text(
        encoding="utf-8"
    ) == f"{sources[0].resolve()}\n", (
        "the one new path file names the roots the export has, and only those"
    )
    assert (env / "bin" / "tool").is_symlink()
    assert (env / "bin" / "python").resolve() != (host.scripts / "python").resolve(), (
        "the environment's own interpreter is never replaced by one of the host's scripts"
    )
    done = subprocess.run(  # nosec B603 -- the interpreter just built, fixed argv
        [
            str(interpreter),
            "-c",
            "import legit_pkg, legit_mod; print(legit_pkg.VALUE, legit_mod.VALUE)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.stdout.split() == ["7", "8"], done.stderr


def test_removing_the_environment_never_follows_a_link_into_the_host(tmp_path: Path) -> None:
    layout = _layout()
    host = _host(tmp_path, layout)
    env = tmp_path / "env"
    stages.build_stage_interpreter(env, _sources(tmp_path, layout), host=host)

    shutil.rmtree(env)

    assert not env.exists()
    assert (host.purelib / "legit_pkg" / "__init__.py").is_file()
    assert (host.purelib / "legit_mod.py").is_file()
    assert (host.scripts / "tool").is_file()


@pytest.mark.parametrize("form", ["package", "module"])
def test_a_host_site_directory_that_holds_an_owned_root_is_refused_by_name(
    tmp_path: Path, form: str
) -> None:
    layout = _layout()
    host = _host(tmp_path, layout)
    if form == "package":
        (host.purelib / layout.absent_root).mkdir()
        (host.purelib / layout.absent_root / "__init__.py").write_text("", encoding="utf-8")
    else:
        (host.purelib / f"{layout.absent_root}.py").write_text("", encoding="utf-8")
    env = tmp_path / "env"

    with pytest.raises(stages.StageEnvironmentError, match=layout.absent_root):
        stages.build_stage_interpreter(env, _sources(tmp_path, layout), host=host)

    assert not env.exists(), "it refuses before it builds, and never links, copies or skips"


def test_a_leaked_path_file_naming_an_owned_root_fails_the_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Teeth of the verification: carry every path file, and the interpreter's own answer refuses."""
    layout = _layout()
    host = _host(tmp_path, layout)
    outside = tmp_path / "outside"
    (outside / layout.absent_root).mkdir(parents=True)
    (outside / layout.absent_root / "__init__.py").write_text("", encoding="utf-8")
    (host.purelib / "leaked.pth").write_text(f"{outside}\n", encoding="utf-8")
    monkeypatch.setattr(stages, "_carried", lambda _name: True)

    with pytest.raises(stages.StageEnvironmentError, match="from outside the export"):
        stages.build_stage_interpreter(tmp_path / "env", _sources(tmp_path, layout), host=host)


# --- a fault in the build is not a verdict on the commit -------------------------------------


def test_a_build_fault_is_not_judged_writes_no_record_and_still_refuses_the_push(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    layout = _layout()
    repo, below, _head = _scratch_repo(tmp_path, layout)
    started: list[object] = []

    def refuse(_env: Path, _sources: object, **_kwargs: object) -> Path:
        message = "a host-side fault, named"
        raise stages.StageEnvironmentError(message)

    def never_run(*_args: object, **_kwargs: object) -> tuple[bool | None, str]:
        started.append(1)
        return True, "ran with the running interpreter instead"

    monkeypatch.setattr(stages, "build_stage_interpreter", refuse)

    verdict, summary = stages.export_run(repo, "post-commit", below, run=never_run)
    record = stages.run_in_export(repo, "post-commit", commit=below, run=never_run)
    admitted = stages.push_gate(repo, [below], full_for=[below])

    assert verdict is None, "not judged: neither passed nor failed"
    assert "not judged" in summary and "a host-side fault, named" in summary
    assert started == [], "the stage never runs with the running interpreter instead"
    assert record.passed is False
    assert stages.read_record(stages._store(repo), record.tree) is None, (
        "a FAILED record keyed by tree would refuse this tree at every later push"
    )
    assert admitted is False, "the push gate still refuses"
    assert "a host-side fault, named" in capsys.readouterr().err


# --- the host listing reads path files only: a bytecode cache never moves its answer (ruling 17)


def test_the_path_file_listing_ignores_a_bytecode_cache_directory(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    (site / "entry.pth").write_text("/some/where\n", encoding="utf-8")
    before = _host_listing(site)
    (site / "__pycache__").mkdir()
    (site / "__pycache__" / "module.cpython-312.pyc").write_bytes(b"\x00")
    (site / "package").mkdir()
    assert _host_listing(site) == before, "a cache directory or a package folder is not a path file"


def test_the_path_file_listing_moves_when_a_path_file_changes(tmp_path: Path) -> None:
    site = tmp_path / "site"
    site.mkdir()
    (site / "entry.pth").write_text("/some/where\n", encoding="utf-8")
    before = _host_listing(site)
    (site / "entry.pth").write_text("/elsewhere\n", encoding="utf-8")
    assert _host_listing(site) != before


# --- every refusal the mechanism raises has an arm of its own (brief ruling 16) ---------------


def _script(path: Path, body: str) -> Path:
    path.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
    path.chmod(0o755)
    return path


def _facts(env: Path, **overrides: object) -> dict[str, object]:
    """An interpreter answer that passes every check, with the named keys replaced."""
    facts: dict[str, object] = {
        "prefix": str(env),
        "base_prefix": sys.base_prefix,
        "version": list(sys.version_info[:3]),
        "path": [],
        "purelib": str(env / "lib" / "site"),
        "platlib": str(env / "lib" / "site"),
    }
    facts.update(overrides)
    return facts


def test_an_interpreter_that_exits_non_zero_is_refused_with_its_last_line(tmp_path: Path) -> None:
    fake = _script(tmp_path / "python", "echo boom >&2\nexit 3")
    with pytest.raises(stages.StageEnvironmentError, match=r"did not answer \(exit 3\): boom"):
        stages._ask_interpreter(fake)


def test_an_interpreter_whose_answer_is_not_json_is_refused(tmp_path: Path) -> None:
    fake = _script(tmp_path / "python", "echo not-json")
    with pytest.raises(stages.StageEnvironmentError, match="answer is not JSON"):
        stages._ask_interpreter(fake)


def test_an_interpreter_answer_with_unexpected_keys_is_refused(tmp_path: Path) -> None:
    fake = _script(tmp_path / "python", 'echo \'{"prefix": "x"}\'')
    with pytest.raises(stages.StageEnvironmentError, match="unexpected keys"):
        stages._ask_interpreter(fake)


def test_a_fact_that_is_not_a_string_is_refused_by_name(tmp_path: Path) -> None:
    with pytest.raises(stages.StageEnvironmentError, match="purelib is not a string: 3"):
        stages._text({"purelib": 3}, "purelib")


def test_a_site_directory_of_the_new_interpreter_outside_its_environment_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _layout()
    env = tmp_path / "env"
    outside = tmp_path / "elsewhere"
    monkeypatch.setattr(
        stages,
        "_ask_interpreter",
        lambda _interpreter: _facts(env, purelib=str(outside), platlib=str(outside)),
    )
    with pytest.raises(stages.StageEnvironmentError, match="is outside"):
        stages.build_stage_interpreter(
            env, _sources(tmp_path, layout), host=_host(tmp_path, layout)
        )


def test_a_source_root_whose_path_holds_a_line_break_is_refused(tmp_path: Path) -> None:
    layout = _layout()
    broken = tmp_path / "export" / "line\nbreak"
    broken.mkdir(parents=True)
    with pytest.raises(stages.StageEnvironmentError, match="holds a line break"):
        stages.build_stage_interpreter(tmp_path / "env", [broken], host=_host(tmp_path, layout))


@pytest.mark.parametrize(
    "failure",
    [OSError("disk gone"), subprocess.SubprocessError("no spawn")],
    ids=["os", "subprocess"],
)
def test_a_fault_while_building_is_wrapped_as_a_build_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    layout = _layout()

    def fault(_interpreter: Path) -> dict[str, object]:
        raise failure

    monkeypatch.setattr(stages, "_ask_interpreter", fault)
    with pytest.raises(
        stages.StageEnvironmentError,
        match=f"building the interpreter of the stage failed: {failure}",
    ):
        stages.build_stage_interpreter(
            tmp_path / "env", _sources(tmp_path, layout), host=_host(tmp_path, layout)
        )


def test_an_interpreter_whose_prefix_is_not_its_environment_fails_the_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / "env"
    monkeypatch.setattr(stages, "_ask_interpreter", lambda _i: _facts(tmp_path / "other"))
    with pytest.raises(stages.StageEnvironmentError, match="prefix is "):
        stages._verify_interpreter(tmp_path / "python", env, [], frozenset())


@pytest.mark.parametrize(
    "override",
    [{"base_prefix": "/nonexistent-base"}, {"version": [0, 0, 0]}],
    ids=["base", "version"],
)
def test_an_interpreter_on_another_base_or_version_fails_the_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, override: dict[str, object]
) -> None:
    env = tmp_path / "env"
    monkeypatch.setattr(stages, "_ask_interpreter", lambda _i: _facts(env, **override))
    with pytest.raises(stages.StageEnvironmentError, match="is on base"):
        stages._verify_interpreter(tmp_path / "python", env, [], frozenset())


@pytest.mark.parametrize("path", ["not a list", [1]], ids=["string", "non-string-entry"])
def test_a_sys_path_that_is_not_a_list_of_strings_fails_the_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: object
) -> None:
    env = tmp_path / "env"
    monkeypatch.setattr(stages, "_ask_interpreter", lambda _i: _facts(env, path=path))
    with pytest.raises(stages.StageEnvironmentError, match="is not a list of strings"):
        stages._verify_interpreter(tmp_path / "python", env, [], frozenset())


def test_an_export_source_root_missing_from_sys_path_fails_the_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / "env"
    source = tmp_path / "export" / "src"
    source.mkdir(parents=True)
    monkeypatch.setattr(stages, "_ask_interpreter", lambda _i: _facts(env, path=[]))
    with pytest.raises(stages.StageEnvironmentError, match="is not on the new interpreter"):
        stages._verify_interpreter(tmp_path / "python", env, [source], frozenset())
