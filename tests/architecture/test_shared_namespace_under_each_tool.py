"""The shared import root resolves under each gate tool, with both arms (plan row D26).

Five workspace members and the residue each put a directory under ``entropic_substrate``
(PEP 420: no ``__init__.py`` at the root, nor at ``series/`` where several members meet).
A gate tool that cannot see across those directories fails SILENTLY: under this repository's
own settings a failed resolution is not an error (``reportMissingImports = false``, the
``reportUnknown*`` family off), so a proof that only says "no errors" cannot fail. Each proof
below therefore asserts a positive outcome that exists only if the name resolved, and then
breaks the resolution and shows that outcome go away.

Shape, the same for the four tools:

* a miniature workspace is built under ``tmp_path`` from the REAL member table: one source
  root per row, a name defined in one member's directory (``proofleaf_a``), and two modules
  that import it, one in the residue's directory and one in another member's;
* every tool runs in a CHILD process. This session never puts a portion of the namespace on
  its own path: the origin check of tests/suite_plugin.py would refuse the whole session;
* the leaf names exist nowhere in the real tree, so a name that resolves can only have
  resolved to the fixture member's directory, never to the real portions the environment's
  editable installs also put on the child's path (asserted, not assumed);
* the settings that decide resolution are READ from the real configuration: the root
  ``.importlinter`` ``root_packages``, the root ``[tool.basedpyright]`` report settings, a
  member's own ``[tool.deptry]`` table, and ``suite_stages.source_paths`` for the path.

The named limit of row D26 is pinned as an expected outcome in the deptry proof.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess  # nosec B404 -- this interpreter, fixed argv, no shell
import sys
import sysconfig
import tomllib
from configparser import ConfigParser
from dataclasses import dataclass
from pathlib import Path

import member_table
import suite_stages as stages

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
ROOT_NAME = "entropic_substrate"
LEVEL = f"{ROOT_NAME}/series"
OWNER_LEAF, RESIDUE_LEAF, CONSUMER_LEAF = "proofleaf_a", "proofleaf_r", "proofleaf_b"
DOTTED_OWNER = f"{ROOT_NAME}.series.{OWNER_LEAF}".replace("/", ".")
TIMEOUT_SECONDS = 300

# One deliberate type error per importing module, on this line (1-based).
ERROR_LINE = 3


@dataclass(frozen=True)
class Workspace:
    """A miniature workspace laid out by the member table, and where each fixture module sits."""

    root: Path
    owner: Path  # the member directory that defines the name
    consumer: Path  # another member's directory, which imports it
    residue: Path  # the residue's directory, which imports it

    def source_root(self, member: member_table.Member) -> Path:
        return self.root / member.source_root

    def path(self, *, without: Path | None = None) -> str:
        """The path a stage would give a session: every member's source root."""
        roots = stages.source_paths(self.root, [m.source_root for m in member_table.MEMBERS])
        return os.pathsep.join(str(r) for r in roots if without is None or r != without)


def _namespace_members() -> list[member_table.Member]:
    return [
        member
        for member in member_table.MEMBERS
        if ROOT_NAME in member.import_roots and member.name != "residue"
    ]


def _importer(leaf: str, *, resolvable: bool) -> str:
    target = OWNER_LEAF if resolvable else "proofleaf_missing"
    return (
        f"from {ROOT_NAME}.series.{target} import VALUE\n"
        "\n"
        "TEXT: str = VALUE\n"  # line ERROR_LINE: int assigned to str
    )


def build_workspace(root: Path, *, resolvable: bool = True) -> Workspace:
    """Lay out one source root per table row and the three fixture modules."""
    for member in member_table.MEMBERS:
        source = root / member.source_root
        for import_root in member.import_roots:
            if import_root == ROOT_NAME:
                (source / ROOT_NAME).mkdir(parents=True, exist_ok=True)  # a portion, no __init__
            else:
                (source / import_root).mkdir(parents=True, exist_ok=True)
                (source / import_root / "__init__.py").write_text("", encoding="utf-8")
    residue = next(m for m in member_table.MEMBERS if m.name == "residue")
    owner, consumer = _namespace_members()[:2]
    place = {
        OWNER_LEAF: (owner, "VALUE: int = 7\n"),
        RESIDUE_LEAF: (residue, _importer(RESIDUE_LEAF, resolvable=resolvable)),
        CONSUMER_LEAF: (consumer, _importer(CONSUMER_LEAF, resolvable=resolvable)),
    }
    for leaf, (member, text) in place.items():
        directory = root / member.source_root / ROOT_NAME / "series"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{leaf}.py").write_text(text, encoding="utf-8")
    return Workspace(
        root=root,
        owner=root / owner.source_root,
        consumer=root / consumer.source_root,
        residue=root / residue.source_root,
    )


def _child_env(path: str, *, keep_site: bool = True) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in ("PYTHONPATH",)}
    env.pop("VIRTUAL_ENV", None)
    env["PYTHONPATH"] = path
    return env


def _run(argv: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        argv, cwd=cwd, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT_SECONDS
    )


def _origin_of(workspace: Workspace, dotted: str, *, path: str) -> Path | None:
    """Where a bare interpreter, given exactly ``path``, finds ``dotted``. No site files."""
    site = sysconfig.get_paths()["purelib"]
    code = (
        "import importlib.util, sys\n"
        f"spec = importlib.util.find_spec({dotted!r})\n"
        "print(spec.origin if spec else '')\n"
    )
    done = _run(
        [sys.executable, "-S", "-c", code],
        cwd=workspace.root,
        env=_child_env(os.pathsep.join([path, site])),
    )
    assert done.returncode == 0, done.stderr[-1500:]
    return Path(done.stdout.strip()) if done.stdout.strip() else None


# --- the fixture itself is honest ----------------------------------------------------


def test_the_leaf_names_exist_nowhere_in_the_real_tree() -> None:
    """A resolved name can then only have come from the fixture member's directory."""
    real = [
        path
        for member in member_table.MEMBERS
        for path in (REPO_ROOT / member.source_root).rglob("proofleaf_*")
    ]
    assert real == []


def test_the_fixture_follows_the_member_table(tmp_path: Path) -> None:
    workspace = build_workspace(tmp_path)
    for member in member_table.MEMBERS:
        assert workspace.source_root(member).is_dir(), member.name
    assert workspace.owner != workspace.consumer != workspace.residue
    assert len(_namespace_members()) >= 2, "two namespace members besides the residue"


def test_every_tool_the_proofs_run_is_installed_and_a_missing_one_fails() -> None:
    names = ["deptry", "basedpyright", "importlinter", "pytest"]
    assert [name for name in names if importlib.util.find_spec(name) is None] == []


# --- pytest ---------------------------------------------------------------------------

PYTEST_MODULE = f"""\
import os
from pathlib import Path

from {ROOT_NAME}.series import {OWNER_LEAF}, {CONSUMER_LEAF}, {RESIDUE_LEAF}


def test_the_name_resolves_into_the_owning_members_directory() -> None:
    owner = Path(os.environ["PROOF_OWNER"]).resolve()
    assert Path({OWNER_LEAF}.__file__).resolve().is_relative_to(owner)
    assert Path({CONSUMER_LEAF}.__file__).resolve().is_relative_to(Path(os.environ["PROOF_CONSUMER"]).resolve())
    assert Path({RESIDUE_LEAF}.__file__).resolve().is_relative_to(Path(os.environ["PROOF_RESIDUE"]).resolve())
    assert {OWNER_LEAF}.VALUE == 7
"""


def _run_pytest(workspace: Workspace, *, path: str) -> subprocess.CompletedProcess[str]:
    test_file = workspace.residue.parent / "proof_tests" / "test_resolution.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text(PYTEST_MODULE, encoding="utf-8")
    env = _child_env(path)
    env.update(
        PROOF_OWNER=str(workspace.owner),
        PROOF_CONSUMER=str(workspace.consumer),
        PROOF_RESIDUE=str(workspace.residue),
    )
    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "-c", os.devnull]
    return _run(
        [*argv, "--rootdir", str(workspace.root), str(test_file)], cwd=workspace.root, env=env
    )


def test_pytest_resolves_the_name_from_the_residue_and_from_another_member(tmp_path: Path) -> None:
    workspace = build_workspace(tmp_path)
    done = _run_pytest(workspace, path=workspace.path())
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-1000:]
    assert "1 passed" in done.stdout
    origin = _origin_of(workspace, DOTTED_OWNER, path=workspace.path())
    assert origin is not None and origin.resolve().is_relative_to(workspace.owner.resolve())


def test_pytest_fails_when_the_owning_members_source_root_leaves_the_path(tmp_path: Path) -> None:
    """The other arm: without the owner's source root the same test cannot import the name."""
    workspace = build_workspace(tmp_path)
    done = _run_pytest(workspace, path=workspace.path(without=workspace.owner))
    assert done.returncode != 0
    assert OWNER_LEAF in done.stdout
    assert "1 passed" not in done.stdout


# --- import-linter -------------------------------------------------------------------------


def _import_contract(workspace: Workspace) -> Path:
    """A config whose root packages are the REAL ones, plus one contract over the fixture names."""
    real = ConfigParser()
    real.read(REPO_ROOT / ".importlinter", encoding="utf-8")
    roots = real["importlinter"]["root_packages"].split()
    lines = ["[importlinter]", "root_packages =", *(f"    {name}" for name in roots)]
    lines += [
        "",
        "[importlinter:contract:one-member-never-imports-another]",
        "name = The consumer never imports the owner",
        "type = forbidden",
        f"source_modules = {ROOT_NAME}.series.{CONSUMER_LEAF}",
        f"forbidden_modules = {ROOT_NAME}.series.{OWNER_LEAF}",
        "",
    ]
    config = workspace.root / "proof.importlinter"
    config.write_text("\n".join(lines), encoding="utf-8")
    return config


def _run_import_linter(workspace: Workspace, *, path: str) -> subprocess.CompletedProcess[str]:
    code = "import sys\nfrom importlinter.cli import lint_imports_command\nsys.exit(lint_imports_command())\n"
    config = _import_contract(workspace)
    site = sysconfig.get_paths()["purelib"]
    # -S: no site path files, so the real editable portions are not on this path at all.
    return _run(
        [sys.executable, "-S", "-c", code, "--config", str(config)],
        cwd=workspace.root,
        env=_child_env(os.pathsep.join([path, site])),
    )


def test_import_linter_sees_the_import_across_two_members_directories(tmp_path: Path) -> None:
    workspace = build_workspace(tmp_path)
    done = _run_import_linter(workspace, path=workspace.path())
    assert done.returncode == 1, done.stdout[-2000:] + done.stderr[-1000:]
    assert "BROKEN" in done.stdout
    edge = f"{ROOT_NAME}.series.{CONSUMER_LEAF} -> {ROOT_NAME}.series.{OWNER_LEAF}"
    assert edge in " ".join(done.stdout.split()), "the report wraps lines; the edge is not"
    origin = _origin_of(workspace, DOTTED_OWNER, path=workspace.path())
    assert origin is not None and origin.resolve().is_relative_to(workspace.owner.resolve())


def test_import_linter_keeps_the_contract_when_the_import_is_removed(tmp_path: Path) -> None:
    """The revert: with the edge gone the same contract is KEPT, so BROKEN above is the edge."""
    workspace = build_workspace(tmp_path)
    consumer = workspace.consumer / ROOT_NAME / "series" / f"{CONSUMER_LEAF}.py"
    consumer.write_text("TEXT: str = 'none'\n", encoding="utf-8")
    done = _run_import_linter(workspace, path=workspace.path())
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-1000:]
    assert "KEPT" in done.stdout


def test_import_linter_cannot_see_the_edge_when_the_owners_directory_is_out_of_reach(
    tmp_path: Path,
) -> None:
    """The other arm. Out of reach, the same contract is KEPT: the tool is SILENT about a name it
    cannot resolve, which is exactly why the positive arm asserts BROKEN and never "exit 0"."""
    workspace = build_workspace(tmp_path)
    done = _run_import_linter(workspace, path=workspace.path(without=workspace.owner))
    assert "BROKEN" not in done.stdout
    assert "KEPT" in done.stdout
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]


# --- basedpyright --------------------------------------------------------------------------


def _type_checker_config(workspace: Workspace) -> Path:
    """The real strict settings, with the include and search paths of the fixture."""
    real = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    settings = dict(real["tool"]["basedpyright"])
    roots = [m.source_root for m in member_table.MEMBERS]
    settings["include"] = roots
    settings["extraPaths"] = roots
    settings.pop("exclude", None)
    config = workspace.root / "proof_pyrightconfig.json"
    config.write_text(json.dumps(settings), encoding="utf-8")
    return config


def _diagnostics(workspace: Workspace) -> list[tuple[str, str, int]]:
    config = _type_checker_config(workspace)
    done = _run(
        [sys.executable, "-m", "basedpyright", "--outputjson", "-p", str(config)],
        cwd=workspace.root,
        env=_child_env(""),
    )
    assert done.stdout.strip(), done.stderr[-2000:]
    report = json.loads(done.stdout)
    return sorted(
        (
            item["rule"],
            Path(item["file"]).resolve().relative_to(workspace.root.resolve()).as_posix(),
            item["range"]["start"]["line"] + 1,
        )
        for item in report["generalDiagnostics"]
        if item["severity"] == "error"
    )


def _expected(workspace: Workspace) -> list[tuple[str, str, int]]:
    return sorted(
        (
            "reportAssignmentType",
            f"{member.relative_to(workspace.root).as_posix()}/{LEVEL}/{leaf}.py",
            ERROR_LINE,
        )
        for member, leaf in ((workspace.residue, RESIDUE_LEAF), (workspace.consumer, CONSUMER_LEAF))
    )


def test_basedpyright_reports_exactly_the_deliberate_errors_on_names_from_another_directory(
    tmp_path: Path,
) -> None:
    """Exact set: rule, file and line of each. A type error only exists if the name resolved."""
    workspace = build_workspace(tmp_path)
    assert _diagnostics(workspace) == _expected(workspace)


def test_basedpyright_reports_none_of_them_when_the_import_does_not_resolve(tmp_path: Path) -> None:
    """The other arm, under the repository's own settings: an unresolved name is silent."""
    workspace = build_workspace(tmp_path, resolvable=False)
    assert set(_diagnostics(workspace)).isdisjoint(_expected(workspace))


def test_the_type_check_settings_the_proof_reads_are_the_real_strict_ones() -> None:
    real = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]
    assert real["basedpyright"]["typeCheckingMode"] == "strict"
    assert real["basedpyright"]["reportMissingImports"] is False, "the silence the proof guards"


# --- deptry (and the named limit of plan row D26) ---------------------------------------------


def _member_project(tmp_path: Path, *, with_namespace_table: bool) -> Path:
    """One member directory whose pyproject carries a real namespace member's deptry table."""
    real_member = REPO_ROOT / member_table.member_dir(_namespace_members()[0]) / "pyproject.toml"
    table = tomllib.loads(real_member.read_text(encoding="utf-8"))["tool"]["deptry"]
    lines = ["[project]", 'name = "proof-consumer"', 'version = "0"', "dependencies = []", ""]
    if with_namespace_table:
        lines += [
            "[tool.deptry]",
            *(f"{key} = {json.dumps(value)}" for key, value in table.items()),
        ]
    project = tmp_path / "member"
    series = project / "src" / ROOT_NAME / "series"
    series.mkdir(parents=True)
    (project / "pyproject.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (series / f"{CONSUMER_LEAF}.py").write_text(
        _importer(CONSUMER_LEAF, resolvable=True), encoding="utf-8"
    )
    return project


def _run_deptry(project: Path) -> subprocess.CompletedProcess[str]:
    return _run(
        [sys.executable, "-m", "deptry", "src", "--no-ansi"],
        cwd=project,
        env=_child_env(""),
    )


def test_deptry_accepts_an_import_of_another_members_module_in_the_namespace(
    tmp_path: Path,
) -> None:
    """THE NAMED LIMIT (plan row D26, ruled 2026-12-05, "Accept, bind by contract").

    deptry cannot attribute a module of ``entropic_substrate`` to a distribution, so an
    undeclared import of ANOTHER member's module exits 0. The edge is bound by import-linter
    contracts (slice 4), not by a dependency check. This is an EXPECTED outcome: a deptry
    release that closes the gap turns this test red, and the plan row is then to be revisited.
    """
    project = _member_project(tmp_path, with_namespace_table=True)
    done = _run_deptry(project)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-500:]
    assert "Scanning 1 file" in done.stderr + done.stdout


def test_deptry_flags_a_third_party_import_the_member_did_not_declare(tmp_path: Path) -> None:
    project = _member_project(tmp_path, with_namespace_table=True)
    extra = project / "src" / ROOT_NAME / "series" / "proofleaf_c.py"
    extra.write_text("import numpy\n\nVALUE = numpy.zeros(1)\n", encoding="utf-8")
    done = _run_deptry(project)
    report = done.stdout + done.stderr
    assert done.returncode != 0, report[-1500:]
    # DEP001 (missing) or DEP003 (transitive): which one deptry picks follows what else the
    # environment installs; either way the undeclared third-party import is refused by name.
    assert "numpy" in report
    assert any(code in report for code in ("DEP001", "DEP003")), report[-1500:]


def test_without_its_namespace_table_a_member_cannot_import_its_own_namespace(
    tmp_path: Path,
) -> None:
    """The setting the limit rests on: the real member table is what makes the first test pass."""
    project = _member_project(tmp_path, with_namespace_table=False)
    done = _run_deptry(project)
    assert done.returncode != 0, done.stdout[-1500:] + done.stderr[-500:]
    assert ROOT_NAME in done.stdout + done.stderr


# --- the runtime arm: the live workspace, resolved by a bare interpreter ----------------------


def _packages_on_disk(member: member_table.Member) -> list[str]:
    """Dotted names of the regular packages a member holds, found on the disk, not spelled."""
    source = REPO_ROOT / member.source_root
    return sorted(
        ".".join(init.parent.relative_to(source).parts)
        for init in source.rglob("__init__.py")
        if "__pycache__" not in init.parts
    )


def test_a_bare_interpreter_resolves_every_members_package_inside_that_member() -> None:
    """The live tree, exactly as an export's stage path gives it: no site files, no install.

    Planting an ``__init__.py`` at any directory several members share turns this red: the
    regular package hides the other members' directories whole.
    """
    sources = [REPO_ROOT / member.source_root for member in member_table.MEMBERS]
    path = os.pathsep.join(str(root) for root in stages.source_paths(REPO_ROOT))
    wanted = {
        dotted: REPO_ROOT / member.source_root
        for member in member_table.MEMBERS
        if member.name != "residue"
        for dotted in _packages_on_disk(member)
    }
    assert len(wanted) >= 6, "the members hold too little for this test to judge"
    code = (
        "import importlib, json, sys\n"
        f"names = json.loads({json.dumps(json.dumps(sorted(wanted)))})\n"
        f"root = importlib.import_module({ROOT_NAME!r})\n"
        "out = {'file': root.__file__, 'path': [str(p) for p in root.__path__], 'where': {}}\n"
        "for name in names:\n"
        "    module = importlib.import_module(name)\n"
        "    out['where'][name] = module.__file__\n"
        "print(json.dumps(out))\n"
    )
    done = _run([sys.executable, "-S", "-c", code], cwd=REPO_ROOT.parent, env=_child_env(path))
    assert done.returncode == 0, done.stderr[-2000:]
    seen = json.loads(done.stdout.splitlines()[-1])
    assert seen["file"] is None, "the root is a namespace: it has no file of its own"
    portions = {Path(entry).resolve() for entry in seen["path"]}
    contributors = {
        (REPO_ROOT / member.source_root / ROOT_NAME).resolve()
        for member in member_table.MEMBERS
        if ROOT_NAME in member.import_roots
    }
    assert portions == contributors, "one portion per contributing directory, no more, no fewer"
    for name, source in wanted.items():
        assert Path(seen["where"][name]).resolve().is_relative_to(source.resolve()), name
    assert all(source.is_dir() for source in sources)
