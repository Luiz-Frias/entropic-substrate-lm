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
  RETRACTED 2026-12-09 as a statement about the image build: it measures the export step
  (`Containerfile:57`) only. The project install (`Containerfile:75`) fails; see Amendment 1.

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
`.github/workflows/ci.yaml`; `Containerfile` (superseded for one line by Amendment 1);
`scripts/suite_stages.py` unless a table-driven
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
`CLAUDE.md` files beyond a placeholder the gate needs, if any; any `Containerfile` change
other than the one line of Amendment 1.

## Amendment 1 (2026-12-09): the image build context and the source attestation

This section was added after the slice's main change landed as
`bdcdc9bb90dec6753e02b503c385e9f92625f98e`. Where it differs from the text above, this section
governs. Everything above that it does not name still binds.

### Why

The integration gate check of run `wf_8800a02a-bf2` found that the workspace table breaks the
image build's project install, a consumer no slice owned. The conductor reproduced it.

| context, built with `git archive`                                        | step, uv 0.11.6 (the image's version)  | result                                                                                                                       |
| ------------------------------------------------------------------------ | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| parent tip `e7d39e21`: the `Containerfile`'s own COPY set                | `uv pip install --no-deps --dry-run .` | exit 0 `[M]`                                                                                                                 |
| tip `bdcdc9bb`: the same COPY set                                        | the same                               | exit 1: "`entropic-kernel` references a workspace in `tool.uv.sources` ... but is not a workspace member" `[M]`              |
| tip `bdcdc9bb`: the same COPY set plus `packages/`                       | the same                               | exit 0 `[M]`                                                                                                                 |
| tip `bdcdc9bb` plus `packages/`, real install into a scratch environment | `uv pip install --no-deps .`           | exit 0; the 21 files under `packages/` are untouched; it writes `build/` and `src/entropic_substrate_lm.egg-info` only `[M]` |

uv validates every `{ workspace = true }` source when it parses the root project, before it
resolves anything, so the dev group's seven member rows fail the parse in a context that holds
no `packages/`. The export step at `Containerfile:57` is answered by the lockfile and is
unaffected.

RETRACTED 2026-12-09: the line above that reads "The image's dependency layer is unaffected"
stands for the export step it measured (`Containerfile:57`). It was read, by the conductor, as a
statement about the image build as a whole. The project install at `Containerfile:75` was never
measured before this amendment and it fails.

The break is latent, not live: the freeze forbids a rebuild, the pinned image is addressed by
digest, and no gate builds an image. `just container-build` and `just container-publish` fail at
`bdcdc9bb`.

### Rulings (operator, heard first-hand by the conductor 2026-12-09; settled)

- **Ruling 8, image build.** Asked "The workspace change breaks the image build's install step
  (Containerfile:75, latent under the freeze, reproduced). The fix is a text-only Containerfile
  edit with no rebuild or re-pin. How should M3 repair it?", the operator answered "Full cut now
  in slice 1b (Recommended)". The option read: "Add `COPY packages/ ./packages/` before the
  install step AND add `packages` to the source attestation table in its four places, with the
  test that ties the COPY list to that table (pulled forward from slice 4). One engine fix round
  on slice 1b, conductor commit. The worker then attests everything the image would copy. The
  image is not rebuilt or re-pinned." Plan row D38.
- **Ruling 9, CI line.** Asked whether `.github/workflows/ci.yaml` line 87 may change from
  `uv run --no-sync basedpyright src scripts` to `uv run --no-sync basedpyright`, the operator
  answered "Yes, that one line (Recommended)". Landed by the conductor with its pin in
  `tests/repo/test_suite_tiers.py`, before this amendment. Plan row D39. Not lane work.

The freeze is untouched by both: no image is built, pulled, re-pinned or published, and no pod
is created. The grant covers this one `Containerfile` edit. Any other byte of that file is a
DECISION.

### Measured state (conductor, at `bdcdc9bb` unless a row says otherwise)

- `Containerfile`: `COPY pyproject.toml uv.lock ./` (`:56`), the export step (`:57`),
  `COPY src/ ./src/` (`:63`), `COPY configs/ ./configs/` (`:64`), `COPY scripts/ ./scripts/`
  (`:65`), `COPY .dvc/config ./.dvc/config` (`:70`),
  `COPY models/field-pphi-v1.pt ./models/field-pphi-v1.pt` (`:74`), the project install (`:75`),
  `ENV PYTHONPATH=/app/src` (`:77`). `:33` is a `COPY --from=` of the uv binary, not a context
  copy.
- `.containerignore` excludes `models/` with one exception line, `.claude/`, `**/.venv`, `.git`
  and caches. It does not exclude `packages`.
- The attestation table is stated twice and pinned equal:
  - `scripts/h_probe_bootstrap.py:24` `SOURCE_ATTESTATION`, six rows of prefix and required
    files, with `PREFIXES` and `REQUIRED` derived at `:35-36`. The script is standalone and
    imports nothing first-party.
  - `src/entropic_substrate/ladder/run/worker/hardware.py:24` `SOURCE_PREFIXES`, the same six
    prefixes, read by `verify_source_tree` (`:62`), which compares the image's files under each
    prefix against the commit's tree, refuses symlinks, compares bytes, and refuses a prefix
    that contributes no path.
  - `tests/unit/ladder/run/worker/test_source_attestation.py:79` pins the two equal in content
    and order; its `_FILE_UNDER` map (`:38`) holds one path per prefix.
  - `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py:409` names the values, under the
    docstring "The only test that names values; M3 edits exactly this one", and asserts four
    required files.
  - `src/entropic_substrate/historical/d_ladder/d_ladder_worker_runtime.py:42` re-exports
    `SOURCE_PREFIXES`; `tests/unit/historical/d_ladder/test_d_ladder_worker_runtime.py:40`
    reads it.
- `hardware.py` is NOT a hashed reader member. It is an exclusion row of
  `src/entropic_substrate/ladder/reader_members.py:170`, one of the four judgment rows that carry
  `reviewed_digest` (plan row D35, guard G3). `tests/architecture/test_reader_import_review.py`
  fails on a byte change of the file with a re-review message. Those digests enter no digest of
  the reader identity, so `_PINNED_MANIFEST_DIGEST` does not move.
- In the scratch environment after the real install: the only first-party distribution is
  `entropic-substrate-lm`; with `PYTHONPATH` at the context's `src`, `entropic_substrate.kernel`
  resolves, and `entropic_kernel`, `entropic_platform` and `entropic_substrate.cli` do NOT
  `[M]`. An image built from the amended file would copy the members and still not import them.
  No module imports a member today.

### Contract (settled; the design gate adjudicates the shape inside it)

1. **One `Containerfile` line.** `COPY packages/ ./packages/` joins the source layer after the
   `scripts/` copy and before the project install, with a comment that records the measurement
   above. No other byte of the file changes.
2. **One attestation row, stated in both places.** `packages` joins `SOURCE_ATTESTATION` and
   `SOURCE_PREFIXES`, same position in both. The conductor's recommendation: directly after
   `scripts`, mirroring the copy order, with no required file, because the tree comparison
   already refuses a missing or extra file under the prefix and the bootstrap cannot read the
   member table. The design gate may rule a different position or a required set; it says why.
3. **The value-naming test and the fixtures follow**, in the same change: the one test that
   names values, the `_FILE_UNDER` map, and every positional use of the prefixes that the new
   row shifts.
4. **A standing test ties the copy list to the table**, in a new file with a series-neutral
   name under `tests/repo/`. Read from the files, never from a second literal list:
   - every attested prefix lies under a context `COPY` source, and that copy precedes the
     project install;
   - every context `COPY` source is an attested prefix, or covers attested prefixes that between
     them hold every tracked file under it, or is a named payload exception (today exactly
     `models/field-pphi-v1.pt`), each exception with its reason in the test;
   - every member directory of `scripts/member_table.py` lies under a copied and attested
     prefix;
   - the ignore file excludes no path under an attested prefix.
5. **The failure itself is a test.** A hermetic CPU test builds the context the copy list
   describes from tracked files and runs the install step's resolution against it, with no
   network and no time bound. It is RED at `bdcdc9bb` with uv's message naming a workspace
   member and GREEN with the new line. If no offline form of the step exists under the uv on
   the gate's PATH, that is a DECISION with the measurement, never a skip. Say which uv version
   ran and whether the image's 0.11.6 and the checkout's uv agree on the parse.
6. **A typed placeholder for the gap that stays open.** The members are copied and attested but
   not importable in a built image, and nothing imports them yet. A standing test goes RED the
   moment any member's source root holds a module with code (anything beyond an empty package
   marker or a docstring-only one) while the `Containerfile` neither installs that member nor
   puts its source root on `PYTHONPATH`. Its message names the remedy and the owning ticket,
   FOR-1899 (filed 2026-12-09 under horizon M4). Choosing between installing the members
   and extending `PYTHONPATH` belongs to the horizon that moves the first module.
7. **The re-review under D32 is the conductor's.** The lane edits `hardware.py` and does NOT
   edit `src/entropic_substrate/ladder/reader_members.py`. The staged tree therefore carries one
   expected cause of red, the changed digest of `run/worker/hardware.py`, which shows as two
   node ids (design-gate item 3, ruled below). The conductor reviews the diff, writes the dated
   row and its digest, and lands them in the hand-off commit. A red from any other cause is not
   expected and is reported as such.

### Touch-set for this amendment

`Containerfile` (one line and its comment); `scripts/h_probe_bootstrap.py`;
`src/entropic_substrate/ladder/run/worker/hardware.py`;
`tests/unit/ladder/run/worker/test_source_attestation.py`;
`tests/unit/historical/d_ladder/test_h_probe_bootstrap.py`; any other test that names the six
prefixes positionally; the new test file under `tests/repo/`; `scripts/suite_stages.py` floor
rows only if a new tier appears (none is expected); `scripts/ship_scope.py` only if the recon
shows the scope guard misses one of these paths.

Added by the design-gate rulings below: `.containerignore` (one line and its comment);
`tests/repo/test_subprocess_env_hygiene.py` (one exact-match allowlist entry and its arms);
`tests/unit/historical/d_ladder/test_d_ladder_worker_runtime.py` (one path in its tree).

Not touched by the lane: `src/entropic_substrate/ladder/reader_members.py`,
`.github/workflows/ci.yaml`, `.pre-commit-config.yaml`, any other byte of `.containerignore`,
`tests/suite_plugin.py`, any hashed reader member, `src/entropic_substrate/kernel/runtime/config.py`,
`docs/`, `.claude/`.

### Guard teeth for this amendment (each RED, each restored byte-identical)

- delete the new `COPY` line: the tie test and the install test go RED;
- move the new `COPY` line below the project install: the tie test goes RED;
- delete the `packages` row from the bootstrap table only: the equality pin and the tie test go
  RED;
- delete it from `SOURCE_PREFIXES` only: the equality pin goes RED;
- add `packages/` to the ignore file: the tie test goes RED;
- add a second context `COPY` of an unattested directory: the tie test goes RED;
- plant one function in a member's package marker: the placeholder test goes RED, and stays
  GREEN for a docstring-only marker;
- `verify_source_tree`: a tree that lacks every path under `packages` is refused by name, and
  an extra file under `packages` is refused (the parametrized cases must cover the new row,
  shown by their collected ids).

### Recon questions for this amendment

1. Every reader of `PREFIXES`, `REQUIRED`, `SOURCE_ATTESTATION` and `SOURCE_PREFIXES`, and every
   other literal list of source prefixes on the host or the pod side (the bundle builder, the
   git provenance adapters, the image publication capture). For each: does it need `packages`?
2. Does anything under `packages/` break `verify_source_tree` today: a symlink, a tracked file
   the ignore file would drop from the context, a file the install step writes?
3. Which tests index the prefixes by position, and which of them the new row shifts.
4. Does `scripts/ship_scope.py` already select the full gate for a changed `Containerfile`,
   `scripts/h_probe_bootstrap.py` and `ladder/run/worker/hardware.py`? Quote the rows.
5. Is there an offline form of the install step's resolution for contract item 5, and how long
   does it take on this host?

### Handoff for this amendment

The slice's main change is already committed. The implement stage does this amendment only,
test first, stages exactly its touched paths, saves `git diff --cached --binary` to
`/tmp/m3-handoff/m3-s1b-a1.patch` (that path is confirmed; `/tmp` is a working directory of the
conductor's session), runs the offline gate once and quotes its tail, accounts for the expected
red as design-gate item 3 rules below, runs `uv run --no-sync lint-imports` on its own, runs the
live gate once (the scope guard selects it for a `Containerfile` change), and
returns DECISION beginning `HUB-HANDOFF` with: the staged paths, the collected counts before and
after, each mutation arm with its observed RED, the sha256 of the staged `hardware.py`, and the
uv version the install test ran under. The conductor lands one commit with the D32 row and
resumes.

### Rulings on the design gate's three items (conductor, 2026-12-09; settled)

Run `wf_6a72d948-5cd` stopped at the design gate with three items. The conductor checked each
against the tree at `bb9eba75` before ruling. None moves a frozen contract; each is reversible
before publish. The gate's thirteen constraints bind as written, with the two notes at the end.

- **Item 1, build residue under the new attested prefix: ACCEPTED.** `[M]` every synced checkout
  holds 28 untracked files, four under each `packages/<member>/src/<dist>.egg-info/`;
  `.containerignore` has no line for them (`.gitignore:9` does); both build recipes upload the
  working checkout as the context (`justfile:301`, `:309`); the pod judges `/app`, and
  `verify_source_tree` skips only `__pycache__` and `.pyc`. `[R, design gate's probe]` the real
  `verify_source_tree` with the one prefix `packages` REFUSED this checkout and PASSED its
  control. So the cut as first written would build an image that refuses its own attestation.
  Remedy: one `.containerignore` line, `**/*.egg-info`, with a comment that records this
  measurement; `.dockerignore` is a symlink to that file, so the byte-parity pin holds. The tie
  test gains a hermetic row: for every member directory under a copied attested prefix, the
  synthetic path `<source_root>/<dist>.egg-info/PKG-INFO` is excluded by the ignore file. Arm:
  delete the line, RED. The file is conductor-committed: the lane stages it. Rejected: a skip in
  `verify_source_tree` (weakens the attestation and widens the re-review); building only from a
  clean export (changes the publish ceremony). Other cache classes that a tool could write
  under `packages` are not measured present and go to the second-pass bucket (FOR-1901).
- **Item 2, the install test against the standing uv-subprocess guard: ACCEPTED.** `[M]`
  `tests/repo/test_subprocess_env_hygiene.py` refuses any test argv that starts with `uv`
  (FOR-1618: `uv run` re-syncs the shared environment under the suite). The guard's base block
  stays. It gains an exact-match allowlist of one entry, the new test file, admitted only for a
  `pip install` argv that carries `--dry-run`, never `run`, `sync`, `lock`, `add` or `remove`,
  with its reason beside it. No spelling that dodges the pattern. Arms: a `uv run` argv in the
  allowlisted file is still RED; a uv argv in any other test file is still RED; the allowlisted
  argv without `--dry-run` is RED. The install test must also show the checkout's environment
  untouched by its run.
- **Item 3, the expected red at the hand-off: ACCEPTED.** `[M]` `clean()` at
  `tests/architecture/test_reader_import_review.py:210` includes `digest_changed`, so one byte
  change of `hardware.py` turns two node ids RED from one cause:
  `TestTheLiveReaders::test_g3_the_four_judgment_rows_match_their_reviewed_digest` and
  `TestTheLiveReaders::test_the_whole_live_review_is_clean`; and the check stage runs
  `--maxfail=1` (`scripts/suite_stages.py:83`), so its tail cannot show the absence of another
  red. Acceptance row A18 reads: exactly the nodes whose failure is
  `digest_changed == {"ladder.run.worker.hardware"}` with every other review field empty. The
  lane runs the configured offline gate string once, byte for byte, and quotes its tail; proves
  the single cause from the review result; then runs the same stage once more with those two
  ids deselected, `uv run python scripts/suite_stages.py run check -- --deselect <id1>
  --deselect <id2>` under the worker cap, which must be green; and runs
  `uv run --no-sync lint-imports` on its own.

Notes on the constraints. First, constraint 9 says no uv 0.11.6 binary exists locally: one does,
under mise's installs, and the conductor's `[M]` rows above ran it. The lane still measures only
the uv on its PATH, fetches nothing, and reports the 0.11.6 side as relayed. Second, the stale
comments the change leaves behind (`Containerfile:61-62` and
`src/entropic_substrate/kernel/runtime/config.py:279`) are not edited here: the first is a byte
of a file under an operator grant of one line, the second may be a hashed reader member. Both
are FOR-1902.

Follow-ups filed, none in this slice: FOR-1900 (pin uv to the image's tag, so the install
test's instrument is the image's), FOR-1901 (cache classes under attested prefixes), FOR-1902
(the two stale comments).
