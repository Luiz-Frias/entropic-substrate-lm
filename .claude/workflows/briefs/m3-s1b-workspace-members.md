# m3-s1b-workspace-members (FOR-1893): seven members and the residue under one lockfile

Slice 1b of horizon M3 (umbrella FOR-1732), contracts `uv-workspace` and
`shared-namespace-proof`. Arch mode. It stacks on slice 1a (FOR-1897), which made
`entropic_substrate` a PEP 420 namespace. Every anchor below was measured by the conductor at
the parent tip `e7d39e219fbb9b4022bed997e81223ce5fc91387` on 2026-12-08 unless a line says
`[R]` (relayed from a read-only scout at trunk `2e7fb341`, in files slice 1a did not touch) or
`[S]` (measured on a scratch export of the trunk with seven toy members, not on this tree).
Anything not measured is a question for recon.

## Why

The plan's end state is a uv workspace whose members are walls inside one modular monolith:
one lockfile, one version, one composition root (rulings R5, R14, R24). Nothing can move into a
member until the members exist, resolve together, and are seen by every gate. This slice
creates the seven members empty, teaches each path-anchored config about them, and proves that
the import root five of them share resolves under import-linter, basedpyright, deptry and
pytest. It moves no existing module.

## Rulings (operator, heard first-hand by the conductor; settled, do not re-raise)

- **R14, naming.** `entropic-kernel` imports as `entropic_kernel` and `entropic-platform` as
  `entropic_platform`. `entropic-core`, `entropic-series-e`, `entropic-series-d`,
  `entropic-series-h` and `entropic-cli` stay under `entropic_substrate`
  (`entropic_substrate.core`, `entropic_substrate.series.<id>`, `entropic_substrate.cli`).
- **D26, the namespace stays shared, with one named limit.** Asked "D26, given the workspace is
  a modular monolith (one lockfile, one version, only kernel and platform ever lifted): how
  should deptry's blind spot inside the shared namespace close?", the operator answered:
  "Accept, bind by contract (Recommended)". deptry polices third-party imports everywhere and
  the two liftable roots fully; inside `entropic_substrate` it cannot attribute a module to a
  distribution, and that is accepted. Cross-member imports inside the namespace are bound by
  import-linter contracts (slice 4, FOR-1896). No other dependency checker is added.
- **D36.** PEP 420, no `__init__.py` at `entropic_substrate/` in any contributing directory;
  the image smoke masks the image's own copy. Landed in slice 1a.
- **D37, the hook line.** `.pre-commit-config.yaml:148` reads
  `files: ^(src/entropic_substrate/|packages/[^/]+/src/|scripts/)` at this slice's start: the
  conductor applied the one ruled line in the commit that carries this brief. The lane does
  not edit that file.
- **R24.** One version for the whole workspace. Every member's version equals the root's.
- **Worker cap.** Every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`.
- **Freeze (R12, R25).** No image rebuild or re-pin; `Containerfile` is not edited.

## Rulings (conductor; settled for this slice)

- **Members join the root `dev` dependency group through workspace sources.** Measured `[S]`
  with a real install into a throwaway environment: CI's own line,
  `uv pip install -e . --group dev` (`.github/workflows/ci.yaml:70`), then writes one
  `__editable__` path file per member and no copy under `site-packages`, so no path entry
  holds an owned root beside third-party code and the path bootstrap of slice 1a has nothing
  to refuse. RETRACTED 2026-12-08: the conductor's earlier reading of a `--dry-run` listing as
  "non-editable"; the dry run's notation does not say which, the real install does. Whether
  plain `uv sync --all-groups` (the engine's install command and the worktree ceremony)
  installs them the same way is a recon question; `uv sync --all-packages --all-groups` does
  `[S]`.
- **One build backend.** Members use the root's backend and requirements
  (`setuptools>=69`, `wheel`, src layout). No new build requirement.
- **Empty members declare only what they import.** Measured `[S]`: a member that declares a
  dependency it does not use yet fails its own deptry gate with DEP002. The dependency edges
  of the plan's topology table arrive with the code that uses them.
- **Nothing lands under a subpackage the residue still owns.** Measured `[S]`: a file at
  `packages/entropic-core/src/entropic_substrate/core/<x>.py` is not importable while
  `src/entropic_substrate/core/__init__.py` exists, because a regular package's first
  directory wins whole. `entropic-core` therefore ships no module under
  `entropic_substrate/core/` in this slice. What the smallest truthful empty `entropic-core`
  holds is for the design gate, under this constraint; the exit record will say that core
  contributes no directory until horizon M4 moves `core` whole.
- **Test kinds.** Each member declares the `unit` kind only. The `identity` kind stays with
  the residue: `identity_door_folder` (`scripts/suite_stages.py:313`) raises when a second
  member declares it.
- **The CI type-check line is the conductor's and the operator's.** `ci.yaml:87` runs
  `basedpyright src scripts`, which never sees `packages/`. The lane does not edit `ci.yaml`;
  it reports the exact line it needs.
- **Carried findings of slice 1a land here**, each test first, each with a mutation arm (run
  `wf_fd96bc70-240`; all minor):
  1. `scripts/ship_scope.py:99` watches only the `container-test` recipe (`GATE_RECIPE`). A
     change to the `logger-smoke-image` recipe must select the full gate too.
  2. The image smoke prints PASS with and without the mask; unmasked it imports the image's
     own copy `[R, adversarial lens]`. `scripts/logger_smoke.py` must refuse, loudly and by
     name, when a module it probes was loaded from outside the mounted source roots, so that
     removing the mask turns the smoke itself RED. The text pin in
     `tests/repo/test_namespace_root.py` stays.
  3. No test pins that `tests/conftest.py` derives the owned roots from
     `scripts/member_table.py`, and no test pins the static import in
     `src/entropic_substrate/kernel/runtime/paths.py:45`.
  4. `tests/import_isolation.py`: a relative `sys.path` entry kept by the prune can hold a
     stale finder in `sys.path_importer_cache` (measured by the local CodeRabbit pass on
     CPython 3.12.15). Invalidate the import caches at the end of the prune, with a regression
     case that primes the finder first.

## Measured state

- The member table, `scripts/member_table.py:57-67`, holds one row: `residue`, source root
  `src`, import roots `("entropic_substrate",)`, tests root `tests`, all eight kinds. `Member`
  (`:47-54`) is a frozen slotted dataclass of `name`, `source_root`, `import_roots`,
  `tests_root`, `kinds`. `tests/repo/test_member_table.py` already builds a synthetic
  `packages/entropic-kernel` member with source root `packages/entropic-kernel/src` and tests
  under `packages/entropic-kernel/tests/unit` `[R]`, so that shape is the anticipated one.
- `tests/repo/test_scope_patterns.py` turns RED by design for a new member row until each of
  these names it (function line numbers measured at the parent tip):
  - `:147` the `logger-smoke-image` recipe mounts `/{source_root}:/app/{source_root}:ro`;
  - `:203` `[tool.basedpyright] include` holds the source root (`pyproject.toml:168`,
    `include = ["src", "scripts"]`);
  - `:212` the basedpyright hook pattern matches `{package}/module.py` (already true, D37);
  - `:227` `.importlinter` `root_packages` (`.importlinter:38-39`) and ruff
    `known-first-party` (`pyproject.toml:145`) hold every import root;
  - `:238` ruff `src` (`pyproject.toml:123`) holds the source root and the tests root;
  - `:247` pytest `testpaths` (`pyproject.toml:206`) holds the tests root.
- `tests/repo/test_packaging_identity.py:116` pins `include == ["src", "scripts"]` exactly.
  It conflicts with the `:203` rule above and moves with it; `:75` (`find_cfg`) stays.
- `tests/repo/test_collected_floor.py:52-61`, `FLOOR_TIERS`, has one floor per declared tier
  and asserts the two key sets are equal `[R]`; each new tier needs a row. Collected at the
  parent tip: unit 9741, repo 1336, integration 467, architecture 630, e2e 67, fault 80, live
  28, identity 13 `[R, run wf_fd96bc70-240]`.
- `scripts/wire_family_catalog.py:60`, `ROOTS = ("scripts", "src", "tools")`;
  `tests/repo/test_wire_family_catalog.py:643-647` requires every member's source root in it
  `[R]`. The catalog JSON is generated and regenerates when a root is added.
- `scripts/ship_scope.py:45-64`, `ROOT_PATTERNS`, matches `pyproject.toml` and `uv.lock`
  exactly; `packages/<member>/pyproject.toml` matches nothing `[R]`. A member's dependency
  change would take the static gate.
- `tests/architecture/test_no_old_prefix.py:51`,
  `LANDED_TOP_SEGMENTS = {"kernel", "core", "ladder", "historical", "composition"}`: an import
  or a string constant `entropic_substrate.<seg>` with any other first segment is an old
  address. `entropic_substrate.cli` and `entropic_substrate.series` are new first segments.
  `:61`, `PY_SUBJECT_DIRS`, walks `src`, `tests`, `scripts`, `tools`, `notebooks` only.
- `justfile`: `typecheck` (`:126`) runs `basedpyright src scripts`; `audit` (`:131-132`) runs
  `deptry src notebooks` and `bandit ... -r src`; `test-all` (`:190`) runs with
  `PYTHONPATH=src`; `logger-smoke-image` is at `:331`. None is table-driven.
- The image smoke, `scripts/logger_smoke.py`: `probe` (`:164`), `run` (`:184`), `image_ref`
  (`:202`). The image sets `PYTHONPATH=/app/src` (`Containerfile:77`), so a member mounted at
  `/app/packages/<m>/src` is not importable in the container unless the recipe says so.
- Release: `release-please-config.json` has one package row and one extra file (the
  `uv.lock` row for the root project); `tests/repo/test_release_please_config.py` pins one
  package row and that the version has no Python-source home.
- Shared-namespace spike `[S]`, tools as locked (uv 0.13.5, import-linter 2.13 with grimp
  3.15, basedpyright 1.39.9 and hook 1.40.1, deptry 0.25.1, pytest 9.1.1, Python 3.12.15):
  - `uv lock` added seven members in 1.9 s; `uv sync --all-packages --all-groups` exit 0.
  - The interpreter saw six directories for `entropic_substrate` and three for
    `entropic_substrate.series`.
  - import-linter with `root_packages = entropic_substrate` unchanged analysed every
    directory; with `entropic_kernel` and `entropic_platform` added, each of four planted
    cross-member imports went BROKEN and each revert KEPT.
  - basedpyright reported seven of seven deliberate type errors on names imported across
    directories, both directions, and five of five through the commit hook's own environment.
  - pytest resolved every directory from the root, from three member directories, and under
    `env -i` with no activated environment.
  - deptry: an undeclared `torch` in the kernel and an undeclared `entropic_substrate` in the
    platform each exit 1. A namespace member importing its own module is reported DEP003
    unless `known_first_party = ["entropic_substrate"]` or `--experimental-namespace-package`
    is set; with either, an undeclared import of another member in the namespace exits 0.
- The image's dependency layer is unaffected `[S]`: `uv export --frozen --no-dev --group
  deploy --prune torch --no-emit-project` on a workspace lock, with members in the dev group
  and no member directory present, yields the same 494 requirement lines as the trunk.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **Seven members, one lockfile.** `[tool.uv.workspace]` in the root `pyproject.toml` names
   `packages/*`. Exactly these directories exist under `packages/`: `entropic-kernel`,
   `entropic-platform`, `entropic-core`, `entropic-series-e`, `entropic-series-d`,
   `entropic-series-h`, `entropic-cli`. `uv.lock` is regenerated by `uv lock`, never
   hand-edited, and lists eight first-party distributions at one version.
2. **Each member is a row.** `scripts/member_table.py` gains one row per member; every config
   that `tests/repo/test_scope_patterns.py` derives from the table names it; every table-driven
   gate (stage table, floors, wire-family roots, ship scope) sees it. No member row is a
   promise the tree does not keep: `tests/repo/test_member_table.py` stays green.
3. **Each empty member has a gate that runs from its own directory.** With cwd set to the
   member directory and no activated environment, its tests, its deptry run and its type check
   pass and exercise at least one real assertion about the member (its import root resolves
   to the member's own directory; its public surface is the declared `__all__`).
4. **The shared namespace is proven under each of the four tools, as standing tests with both
   arms.** For import-linter, basedpyright, deptry and pytest: a test that shows the tool
   resolving a name in a member's directory from the residue and from another member, and a
   mutation arm that shows the same test RED when the resolution is broken. The deptry test
   also pins the named limit of D26 as an expected outcome, citing the plan row, so that a
   deptry release that closes the gap is noticed.
5. **The two liftable roots are import roots the contracts can see.** `.importlinter`
   `root_packages` names `entropic_kernel` and `entropic_platform` beside
   `entropic_substrate`. The ban contract itself is slice 4.
6. **No existing module moves, and no reader member changes.** The diff adds `packages/**`,
   edits config and tests, and edits the scripts named in the touch-set. `src/entropic_substrate`
   is untouched except by carried finding 3 if it needs a source edit (it should not).
7. **The carried findings are closed** as ruled above.

## Touch-set

- `pyproject.toml`, `uv.lock` (regenerated)
- `packages/<member>/pyproject.toml`, `packages/<member>/src/**`, `packages/<member>/tests/**`
  for the seven members (new)
- `scripts/member_table.py`
- `.importlinter` (the `root_packages` list only; the stale header and the ban contract are
  slice 4's)
- `justfile` (`typecheck`, `audit`, `test-all`, `logger-smoke-image` and their comments)
- `scripts/wire_family_catalog.py` (`ROOTS`) and the regenerated `scripts/wire_family_catalog.json`
- `scripts/ship_scope.py`, `scripts/logger_smoke.py`
- `release-please-config.json`
- `tests/conftest.py`, `tests/import_isolation.py`
- `tests/architecture/test_no_old_prefix.py` (the landed-segment set only; its walk roots are
  slice 2's)
- `tests/repo/test_scope_patterns.py`, `tests/repo/test_packaging_identity.py`,
  `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py`,
  `tests/repo/test_release_please_config.py`, `tests/repo/test_ship_scope.py`,
  `tests/repo/test_logger_smoke.py`, `tests/repo/test_import_isolation.py`,
  `tests/repo/test_namespace_root.py`, `tests/repo/test_wire_family_catalog.py`
- new tests for contract rows 3 and 4 under `tests/architecture/` or `tests/repo/`

Not touched: any reader member; `tests/suite_plugin.py`; `.pre-commit-config.yaml`;
`.github/workflows/ci.yaml`; `Containerfile`; `scripts/suite_stages.py` unless a table-driven
function there proves wrong for a member row, which is a DECISION; `tests/support/repo_paths.py`
and every other walker that hard-codes a root (slice 2, FOR-1894); `platform.toml` and the
spec loader (slice 3); anything under `.claude/workflows/` and `docs/plans/`.

## Tracer bullet (pytest, CPU)

RED first, by a direct test run: add the `entropic-kernel` row to the member table with
nothing else, and show `tests/repo/test_scope_patterns.py` and `tests/repo/test_member_table.py`
naming each config that does not know the member. Then land the member and each config until
they are GREEN. Repeat the same shape once for a namespace-sharing member (`entropic-cli`),
which adds the old-address segment and the four-tool proof. Then the remaining five members.

## Guard teeth (mutation, each RED, each restored byte-identical; both arms)

- remove one member's source root from basedpyright `include`: the scope test goes RED;
- drop `entropic_kernel` from `.importlinter` `root_packages`: the scope test goes RED;
- plant an `__init__.py` at `packages/entropic-cli/src/entropic_substrate/`: the namespace
  test of slice 1a goes RED, and the four-tool proof's runtime arm goes RED;
- give one member a version that differs from the root's: a test goes RED;
- in each of the four tool proofs, break the resolution (for basedpyright, replace the
  cross-directory import with an unresolved name; for import-linter, remove the member's
  directory from the graph's reach; for deptry, declare nothing and import a third-party
  module; for pytest, drop the member's source root from the path): each proof goes RED;
- remove the mask mount from the smoke recipe: the smoke's own refusal goes RED (carried
  finding 2), shown by a hermetic test of `scripts/logger_smoke.py` with a planted foreign
  copy, since the container is run once and only through the recipe;
- change the `logger-smoke-image` recipe text: the scope guard selects the full gate;
- replace the conftest's table derivation with a literal: a test goes RED;
- replace the static import in `paths.py` with a `sys.modules` lookup: a test goes RED;
- the happy path stays GREEN with every guard in place.

## Recon questions

- Does plain `uv sync --all-groups` install every member once the members are in the root
  `dev` group, and does it leave one path file per member? Measure in a throwaway copy, never
  by re-syncing this environment.
- Does setuptools build a member whose `src` holds no package at all, and what does `uv sync`
  write for it? This decides the empty shape of `entropic-core`.
- Which further tests enumerate the member table and would go RED or silently skip for a
  member whose tests root holds one kind only (`tests/repo/test_suite_stages.py`,
  `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_tiers.py`)?
- Does the post-commit export stage see member source roots (`source_paths`,
  `scripts/suite_stages.py`) and does the path bootstrap prune the checkout's seven new
  editable entries in an export? Show it with the stage's own export, as slice 1a did.
- What does the dead-code report (`scripts/dead_code_report.py`) derive from the table, and
  does an empty member change its output?
- Does `bandit -r src` need the member roots, and does `[tool.bandit] exclude_dirs`
  (`pyproject.toml:186`) exclude `packages/<m>/tests`?

## Handoff

`pyproject.toml`, `uv.lock`, `.importlinter`, `justfile` and the release files are hub files
the conductor commits. This slice uses the hand-off protocol for the whole change set, as
slice 1a did: implement everything, prove RED and GREEN and every mutation arm locally, STAGE
the whole change set, save `git diff --cached --binary` to `/tmp/m3-handoff/m3-s1b.patch`,
run `just check`, the live gate and a post-commit style run on an export of the staged tree,
quote each tail, and return status DECISION beginning with the literal marker `HUB-HANDOFF`.
The conductor lands one commit and resumes. Publishing is deferred.

Every suite runs under the host suite lock and with the worker cap. One suite at a time,
nothing else beside it. Exit 75 means queued. A wall-clock failure outside the diff in
`tests/architecture/test_cold_import.py`, the CLI help tests or the watchdog tests is the known
class of FOR-1852 and FOR-1890: cite it, rerun once, never touch a bound.

## Out of scope

Moving any module into a member (M4 onward); the import ban contract and the `.importlinter`
header (FOR-1896); walkers, the two-root path helper, the residue ratchet, the file ceiling
and the FOR-1898 decision (FOR-1894); the spec loader and `platform.toml` (FOR-1895); member
`CLAUDE.md` files beyond a placeholder the gate needs, if any; any `Containerfile` change.
