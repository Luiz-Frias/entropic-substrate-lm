# m3-s2b-ratchets-and-ceilings (FOR-1905): the teeth that keep the member table's reach from shrinking

Horizon M3, slice 2b. Parent tip `2257ac150089ca5ea051d3b8d603e3caf8699eb5`
(`refactor/workspace/m3-member-roots`, CERTIFIED and VALIDATED by run `wf_a6d3b30a-07b`).
Vehicle: arch cascade, publish deferred. The lane commits its own work: this slice touches no
hub file.

Markers: `[M]` measured by the conductor at the parent tip, `[R]` relayed.

## Why

Slice 2a moved every root onto the member table and proved each guard sees a member, once, by
a planted file. The plan asks for teeth that hold that reach through the horizons that move
code (plan section "Tests refactor", teeth 7 and 8, and ruling R17): a residue count that only
falls, a forwarder count of zero, a file-length ceiling that only ratchets down. Slice 2a's
reviews added three more of the same kind: a standing proof per converted guard, a stage test
that compares folders by bare name, and a naming rule that bound only in review and was broken
twice by a stage that was fixing something else.

Every item here is a standing test. None moves a module.

## Rulings (settled; do not re-raise)

Every ruling for this slice is in this file. If a stage needs one that is not here, it stops
with DECISION; the conductor writes it here before anything resumes.

- **Operator rulings in the plan register** (`docs/plans/series-plugin-topology.plan.md`): D26,
  D33 and R27 (series-neutral names), D36, D37, D38, D39, R17 (member gates carry the file
  ceiling).
- **Worker cap** (operator, 2026-12-05, heard first-hand: "Allow the 4-worker cap
  (Recommended)"): every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`. No
  bound, timeout or retry count changes.
- **Conductor, this slice:**
  1. The child-process fall-through (FOR-1898) is NOT part of this slice. A test here that
     spawns a child passes `repo_paths.source_path()` as its path.
  2. The collected-test floor is the conductor's. The lane does not edit `FLOOR_TIERS` or
     `FLOOR_STAGES`, and adds no tier.
  3. A member's tests collect and pass when the member directory is copied out alone, with no
     workspace above it (slice 2a, ruling 5). Any file this slice adds under `packages/*/tests`
     keeps that true, and the standing lift test in `tests/repo/test_member_roots.py` is the
     judge.
  4. The live gate is judged at the launch checkout, by the validation stage and the publish
     recipe. A stage in an isolation worktree does not run or judge `just container-test`, and
     copies no payload between worktrees. An isolation worktree also cannot judge the
     integration tier.
  5. Per-tree post-commit records are pruned to branch-tip trees by any push-stage gate. A
     missing record for an intermediate commit is not a finding.
  6. "No time bound" means no assertion on elapsed time. A hang guard on a child equal to the
     constant `tests/architecture/test_member_gates.py` uses is admissible and never raised.
  7. The mapping-coverage guard judges the residue's modules only (slice 2a, ruling 1). Its
     standing arm under contract item 5 below is the residue arm: a sixth top-level package
     planted in the residue goes RED.
  8. The naming rule applies to this lane's own work from its first commit: contract item 1
     lands FIRST, so every later commit of this lane runs under it.

## Measured state

- The residue holds 397 Python files under `src/entropic_substrate`; the seven members hold 6
  between them `[M, git ls-files]`. A slice 2a reviewer counted the same 397 as import-graph
  modules `[R]`.
- Re-export-only modules today, that is, a module other than a package marker whose every
  statement is a docstring, an import or `__all__`, and which imports a first-party name: one
  `[M, ast over the tracked source]`. It is
  `src/entropic_substrate/ladder/run/trainer/checkpoint_envelope.py`, whose docstring calls it
  a stable public facade; it re-exports two sibling modules of its own package and has five
  importers. It sits at no retired path. A forwarder, in the plan's sense (section "Order of
  work": "forwarders at old import paths ride for exactly one wave"), is a module left at an
  old path that re-exports names now held by another member. There are none today, because no
  module has moved.
- Longest source files `[M, wc -l]`: `ladder/run/object_worker.py` 1280,
  `scripts/rewrite_path_refs.py` 1060, `ladder/capture/adapters/mlflow.py` 1007,
  `ladder/run/worker_execution.py` 995, `composition/entrypoints/cli.py` 990. The plan's
  "Tests refactor" section gives the ceiling's rule: "set to the tightest threshold the tree
  fits ... and only ratchets down", and corrects its own baseline from 1007 to 1256; the
  measured value today is 1280. No tree-walking ceiling exists.
- Kinds `[M]`: `tests/repo/test_member_table.py:94` already pins that only the residue declares
  a kind beyond `unit`, and `tests/repo/test_suite_stages.py:526-530` already pins that
  `identity_door_folder` refuses none and several. The "workspace tier stays at the root"
  clause of FOR-1894 is therefore already a standing test; this slice adds nothing for it
  unless recon finds a hole.
- Converted guards with a standing narrowed-scan arm today: two, the string-import ban and the
  uv-subprocess guard `[R, adversarial lens of slice 2a]`. Without one: the old-prefix scan,
  module identity, reader door hygiene, namespace retired, the test import budget,
  observability conformance, the suite stages and tiers tests, the sha256 caller audit, the
  ambient-source scan, the operator-evidence scan, the pair-request and wave-monitor scans, the
  source attestation scan, and the mapping-coverage guard (whose arm is the residue arm, by
  ruling 7).
- `tests/repo/test_suite_stages.py::_folders_with_tests` reads every tests root and compares
  `Path(path).name` `[R, local review of slice 2a]`.
- The naming collector `[M]`: `tests/architecture/test_reader_door_hygiene.py:48`
  `_SERIES_IDENTIFIER = re.compile(r"(^|_)((h|d|e)\d*|probe)(_|$)")` and `:248`
  `defined_series_identifiers(source)`. It binds over a fixed list of files today. A quick scan
  with that expression over the 547 tracked Python files under `tests`, `packages/*/tests`,
  `scripts` and `tools` finds a hit in 118 files, 340 names `[M, an approximation of the
  collector: function, class, argument and stored names]`. Most are old names in files that
  belong to a series.
  RETRACTED 2026-12-10: the count of 547 left out the 14 test files under `packages/*/tests`;
  the validator of this slice measured 561 files at the parent tip with `git ls-tree`. The
  118 and 340 beside it came from the same short list and are superseded by the slice's own
  baseline of 651 rows.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **The naming rule binds at the commit stage (first commit of the lane).** A standing test
   runs the repo's own collector over every tests root and over `scripts` and `tools`, against
   a baseline of the names that exist at the parent tip, keyed by file and name, exact match.
   A name not in the baseline fails. A baseline row whose name is gone fails, so the baseline
   only shrinks. The baseline is generated, not typed: the test's failure message prints the
   command that regenerates it, and a pin shows the committed baseline equals a fresh
   generation at the tip. A file under a series' own member is outside the rule (D33), read
   from the member table, not from a path string.
2. **The residue count only falls.** One standing test states how many modules the residue
   holds, counted through the member table, and fails when the tree holds more. It also fails
   when the tree holds fewer than stated, so the lane that moves modules lowers the number in
   the commit that moves them and the figure stays true. Recon decides whether the unit is a
   file or an import-graph module and says why; the brief's two counts agree today.
3. **The forwarder count is zero.** One standing test counts modules, outside package markers,
   whose every statement is a docstring, an import or `__all__` and whose first-party imports
   cross a member boundary (the owner of the imported name is not the owner of the importing
   module, both read from the member table), and fails above zero. The facade named above is
   not one and must not be counted; a same-member re-export is a design choice this test does
   not judge. No allowlist.
4. **The file-length ceiling only ratchets down.** One standing test walks every member's
   source root from the member table and fails on a file longer than the ceiling, which is
   stated once and equals the longest file at the tip. It fails too when the longest file is
   shorter than the stated ceiling, so the number ratchets with the tree. Each member's own
   gate carries the same check for its own files (R17), stays byte-identical across the seven
   the way the member `conftest.py` does, and holds when the member is copied out alone.
   Whether `scripts` and `tools` fall under the ceiling is a recon answer with a measurement;
   tests do not.
5. **A standing arm per converted guard.** For each guard slice 2a moved onto the member
   table: a standing test that goes RED when the guard's scan is narrowed to the residue's
   root alone, or the equivalent proof that the scanner read a file under a member root. One
   parametrized test is preferred to fourteen copies. The mapping-coverage guard's arm is the
   residue arm of ruling 7.
6. **Folders are compared by path.** `_folders_with_tests` and the full-run check key both
   sides by the repo-relative folder path from `member_table.tier_paths`, so a stage that omits
   one member's unit folder fails even when another member has a folder of the same name.

## Touch-set

New standing tests under `tests/repo` or `tests/architecture`, with series-neutral names; a
generated baseline file beside the naming test; `tests/repo/test_suite_stages.py`;
`tests/architecture/test_reader_door_hygiene.py` only to expose its collector for reuse;
`scripts/member_table.py` and `tests/support/repo_paths.py` for a helper two tests need; one
byte-identical file per member tests root for the ceiling, with its pin in
`tests/repo/test_member_roots.py`; `tests/architecture/test_member_gates.py`.

Not touched: `pyproject.toml`, `uv.lock`, `.importlinter`, `justfile`, the release files (a
needed change is a DECISION beginning `HUB-HANDOFF`); `.pre-commit-config.yaml`,
`.github/workflows/ci.yaml`, `Containerfile`, `.containerignore`; `tests/suite_plugin.py`;
`scripts/suite_stages.py` (FOR-1898 and the stage driver are not this slice);
`tests/repo/test_collected_floor.py` floors; any file under `src/entropic_substrate` or
`packages/*/src`; `tools/mapping.json`; `docs/`, `.claude/`.

## Tracer bullet (pytest, CPU)

Add a function named `d1_planted` to a scratch copy of one test file under `tests/repo` and run
the naming test: RED, naming the file and the name. Remove it: green. Then delete one baseline
row whose name still exists: RED. Restore: green, `git status --porcelain` empty.

## Guard teeth (each RED, each restored byte-identical; both arms)

- naming: a new series-token name in `tests`, in a member's tests, in `scripts` and in `tools`
  each RED; a stale baseline row RED; a name under a series' own member GREEN;
- residue: one planted module in the residue RED (more than stated); the stated number raised
  by one RED (fewer than stated);
- forwarders: a planted re-export-only module in the residue that imports from
  `entropic_kernel` RED; the same module importing a sibling of its own package GREEN; the
  existing facade GREEN;
- ceiling: one file padded past the ceiling in a scratch copy RED; the stated ceiling raised by
  one RED; a member copied out alone still runs its own ceiling check and passes; one member's
  copy of the check differing by a byte RED;
- arms: for each converted guard, the narrowed scan RED, shown by the collected parametrized
  ids;
- folders: a planted `unit` folder under a second member that no stage runs RED.

## Recon questions

1. The exact list of guards slice 2a converted, with the function each uses to obtain its
   roots, so one parametrized arm can drive them. Which cannot be driven that way, and why?
2. File or import-graph module for the residue count: do the two differ anywhere today?
3. Do `scripts` and `tools` fit under the source ceiling of 1280, and does anything in the plan
   place them under it or outside it?
4. How does the naming collector decide a name is DEFINED, and does it see a planted file name?
   Slice 2a's second break included a planted file name `test_probe.py` built from a string.
5. Which files lie under a series' own member today, by the member table?
6. Is the baseline's size a problem for the commit stage's run time? Measure the collector
   over the 547 files once.

## Handoff

The lane commits its own work on `refactor/workspace/m3-ratchets`, test first, contract item 1
in its first commit. It reports: the stated residue count and its unit, the ceiling and the
file that sets it, the forwarder detector's rule in one sentence, the baseline's row count,
the list of guards with their arms, the collected counts per tier before and after with no id
lost, and the offline gate's tail. If the scope guard selects the full gate, the live gate is
the validation stage's, at the launch checkout.

## Out of scope

FOR-1898 (its own lane, or an operator ruling); moving any module (M4); the import ban and the
`.importlinter` header (FOR-1896); the spec loader and `platform.toml` (FOR-1895); FOR-1899 to
FOR-1903; renaming any existing identifier to shrink the baseline.
