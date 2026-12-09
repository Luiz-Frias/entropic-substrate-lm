"""The image's project install, resolved against the context its copy list describes.

The workspace table (``[tool.uv.workspace]`` and the ``{ workspace = true }`` sources of the dev
group) breaks the install step of the training image unless the build context holds the member
directories: uv validates every workspace source when it parses the root project, before it
resolves anything (plan row D38). MEASURED 2026-12-09 [M] (conductor, uv 0.11.6, a context built
with ``git archive``): the parent tip's copy set exits 0, the workspace tip's exits 1 naming
``entropic-kernel``, and the same set plus ``packages/`` exits 0.

This test reproduces that step without building an image (the freeze, plan rulings R12 and R25).
It writes the files each ``COPY`` before the install lands, from tracked files, into a scratch
directory standing in for ``WORKDIR``, and runs the step's resolution there: ``pip install
--no-deps .``, as a dry run, offline, into a scratch target, so it neither builds nor writes
anywhere the checkout reads. Both arms run every time, on one argv:

- the context the copy list describes resolves, and the output names the root distribution;
- the same context without the copy sources that hold member directories fails, naming a member
  of the member table and a workspace. This standing control is what keeps the first arm from
  being green by default: a uv that stopped validating workspace sources turns it red.

Nothing here skips, bounds the child by time or retries it. A uv absent from ``PATH`` fails by
name. The uv that runs is the one on ``PATH`` (the checkout's), which floats to the latest in mise
and in CI (FOR-1900); the image pins 0.11.6, whose parse the conductor measured. This file is the
one test admitted to hand uv a subprocess, for a ``pip install --dry-run`` argv only
(``tests/repo/test_subprocess_env_hygiene.py``).
"""

from __future__ import annotations

import os
import shutil
import subprocess  # nosec B404 -- fixed uv argv, no shell
import sys
import sysconfig
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath

import member_table
import pytest

import image_context as ctx
import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT

# What the child must not inherit: it would steer uv to the checkout's environment or cache.
_DROPPED = ("VIRTUAL_ENV", "CONDA_", "UV_", "PYTHON", "GIT_", "PYTEST_")
# Install metadata of an environment, by name; bytecode is excluded (xdist workers write it).
_METADATA = (".dist-info", ".egg-info", ".pth", "__editable__")


def member_directories(members: Sequence[member_table.Member]) -> list[str]:
    """The directories of the members that sit under ``packages``, never the residue's root."""
    directories = [
        ctx.normalize(str(PurePosixPath(member.source_root).parent)) for member in members
    ]
    return [directory for directory in directories if directory != "."]


def build_context(
    root: Path,
    image: ctx.ImageFile,
    tracked: Sequence[str],
    *,
    drop: Callable[[str], bool] = lambda _source: False,
) -> list[str]:
    """Write what each ``COPY`` before the install lands, from tracked files, under ``root``.

    ``root`` stands for ``WORKDIR``. Payload copies that git does not track are absent from the
    listing and so from the context; the install step does not read them. Returns the paths
    written, relative to ``root``.
    """
    install = ctx.project_install(image)
    written: list[str] = []
    for copy in image.copies:
        if copy.order > install.order:
            continue
        for source in copy.sources:
            if drop(source):
                continue
            for name in tracked:
                if not ctx.is_under(name, source):
                    continue
                relative = PurePosixPath(ctx.landing(copy, name, tracked)).relative_to(
                    image.workdir
                )
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPO_ROOT / name, target)
                written.append(relative.as_posix())
    return written


def holds_a_member(directories: Sequence[str]) -> Callable[[str], bool]:
    """A copy source that covers any of ``directories``."""
    return lambda source: any(ctx.is_under(directory, source) for directory in directories)


def child_environment(scratch: Path) -> dict[str, str]:
    """The caller's environment minus anything that steers uv, plus a cache and config of its own."""
    kept = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(_DROPPED) and key != "VIRTUAL_ENV"
    }
    home = scratch / "home"
    home.mkdir(exist_ok=True)
    return {
        **kept,
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "config"),
        "XDG_CACHE_HOME": str(home / "cache"),
        "UV_CACHE_DIR": str(scratch / "uv-cache"),
        "UV_NO_CONFIG": "1",
        "UV_OFFLINE": "1",
        "UV_PYTHON": sys.executable,
    }


def resolve(context: Path, scratch: Path) -> subprocess.CompletedProcess[str]:
    """The install step's resolution: ``pip install --no-deps .`` there, as an offline dry run."""
    environment = child_environment(scratch)
    if shutil.which("uv", path=environment.get("PATH")) is None:
        pytest.fail("uv is not on PATH: this test never skips, install uv (mise.toml pins it)")
    argv = ["uv", "pip", "install", "--dry-run", "--no-deps", "--target", str(scratch / "t"), "."]
    return subprocess.run(  # nosec B603 B607 -- uv from PATH, fixed argv, scratch cwd and target
        argv, cwd=context, env=environment, capture_output=True, text=True, check=False
    )


def root_distribution() -> str:
    with (REPO_ROOT / "pyproject.toml").open("rb") as handle:
        name = tomllib.load(handle)["project"]["name"]
    assert isinstance(name, str)
    return name


def environment_snapshot() -> dict[str, tuple[int, int] | None]:
    """The install metadata of the environment this interpreter belongs to, by relative path."""
    prefix = Path(sys.prefix)
    purelib = Path(sysconfig.get_paths()["purelib"])
    found: dict[str, tuple[int, int] | None] = {}
    for top in sorted(purelib.iterdir()):
        if not top.name.endswith(_METADATA) and not top.name.startswith("__editable__"):
            continue
        files = (
            [top] if top.is_file() else sorted(path for path in top.rglob("*") if path.is_file())
        )
        for path in files:
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            stat = path.stat()
            found[path.relative_to(prefix).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    for name in ("pyvenv.cfg", "uv.lock", ".lock"):
        path = prefix / name
        found[name] = (path.stat().st_size, path.stat().st_mtime_ns) if path.is_file() else None
    return found


@pytest.fixture(scope="module")
def tracked() -> list[str]:
    return ctx.tracked_files(REPO_ROOT)


@pytest.fixture(scope="module")
def image() -> ctx.ImageFile:
    return ctx.parse_containerfile((REPO_ROOT / "Containerfile").read_text(encoding="utf-8"))


def test_the_context_the_copy_list_describes_resolves_and_names_the_project(
    tmp_path: Path, image: ctx.ImageFile, tracked: list[str]
) -> None:
    context = tmp_path / "context"
    written = build_context(context, image, tracked)
    assert "pyproject.toml" in written and "uv.lock" in written
    result = resolve(context, tmp_path)
    assert result.returncode == 0, result.stderr
    assert root_distribution() in result.stdout + result.stderr, result.stderr


def test_the_same_context_without_its_member_directories_fails_naming_a_member(
    tmp_path: Path, image: ctx.ImageFile, tracked: list[str]
) -> None:
    directories = member_directories(member_table.MEMBERS)
    assert directories, "the member table holds no member under a directory of its own"
    context = tmp_path / "context"
    written = build_context(context, image, tracked, drop=holds_a_member(directories))
    assert "pyproject.toml" in written
    assert not any(ctx.is_under(name, directory) for name in written for directory in directories)
    result = resolve(context, tmp_path)
    assert result.returncode != 0, result.stdout + result.stderr
    named = [
        member.name
        for member in member_table.MEMBERS
        if member.source_root != "src" and member.name in result.stderr
    ]
    assert named, f"uv's refusal names no member of the table: {result.stderr}"
    assert "workspace" in result.stderr.lower(), result.stderr


def test_the_builder_drops_exactly_the_member_copies_in_the_control(
    tmp_path: Path, image: ctx.ImageFile, tracked: list[str]
) -> None:
    """The control differs from the first arm by the member files and by nothing else."""
    directories = member_directories(member_table.MEMBERS)
    full = set(build_context(tmp_path / "full", image, tracked))
    reduced = set(
        build_context(tmp_path / "reduced", image, tracked, drop=holds_a_member(directories))
    )
    removed = full - reduced
    assert removed
    assert all(any(ctx.is_under(name, directory) for directory in directories) for name in removed)
    assert reduced <= full


def test_a_resolution_leaves_the_checkouts_environment_untouched(
    tmp_path: Path, image: ctx.ImageFile, tracked: list[str]
) -> None:
    before = environment_snapshot()
    assert before, "the snapshot sees no install metadata: it cannot show an untouched environment"
    build_context(tmp_path / "context", image, tracked)
    resolve(tmp_path / "context", tmp_path)
    assert environment_snapshot() == before
    # A dry run installs nothing into its scratch target; uv leaves only its own lock file there.
    target = tmp_path / "t"
    left = {path.name for path in target.iterdir()} if target.exists() else set()
    assert left <= {".lock"}
