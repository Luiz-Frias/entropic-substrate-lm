"""The identity pin of ``platform.toml``: the digest of what the file means, not of its bytes.

The platform's pins (the image digest, the pod CLI and its binary, the sentence splitter) are set
from one spec file and read through one strict loader (plan rows C1 and D1). This door pins the
digest of the parsed, frozen value under the kernel's canonical scheme, bound to the family
``platform-spec-v1``. A changed pin turns it red naming both digests; a reformat (spacing,
comments, key order) leaves it green, because the digest is never taken over file bytes.

A lane never edits the pin: a change that moves it is handed to the conductor, who recomputes it
from the loader and records why. The value is the SHA-256 the loader and the scheme write, so it
is re-derivable apart from the shipped code: SHA-256 over the canonical JSON of
``{"family": "platform-spec-v1", "value": <the parsed spec>}``, keys sorted, no spaces.

Every module whose code decides the digest is imported at module level below, as a plain static
import. The commit stage selects this door from a staged edit of a file this folder imports
directly (``suite_stages.door_import_candidates``), so a one-character edit of the scheme, the
loader or the schema cannot slip past the hook; the last test holds the list complete.
"""

from __future__ import annotations

import ast
from pathlib import Path

import member_table

import entropic_kernel.spec.canonical as scheme_module
import entropic_kernel.spec.declared as declared_module
import entropic_kernel.spec.duplicates as duplicates_module
import entropic_kernel.spec.loader as loader_module
import entropic_kernel.spec.refusal as refusal_module
import entropic_platform.spec.schema as schema_module
import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
SPEC_FILE = REPO_ROOT / "platform.toml"

# The ONE pin of this door. A lane never edits it.
_PINNED_PLATFORM_SPEC_DIGEST = (
    "c3c4033435bb1efd0b2d52840c79462b169c0b81062677843ecc8f78e5120b7a"  # pragma: allowlist secret
)
_PINNED_FAMILY = "platform-spec-v1"
_PINNED_SCHEME = "kernel-canonical-json-v1"

# The modules the digest depends on, in the order they are imported above.
_DETERMINING = (
    scheme_module,
    declared_module,
    duplicates_module,
    loader_module,
    refusal_module,
    schema_module,
)


def test_the_committed_platform_spec_digest_is_the_pinned_one() -> None:
    observed = schema_module.digest(schema_module.load(SPEC_FILE))
    assert observed == _PINNED_PLATFORM_SPEC_DIGEST, (
        f"platform.toml digests to {observed}, the pin is {_PINNED_PLATFORM_SPEC_DIGEST}: a pin "
        "in the file changed (or the loader, the schema or the scheme did). Hand it to the "
        "conductor; a lane never edits the pin"
    )


def test_a_reformat_of_the_committed_text_leaves_the_pin_green() -> None:
    """Spacing, comments and blank lines are not part of the value."""
    committed = SPEC_FILE.read_text(encoding="utf-8")
    spaced = "\n".join(
        line.replace(" = ", "   =   ") + "   # noted" if "=" in line else line
        for line in committed.splitlines()
    )
    text = "# leading note\n\n" + spaced.replace("\n[", "\n\n\n[") + "\n"
    assert text != committed
    reformatted = schema_module.load_text(text, file="reformatted.toml")
    assert schema_module.digest(reformatted) == _PINNED_PLATFORM_SPEC_DIGEST


def test_the_family_and_the_scheme_are_the_pinned_names() -> None:
    assert schema_module.FAMILY == _PINNED_FAMILY
    assert scheme_module.SCHEME == _PINNED_SCHEME


def _source_file(dotted: str) -> Path:
    """The one existing source file of a dotted name among the member table's candidates."""
    found = [
        REPO_ROOT / name
        for name in member_table.module_files(dotted)
        if (REPO_ROOT / name).is_file()
    ]
    assert len(found) == 1, f"{dotted}: {found}"
    return found[0]


def _own_imports(dotted: str, roots: frozenset[str]) -> set[str]:
    """The modules under ``roots`` that module ``dotted`` imports, relative imports resolved."""
    path = _source_file(dotted)
    package = dotted if path.name == "__init__.py" else dotted.rpartition(".")[0]
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base = ".".join(parts[: len(parts) - (node.level - 1)])
                module = f"{base}.{node.module}" if node.module else base
            else:
                module = node.module or ""
            names = [module, *(f"{module}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:
            if name.split(".")[0] not in roots:
                continue
            if any(
                (REPO_ROOT / candidate).is_file() for candidate in member_table.module_files(name)
            ):
                found.add(name)
    return found


def _closure(start: str, roots: frozenset[str]) -> set[str]:
    seen: set[str] = set()
    pending = [start]
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        pending.extend(_own_imports(current, roots) - seen)
    return seen


def _imported_here(roots: frozenset[str]) -> set[str]:
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    return {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name.split(".")[0] in roots
    }


def test_every_module_the_digest_depends_on_is_imported_by_this_door() -> None:
    """A module added to the loader's closure must be named here, or the hook would not see it."""
    roots = frozenset(
        root
        for member in member_table.MEMBERS
        if member.name in ("entropic-kernel", "entropic-platform")
        for root in member.import_roots
    )
    closure = _closure(schema_module.__name__, roots)
    assert closure == _imported_here(roots), (
        "the modules the schema reaches, and the ones this file imports, differ: "
        f"{sorted(closure ^ _imported_here(roots))}"
    )
    assert {module.__name__ for module in _DETERMINING} == closure
