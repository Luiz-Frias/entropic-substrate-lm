#!/usr/bin/env python3
"""Decide whether a change may ship through slim ``just ship-it``.

Slim ``ship-it`` does not bring up the live MLflow stack. This guard reads
the files changed against the base and exits 3, naming them and
``just ship-it-full``, when any of them can change how the live stack
behaves: the compose project, the image definition, the dependency set, the
MLflow adapter and sinks, the container gate itself (its script and its\n``container-test`` recipe), the image smoke recipe (``logger-smoke-image``), a\nmember's own project file, or the live tests.

    python scripts/ship_scope.py                # base: origin/<the stack's trunk>
    python scripts/ship_scope.py --base main

Without ``--base`` a stack is measured against the remote ref of the trunk it
is stacked on, as ``gt trunk`` names it (operator ruling of 2026-11-30, "Yes,
fix the guard"). Measuring a stack on ``refactor/platform-topology`` against
``origin/main`` judged it by every file that trunk had landed: MEASURED at
c9547010, 521 files and exit 3 against ``origin/main``, 5 files and exit 0
against the trunk. Any failure to resolve the trunk, or a trunk with no remote
ref, falls back to ``origin/main``: the wider diff, never a narrower one.

MEASURED reason this is mechanical and not a habit: dependency commit 81bd4dd
(mlflow -> mlflow-skinny) turned the live gate red under a green CI, because
the live tests skip without a stack and nothing else runs them.
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess  # nosec B404 -- fixed git argv, no shell
import sys
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath

import member_table
from member_table import Member

EXIT_NEEDS_FULL = 3
EXIT_NOTHING_EXAMINED = 2
FALLBACK_BASE = "origin/main"
TRUNK_TIMEOUT_SECONDS = 30
Runner = Callable[[list[str]], "subprocess.CompletedProcess[str]"]

# Files at fixed places in the repository.
ROOT_PATTERNS: tuple[str, ...] = (
    "compose.yaml",
    "Containerfile*",
    ".containerignore",
    ".dockerignore",
    "Caddyfile",
    "pyproject.toml",
    "uv.lock",
    # The platform's pins: the image digest and the tool versions a pod runs. It is the
    # input of the live stack's image, so a change to it takes the full gate.
    "platform.toml",
    "scripts/run_container_test.sh",
    "scripts/derive_compose_project.sh",
    "scripts/pin_compose_provider.sh",
    # The READY publish path decides which gate runs; a change to it takes
    # the full gate, never the one it could have just weakened.
    "scripts/give_it_to_god.sh",
    # The logger smoke itself (its subject is in PACKAGE_PATTERNS below).
    "scripts/logger_smoke.py",
    # This guard: a change to what it measures, or against which base, takes the
    # full gate and never ships under the rule it may have just narrowed.
    "scripts/ship_scope.py",
)
# Paths inside a member's package directory, applied to every member
# (scripts/member_table.py). A file that moves between members keeps its guard
# only if its pattern here still matches a tracked path;
# tests/repo/test_ship_scope.py fails a pattern that matches nothing.
PACKAGE_PATTERNS: tuple[str, ...] = (
    "ladder/capture/adapters/mlflow*.py",
    "ladder/capture/reader/sinks.py",
    # The logger smoke's subject: the logging substrate and each series'
    # emission path. `just logger-smoke-image` (the full gate only) is the one
    # place they run inside the pinned image.
    "kernel/runtime/logging.py",
    "*_log_events.py",
    "*_host_log.py",
)


def infra_patterns(*, members: Sequence[Member] = member_table.MEMBERS) -> tuple[str, ...]:
    """Every path pattern that sends a stack through the full gate, each once."""
    return tuple(
        dict.fromkeys(
            (
                *ROOT_PATTERNS,
                *(
                    f"{package}/{pattern}"
                    for package in member_table.package_dirs(members=members)
                    for pattern in PACKAGE_PATTERNS
                ),
                # Every member's live tier: the tests only the full gate runs.
                *(f"{tier}/*" for tier in member_table.tier_paths("live", members=members)),
                # Every member's own project file: its dependency set is what the image and
                # the live stack resolve against, as the root's is. The residue's row is
                # ``pyproject.toml``, which ROOT_PATTERNS already holds.
                *(
                    PurePosixPath(member_table.member_dir(member))
                    .joinpath("pyproject.toml")
                    .as_posix()
                    for member in members
                ),
            )
        )
    )


INFRA_PATTERNS: tuple[str, ...] = infra_patterns()
# The gates' own entry points. The justfile as a whole is not a live-stack
# file (most recipes are unrelated), so only a change to one of THESE recipes
# counts; `changed_files` reports each under its own label. `logger-smoke-image`
# is the one place the series' log emission paths run inside the pinned image,
# and the one recipe whose mounts and mask decide what that run proves.
GATE_RECIPES: tuple[str, ...] = ("container-test", "logger-smoke-image")


def recipe_label(name: str) -> str:
    """The name a changed recipe is reported under."""
    return f"justfile ({name} recipe)"


GATE_RECIPE_LABELS: tuple[str, ...] = tuple(recipe_label(name) for name in GATE_RECIPES)


def recipe_text(justfile: str, name: str) -> str:
    """One recipe's header line and indented body, or "" when it is absent."""
    lines = justfile.splitlines()
    for index, line in enumerate(lines):
        head = line.split(":", 1)[0].split()
        if ":" not in line or line[:1].isspace() or not head or head[0].lstrip("@") != name:
            continue
        body = [line]
        for following in lines[index + 1 :]:
            if following.strip() and not following[:1].isspace():
                break
            body.append(following)
        return "\n".join(body).rstrip()
    return ""


def requires_full(changed: Sequence[str], *, patterns: Sequence[str] = INFRA_PATTERNS) -> list[str]:
    """The changed paths that can alter live-stack behaviour, sorted."""
    return sorted(
        {
            path
            for path in changed
            if path in GATE_RECIPE_LABELS
            or any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)
        }
    )


def decide(changed: Sequence[str]) -> tuple[int, str]:
    """Exit code and message for a change set."""
    if not changed:
        return EXIT_NOTHING_EXAMINED, "no changed files against the base: nothing examined"
    hits = requires_full(changed)
    if hits:
        listed = "\n".join(f"    {path}" for path in hits)
        return (
            EXIT_NEEDS_FULL,
            f"this change touches the live stack:\n{listed}\n  publish it with: just ship-it-full"
            " (drafts), or just give-it-to-God (READY; it runs the full gate itself)",
        )
    return 0, f"{len(changed)} changed file(s), none touch the live stack"


def changed_files(repo: Path, base: str) -> list[str]:
    if not base or base.startswith("-"):
        message = f"not a revision: {base!r}"
        raise ValueError(message)

    def git(*args: str) -> str:
        done = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv plus one validated revision
            ["git", *args], cwd=repo, check=True, capture_output=True, text=True
        )
        return done.stdout

    def justfile_at(revision: str) -> str:
        shown = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv plus one resolved commit
            ["git", "show", f"{revision}:justfile"],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        return shown.stdout if shown.returncode == 0 else ""

    merge_base = git("merge-base", "HEAD", base).strip()
    # --no-renames: with rename detection a moved file is reported under its
    # NEW path only, so renaming compose.yaml away would hide that it left.
    # -z: NUL-separated and unquoted. Without it git C-quotes a non-ASCII
    # path, and the quoted form matches no pattern.
    listing = git("diff", "--name-only", "--no-renames", "-z", f"{merge_base}..HEAD")
    files = [name for name in listing.split("\0") if name]
    if "justfile" in files:
        before, after = justfile_at(merge_base), justfile_at("HEAD")
        files += [
            recipe_label(name)
            for name in GATE_RECIPES
            if recipe_text(before, name) != recipe_text(after, name)
        ]
    return files


def _gt_trunk(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # nosec B603 B607 -- gt from PATH by design, fixed argv
        argv, check=False, capture_output=True, text=True, timeout=TRUNK_TIMEOUT_SECONDS
    )


def stack_trunk(repo: Path, *, run: Runner = _gt_trunk) -> str | None:
    """The trunk the current branch is stacked on, as Graphite names it, or None.

    None on anything but one plain branch name from a zero exit: ``gt`` missing,
    a refusal (outside a repository, an untracked branch), a timeout, empty or
    several lines. The caller then measures against the wider ``origin/main``.
    """
    try:
        done = run(["gt", "--cwd", str(repo), "trunk", "--no-interactive"])
    except (OSError, subprocess.SubprocessError):
        return None
    lines = done.stdout.splitlines()
    if done.returncode != 0 or len(lines) != 1:
        return None
    name = lines[0].strip()
    if not name or name.startswith("-") or any(c.isspace() for c in name):
        return None
    return name


def _is_commit(repo: Path, revision: str) -> bool:
    done = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv plus one checked name
        ["git", "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"],
        cwd=repo,
        check=False,
        capture_output=True,
        text=True,
    )
    return done.returncode == 0


def default_base(repo: Path) -> tuple[str, str]:
    """The base a stack is measured against when none is given, and why."""
    trunk = stack_trunk(repo)
    if trunk is None:
        return FALLBACK_BASE, "the stack's trunk could not be resolved; the wider diff"
    # the full remote-tracking name: a local tag or branch called `origin/<trunk>` must
    # never stand in for the remote ref and narrow the diff
    remote = f"refs/remotes/origin/{trunk}"
    if not _is_commit(repo, remote):
        return FALLBACK_BASE, f"{remote} does not resolve to a commit; the wider diff"
    return remote, f"the trunk this stack is stacked on ({trunk})"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--base",
        default=None,
        help="revision the stack is measured against (default: origin/<the stack's trunk>,"
        f" else {FALLBACK_BASE})",
    )
    args = parser.parse_args(argv)
    repo = Path.cwd()
    base: str = args.base
    if args.base is None:
        base, why = default_base(repo)
        print(f"ship-scope: base {base}: {why}", file=sys.stderr)
    code, message = decide(changed_files(repo, base))
    print(f"ship-scope: {message}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
