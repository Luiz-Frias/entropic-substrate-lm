"""No module is left at an old path to re-export names another member now holds.

Plan "Order of work": forwarders at old import paths ride for exactly one wave, and plan "Tests
refactor", tooth 8, holds the count at zero at every horizon tip. A forwarder here is a module,
other than a package marker, whose every statement is a docstring, an import or ``__all__``, and
at least one of whose first-party imports names a module owned by another member. Both owners come
from the member table (``member_table.owner_of``); nothing is read from a path string.

* A same-member re-export is a design choice this test does not judge: the stable facade
  ``checkpoint_envelope.py`` re-exports two siblings of its own package and is not counted.
* An import counts when ANY of its first-party names resolves to another member. The name is
  resolved to the most specific existing module file (``member_table.module_files``), after a
  relative import is resolved against the importing module's own package.
* An import whose owner cannot be resolved to exactly one member (no file holds the name, or two
  members hold a file for it) is an error naming the site, never counted as same-member. Under
  PEP 420 the shared namespace ``entropic_substrate`` has no marker, so a name that stops there
  is unresolved: treating it as the importer's own member would pass a forwarder silently.
* There is no allowlist. A source file that will not decode or parse is an error naming it.
"""

from __future__ import annotations

import ast
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import member_table
import pytest

import repo_paths

ROOT = repo_paths.REPO_ROOT
FACADE = "src/entropic_substrate/ladder/run/trainer/checkpoint_envelope.py"
MARKER = "__init__.py"


class ForwarderScanError(ValueError):
    """A site the scan cannot judge: it names the file and line, and is never skipped."""


@dataclass
class Scan:
    read: list[str] = field(default_factory=list)
    reexport_only: list[str] = field(default_factory=list)
    forwarders: list[str] = field(default_factory=list)


def _is_reexport_statement(node: ast.stmt) -> bool:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return True
    if isinstance(node, ast.Expr):
        return isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
    if isinstance(node, ast.Assign):
        return all(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets)
    if isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        return isinstance(node.target, ast.Name) and node.target.id == "__all__"
    return False


def _package_of(relative_to_source: Path) -> list[str]:
    """The dotted package a module file sits in: its directory, whatever its own name is."""
    return list(relative_to_source.parent.parts)


def _targets(
    node: ast.Import | ast.ImportFrom, package: list[str], *, site: str
) -> list[list[str]]:
    """The dotted names an import statement asks for, relative imports resolved to absolute."""
    if isinstance(node, ast.Import):
        return [alias.name.split(".") for alias in node.names]
    if node.level:
        up = node.level - 1
        # One dot is the module's own package and each further dot drops one component. The
        # top-level package must survive, so dropping every component is a climb above it too.
        if up >= len(package):
            message = f"{site}: a relative import that climbs above its top-level package"
            raise ForwarderScanError(message)
        base = package[: len(package) - up]
    else:
        base = []
    base = [*base, *(node.module.split(".") if node.module else [])]
    return [[*base, alias.name] if alias.name != "*" else base for alias in node.names]


def _owner_of_name(
    dotted: list[str], *, root: Path, members: Sequence[member_table.Member], site: str
) -> member_table.Member:
    """The one member holding the most specific existing module file along ``dotted``."""
    for length in range(len(dotted), 0, -1):
        name = ".".join(dotted[:length])
        existing = [
            relative
            for relative in member_table.module_files(name, members=members)
            if (root / relative).is_file()
        ]
        if not existing:
            continue
        owners = {member_table.owner_of(relative, members=members).name for relative in existing}
        if len(owners) != 1:
            message = f"{site}: {name!r} is held by {sorted(owners)}, not by exactly one member"
            raise ForwarderScanError(message)
        return member_table.owner_of(existing[0], members=members)
    message = f"{site}: no member holds a module file for {'.'.join(dotted)!r}"
    raise ForwarderScanError(message)


def scan(root: Path, members: Sequence[member_table.Member] = member_table.MEMBERS) -> Scan:
    """Read every member's source root; list the re-export-only modules and the forwarders."""
    first_party = {name for member in members for name in member.import_roots}
    found = Scan()
    for member in members:
        source = root / member.source_root
        for path in repo_paths.python_files([source]):
            relative = path.relative_to(root).as_posix()
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, SyntaxError) as error:
                message = f"{relative}: cannot be read as Python source: {error}"
                raise ForwarderScanError(message) from error
            found.read.append(relative)
            if path.name == MARKER or not all(_is_reexport_statement(n) for n in tree.body):
                continue
            package = _package_of(path.relative_to(source))
            owner = member_table.owner_of(relative, members=members)
            crossing = False
            first_party_import = False
            for node in tree.body:
                if not isinstance(node, (ast.Import, ast.ImportFrom)):
                    continue
                site = f"{relative}:{node.lineno}"
                for dotted in _targets(node, package, site=site):
                    if not dotted or dotted[0] not in first_party:
                        continue
                    first_party_import = True
                    held_by = _owner_of_name(dotted, root=root, members=members, site=site)
                    crossing = crossing or held_by != owner
            if first_party_import:
                found.reexport_only.append(relative)
            if crossing:
                found.forwarders.append(relative)
    return found


def test_the_forwarder_count_is_zero_and_no_allowlist_holds_it_there() -> None:
    assert scan(ROOT).forwarders == []


def test_the_scan_read_past_the_residue_and_judged_the_facade_without_counting_it() -> None:
    found = scan(ROOT)
    assert found.read, "a scan that read no file proves nothing"
    assert any(
        not path.startswith(member_table.MEMBERS[0].source_root + "/") for path in found.read
    )
    assert FACADE in found.reexport_only, "the detector no longer sees the same-member facade"
    assert FACADE not in found.forwarders


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _tree(root: Path) -> str:
    """A scratch workspace: a residue package, a sibling module, and the kernel's marker."""
    residue = member_table.MEMBERS[0].source_root
    kernel = next(m for m in member_table.MEMBERS if m.name == "entropic-kernel")
    _write(root, f"{kernel.source_root}/entropic_kernel/__init__.py", "")
    _write(root, f"{residue}/entropic_substrate/kernel/scratch/__init__.py", "")
    _write(root, f"{residue}/entropic_substrate/kernel/scratch/sibling.py", "VALUE = 1\n")
    return f"{residue}/entropic_substrate/kernel/scratch"


@pytest.mark.parametrize(
    "body",
    [
        '"""A forwarder."""\nfrom entropic_kernel import thing\n\n__all__ = ["thing"]\n',
        "from entropic_kernel import thing\n",
        "import entropic_kernel\n",
        "from __future__ import annotations\n\nfrom entropic_kernel import thing\n",
        '__all__: list[str] = ["thing"]\nfrom entropic_kernel import thing\n',
        '__all__ = []\n__all__ += ["thing"]\nfrom entropic_kernel import thing\n',
        "from entropic_substrate.kernel.scratch import sibling\nfrom entropic_kernel import thing\n",
    ],
    ids=[
        "docstring_and_all",
        "bare_import_from",
        "plain_import",
        "future_import",
        "annotated_all",
        "augmented_all",
        "one_crossing_among_two",
    ],
)
def test_a_reexport_only_module_importing_another_members_name_is_a_forwarder(
    tmp_path: Path, body: str
) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", body)
    assert scan(tmp_path).forwarders == [f"{package}/moved.py"]


@pytest.mark.parametrize(
    "body",
    [
        "from entropic_substrate.kernel.scratch.sibling import VALUE\n\n__all__ = ['VALUE']\n",
        "from entropic_substrate.kernel.scratch import sibling\n",
        "from . import sibling\n",
        "from .sibling import VALUE\n",
        "import os\nimport json\n",
    ],
    ids=["absolute_module", "absolute_package", "relative_module", "relative_name", "stdlib_only"],
)
def test_the_same_module_importing_a_sibling_of_its_own_package_is_not(
    tmp_path: Path, body: str
) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", body)
    assert scan(tmp_path).forwarders == []


def test_a_module_with_any_other_statement_is_not_a_reexport_only_module(tmp_path: Path) -> None:
    package = _tree(tmp_path)
    _write(
        tmp_path,
        f"{package}/moved.py",
        "from entropic_kernel import thing\n\n\ndef wrapper() -> None:\n    thing()\n",
    )
    found = scan(tmp_path)
    assert found.forwarders == []
    assert f"{package}/moved.py" not in found.reexport_only


def test_a_package_marker_is_never_counted(tmp_path: Path) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/__init__.py", "from entropic_kernel import thing\n")
    assert scan(tmp_path).forwarders == []


def test_an_import_no_member_can_answer_is_an_error_naming_the_site(tmp_path: Path) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", "from entropic_substrate.kernel.nowhere import thing\n")
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: no member holds a module file"):
        scan(tmp_path)


def test_a_name_that_stops_at_the_markerless_namespace_is_unresolved_not_same_member(
    tmp_path: Path,
) -> None:
    package = _tree(tmp_path)
    residue = member_table.MEMBERS[0].source_root
    _write(tmp_path, f"{residue}/entropic_substrate/series/inner.py", "VALUE = 1\n")  # no marker
    _write(tmp_path, f"{package}/moved.py", "from entropic_substrate import series\n")
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: no member holds a module file"):
        scan(tmp_path)


def test_a_name_two_members_hold_is_an_error_naming_the_site(tmp_path: Path) -> None:
    package = _tree(tmp_path)
    series = next(m for m in member_table.MEMBERS if m.name == "entropic-series-e")
    _write(
        tmp_path,
        f"{series.source_root}/entropic_substrate/kernel/scratch/sibling.py",
        "VALUE = 2\n",
    )
    _write(
        tmp_path, f"{package}/moved.py", "from entropic_substrate.kernel.scratch import sibling\n"
    )
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: .* is held by"):
        scan(tmp_path)


def test_a_relative_import_above_the_top_package_is_an_error_naming_the_site(
    tmp_path: Path,
) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", "from ..... import thing\n")
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: a relative import that climbs"):
        scan(tmp_path)


def test_a_relative_import_that_removes_the_whole_package_is_an_error_naming_the_site(
    tmp_path: Path,
) -> None:
    """The boundary: the package here has three components, so four dots leave none of them."""
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", "from .... import thing\n")
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: a relative import that climbs"):
        scan(tmp_path)


def test_a_relative_import_that_keeps_the_top_package_is_not_a_climb(tmp_path: Path) -> None:
    """The control for the boundary above: three dots stop at the top-level package itself, so the
    scan goes on to resolve the name and finds no member holding it, which is a different error."""
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/moved.py", "from ... import thing\n")
    with pytest.raises(ForwarderScanError, match=r"moved\.py:1: no member holds a module file"):
        scan(tmp_path)


def test_a_file_that_will_not_parse_is_an_error_naming_it_and_never_skipped(
    tmp_path: Path,
) -> None:
    package = _tree(tmp_path)
    _write(tmp_path, f"{package}/broken.py", "def broken(:\n")
    with pytest.raises(ForwarderScanError, match=r"broken\.py: cannot be read as Python source"):
        scan(tmp_path)
