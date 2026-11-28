#!/usr/bin/env python3
"""Decide whether a change may ship through slim ``just ship-it``.

Slim ``ship-it`` does not bring up the live MLflow stack. This guard reads
the files changed against the base and exits 3, naming them and
``just ship-it-full``, when any of them can change how the live stack
behaves: the compose project, the image definition, the dependency set, the
MLflow adapter and sinks, the container gate itself (its script and its\n``container-test`` recipe), or the live tests.

    python scripts/ship_scope.py                # base: origin/main
    python scripts/ship_scope.py --base main

MEASURED reason this is mechanical and not a habit: dependency commit 81bd4dd
(mlflow -> mlflow-skinny) turned the live gate red under a green CI, because
the live tests skip without a stack and nothing else runs them.
"""

from __future__ import annotations

import argparse
import fnmatch
import subprocess  # nosec B404 -- fixed git argv, no shell
import sys
from collections.abc import Sequence
from pathlib import Path

import member_table
from member_table import Member

EXIT_NEEDS_FULL = 3
EXIT_NOTHING_EXAMINED = 2

# Files at fixed places in the repository.
ROOT_PATTERNS: tuple[str, ...] = (
    "compose.yaml",
    "Containerfile*",
    ".containerignore",
    ".dockerignore",
    "Caddyfile",
    "pyproject.toml",
    "uv.lock",
    "scripts/run_container_test.sh",
    "scripts/derive_compose_project.sh",
    "scripts/pin_compose_provider.sh",
    # The READY publish path decides which gate runs; a change to it takes
    # the full gate, never the one it could have just weakened.
    "scripts/give_it_to_god.sh",
    # The logger smoke itself (its subject is in PACKAGE_PATTERNS below).
    "scripts/logger_smoke.py",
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
    """Every path pattern that sends a stack through the full gate."""
    return (
        *ROOT_PATTERNS,
        *(
            f"{package}/{pattern}"
            for package in member_table.package_dirs(members=members)
            for pattern in PACKAGE_PATTERNS
        ),
        # Every member's live tier: the tests only the full gate runs.
        *(f"{tier}/*" for tier in member_table.tier_paths("live", members=members)),
    )


INFRA_PATTERNS: tuple[str, ...] = infra_patterns()
# The gate's own entry point. The justfile as a whole is not a live-stack
# file (most recipes are unrelated), so only a change to THIS recipe counts;
# `changed_files` reports it under this label.
GATE_RECIPE = "container-test"
GATE_RECIPE_LABEL = f"justfile ({GATE_RECIPE} recipe)"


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
            if path == GATE_RECIPE_LABEL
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

    def recipe_at(revision: str) -> str:
        shown = subprocess.run(  # nosec B603 B607 -- git from PATH by design, fixed argv plus one resolved commit
            ["git", "show", f"{revision}:justfile"],
            cwd=repo,
            check=False,
            capture_output=True,
            text=True,
        )
        return recipe_text(shown.stdout, GATE_RECIPE) if shown.returncode == 0 else ""

    merge_base = git("merge-base", "HEAD", base).strip()
    # --no-renames: with rename detection a moved file is reported under its
    # NEW path only, so renaming compose.yaml away would hide that it left.
    # -z: NUL-separated and unquoted. Without it git C-quotes a non-ASCII
    # path, and the quoted form matches no pattern.
    listing = git("diff", "--name-only", "--no-renames", "-z", f"{merge_base}..HEAD")
    files = [name for name in listing.split("\0") if name]
    if "justfile" in files and recipe_at(merge_base) != recipe_at("HEAD"):
        files.append(GATE_RECIPE_LABEL)
    return files


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument(
        "--base", default="origin/main", help="revision the stack is measured against"
    )
    args = parser.parse_args(argv)
    code, message = decide(changed_files(Path.cwd(), args.base))
    print(f"ship-scope: {message}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
