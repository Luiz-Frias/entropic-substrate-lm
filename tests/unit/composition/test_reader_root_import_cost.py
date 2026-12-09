"""Importing a composition module or an entry composes nothing.

``reader_root`` promises that nothing is composed at import time, and the CLI promises that a
command which reads no reader-bound artifact never pays for the composition. Both are guards on
a cost: ``load_readers`` opens every declared member file through the kernel's artifact reader,
so an import-time call shows up as a call of ``read_d1_artifact_bytes`` while a module is
being imported.

The audit runs in a fresh subprocess so that nothing a test has already imported hides an
import-time call. The counter is installed on the kernel reader BEFORE any composition module
is imported, then every composition module, plus each tool and script that calls
``load_readers``, is imported and the calls are attributed to the module being imported. The
audit also finishes with a control: it composes one layer on purpose and requires the counter
to move, so a counter that cannot see ``reader_root``'s calls fails the audit instead of
passing it silently.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from functools import cache
from pathlib import Path

import repo_paths

_IMPORT_AUDIT = r"""
import importlib
import importlib.util
import json
import pathlib
import pkgutil
import sys

import entropic_substrate.kernel.artifacts as artifacts

calls = []
real = artifacts.read_d1_artifact_bytes


def counting(*args, **kwargs):
    calls.append(1)
    return real(*args, **kwargs)


artifacts.read_d1_artifact_bytes = counting

offenders = []
imported = []


def attribute(name, load):
    before = len(calls)
    load()
    imported.append(name)
    if len(calls) != before:
        offenders.append([name, len(calls) - before])


attribute("reader_root", lambda: importlib.import_module("entropic_substrate.composition.reader_root"))
import entropic_substrate.composition as composition

for info in pkgutil.walk_packages(composition.__path__, "entropic_substrate.composition."):
    attribute(info.name, lambda info=info: importlib.import_module(info.name))

for raw in sys.argv[1:]:
    def load(raw=raw):
        # a script run directly has its own directory first on sys.path
        sys.path.insert(0, str(pathlib.Path(raw).resolve().parent))
        spec = importlib.util.spec_from_file_location("_audited_" + raw.replace("/", "_"), raw)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # dataclasses resolve their module by name
        spec.loader.exec_module(module)
    attribute(raw, load)

from entropic_substrate.composition import reader_root

before = len(calls)
reader_root.layer_digests(reader_root.MANIFESTS[:1])
control = len(calls) - before
print(json.dumps({"offenders": offenders, "imported": imported, "control": control,
                  "control_rows": len(reader_root.MANIFESTS[0].members)}))
"""


def _calls_reader_root(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module == (
            "entropic_substrate.composition.reader_root"
        ):
            return True
    return False


def _outside_src_callers() -> list[str]:
    """The tools and scripts that import the root: each is a process entry too."""
    root = repo_paths.REPO_ROOT
    found = [
        path.relative_to(root).as_posix()
        for folder in ("tools", "scripts")
        for path in sorted((root / folder).glob("*.py"))
        if _calls_reader_root(path)
    ]
    assert found, "no tool or script imports the reader root: the glob or the layout moved"
    return found


@cache
def _run_import_audit() -> dict[str, object]:
    root = repo_paths.REPO_ROOT
    env = {**os.environ, "PYTHONPATH": repo_paths.source_path(root=root)}
    done = subprocess.run(
        [sys.executable, "-c", _IMPORT_AUDIT, *_outside_src_callers()],
        capture_output=True,
        text=True,
        env=env,
        cwd=root,
        check=False,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_importing_the_root_and_every_entry_composes_nothing() -> None:
    result = _run_import_audit()
    assert result["offenders"] == [], (
        "a module composed the reader identity while being imported: " + str(result["offenders"])
    )


def test_the_audit_saw_the_root_the_entries_and_the_callers_outside_src() -> None:
    result = _run_import_audit()
    imported = result["imported"]
    assert isinstance(imported, list)
    assert "reader_root" in imported
    for needed in (
        "entropic_substrate.composition.entrypoints.cli",
        "entropic_substrate.composition.entrypoints.pod_worker",
        "entropic_substrate.composition.wiring.h_tiny_tracer",
    ):
        assert needed in imported, needed
    for caller in _outside_src_callers():
        assert caller in imported, caller


def test_the_counter_sees_the_roots_own_reads() -> None:
    result = _run_import_audit()
    assert result["control_rows"] and result["control"] == result["control_rows"], (
        "the audit's counter did not see reader_root read its declared files, "
        "so a zero above would prove nothing"
    )
