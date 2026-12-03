"""Standing hygiene of the reader identity door.

* No member file names a path under ``tests/``: a member's bytes are bound into the identity, so
  a comment that names a test file would re-pin the identity whenever that file moves.
* The retired private names and the old family labels appear nowhere in the source tree, the
  tools or the scripts. Two retraction comments in unrelated review modules name a different,
  retired symbol and are the only permitted substring hits, pinned by file and by count.
* Every file this door added is named without a series prefix.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import repo_paths
from entropic_substrate.composition import reader_root

_ROOT = repo_paths.REPO_ROOT
_TEST_PATH = re.compile(r"(?<![A-Za-z0-9_])tests/")
_RETIRED_PRIVATE_NAMES = ("_reader_identity", "_READER_MODULES", "_READER_IDENTITY_LABEL")
_OLD_LABEL_STEMS = ("h-checkpoint-reader", "h-source-reader")

# The only permitted hits of the private-name substring: two RETRACTED comments about a
# different symbol, retired 2026-09-20, in modules outside this door.
_PERMITTED_PRIVATE_NAME_HITS = {
    "src/entropic_substrate/ladder/review/d1_external_analysis_adapter.py": 1,
    "src/entropic_substrate/ladder/review/d1_external_worker.py": 1,
}

_NEW_FILES = (
    "src/entropic_substrate/kernel/identity/reader_manifest.py",
    "src/entropic_substrate/composition/reader_root.py",
    "src/entropic_substrate/composition/reader_members.py",
    "src/entropic_substrate/core/reader_members.py",
    "src/entropic_substrate/kernel/reader_members.py",
    "src/entropic_substrate/ladder/reader_members.py",
    "src/entropic_substrate/composition/entrypoints/pod_worker.py",
)
_SERIES_PREFIXES = re.compile(r"(^|[_/])(h|d1|probe)(_|$|\.)")

# Every .py file that sat in a door directory before this door, by directory. Their series-prefixed
# names are grandfathered (D33 forbids renames); a file added after this door that is not in the
# set must carry a series-neutral name, so a new prefixed file goes red (a standing guard, not a
# one-time diff inspection).
_DOOR_DIRECTORIES = {
    "src/entropic_substrate/kernel/identity": frozenset(
        {"__init__.py", "d1_primitives.py", "factory_attestation.py"}
    ),
    "src/entropic_substrate/composition": frozenset(
        {"__init__.py", "capture_cli.py", "cli.py", "source_cli.py", "span_cli.py"}
    ),
    "src/entropic_substrate/composition/entrypoints": frozenset(
        {
            "__init__.py",
            "__main__.py",
            "cli.py",
            "d1_r2_trainer_mailbox_worker.py",
            "d1_trainer_mailbox_command.py",
            "d1_trainer_process_worker.py",
            "d1_trainer_worker_command.py",
            "embedding_geometry_cli.py",
            "h_analysis_cli.py",
            "h_wave_monitor.py",
            "pod_worker.py",
        }
    ),
}


def member_files(manifests: tuple[object, ...] | None = None) -> list[Path]:
    found: list[Path] = []
    for manifest in reader_root.MANIFESTS if manifests is None else manifests:
        found.extend(manifest.directory / row.path for row in manifest.members)  # type: ignore[attr-defined]
    return found


def paths_naming_tests(files: list[Path]) -> dict[str, list[int]]:
    hits: dict[str, list[int]] = {}
    for file in files:
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
            if _TEST_PATH.search(line):
                hits.setdefault(file.name, []).append(number)
    return hits


def test_no_member_file_names_a_path_under_tests() -> None:
    files = member_files()
    assert len(files) == 57
    assert paths_naming_tests(files) == {}


def test_a_tests_path_added_to_a_member_comment_goes_red(tmp_path: Path) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text("# nothing here\nVALUE = 1\n", encoding="utf-8")
    dirty = tmp_path / "dirty.py"
    dirty.write_text("VALUE = 1  # see tests/unit/x/test_y.py\n", encoding="utf-8")
    assert paths_naming_tests([clean]) == {}
    assert paths_naming_tests([clean, dirty]) == {"dirty.py": [1]}


def test_the_pattern_does_not_fire_on_names_that_merely_end_in_tests() -> None:
    assert _TEST_PATH.search("src/unit_tests/x.py") is None
    assert _TEST_PATH.search("see the tests/ folder") is not None


def _text_candidates(*roots: str) -> list[Path]:
    """Every file under the roots that git tracks or would add: tracked, staged or untracked.

    The acceptance greps read every file on disk, so an untracked note is checked too; only a
    gitignored file is skipped.
    """
    listed = subprocess.run(
        [
            "git",
            "-C",
            str(_ROOT),
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            *roots,
        ],
        check=True,
        capture_output=True,
    ).stdout.decode("utf-8")
    return [_ROOT / rel for rel in listed.split("\0") if rel and (_ROOT / rel).is_file()]


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def test_the_retired_private_names_appear_only_in_the_two_permitted_retractions() -> None:
    counts: dict[str, int] = {}
    for path in _text_candidates("src", "tools"):
        text = _text(path)
        if text is None:
            continue
        total = sum(text.count(name) for name in _RETIRED_PRIVATE_NAMES)
        if total:
            counts[path.relative_to(_ROOT).as_posix()] = total
    assert counts == _PERMITTED_PRIVATE_NAME_HITS


def test_the_old_family_labels_appear_nowhere_in_src_tools_or_scripts() -> None:
    hits = [
        path.relative_to(_ROOT).as_posix()
        for path in _text_candidates("src", "tools", "scripts")
        if any(stem in (_text(path) or "") for stem in _OLD_LABEL_STEMS)
    ]
    assert hits == []


def test_the_files_this_door_added_carry_no_series_prefix() -> None:
    for relative in _NEW_FILES:
        assert (_ROOT / relative).is_file(), relative
        assert _SERIES_PREFIXES.search(relative.removeprefix("src/entropic_substrate/")) is None


def test_a_file_added_to_a_door_directory_carries_no_series_prefix() -> None:
    for directory, pre_door in _DOOR_DIRECTORIES.items():
        added = {path.name for path in (_ROOT / directory).glob("*.py")} - pre_door
        for name in sorted(added):
            assert (
                _SERIES_PREFIXES.search(
                    f"{directory}/{name}".removeprefix("src/entropic_substrate/")
                )
                is None
            ), (
                directory,
                name,
            )
