"""The kernel's spec modules import the standard library and nothing else, listed by AST.

The lift boundary (plan ruling R14) is that the kernel stands alone: copied out of the workspace
it needs no other member and no installed package. This reads each module's own imports, so a
third-party or workspace import is red by name, whether it is absolute or relative past the
package.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import entropic_kernel.spec as package


def modules() -> list[Path]:
    assert package.__file__ is not None
    return sorted(Path(package.__file__).parent.glob("*.py"))


def imported_roots(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level <= 1, f"{path.name}: a relative import above the package"
            found.add(node.module.split(".")[0] if node.module and not node.level else ".")
    return found


def test_the_spec_modules_import_the_standard_library_and_this_package_only() -> None:
    files = modules()
    assert len(files) >= 6
    stdlib = set(sys.stdlib_module_names)
    outside = {
        path.name: sorted(roots - stdlib - {"."})
        for path in files
        if (roots := imported_roots(path)) - stdlib - {"."}
    }
    assert outside == {}


def test_no_module_imports_the_workspace_namespaces() -> None:
    forbidden = {"entropic_substrate", "entropic_platform"}
    assert {path.name for path in modules() if imported_roots(path) & forbidden} == set()


def test_a_planted_third_party_import_would_be_found(tmp_path: Path) -> None:
    planted = tmp_path / "planted.py"
    planted.write_text("import json\nimport pytest\nfrom . import sibling\n", encoding="utf-8")
    assert imported_roots(planted) == {"json", "pytest", "."}
    assert imported_roots(planted) - set(sys.stdlib_module_names) - {"."} == {"pytest"}
