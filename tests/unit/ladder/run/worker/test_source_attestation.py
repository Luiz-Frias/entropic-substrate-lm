"""Source attestation: the package copy of the prefixes is pinned to the bootstrap table,
and `verify_source_tree` refuses a prefix that contributes no path, by name.

The bootstrap table is read from the bootstrap module loaded by file path, because the
bootstrap runs before the package exists on a pod and the package must never import
`scripts/`.
"""

import ast
import re
from pathlib import Path

import pytest

import repo_paths
from entropic_substrate.ladder.run.worker.hardware import SOURCE_PREFIXES, verify_source_tree

_BOOTSTRAP_PATH = repo_paths.REPO_ROOT / "scripts/h_probe_bootstrap.py"
_PAYLOAD = b"verified source\n"
_COMMIT = "a" * 40


def _load_bootstrap_table() -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Read the one literal table at its definition in the bootstrap source."""
    tree = ast.parse(_BOOTSTRAP_PATH.read_text(encoding="utf-8"))
    tables: list[ast.expr] = []
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            try:
                ast.literal_eval(node.value)
            except ValueError:
                continue
            tables.append(node.value)
    assert len(tables) == 1, "the bootstrap must hold exactly one literal table"
    return ast.literal_eval(tables[0])


_FILE_UNDER = {
    "src/entropic_substrate": "src/entropic_substrate/a.py",
    "configs": "configs/a.yaml",
    "scripts": "scripts/a.py",
    "packages": "packages/a/pyproject.toml",
    "pyproject.toml": "pyproject.toml",
    "uv.lock": "uv.lock",
    ".dvc/config": ".dvc/config",
}


def _tree(skip: tuple[str, ...] = ()) -> tuple[str, ...]:
    """One path per prefix, except the skipped ones."""
    return tuple(_FILE_UNDER[prefix] for prefix in SOURCE_PREFIXES if prefix not in skip)


class _Git:
    def __init__(self, paths: tuple[str, ...]) -> None:
        self.paths = paths
        self.calls = 0

    def tree_paths(self, commit: str, prefixes: tuple[str, ...]) -> tuple[str, ...]:
        assert commit == _COMMIT and prefixes == SOURCE_PREFIXES
        self.calls += 1
        return self.paths

    def read_file(self, commit: str, path: str) -> bytes:
        return _PAYLOAD


def _write(root: Path, paths: tuple[str, ...]) -> None:
    for relative in paths:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_PAYLOAD)


def _named(prefix: str) -> str:
    """Escaped and delimited, so 'configs' cannot match inside '.dvc/config'."""
    return re.escape(f"attested prefix {prefix!r}")


def test_package_prefixes_are_the_bootstrap_table_in_content_and_order() -> None:
    table_prefixes = tuple(prefix for prefix, _ in _load_bootstrap_table())
    assert table_prefixes == SOURCE_PREFIXES


def test_populated_tree_passes_and_reads_the_git_tree_once(tmp_path: Path) -> None:
    git = _Git(_tree())
    _write(tmp_path, git.paths)
    verify_source_tree(tmp_path, _COMMIT, git)
    assert git.calls == 1


@pytest.mark.parametrize("prefix", SOURCE_PREFIXES)
def test_a_prefix_with_no_path_on_either_side_is_refused_by_name(
    tmp_path: Path, prefix: str
) -> None:
    git = _Git(_tree(skip=(prefix,)))
    _write(tmp_path, git.paths)
    with pytest.raises(ValueError, match=_named(prefix)) as refusal:
        verify_source_tree(tmp_path, _COMMIT, git)
    assert "bytes" not in str(refusal.value) and "inventory" not in str(refusal.value)
    assert git.calls == 1


def test_the_first_empty_prefix_in_table_order_is_the_one_named(tmp_path: Path) -> None:
    skipped = (SOURCE_PREFIXES[2], SOURCE_PREFIXES[1])
    git = _Git(_tree(skip=skipped))
    _write(tmp_path, git.paths)
    with pytest.raises(ValueError, match=_named(SOURCE_PREFIXES[1])):
        verify_source_tree(tmp_path, _COMMIT, git)


def test_a_tree_with_every_prefix_empty_is_refused_naming_the_first_prefix(
    tmp_path: Path,
) -> None:
    """Contract row 3: zero paths under a prefix is refused even when every prefix is empty,
    so a guard that skips an empty inventory cannot wave this tree through."""
    git = _Git(())
    with pytest.raises(ValueError, match=_named(SOURCE_PREFIXES[0])):
        verify_source_tree(tmp_path, _COMMIT, git)
    assert git.calls == 1


def test_a_nested_prefix_counts_a_path_for_every_prefix_it_sits_under(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existential attribution: one path may populate two nested prefixes."""
    import entropic_substrate.ladder.run.worker.hardware as hardware

    nested = ("tree", "tree/inner")
    monkeypatch.setattr(hardware, "SOURCE_PREFIXES", nested)

    class Nested:
        def tree_paths(self, commit: str, prefixes: tuple[str, ...]) -> tuple[str, ...]:
            assert prefixes == nested
            return ("tree/inner/a.py",)

        def read_file(self, commit: str, path: str) -> bytes:
            return _PAYLOAD

    _write(tmp_path, ("tree/inner/a.py",))
    hardware.verify_source_tree(tmp_path, _COMMIT, Nested())


@pytest.mark.parametrize("prefix", SOURCE_PREFIXES)
def test_a_prefix_populated_in_git_but_absent_on_disk_keeps_the_difference_refusal(
    tmp_path: Path, prefix: str
) -> None:
    git = _Git(_tree())
    _write(tmp_path, _tree(skip=(prefix,)))
    with pytest.raises(ValueError, match="inventory differs"):
        verify_source_tree(tmp_path, _COMMIT, git)


@pytest.mark.parametrize("prefix", SOURCE_PREFIXES)
def test_a_prefix_populated_on_disk_but_absent_in_git_keeps_the_difference_refusal(
    tmp_path: Path, prefix: str
) -> None:
    git = _Git(_tree(skip=(prefix,)))
    _write(tmp_path, _tree())
    with pytest.raises(ValueError, match="inventory differs"):
        verify_source_tree(tmp_path, _COMMIT, git)


def test_no_module_under_src_imports_from_scripts() -> None:
    """The package never imports `scripts/`: the bootstrap runs before it exists."""
    forbidden = {"scripts"} | {
        path.stem for path in (repo_paths.REPO_ROOT / "scripts").glob("*.py")
    }
    hits: list[str] = []
    sources = repo_paths.python_files(repo_paths.source_roots())
    assert sources, "the source scan read no file, so it would pass on nothing"
    for source in sources:
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
                names = [node.module]
            hits.extend(
                f"{source.relative_to(repo_paths.REPO_ROOT)}: {name}"
                for name in names
                if name.split(".")[0] in forbidden
            )
    assert not hits, hits


def test_an_empty_prefix_does_not_preempt_a_byte_drift_refusal(tmp_path: Path) -> None:
    """A prefix empty on both sides must not change which refusal a drifted byte gets."""
    git = _Git(_tree(skip=("configs",)))
    _write(tmp_path, git.paths)
    (tmp_path / "scripts/a.py").write_bytes(b"drifted on disk\n")
    with pytest.raises(ValueError, match="bytes differ") as refusal:
        verify_source_tree(tmp_path, _COMMIT, git)
    assert "scripts/a.py" in str(refusal.value)
    assert "attested prefix" not in str(refusal.value)


def test_a_sibling_prefix_string_does_not_hide_an_empty_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """'config' is a string prefix of 'configs/x.yaml' but not a component prefix of it."""
    import entropic_substrate.ladder.run.worker.hardware as hardware

    siblings = ("config", "configs")
    monkeypatch.setattr(hardware, "SOURCE_PREFIXES", siblings)

    class Siblings:
        def tree_paths(self, commit: str, prefixes: tuple[str, ...]) -> tuple[str, ...]:
            assert prefixes == siblings
            return ("configs/x.yaml",)

        def read_file(self, commit: str, path: str) -> bytes:
            return _PAYLOAD

    _write(tmp_path, ("configs/x.yaml",))
    with pytest.raises(ValueError, match=_named("config")):
        hardware.verify_source_tree(tmp_path, _COMMIT, Siblings())
