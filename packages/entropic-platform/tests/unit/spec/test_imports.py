"""The platform's spec modules import the kernel and the standard library only (plan ruling R14)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import entropic_platform.spec as package


def imported_roots(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add(node.module.split(".")[0] if node.module and not node.level else ".")
    return found


def test_the_spec_modules_import_the_kernel_and_the_standard_library_only() -> None:
    assert package.__file__ is not None
    files = sorted(Path(package.__file__).parent.glob("*.py"))
    assert len(files) >= 2
    allowed = set(sys.stdlib_module_names) | {"entropic_kernel", "."}
    outside = {
        path.name: sorted(roots - allowed)
        for path in files
        if (roots := imported_roots(path)) - allowed
    }
    assert outside == {}
    assert any("entropic_kernel" in imported_roots(path) for path in files)


def test_no_module_imports_the_shared_namespace() -> None:
    assert package.__file__ is not None
    files = sorted(Path(package.__file__).parent.glob("*.py"))
    assert [path.name for path in files if "entropic_substrate" in imported_roots(path)] == []
