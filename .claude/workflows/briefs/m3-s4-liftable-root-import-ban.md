# m3-s4-liftable-root-import-ban (FOR-1896): the two liftable roots never import the shared namespace

Horizon M3, slice 4. Parent tip `b9e7375b852db469e34fd345f7294a6333de2cd1`
(`refactor/workspace/m3-ratchets`, CERTIFIED and VALIDATED by run `wf_72e72e6c-527`).
Vehicle: arch cascade, publish deferred, hub hand-off: `.importlinter` is a hub file the
conductor commits.

Markers: `[M]` measured by the conductor at the parent tip, `[R]` relayed.

## Why

Plan ruling R14: `entropic_kernel` imports the standard library only, `entropic_platform`
depends on no other workspace member than the kernel, and neither ever imports
`entropic_substrate`. That ban is the lift boundary. The horizon's exit says "the liftable-root
import ban is in force" and its oracle says "the import ban red under mutation". Today the two
roots are empty packages and nothing forbids the import; slice 3 puts the first code into both,
so the ban lands before it.

This slice was planned to carry three things. Two have left it: the `Containerfile` COPY
attestation test went to slice 1b by operator ruling 8, and the nested `CLAUDE.md` sentinel is
a measurement the conductor makes, not lane work.

## Rulings (settled; do not re-raise)

Every ruling for this slice is in this file. If a stage needs one that is not here, it stops
with DECISION; the conductor writes it here before anything resumes.

- **Operator rulings in the plan register** (`docs/plans/series-plugin-topology.plan.md`): R14
  (the lift boundary), R2 (one registry in the composition root is the only place a string
  import is legal), D26, D33 and R27, D36 to D39.
- **Worker cap** (operator, 2026-12-05, heard first-hand: "Allow the 4-worker cap
  (Recommended)"): every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`. No
  bound, timeout or retry count changes.
- **Conductor, this slice:**
  1. "Standard library only" for the kernel is horizon M4's exit, not this slice's. This slice
     forbids first-party imports across the lift boundary and nothing about third parties.
  2. The kernel also never imports `entropic_platform`: the platform depends on the kernel,
     never the reverse. It is true today and costs one line of contract.
  3. `.importlinter` is conductor-committed. The lane stages its change, never commits it.
  4. The header of `.importlinter` is rewritten in this slice. It says the file is edited only
     at two named points of an older sprint, and it has been edited since by ruling (slice 1b
     added two root packages). A measured claim that still holds stays, with its measurement;
     a claim that no longer holds is retracted in place with a dated RETRACTED line (house rule
     4), never silently dropped.
  5. The naming rule is a standing test since slice 2b
     (`tests/repo/test_series_neutral_names.py`). Every name this lane writes, planted file
     names included, carries no series token.
  6. A member's tests collect and pass when the member directory is copied out alone; the
     standing lift arms stay green.
  7. The live gate is judged at the launch checkout, by the validation stage and the publish
     recipe. A stage in an isolation worktree does not run `just container-test`, copies no
     payload, and cannot judge the integration tier.
  8. Per-tree post-commit records are pruned to branch tips; a record missing later for an
     intermediate commit is not a finding. "No time bound" means no assertion on elapsed time.

## Measured state

- `.importlinter` `[M]`: `root_packages` are `entropic_substrate`, `entropic_kernel` and
  `entropic_platform`; `include_external_packages = True`; three contracts: `landed-layers`
  (layers), `core-forbids-external-io` (forbidden), `mlflow-only-from-adapter` (forbidden, one
  `ignore_imports` line). No contract names either liftable root as a source. `lint-imports`
  at the parent tip: 3 kept, 0 broken, 466 files analyzed `[R, validator of slice 2b]`.
- The header `[M]`: it opens "p0-contract-pin (design-gate rulings D1/D2, DN-P1 2026-09-17)",
  says the file "is edited ONLY here and at p13", and names a "SECOND AND LAST EDIT". It also
  records two measurements worth keeping: import-linter 2.13 breaks a contract on a listed
  layer that does not exist unless the layer is optional, and a string-only
  `importlib.import_module` shim leaves the layers contract green.
- The liftable roots `[M]`: `packages/entropic-kernel/src/entropic_kernel/__init__.py` and
  `packages/entropic-platform/src/entropic_platform/__init__.py`, each a docstring, a future
  import and an empty `__all__`.
- An earlier scratch measurement `[R, FOR-1896, 2026-12-05]`: import-linter 2.13 went BROKEN on
  each of four planted cross-member imports and KEPT on each revert.
- The string form `[M]`: `tests/architecture/test_string_import_ban.py` reads every member's
  source root since slice 2a, and its live scan is bound to those roots since `a684b5e1`. A
  string import planted in a liftable root turned it RED in slice 2a's validation `[R]`.
- The four-tool namespace proof, `tests/architecture/test_shared_namespace_under_each_tool.py`,
  already runs import-linter on a scratch project `[M]`; its helper is the pattern to reuse.
- `tests/repo/test_scope_patterns.py::test_the_linter_and_the_import_contracts_know_every_import_root`
  pins `root_packages` against the member table `[M]`.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **The ban.** `.importlinter` gains forbidden contracts so that `entropic_kernel` never
   imports `entropic_substrate` or `entropic_platform`, and `entropic_platform` never imports
   `entropic_substrate`, directly or through a chain. No `ignore_imports` line. One contract or
   two is the design gate's call.
2. **Red under a one-line mutation, as a standing test.** On a scratch project that copies the
   repo's contract file and the two roots, one planted line in the kernel root
   (`import entropic_substrate.kernel`) makes `lint-imports` exit non-zero and name the ban;
   removing it restores "kept". The same for the platform root, and for the kernel importing
   the platform. The arm that the platform MAY import the kernel is shown kept. The test reads
   the committed contract text, so deleting the ban from `.importlinter` turns it RED.
3. **The string form is covered by the existing ban.** A standing arm shows that the same
   import written as a string in a liftable root leaves the import contracts green and turns
   `tests/architecture/test_string_import_ban.py` RED, so the two instruments together close
   the boundary. No new scanner.
4. **The table pins the contracts.** For every member whose import root is not the shared
   namespace, read from the member table, a ban contract names that root as its source and
   forbids `entropic_substrate`. A third liftable root added to the table without a contract
   is RED.
5. **The header says what is true.** Rewritten under ruling 4, in the same staged change.

## Touch-set

`.importlinter` (staged, conductor-committed); one new standing test under
`tests/architecture` with a series-neutral name, reusing the scratch-project helper;
`tests/repo/test_scope_patterns.py` for contract item 4;
`tests/architecture/test_shared_namespace_under_each_tool.py` only to share its helper.

Added 2026-12-10 after the run (review lens B, minor): the lane also touched
`tests/architecture/test_string_import_ban.py` (one new test and one import; its scan functions
are unchanged) and added `tests/support/ban_contracts.py` and
`tests/support/import_linter_child.py`, the shared reader and the child runner moved out of the
shared-namespace test. All three are test files, inside acceptance row A8; this paragraph did
not list them.

Not touched: `pyproject.toml`, `uv.lock`, `justfile`, the release files;
`.pre-commit-config.yaml`, `.github/workflows/ci.yaml`, `Containerfile`, `.containerignore`;
`tests/suite_plugin.py`, `scripts/suite_stages.py`, the floors; any file under
`src/entropic_substrate` or `packages/*/src` (a mutation plants and removes, and the tree ends
byte-identical); `docs/`, `.claude/`.

## Tracer bullet (pytest, CPU)

Add `import entropic_substrate.kernel` to
`packages/entropic-kernel/src/entropic_kernel/__init__.py` and run
`uv run --no-sync lint-imports` in the checkout: non-zero exit naming the ban. Remove the line:
"kept". `git status --porcelain` empty.

## Guard teeth (each RED, each restored byte-identical; both arms)

- the three planted imports of contract item 2, each BROKEN and each KEPT on revert;
- the platform importing the kernel: KEPT;
- the ban deleted from the contract text: the standing test RED;
- the string form: import contracts green, the string-import ban RED;
- a third liftable root in a scratch member table with no contract: RED.

## Recon questions

1. Does a `forbidden` contract with `entropic_substrate` as the forbidden module catch an
   import of any module under the shared namespace, the five member parts included? Measure
   one planted import of a member's part (`entropic_substrate.cli`).
2. Does `lint-imports` analyze the two liftable roots today (they are root packages)? Quote the
   analyzed file count with and without them.
3. Which sentences of the header still hold at this tip, and which do not?
4. Where does the scope guard stand: does a changed `.importlinter` select the full gate?

## Handoff

The implement stage NEVER commits. It implements everything test first, proves every arm,
STAGES exactly its touched paths, saves `git diff --cached --binary` to
`/tmp/m3-handoff/m3-s4.patch` (that path is confirmed), runs the offline gate once and quotes
its tail, runs `uv run --no-sync lint-imports` on its own and quotes it, and returns status
DECISION whose text BEGINS with `HUB-HANDOFF` followed by: the staged paths, the contract text
it added, each arm with its observed result, the collected counts per tier before and after
with no id lost, and the header sentences it retracted. No red is expected at the hand-off.
The conductor lands one commit and resumes.

## Out of scope

The spec loader and `platform.toml` (FOR-1895); the nested `CLAUDE.md` sentinel (a conductor
measurement); "standard library only" for the kernel (M4); FOR-1898 to FOR-1909; member
`CLAUDE.md` files.
