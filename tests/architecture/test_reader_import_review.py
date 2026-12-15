"""The non-member import review (operator ruling D32), recomputed by AST on every run.

A module a reader member imports directly is either itself a member, because its bytes can
change an artifact the reader writes or admits, or a recorded exclusion with a reason from
a closed vocabulary. Membership and exclusions are read from the layer manifests, never
from a list in this file. The review walks EVERY import node of every member: module level,
inside functions, and inside ``TYPE_CHECKING`` blocks. It runs per family: a checkpoint
member's target must be a checkpoint member or an exclusion, and a source member's target
must be a source member or an exclusion, so a source member that came to depend on a
checkpoint-only module would be caught, because the source id would not bind it.

The review goes RED on: an unclassified target, an exclusion no member imports, an exclusion
whose file is missing, and an exclusion that is also a member.

An exclusion is a claim about what members USE from a module, so three role-change guards bind
the use and not the file (operator ruling, 2026-12-02, "Yes, all three"):

* G1 use-surface pin. Each row declares ``names``, every name any member binds from the module
  (an alias contributes the original name). The review recomputes it and fails in both
  directions. A member that binds the excluded module itself (``import module``, ``from
  package import module``, ``from module import *``) is refused by name, because its use
  surface cannot be enumerated.
* G2 kind check. A ``port`` row's names must each resolve, by AST of the excluded file, to a
  class with ``Protocol`` among its bases. A ``names-only vocabulary`` row's names must each
  resolve to a module-level assignment of a literal or to an Enum class holding only member
  assignments. The value module that carries the identity type is the one named exemption.
* G3 review digest. Exactly four judgment rows carry ``reviewed_digest``, the SHA-256 of the
  file as last reviewed under D32. A changed file fails with the re-review message below.
  These digests enter no digest of the reader identity and never void evidence.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pytest

import repo_paths
from entropic_substrate.composition import reader_root
from entropic_substrate.kernel.identity import reader_manifest as rm

_ROOT_NAME = "entropic_substrate"
# Every member's portion of the root package: a bound name is a module when any portion holds it.
_PACKAGE = repo_paths.package_dirs(_ROOT_NAME)

# The four rows whose verdict hangs on a judgment, and so carry a review digest.
_LIVE_DIGEST_ROWS = frozenset(
    {
        "ladder.capture.resource.resource_meter_runtime",
        "ladder.run.campaign.d1_operator_values",
        "ladder.run.worker.d1_predecessor_loader",
        "ladder.run.worker.hardware",
    }
)
# The one port-category row whose names are a value type and its constructor refusal, not a
# Protocol: the kernel value module that defines the identity the readers are handed.
_LIVE_KIND_EXEMPT = frozenset({"kernel.identity.reader_manifest"})

DIGEST_MESSAGE = (
    "re-review this row under ruling D32 (docs/plans/series-plugin-topology.plan.md, register) "
    "and update the digest with a dated reason in the row; a verdict of MEMBER goes to the "
    "operator"
)


PackageDirs = Path | Sequence[Path]


def _is_module(dotted: str, package_dir: PackageDirs, root_name: str) -> bool:
    parts = dotted.split(".")
    if parts[0] != root_name:
        return False
    portions = (package_dir,) if isinstance(package_dir, Path) else tuple(package_dir)
    for portion in portions:
        base = portion.joinpath(*parts[1:])
        if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file():
            return True
    return False


@dataclass(frozen=True)
class Binding:
    """One first-party name an import binds: ``name`` is None when the module itself is bound."""

    module: str
    name: str | None
    line: int


def _bindings(file: Path, dotted: str, package_dir: PackageDirs, root_name: str) -> list[Binding]:
    """Every first-party binding one file's import nodes make, at any depth."""
    package = dotted if file.name == "__init__.py" else dotted.rpartition(".")[0]
    found: list[Binding] = []
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.extend(Binding(alias.name, None, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")
                if node.level - 1 > len(base) - 1:
                    raise AssertionError(f"{file} climbs above the root package")
                base = base[: len(base) - (node.level - 1)]
                module = ".".join([*base, *([node.module] if node.module else [])])
            else:
                module = node.module or ""
            for alias in node.names:
                candidate = f"{module}.{alias.name}"
                if alias.name == "*":
                    found.append(Binding(module, "*", node.lineno))
                elif _is_module(candidate, package_dir, root_name):
                    found.append(Binding(candidate, None, node.lineno))
                else:
                    found.append(Binding(module, alias.name, node.lineno))
    return [item for item in found if item.module.split(".")[0] == root_name]


def _targets_of(file: Path, dotted: str, package_dir: PackageDirs, root_name: str) -> set[str]:
    """Every first-party module one file imports, as dotted names under ``root_name``."""
    return {item.module for item in _bindings(file, dotted, package_dir, root_name)}


# ------------------------------------------------------------------ G2: kind of a declared name


def _base_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _is_literal(node: ast.expr | None) -> bool:
    """A str, int or bytes constant, a tuple or frozenset of them, or a ``Literal[...]`` alias."""
    if isinstance(node, ast.Constant):
        return type(node.value) in (str, int, bytes)
    if isinstance(node, ast.Tuple):
        return all(_is_literal(item) for item in node.elts)
    if isinstance(node, ast.Call):
        func = node.func
        if not (isinstance(func, ast.Name) and func.id == "frozenset") or len(node.args) != 1:
            return False
        inner = node.args[0]
        return isinstance(inner, (ast.Tuple, ast.Set, ast.List)) and all(
            _is_literal(item) for item in inner.elts
        )
    if isinstance(node, ast.Subscript):
        # a closed set of labels written as a type alias: ``Name = Literal["a", "b"]``
        return _base_name(node.value) == "Literal" and _is_literal(node.slice)
    return False


def _is_enum_of_members(node: ast.ClassDef) -> bool:
    if not node.bases or any(_base_name(base) not in {"Enum", "StrEnum"} for base in node.bases):
        return False
    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    return all(isinstance(item, (ast.Assign, ast.AnnAssign)) for item in body)


def _kind_failures(row: rm.ExclusionRow, file: Path, exempt: bool) -> set[str]:
    """Names of a ``port`` or ``names-only vocabulary`` row that are not what the category says."""
    if exempt or row.category not in {"port", "names-only vocabulary"}:
        return set()
    classes: dict[str, ast.ClassDef] = {}
    values: dict[str, ast.expr | None] = {}
    for node in ast.parse(file.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.ClassDef):
            classes[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            values[node.target.id] = node.value
    failed: set[str] = set()
    for name in row.names:
        if row.category == "port":
            cls = classes.get(name)
            ok = cls is not None and any(_base_name(base) == "Protocol" for base in cls.bases)
        else:
            cls = classes.get(name)
            ok = _is_enum_of_members(cls) if cls is not None else _is_literal(values.get(name))
        if not ok:
            failed.add(name)
    return failed


# ------------------------------------------------------------------------------- the review


@dataclass
class Review:
    unclassified: dict[str, set[str]] = field(default_factory=dict)
    stale: set[str] = field(default_factory=set)
    missing: set[str] = field(default_factory=set)
    both: set[str] = field(default_factory=set)
    surface_undeclared: dict[str, set[str]] = field(default_factory=dict)
    surface_unused: dict[str, set[str]] = field(default_factory=dict)
    module_bound: set[str] = field(default_factory=set)
    kind: set[str] = field(default_factory=set)
    digest_changed: set[str] = field(default_factory=set)
    digest_rows_extra: set[str] = field(default_factory=set)
    digest_rows_missing: set[str] = field(default_factory=set)

    def clean(self) -> bool:
        return not (
            self.unclassified
            or self.stale
            or self.missing
            or self.both
            or self.surface_undeclared
            or self.surface_unused
            or self.module_bound
            or self.kind
            or self.digest_changed
            or self.digest_rows_extra
            or self.digest_rows_missing
        )


def review(
    manifests: tuple[rm.LayerManifest, ...],
    package_dir: PackageDirs,
    root_name: str,
    *,
    digest_rows: frozenset[str] = frozenset(),
    kind_exempt: frozenset[str] = frozenset(),
) -> Review:
    result = Review()
    members: dict[str, set[str]] = {family: set() for family in rm.FAMILIES}
    files: list[tuple[str, Path, tuple[str, ...]]] = []
    exclusions: dict[str, tuple[rm.ExclusionRow, Path]] = {}
    for manifest in manifests:
        for row in manifest.members:
            name = rm.derive_member_name(manifest.layer, row.path)
            files.append((name, manifest.directory / row.path, row.families))
            for family in row.families:
                members[family].add(name)
        for excluded in manifest.exclusions:
            exclusions[rm.derive_member_name(manifest.layer, excluded.path)] = (
                excluded,
                manifest.directory / excluded.path,
            )
    result.missing = {name for name, (_, file) in exclusions.items() if not file.is_file()}
    result.both = set(exclusions) & {name for name, _, _ in files}
    imported: set[str] = set()
    used: dict[str, set[str]] = {name: set() for name in exclusions}
    prefix = f"{root_name}."
    for name, file, families in files:
        bindings = _bindings(file, f"{root_name}.{name}", package_dir, root_name)
        targets = {item.module.removeprefix(prefix) for item in bindings}
        targets.discard(name)
        imported |= targets
        for item in bindings:
            target = item.module.removeprefix(prefix)
            if target not in exclusions or target == name:
                continue
            if item.name is None or item.name == "*":
                how = "star import" if item.name == "*" else "binds the module itself"
                result.module_bound.add(f"{name}:{item.line} {how} -> {target}")
            else:
                used[target].add(item.name)
        for family in families:
            allowed = members[family] | set(exclusions)
            for target in sorted(targets - allowed):
                result.unclassified.setdefault(f"{family}:{name}", set()).add(target)
    result.stale = set(exclusions) - imported
    for name, (row, file) in exclusions.items():
        if name in result.missing:
            continue
        declared = set(row.names)
        if used[name] - declared:
            result.surface_undeclared[name] = used[name] - declared
        if declared - used[name] and name not in result.stale:
            result.surface_unused[name] = declared - used[name]
        result.kind |= {f"{name}:{item}" for item in _kind_failures(row, file, name in kind_exempt)}
        if row.reviewed_digest is not None and (
            hashlib.sha256(file.read_bytes()).hexdigest() != row.reviewed_digest
        ):
            result.digest_changed.add(name)
    carrying = {name for name, (row, _) in exclusions.items() if row.reviewed_digest is not None}
    result.digest_rows_extra = carrying - digest_rows
    result.digest_rows_missing = digest_rows - carrying
    return result


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


_BASE_IMPORTS = "from fake.beta import two\nfrom fake.beta.helper import HELP\n"


def _tree(tmp_path: Path) -> tuple[Path, tuple[rm.LayerManifest, ...]]:
    """A two-layer fake package: alpha.one imports beta.two and the name HELP of beta.helper."""
    package = tmp_path / "fake"
    _write(package / "alpha" / "__init__.py", "")
    _write(package / "beta" / "__init__.py", "")
    _write(package / "alpha" / "one.py", _BASE_IMPORTS)
    _write(package / "beta" / "two.py", "VALUE = 1\n")
    _write(package / "beta" / "helper.py", "HELP = 1\n")
    alpha = rm.LayerManifest(
        "alpha", package / "alpha", (rm.MemberRow("one.py", rm.BOTH_FAMILIES),)
    )
    beta = rm.LayerManifest(
        "beta",
        package / "beta",
        (rm.MemberRow("two.py", rm.BOTH_FAMILIES),),
        (rm.ExclusionRow("helper.py", "names-only vocabulary", "a label", names=("HELP",)),),
    )
    return package, (alpha, beta)


def _with_exclusion(beta: rm.LayerManifest, **changes: object) -> rm.LayerManifest:
    row = dataclasses.replace(beta.exclusions[0], **changes)
    return rm.LayerManifest("beta", beta.directory, beta.members, (row,))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestTheLiveReaders:
    def test_every_direct_first_party_import_of_every_member_is_a_member_or_an_exclusion(
        self,
    ) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME)
        assert result.unclassified == {}
        assert result.stale == set()
        assert result.missing == set()
        assert result.both == set()

    def test_the_review_found_real_imports(self) -> None:
        imported = {
            target
            for manifest in reader_root.MANIFESTS
            for row in manifest.members
            for target in _targets_of(
                manifest.directory / row.path,
                f"{_ROOT_NAME}.{rm.derive_member_name(manifest.layer, row.path)}",
                _PACKAGE,
                _ROOT_NAME,
            )
        }
        assert f"{_ROOT_NAME}.kernel.artifacts" in imported
        assert f"{_ROOT_NAME}.core.sentence.records" in imported
        assert len(imported) > 40

    def test_the_source_family_imports_nothing_outside_the_source_family_and_the_exclusions(
        self,
    ) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME)
        assert [key for key in result.unclassified if key.startswith(rm.SOURCE_FAMILY)] == []

    def test_every_exclusion_names_a_regular_file_and_a_reason(self) -> None:
        for manifest in reader_root.MANIFESTS:
            for row in manifest.exclusions:
                assert (manifest.directory / row.path).is_file()
                assert row.reason.strip()
                assert row.category in rm.EXCLUSION_CATEGORIES

    def test_g1_every_declared_use_surface_is_exactly_what_the_members_bind(self) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME)
        assert result.surface_undeclared == {}, "a member binds a name the row does not declare"
        assert result.surface_unused == {}, "a row declares a name no member binds"

    def test_g1_no_member_binds_an_excluded_module_itself(self) -> None:
        assert review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME).module_bound == set()

    def test_g1_covers_all_twenty_rows_including_the_kernel_value_module(self) -> None:
        rows = {
            rm.derive_member_name(manifest.layer, row.path)
            for manifest in reader_root.MANIFESTS
            for row in manifest.exclusions
        }
        assert len(rows) == 20
        assert "kernel.identity.reader_manifest" in rows

    def test_g2_every_port_and_vocabulary_row_names_what_its_category_says(self) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME, kind_exempt=_LIVE_KIND_EXEMPT)
        assert result.kind == set()

    def test_g2_the_exemption_is_one_named_row_and_nothing_else(self) -> None:
        rows = {
            rm.derive_member_name(manifest.layer, row.path): row
            for manifest in reader_root.MANIFESTS
            for row in manifest.exclusions
        }
        assert _LIVE_KIND_EXEMPT == {"kernel.identity.reader_manifest"}
        assert rows["kernel.identity.reader_manifest"].category == "port"
        without = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME)
        assert {item.partition(":")[0] for item in without.kind} == _LIVE_KIND_EXEMPT

    def test_g3_the_four_judgment_rows_match_their_reviewed_digest(self) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME, digest_rows=_LIVE_DIGEST_ROWS)
        assert result.digest_changed == set(), DIGEST_MESSAGE

    def test_g3_exactly_the_four_judgment_rows_carry_a_digest(self) -> None:
        result = review(reader_root.MANIFESTS, _PACKAGE, _ROOT_NAME, digest_rows=_LIVE_DIGEST_ROWS)
        assert result.digest_rows_extra == set()
        assert result.digest_rows_missing == set()

    def test_the_whole_live_review_is_clean(self) -> None:
        assert review(
            reader_root.MANIFESTS,
            _PACKAGE,
            _ROOT_NAME,
            digest_rows=_LIVE_DIGEST_ROWS,
            kind_exempt=_LIVE_KIND_EXEMPT,
        ).clean()


class TestTheReviewHasTeeth:
    def test_the_fake_tree_is_clean(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        assert review(manifests, package, "fake").clean()

    def test_a_new_non_member_import_goes_red(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "extra.py", "X = 1\n")
        one = package / "alpha" / "one.py"
        one.write_text(one.read_text() + "from fake.beta.extra import X\n", encoding="utf-8")
        result = review(manifests, package, "fake")
        assert result.unclassified == {
            f"{rm.CHECKPOINT_FAMILY}:alpha.one": {"beta.extra"},
            f"{rm.SOURCE_FAMILY}:alpha.one": {"beta.extra"},
        }

    def test_an_import_inside_a_function_is_seen(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "extra.py", "X = 1\n")
        _write(
            package / "alpha" / "one.py",
            _BASE_IMPORTS + "\n\ndef late() -> None:\n    from fake.beta.extra import X\n",
        )
        assert review(manifests, package, "fake").unclassified != {}

    def test_an_import_under_a_type_checking_block_is_seen(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "extra.py", "X = 1\n")
        _write(
            package / "alpha" / "one.py",
            "from typing import TYPE_CHECKING\n"
            + _BASE_IMPORTS
            + "if TYPE_CHECKING:\n    from fake.beta.extra import X\n",
        )
        assert review(manifests, package, "fake").unclassified != {}

    def test_a_relative_import_is_resolved_and_seen(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "alpha" / "side.py", "X = 1\n")
        _write(package / "alpha" / "one.py", _BASE_IMPORTS + "from . import side\n")
        result = review(manifests, package, "fake")
        assert result.unclassified[f"{rm.CHECKPOINT_FAMILY}:alpha.one"] == {"alpha.side"}

    def test_a_bare_root_package_import_is_an_unknown_target(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "alpha" / "one.py", _BASE_IMPORTS + "import fake\n")
        result = review(manifests, package, "fake")
        assert result.unclassified[f"{rm.CHECKPOINT_FAMILY}:alpha.one"] == {"fake"}

    def test_deleting_a_live_exclusion_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        without = rm.LayerManifest("beta", beta.directory, beta.members, ())
        result = review((alpha, without), package, "fake")
        assert result.unclassified[f"{rm.CHECKPOINT_FAMILY}:alpha.one"] == {"beta.helper"}

    def test_a_stale_exclusion_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        _write(package / "beta" / "unused.py", "X = 1\n")
        stale = rm.LayerManifest(
            "beta",
            beta.directory,
            beta.members,
            (
                *beta.exclusions,
                rm.ExclusionRow("unused.py", "names-only vocabulary", "a label", names=("X",)),
            ),
        )
        assert review((alpha, stale), package, "fake").stale == {"beta.unused"}

    def test_an_exclusion_naming_a_missing_file_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        gone = rm.LayerManifest(
            "beta",
            beta.directory,
            beta.members,
            (rm.ExclusionRow("gone.py", "port", "a port", names=("X",)), *beta.exclusions),
        )
        assert review((alpha, gone), package, "fake").missing == {"beta.gone"}

    def test_a_source_member_importing_a_checkpoint_only_member_goes_red(
        self, tmp_path: Path
    ) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        narrowed = rm.LayerManifest(
            "beta",
            beta.directory,
            (rm.MemberRow("two.py", rm.CHECKPOINT_ONLY),),
            beta.exclusions,
        )
        result = review((alpha, narrowed), package, "fake")
        assert result.unclassified == {f"{rm.SOURCE_FAMILY}:alpha.one": {"beta.two"}}

    def test_an_exclusion_that_is_also_a_member_across_layers_cannot_exist(self) -> None:
        with pytest.raises(ValueError, match="both member and exclusion"):
            rm.LayerManifest(
                "beta",
                Path("/x"),
                (rm.MemberRow("two.py", rm.BOTH_FAMILIES),),
                (rm.ExclusionRow("two.py", "port", "a port", names=("X",)),),
            )


class TestG1TheUseSurfaceHasTeeth:
    def test_a_second_name_from_an_excluded_module_goes_red(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "helper.py", "HELP = 1\nMORE = 2\n")
        _write(
            package / "alpha" / "one.py",
            "from fake.beta import two\nfrom fake.beta.helper import HELP, MORE\n",
        )
        assert review(manifests, package, "fake").surface_undeclared == {"beta.helper": {"MORE"}}

    def test_a_declared_name_nobody_uses_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        wider = _with_exclusion(beta, names=("HELP", "UNUSED"))
        _write(package / "beta" / "helper.py", "HELP = 1\nUNUSED = 2\n")
        assert review((alpha, wider), package, "fake").surface_unused == {"beta.helper": {"UNUSED"}}

    def test_an_alias_contributes_the_original_name(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(
            package / "alpha" / "one.py",
            "from fake.beta import two\nfrom fake.beta.helper import HELP as renamed\n",
        )
        assert review(manifests, package, "fake").clean()

    def test_a_name_bound_in_a_function_or_under_type_checking_counts(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "helper.py", "HELP = 1\nLATE = 2\nTYPED = 3\n")
        _write(
            package / "alpha" / "one.py",
            "from typing import TYPE_CHECKING\nfrom fake.beta import two\n"
            "from fake.beta.helper import HELP\n"
            "if TYPE_CHECKING:\n    from fake.beta.helper import TYPED\n\n\n"
            "def late() -> None:\n    from fake.beta.helper import LATE\n",
        )
        assert review(manifests, package, "fake").surface_undeclared == {
            "beta.helper": {"LATE", "TYPED"}
        }

    @pytest.mark.parametrize(
        "line",
        [
            "import fake.beta.helper",
            "from fake.beta import helper",
            "from fake.beta import helper as h",
            "from fake.beta.helper import *",
        ],
    )
    def test_a_member_binding_the_excluded_module_itself_is_refused_by_name(
        self, tmp_path: Path, line: str
    ) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "alpha" / "one.py", f"from fake.beta import two\n{line}\n")
        refused = review(manifests, package, "fake").module_bound
        assert len(refused) == 1
        assert "alpha.one:2" in next(iter(refused))
        assert "beta.helper" in next(iter(refused))

    def test_a_member_binding_a_member_module_is_not_refused(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        assert review(manifests, package, "fake").module_bound == set()


class TestG2TheKindCheckHasTeeth:
    @staticmethod
    def _port_tree(tmp_path: Path, source: str) -> tuple[Path, tuple[rm.LayerManifest, ...]]:
        package, (alpha, beta) = _tree(tmp_path)
        _write(package / "beta" / "helper.py", source)
        return package, (alpha, _with_exclusion(beta, category="port", names=("HELP",)))

    def test_a_protocol_class_is_a_port(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(
            tmp_path, "from typing import Protocol\n\n\nclass HELP(Protocol):\n    ...\n"
        )
        assert review(manifests, package, "fake").kind == set()

    def test_a_generic_protocol_class_is_a_port(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(
            tmp_path,
            "import typing\n\n\nclass HELP(typing.Protocol[int]):\n    ...\n",
        )
        assert review(manifests, package, "fake").kind == set()

    def test_a_declared_port_turned_into_a_plain_class_goes_red(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(tmp_path, "class HELP:\n    ...\n")
        assert review(manifests, package, "fake").kind == {"beta.helper:HELP"}

    def test_a_declared_port_that_is_not_a_class_goes_red(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(tmp_path, "HELP = 1\n")
        assert review(manifests, package, "fake").kind == {"beta.helper:HELP"}

    def test_a_declared_name_the_file_does_not_define_goes_red(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(tmp_path, "from typing import Protocol\n")
        assert review(manifests, package, "fake").kind == {"beta.helper:HELP"}

    def test_the_named_exemption_skips_only_the_named_row(self, tmp_path: Path) -> None:
        package, manifests = self._port_tree(tmp_path, "class HELP:\n    ...\n")
        exempt = review(manifests, package, "fake", kind_exempt=frozenset({"beta.helper"}))
        assert exempt.kind == set()
        other = review(manifests, package, "fake", kind_exempt=frozenset({"beta.other"}))
        assert other.kind == {"beta.helper:HELP"}

    @staticmethod
    def _vocab(tmp_path: Path, source: str) -> Review:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "helper.py", source)
        return review(manifests, package, "fake")

    @pytest.mark.parametrize(
        "source",
        [
            "HELP = 'label'\n",
            "HELP = 7\n",
            "HELP = b'label'\n",
            "from typing import Final\nHELP: Final = 'label'\n",
            "HELP = ('a', 'b')\n",
            "HELP = frozenset({'a', 'b'})\n",
            "HELP = frozenset(('a', 'b'))\n",
            "from typing import Literal\nHELP = Literal['a', 'b']\n",
            "from enum import StrEnum\n\n\nclass HELP(StrEnum):\n    A = 'a'\n    B = 'b'\n",
            'import enum\n\n\nclass HELP(enum.Enum):\n    """Doc."""\n\n    A = 1\n',
        ],
    )
    def test_a_literal_or_a_plain_enum_is_a_vocabulary(self, tmp_path: Path, source: str) -> None:
        assert self._vocab(tmp_path, source).kind == set()

    def test_an_enum_given_a_method_goes_red(self, tmp_path: Path) -> None:
        source = (
            "from enum import StrEnum\n\n\nclass HELP(StrEnum):\n    A = 'a'\n\n"
            "    def shout(self) -> str:\n        return self.value.upper()\n"
        )
        assert self._vocab(tmp_path, source).kind == {"beta.helper:HELP"}

    def test_a_class_with_a_foreign_base_goes_red(self, tmp_path: Path) -> None:
        assert self._vocab(tmp_path, "class HELP(dict):\n    A = 'a'\n").kind == {
            "beta.helper:HELP"
        }

    @pytest.mark.parametrize(
        "source",
        [
            "HELP = ['a']\n",
            "HELP = {'a': 1}\n",
            "HELP = 1.5\n",
            "HELP = None\n",
            "HELP = compute()\n",
            "HELP = ('a', compute())\n",
            "def HELP() -> None:\n    ...\n",
        ],
    )
    def test_anything_but_a_literal_goes_red(self, tmp_path: Path, source: str) -> None:
        assert self._vocab(tmp_path, source).kind == {"beta.helper:HELP"}

    def test_other_categories_are_not_kind_checked(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        _write(package / "beta" / "helper.py", "def HELP() -> None:\n    ...\n")
        logging_row = _with_exclusion(beta, category="logging")
        assert review((alpha, logging_row), package, "fake").kind == set()


class TestG3TheReviewDigestHasTeeth:
    def test_a_matching_digest_on_an_expected_row_is_clean(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        carrying = _with_exclusion(beta, reviewed_digest=_sha(package / "beta" / "helper.py"))
        result = review((alpha, carrying), package, "fake", digest_rows=frozenset({"beta.helper"}))
        assert result.clean()

    def test_one_changed_byte_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        carrying = _with_exclusion(beta, reviewed_digest=_sha(package / "beta" / "helper.py"))
        _write(package / "beta" / "helper.py", "HELP = 2\n")
        result = review((alpha, carrying), package, "fake", digest_rows=frozenset({"beta.helper"}))
        assert result.digest_changed == {"beta.helper"}

    def test_a_file_without_a_digest_row_stays_green_when_it_changes(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        _write(package / "beta" / "helper.py", "HELP = 2\n")
        assert review(manifests, package, "fake").clean()

    def test_dropping_a_digest_from_a_judgment_row_goes_red(self, tmp_path: Path) -> None:
        package, manifests = _tree(tmp_path)
        result = review(manifests, package, "fake", digest_rows=frozenset({"beta.helper"}))
        assert result.digest_rows_missing == {"beta.helper"}

    def test_a_digest_on_any_other_row_goes_red(self, tmp_path: Path) -> None:
        package, (alpha, beta) = _tree(tmp_path)
        carrying = _with_exclusion(beta, reviewed_digest=_sha(package / "beta" / "helper.py"))
        result = review((alpha, carrying), package, "fake")
        assert result.digest_rows_extra == {"beta.helper"}

    def test_the_message_tells_the_reviewer_what_to_do(self) -> None:
        assert DIGEST_MESSAGE.startswith("re-review this row under ruling D32")
        assert "docs/plans/series-plugin-topology.plan.md" in DIGEST_MESSAGE
        assert "dated reason" in DIGEST_MESSAGE
        assert "MEMBER goes to the operator" in DIGEST_MESSAGE
