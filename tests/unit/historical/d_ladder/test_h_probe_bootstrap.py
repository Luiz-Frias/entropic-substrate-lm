"""Bootstrap uses real Git objects without importing the not-yet-installed H package."""

import ast
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

import repo_paths

_SPEC = importlib.util.spec_from_file_location(
    "h_probe_bootstrap", repo_paths.REPO_ROOT / "scripts/h_probe_bootstrap.py"
)
assert _SPEC is not None and _SPEC.loader is not None
bootstrap = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bootstrap)
materialize_source = bootstrap.materialize_source


def _under(path: str, prefix: str) -> bool:
    return path == prefix or path.startswith(prefix + "/")


def bundle(
    root: Path,
    *,
    symlink: bool = False,
    missing_worker: bool = False,
    empty_prefixes: tuple[str, ...] = (),
) -> tuple[Path, str, str]:
    """A real repository with every attested prefix populated.

    `empty_prefixes` is an explicit opt-in that leaves those prefixes without a blob;
    `missing_worker` drops only the worker file and keeps the src prefix populated.
    """
    repo = root / "repository"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.check_output(("git", *args), cwd=repo, text=True).strip()

    git("init", "-b", "fixture")
    git("config", "user.name", "Fixture")
    git("config", "user.email", "fixture@example.test")
    for name, body in {
        "pyproject.toml": "[project]\nname='fixture'\nversion='0.1.0'\n",
        "uv.lock": "version = 1\n",
        ".dvc/config": "[core]\nremote=r2\n",
        "src/entropic_substrate/composition/entrypoints/pod_worker.py": "raise SystemExit(0)\n",
        "src/entropic_substrate/example.py": "VALUE = 1\n",
        "configs/example.yaml": "key: value\n",
        "scripts/example.py": "print('never execute during extraction')\n",
        "packages/example/pyproject.toml": "[project]\nname='example'\n",
        "private-not-runtime.txt": "must not be exported\n",
    }.items():
        if missing_worker and name.endswith("pod_worker.py"):
            continue
        if any(_under(name, prefix) for prefix in empty_prefixes):
            continue
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    if "scripts" not in empty_prefixes:
        (repo / "scripts/example.py").chmod(0o755)
    if symlink:
        (repo / "scripts/escape").symlink_to("/etc/passwd")
    git("add", ".")
    git("-c", "core.hooksPath=/dev/null", "commit", "-m", "fixture")
    commit = git("rev-parse", "HEAD")
    path = root / "source.bundle"
    git("bundle", "create", str(path), "fixture")
    return path, commit, hashlib.sha256(path.read_bytes()).hexdigest()


def run(root: Path, artifact: tuple[Path, str, str], **changes: object) -> dict[str, object]:
    source, commit, digest = artifact
    options = {
        "max_bundle_bytes": 1_000_000,
        "max_source_bytes": 1_000_000,
        "max_files": 100,
        "timeout_seconds": 10.0,
    } | changes
    return materialize_source(source, root, commit, digest, **options)


def test_real_bundle_exports_only_runtime_files_and_commits_readiness_last(tmp_path: Path) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    result = run(root, artifact)
    assert result["schema"] == "h-bootstrap-source-v1"
    assert result["code_commit"] == artifact[1]
    assert result["file_count"] == 8
    assert result["scientific_authority"] == "none"
    assert json.loads((root / "source-ready.json").read_bytes()) == result
    source = root / "source"
    assert not (source / "private-not-runtime.txt").exists()
    assert not (source / ".git").exists()
    assert (source / "scripts/example.py").stat().st_mode & 0o111
    assert (source / "uv.lock").read_text() == "version = 1\n"


_ARM_REFUSALS: dict[str, tuple[type[Exception], str]] = {
    "digest": (ValueError, "bootstrap bundle size or digest differs"),
    "size": (ValueError, "bootstrap bundle is not a bounded regular file"),
    "commit": (RuntimeError, "bootstrap Git operation failed"),
    "symlink": (ValueError, "bootstrap runtime must contain canonical regular blobs only"),
    "occupied": (ValueError, "bootstrap requires an empty owned directory"),
    "files": (ValueError, "bootstrap runtime exceeds extraction limits"),
    "bytes": (ValueError, "bootstrap runtime exceeds extraction limits"),
    "required": (ValueError, "bootstrap runtime is duplicate or lacks required H inputs"),
}


@pytest.mark.parametrize("mutation", list(_ARM_REFUSALS))
def test_invalid_bundle_or_envelope_never_produces_ready_evidence(
    tmp_path: Path, mutation: str
) -> None:
    artifact = bundle(
        tmp_path, symlink=mutation == "symlink", missing_worker=mutation == "required"
    )
    root = tmp_path / "bootstrap"
    root.mkdir()
    options = {}
    if mutation == "digest":
        artifact = (artifact[0], artifact[1], "0" * 64)
    if mutation == "commit":
        artifact = (artifact[0], "0" * 40, artifact[2])
    if mutation == "size":
        options["max_bundle_bytes"] = 1
    if mutation == "files":
        options["max_files"] = 1
    if mutation == "bytes":
        options["max_source_bytes"] = 1
    if mutation == "occupied":
        (root / "existing").write_bytes(b"preserved")
    error, message = _ARM_REFUSALS[mutation]
    with pytest.raises(error, match=re.escape(message)):
        run(root, artifact, **options)
    assert not (root / "source-ready.json").exists()
    if mutation == "occupied":
        assert (root / "existing").read_bytes() == b"preserved"


@pytest.mark.parametrize("limit", [0, -1, True])
def test_invalid_limits_fail_before_any_git_or_disk_output(tmp_path: Path, limit: int) -> None:
    artifact = (tmp_path / "absent.bundle", "1" * 40, "2" * 64)
    with pytest.raises(ValueError, match="limits"):
        run(tmp_path, artifact, max_files=limit)
    assert not tuple(tmp_path.iterdir())


def test_standalone_command_needs_no_installed_project(tmp_path: Path) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(bootstrap.__file__)),
            "--bundle",
            str(artifact[0]),
            "--root",
            str(root),
            "--commit",
            artifact[1],
            "--sha256",
            artifact[2],
            "--max-bundle-bytes",
            "1000000",
            "--max-source-bytes",
            "1000000",
            "--max-files",
            "100",
            "--timeout-seconds",
            "10",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["file_count"] == 8


@pytest.mark.parametrize("mode", ["timeout", "overflow"])
def test_git_subprocess_guards_reap_the_owned_process(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    real = subprocess.Popen
    processes: list[subprocess.Popen[bytes]] = []

    def launch(
        _args: tuple[str, ...],
        *,
        cwd: Path,
        env: dict[str, str],
        stdin: int,
        stdout: int,
        stderr: int,
        start_new_session: bool,
    ) -> subprocess.Popen[bytes]:
        code = "import time; time.sleep(30)" if mode == "timeout" else "print('x' * 10000)"
        process = real(
            (sys.executable, "-c", code),
            cwd=cwd,
            env=env,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            start_new_session=start_new_session,
        )
        processes.append(process)
        return process

    monkeypatch.setattr(bootstrap.subprocess, "Popen", launch)
    with pytest.raises(RuntimeError, match=r"deadline|output limit"):
        bootstrap._git(tmp_path, ("version",), timeout=0.2, max_bytes=10)
    assert len(processes) == 1 and processes[0].poll() is not None


@pytest.mark.parametrize("refusal", [PermissionError, ProcessLookupError])
def test_git_guard_cleanup_survives_a_refused_or_missing_group_kill(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    refusal: type[OSError],
) -> None:
    """FOR-1537: the cleanup's killpg may be answered EPERM (PGID reused by a
    session we do not own) as well as ESRCH; both mean "not ours", neither may
    escape _git. ProcessLookupError is the control arm (already handled)."""
    reaped: list[int] = []
    real_killpg = bootstrap.os.killpg

    def refuse(pgid: int, sig: int) -> None:
        reaped.append(pgid)
        raise refusal(1, "refused by the kernel")

    monkeypatch.setattr(bootstrap.os, "killpg", refuse)
    try:
        output = bootstrap._git(tmp_path, ("--version",), timeout=10, max_bytes=65536)
    finally:
        monkeypatch.setattr(bootstrap.os, "killpg", real_killpg)
    assert output.startswith(b"git version")
    assert len(reaped) == 1


def test_failed_atomic_readiness_publication_keeps_marker_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    original = bootstrap.os.link

    def link(source: Path, destination: Path) -> None:
        if Path(destination).name == "source-ready.json":
            raise OSError("simulated readiness publication failure")
        return original(source, destination)

    monkeypatch.setattr(bootstrap.os, "link", link)
    with pytest.raises(OSError, match="simulated"):
        run(root, artifact)
    assert not (root / "source-ready.json").exists()
    assert not list(root.glob(".h-bootstrap-*"))


@pytest.mark.parametrize("boundary", ["foreign_owner", "group_writable", "world_writable"])
def test_bootstrap_enforces_workspace_ownership_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, boundary: str
) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    if boundary == "foreign_owner":
        foreign = root.stat().st_uid + 1
        monkeypatch.setattr(bootstrap.os, "geteuid", lambda: foreign)
    else:
        root.chmod(0o775 if boundary == "group_writable" else 0o757)
    with pytest.raises(ValueError, match="owned"):
        run(root, artifact)
    assert not tuple(root.iterdir())


def test_internal_workspaces_remain_private_under_shared_umask(tmp_path: Path) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir(mode=0o755)
    original = os.umask(0o002)
    try:
        run(root, artifact)
    finally:
        os.umask(original)
    assert stat.S_IMODE((root / "source").stat().st_mode) == 0o700
    assert stat.S_IMODE((root / "proof.git").stat().st_mode) == 0o700


def _entrypoints_env() -> dict[str, str]:
    """P13-BOOTSTRAP-PATH: entrypoints.env is READ AS A FILE, never through
    os.environ (that is green only under `just` recipes' dotenv-load and
    raises KeyError under the plain prek/pytest environment)."""
    env_path = repo_paths.REPO_ROOT / "scripts" / "entrypoints.env"
    values: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def test_required_h_worker_path_matches_entrypoints_env_h_worker_module() -> None:
    """P13-BOOTSTRAP-PATH parity pin, RED-first: REQUIRED's worker path must
    name the same module scripts/entrypoints.env's ENTRYPOINT_H_WORKER
    value resolves to. The RED arm (recorded, 2026-09-26): before this
    phase's edit, REQUIRED named
    'src/entropic_substrate/sentence_prediction/worker_command.py' while
    ENTRYPOINT_H_WORKER already named the landed dotted address
    'entropic_substrate.ladder.run.worker_command' -- the two disagreed, and
    this test failed loud on that disagreement rather than passing
    vacuously (at the B1 tip, ENTRYPOINT_H_WORKER resolves through its shim
    to the SAME file REQUIRED already named, which is why a naive
    ``find_spec(old).origin`` comparison would have been vacuously green
    there -- this pin compares the two SOURCES OF TRUTH directly instead,
    by dotted-to-path derivation, never through find_spec)."""
    dotted = _entrypoints_env()["ENTRYPOINT_H_WORKER"]
    expected_path = "src/" + dotted.replace(".", "/") + ".py"
    required_worker_paths = [p for p in bootstrap.REQUIRED if p.endswith("pod_worker.py")]
    assert required_worker_paths == [expected_path], (
        f"REQUIRED names {required_worker_paths!r} but scripts/entrypoints.env's "
        f"ENTRYPOINT_H_WORKER ({dotted!r}) resolves to {expected_path!r} -- "
        "the base-image bootstrap and the pod entrypoint have drifted apart"
    )


def _table_nodes(tree: ast.Module) -> list[ast.Assign | ast.AnnAssign]:
    """Module-level assignments, plain or annotated, whose value is a literal."""
    found: list[ast.Assign | ast.AnnAssign] = []
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            try:
                ast.literal_eval(node.value)
            except ValueError:
                continue
            found.append(node)
    return found


def _bootstrap_tree() -> ast.Module:
    source = (repo_paths.REPO_ROOT / "scripts/h_probe_bootstrap.py").read_text(encoding="utf-8")
    return ast.parse(source)


def _table_rows() -> tuple[tuple[str, tuple[str, ...]], ...]:
    (node,) = _table_nodes(_bootstrap_tree())
    assert node.value is not None
    return ast.literal_eval(node.value)


def test_the_bootstrap_states_one_literal_table_and_derives_everything_else() -> None:
    tree = _bootstrap_tree()
    (node,) = _table_nodes(tree)
    assert isinstance(node.value, ast.Tuple)
    assert ast.literal_eval(node.value) == bootstrap.SOURCE_ATTESTATION
    for row in node.value.elts:
        assert isinstance(row, ast.Tuple) and len(row.elts) == 2
        assert isinstance(row.elts[0], ast.Constant) and isinstance(row.elts[1], ast.Tuple)
    inside = {id(item) for item in ast.walk(node)}
    attested = set(bootstrap.PREFIXES) | set(bootstrap.REQUIRED)
    outside = [
        item.value
        for item in ast.walk(tree)
        if isinstance(item, ast.Constant) and item.value in attested and id(item) not in inside
    ]
    assert not outside, f"a second statement of the attested set: {outside!r}"


def test_the_derived_names_follow_the_table() -> None:
    rows = _table_rows()
    assert bootstrap.PREFIXES == tuple(prefix for prefix, _ in rows)
    assert bootstrap.REQUIRED == {path for _, paths in rows for path in paths}


def test_table_rows_are_unique_covered_and_canonical() -> None:
    rows = _table_rows()
    prefixes = [prefix for prefix, _ in rows]
    required = [path for _, paths in rows for path in paths]
    assert len(set(prefixes)) == len(prefixes)
    assert len(set(required)) == len(required)
    for prefix, paths in rows:
        assert all(_under(path, prefix) for path in paths), (prefix, paths)
    for prefix in prefixes:
        pure = PurePosixPath(prefix)
        assert prefix and pure.parts, "a prefix names at least one path component"
        assert pure.as_posix() == prefix and not pure.is_absolute()
        assert ".." not in pure.parts and not prefix.endswith("/") and not prefix.startswith(":")
        assert "\\" not in prefix and not set("*?[") & set(prefix)
    assert all("\\" not in path for path in required)


def test_the_attested_values_are_the_ones_the_pod_was_built_against() -> None:
    """The only test that names values; M3 edits exactly this one."""
    rows = _table_rows()
    assert tuple(prefix for prefix, _ in rows) == (
        "src/entropic_substrate",
        "configs",
        "scripts",
        "packages",
        "pyproject.toml",
        "uv.lock",
        ".dvc/config",
    )
    required = [path for _, paths in rows for path in paths]
    assert len(required) == 4
    assert set(required) == {
        "pyproject.toml",
        "uv.lock",
        ".dvc/config",
        "src/entropic_substrate/composition/entrypoints/pod_worker.py",
    }


def test_the_bootstrap_imports_only_the_standard_library() -> None:
    names: list[tuple[int, str]] = []
    for node in ast.walk(_bootstrap_tree()):
        if isinstance(node, ast.Import):
            names.extend((0, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.append((node.level, node.module or ""))
    assert names
    outside = [
        (level, name)
        for level, name in names
        if level or name.split(".")[0] not in sys.stdlib_module_names
    ]
    assert not outside, outside


@pytest.mark.parametrize("prefix", bootstrap.PREFIXES)
def test_a_prefix_with_no_blob_is_refused_by_name(tmp_path: Path, prefix: str) -> None:
    """Covers a prefix no required file sits under (configs, scripts, packages) and prefixes a
    required file sits under (src, pyproject.toml, uv.lock, .dvc/config): the named refusal
    must come before the combined required-files refusal."""
    artifact = bundle(tmp_path, empty_prefixes=(prefix,))
    root = tmp_path / "bootstrap"
    root.mkdir()
    pattern = re.escape(f"attested prefix {prefix!r}")
    with pytest.raises(ValueError, match=pattern) as refusal:
        run(root, artifact)
    assert "required" not in str(refusal.value)
    assert not (root / "source").exists()
    assert not (root / "source-ready.json").exists()


def test_the_first_empty_prefix_in_table_order_is_the_one_named(tmp_path: Path) -> None:
    artifact = bundle(tmp_path, empty_prefixes=("scripts", "configs"))
    root = tmp_path / "bootstrap"
    root.mkdir()
    with pytest.raises(ValueError, match=re.escape(f"attested prefix {'configs'!r}")):
        run(root, artifact)


def test_an_entirely_empty_inventory_keeps_its_own_refusal_message(tmp_path: Path) -> None:
    """Contract row 3: when no prefix has a blob the whole-inventory message is kept; the
    per-prefix refusal is for a partly populated tree."""
    artifact = bundle(tmp_path, empty_prefixes=bootstrap.PREFIXES)
    root = tmp_path / "bootstrap"
    root.mkdir()
    with pytest.raises(
        ValueError, match=re.escape("bootstrap runtime inventory is empty or malformed")
    ):
        run(root, artifact)
    assert not (root / "source").exists()
    assert not (root / "source-ready.json").exists()


def test_inventory_is_one_git_call_with_the_table_prefixes_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    real = bootstrap._git
    listings: list[tuple[str, ...]] = []

    def record(cwd: Path, args: tuple[str, ...], **bounds: object) -> bytes:
        if "ls-tree" in args:
            listings.append(args)
        return real(cwd, args, **bounds)

    monkeypatch.setattr(bootstrap, "_git", record)
    run(root, artifact)
    assert listings == [("ls-tree", "-rzl", "--full-tree", artifact[1], "--", *bootstrap.PREFIXES)]


def test_the_refusal_attributes_a_path_to_every_prefix_it_sits_under(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existential attribution: with nested prefixes one blob populates both."""
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    nested = ("src/entropic_substrate", "src/entropic_substrate/composition", "pyproject.toml")
    monkeypatch.setattr(bootstrap, "PREFIXES", nested)
    monkeypatch.setattr(bootstrap, "REQUIRED", {"pyproject.toml"})
    assert run(root, artifact)["file_count"] == 3


@pytest.mark.parametrize(
    ("symlink", "changes", "refusal"),
    [
        (True, {}, "bootstrap runtime must contain canonical regular blobs only"),
        (False, {"max_files": 1}, "bootstrap runtime exceeds extraction limits"),
        (False, {"max_source_bytes": 1}, "bootstrap runtime exceeds extraction limits"),
    ],
)
def test_an_empty_prefix_does_not_preempt_canonical_or_limit_refusals(
    tmp_path: Path, symlink: bool, changes: dict[str, int], refusal: str
) -> None:
    """The empty-prefix refusal is judged after the parse loop, so a canonical or limit
    refusal raised by that loop keeps its own message when a prefix is empty."""
    artifact = bundle(tmp_path, empty_prefixes=("configs",), symlink=symlink)
    root = tmp_path / "bootstrap"
    root.mkdir()
    with pytest.raises(ValueError, match=re.escape(refusal)) as caught:
        run(root, artifact, **changes)
    assert "attested prefix" not in str(caught.value)
    assert not (root / "source").exists()


def test_a_sibling_prefix_string_does_not_hide_an_empty_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """'config' is a string prefix of 'configs/example.yaml' but not a path component
    prefix of it, so 'config' is empty and must be named."""
    artifact = bundle(tmp_path)
    root = tmp_path / "bootstrap"
    root.mkdir()
    monkeypatch.setattr(bootstrap, "PREFIXES", ("config", "configs"))
    with pytest.raises(ValueError, match=re.escape("attested prefix 'config'")):
        run(root, artifact)
    assert not (root / "source").exists()
