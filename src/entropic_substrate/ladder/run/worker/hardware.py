"""Measured pod hardware and source-tree provenance.

Split from `entropic_substrate.__legacy.d_ladder_worker_runtime` (design-gate
RULING D-E, conductor 2026-09-22, wf_6d1caf7e-2e6): this is exactly the two
names p4's own moved importers consume, `measure_hardware` and
`verify_source_tree`, plus the `SOURCE_PREFIXES` constant and the two
Protocol helpers each one needs. `build_worker_factory` and
`verify_worker_source` moved to `historical/d_ladder/d_ladder_worker_runtime.py`
in p12 (commit `0177d60`, FOR-1490, P12-WORKER-REMAINDER, 2026-09-25);
`worker_resource_registration` moved to
`entropic_substrate.ladder.run.worker.resource_registration` in p10 (ruling
P10-WORKER-SPLIT, 2026-09-24). The remainder re-exports that name and the
three names below by identity, so its own module-level consumers resolve
unchanged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, cast

from entropic_substrate.kernel.artifacts import read_d1_artifact_bytes

SOURCE_PREFIXES = (
    "src/entropic_substrate",
    "configs",
    "scripts",
    "packages",
    "pyproject.toml",
    "uv.lock",
    ".dvc/config",
)


class _Hardware(Protocol):
    def is_available(self) -> bool: ...
    def device_count(self) -> int: ...
    def get_device_name(self, device: int) -> str: ...


class _GitTree(Protocol):
    def tree_paths(self, revision: str, prefixes: tuple[str, ...]) -> tuple[str, ...]: ...
    def read_file(self, revision: str, path: str) -> bytes | None: ...


def measure_hardware(cuda: object | None = None) -> tuple[str, int]:
    if cuda is None:
        import torch

        cuda = torch.cuda
    runtime = cast(_Hardware, cuda)
    if not runtime.is_available():
        raise ValueError("pod worker requires available CUDA")
    count = runtime.device_count()
    if type(count) is not int or count < 1:
        raise ValueError("CUDA device count must be measured positive")
    names = {runtime.get_device_name(index) for index in range(count)}
    if len(names) != 1 or any(type(name) is not str or not name for name in names):
        raise ValueError("pod worker requires measured homogeneous accelerator models")
    return names.pop(), count


def verify_source_tree(root: Path, commit: str, git: _GitTree) -> None:
    """Compare the image's entire runtime source inventory against committed bytes."""
    expected = set(git.tree_paths(commit, SOURCE_PREFIXES))
    actual: set[str] = set()
    for prefix in SOURCE_PREFIXES:
        selected = root / prefix
        paths = selected.rglob("*") if selected.is_dir() else (selected,)
        for path in paths:
            if "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            if path.is_symlink():
                raise ValueError("image runtime source inventory contains a symlink")
            if path.is_file():
                actual.add(path.relative_to(root).as_posix())
    if actual != expected:
        raise ValueError("image runtime source inventory differs from source commit")
    for path in sorted(actual):
        _, payload, _ = read_d1_artifact_bytes(root, path, label="image source")
        if payload != git.read_file(commit, path):
            raise ValueError(f"image source bytes differ from source commit: {path}")
    # A prefix that contributes no path passes the set equality above when it is empty on
    # both sides. `git ls-tree` drops a pathspec that matches nothing and exits 0
    # (MEASURED 2026-12-02, git 2.56.0: `ls-tree -r --name-only --full-tree HEAD -- uv.lock
    # no-such-prefix` printed only `uv.lock`), so this is judged here. `actual` equals the
    # committed paths at this point. Each prefix is judged on its own, never by partition.
    for prefix in SOURCE_PREFIXES:
        if not any(path == prefix or path.startswith(prefix + "/") for path in actual):
            raise ValueError(f"image runtime source has no path under attested prefix {prefix!r}")
