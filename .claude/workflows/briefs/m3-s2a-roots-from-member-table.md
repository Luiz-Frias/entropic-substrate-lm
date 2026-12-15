# m3-s2a-roots-from-member-table (FOR-1894): every root a test or script reads comes from the member table

Horizon M3, slice 2a. Parent tip `4c1b4013a52920114dc97064b5765f041d893807`
(`refactor/workspace/m3-workspace-members`, CERTIFIED and VALIDATED by run `wf_e629eb60-d7a`).
Vehicle: arch cascade, publish deferred. The lane commits its own work: this slice touches no
hub file (the one `pyproject.toml` change it needs is already in this brief's commit).

Markers: `[M]` measured by the conductor at the parent tip, `[R]` relayed.

## Why

Slice 1b made seven members real and taught every path-anchored config to read
`scripts/member_table.py`. The tests and scripts did not follow. Most guards that scan "all
source" or "all tests" still spell `src/entropic_substrate` or `tests` themselves, so a file
planted under `packages/<member>/` is invisible to them, and the first module that moves in M4
would leave each guard vouching for a tree it no longer reads. A guard that walks a directory
that has gone quiet does not fail. It passes on nothing.

The slice was split by the conductor on 2026-12-09. This half, 2a, moves the roots. The other
half, 2b (FOR-1905), holds the ratchets and ceilings and the FOR-1898 decision.

## Rulings (settled; do not re-raise)

- **Operator rulings in the plan register** (`docs/plans/series-plugin-topology.plan.md`): D26
  (the namespace stays shared; deptry's blind spot inside it is a named limit), D33 and R27
  (series-neutral names outside a series' own member), D36 (PEP 420), D37, D38, D39.
- **Worker cap** (operator, 2026-12-05, heard first-hand: "Allow the 4-worker cap
  (Recommended)"): every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`. No
  bound, timeout or retry count changes.
- **Conductor, this slice:**
  1. `REPO_ROOT` keeps its name and its meaning, the workspace root. 107 files import the
     helper and use that name 149 times `[M]`; renaming it buys nothing.
  2. No eighth distribution and nothing test-shaped inside `entropic_kernel` or
     `entropic_platform`. The member count is ruled.
  3. The child-process fall-through (FOR-1898) is NOT decided here. It belongs to slice 2b. A
     test in this slice that spawns a child passes the stage's source paths the way
     `tests/architecture/test_member_gates.py` does.
  4. The collected-test floor is a ratchet the conductor raises. The lane does not edit
     `FLOOR_TIERS` or `FLOOR_STAGES` unless a floor row is missing for a tier it adds, and it
     adds no tier.

## Measured state

- `tests/support/repo_paths.py` `[M]`: `MARKER = "pyproject.toml"`, `find_root(start)`,
  `REPO_ROOT`, `TESTS_ROOT`. 107 files under `tests`, `packages`, `scripts` and `tools` mention
  it; uses: `REPO_ROOT` 149, `TESTS_ROOT` 21, `find_root` 1 (its own test). It is importable
  because `pyproject.toml:153` puts `tests/support` on pytest's path, which a member's bare
  directory run does not have.
- Every member now holds a `pyproject.toml`, so `find_root` started inside a member stops at
  the member, not at the workspace `[M]`.
- Member tests encode their depth `[M]`: `packages/entropic-kernel/tests/unit/test_member_root.py`
  has `MEMBER = Path(__file__).resolve().parents[2]`, the pattern `repo_paths` exists to
  retire. Seven such files.
- The member table `[M]`, `scripts/member_table.py`: eight rows; helpers `tier_paths` (`:124`),
  `package_dirs` (`:142`), `mirrors` (`:149`), `module_files` (`:159`).
  `scripts/suite_stages.py:695` `source_paths(root)` returns every member's source root.
- Files that spell the residue's source root `[M]` (`"src" / "entropic_substrate"`,
  `src/entropic_substrate`, or `REPO_ROOT / "src"`), under `tests`, `scripts` and `tools`: 48.
  Of those, 32 also call a walker (`rglob`, `.glob(`, `os.walk`, `iterdir` or `ls-files`), and
  23 of the 32 never mention `member_table`. The 32, by walker-call count:

  | file                                                                            | walker calls | reads member table |
  | ------------------------------------------------------------------------------- | ------------ | ------------------ |
  | `tests/repo/test_suite_stages.py`                                               | 5            | yes                |
  | `tests/unit/composition/test_reader_identity_has_no_ambient_source.py`          | 5            | no                 |
  | `tests/repo/test_rewrite_path_refs.py`                                          | 4            | no                 |
  | `tests/architecture/test_namespace_retired.py`                                  | 4            | no                 |
  | `scripts/suite_stages.py`                                                       | 4            | yes                |
  | `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py`                      | 3            | no                 |
  | `tests/repo/test_wire_family_catalog.py`                                        | 3            | yes                |
  | `tests/repo/test_namespace_root.py`                                             | 2            | yes                |
  | `tests/architecture/test_cold_import.py`                                        | 2            | no                 |
  | `tests/unit/ladder/run/worker/test_source_attestation.py`                       | 2            | no                 |
  | `tests/unit/kernel/identity/test_sha256_caller_audit.py`                        | 2            | no                 |
  | `tests/architecture/test_no_old_prefix.py`                                      | 2            | no                 |
  | `tests/repo/test_member_table.py`                                               | 2            | yes                |
  | `tests/architecture/test_reader_door_hygiene.py`                                | 2            | no                 |
  | `tests/unit/ladder/capture/reader/test_review_packet.py`                        | 2            | no                 |
  | `tests/architecture/test_module_identity.py`                                    | 2            | no                 |
  | `scripts/assemble_review_packet.py`                                             | 2            | no                 |
  | `tests/repo/test_packaging_identity.py`                                         | 1            | yes                |
  | `tests/repo/test_observability_conformance.py`                                  | 1            | no                 |
  | `tests/repo/test_release_please_config.py`                                      | 1            | yes                |
  | `scripts/h_probe_bootstrap.py`                                                  | 1            | no                 |
  | `tests/repo/test_logger_smoke.py`                                               | 1            | yes                |
  | `tests/repo/test_scope_patterns.py`                                             | 1            | yes                |
  | `tools/import_graph.py`                                                         | 1            | no                 |
  | `tests/unit/ladder/run/transport/test_strict_json_adoption_run.py`              | 1            | no                 |
  | `tests/unit/ladder/run/test_h_worker_log_lines.py`                              | 1            | no                 |
  | `tests/unit/ladder/run/campaign/test_d1_operator_evidence.py`                   | 1            | no                 |
  | `tests/unit/ladder/register/test_strict_json_adoption_register.py`              | 1            | no                 |
  | `tests/unit/ladder/capture/records/test_strict_json_adoption_kernel_capture.py` | 1            | no                 |
  | `tests/unit/ladder/analyze/test_strict_json_adoption_analyze_review_file.py`    | 1            | no                 |
  | `tests/repo/test_repo_paths.py`                                                 | 1            | no                 |
  | `tests/architecture/test_string_import_ban.py`                                  | 1            | no                 |

  A count of pattern hits is not a classification. Which of these scan the whole source, which
  scan one named package, and which only hold a path inside sample text is recon work.
- Files that spell the tests root and call a walker `[M]`: nine. Without the member table:
  `tests/repo/test_rewrite_path_refs.py`, `tests/unit/ladder/run/test_h_pair_request.py`,
  `tests/repo/test_suite_lock.py`, `tests/architecture/test_test_import_budget.py`,
  `tests/repo/test_subprocess_env_hygiene.py`, `tests/repo/test_repo_paths.py`,
  `tests/repo/test_observability_conformance.py`. With it: `tests/repo/test_suite_stages.py`,
  `tests/repo/test_suite_tiers.py`.
- "A member's directory is the parent of its source root" is spelled nine times `[M]`:
  `scripts/ship_scope.py:98`, `tests/architecture/test_member_gates.py:38`,
  `tests/architecture/test_shared_namespace_under_each_tool.py:369`,
  `tests/repo/test_image_context.py:131`, `tests/repo/test_ship_scope.py:207`,
  `tests/repo/test_image_member_import_gap.py:57`, `tests/repo/test_release_please_config.py:161`,
  `tests/repo/test_member_projects.py:39`, `tests/repo/test_image_install_resolution.py:56`.
  The member table has no statement of it.
- The uv-subprocess guard `[R, two reviewers of slice 1b]`:
  `tests/repo/test_subprocess_env_hygiene.py` scans the residue's tests root only, so a uv argv
  in a member's test is invisible to it.
- The type checker's search paths `[M]`: this brief's commit adds `extraPaths` to
  `[tool.basedpyright]`, one entry per member-table source root, pinned by
  `tests/repo/test_scope_patterns.py::test_the_type_checker_resolves_every_members_source_root_without_an_environment`
  (RED before the config line, RED again with one member dropped, `basedpyright` 0 errors
  after). That pin is structural. The behaviour it protects was measured once by a reviewer
  `[R]` and has no standing test.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **Two roots.** A test or script can ask for the workspace root and for the root of the
   member a given file belongs to, and neither answer depends on how deep the asking file
   sits. `REPO_ROOT` and `TESTS_ROOT` keep their meaning. A member's tests get both answers
   when run from the member's own directory with no environment activated, and never through
   `parents[N]`. The conductor's recommendation: one small `conftest.py` per member tests root,
   byte-identical across the seven and pinned so by a root test, the way
   `tests/repo/test_member_projects.py` pins the members' project tables; the workspace root is
   the nearest ancestor whose `pyproject.toml` declares `[tool.uv.workspace]`. The design gate
   may rule another shape inside rulings 1 and 2; it says why.
2. **One statement of each member-derived path.** The member table states the member's
   directory, and resolves a dotted first-party package to the directory that holds it,
   whichever member that is. The nine spellings above read the first. Scans of one named
   package read the second.
3. **No root spelled outside the table.** Every guard that scans all first-party source takes
   its roots from every member's source root; every guard that scans all tests takes them from
   every member's tests root. A scan of one named package resolves it by dotted name through
   the table and asserts that it read at least one file, so a package that moves or empties
   cannot turn the scan vacuous.
4. **The rule is a standing test at zero.** One test scans `tests`, `packages/*/tests`,
   `scripts` and `tools` for the spellings of a source root or a tests root and fails on any
   file not in an exact-match allowlist. Each allowlist row carries its reason (a path inside
   sample text, the table itself, a standalone script that cannot import the table). The
   allowlist can only shrink: a row whose file no longer needs it fails the test.
5. **Each converted guard is shown to see a member.** For every guard moved under item 3: a
   file carrying the thing the guard refuses, planted under a member root, turns it RED, and
   is removed. The hand-off lists guard, planted path and observed RED.
6. **The uv-subprocess guard scans every member's tests root**, and its self-skip compares the
   repo-relative path, not the basename (this closes FOR-1904). Arms: a uv argv planted in a
   member's test RED; a same-named file elsewhere under a scanned root RED.
7. **The search paths are proven by behaviour.** A standing test runs the type checker on a
   scratch project that copies the repo's `[tool.basedpyright]` table, with no environment
   beside it, and reports a planted cross-member type error. Arm: without `extraPaths` the
   error goes unreported. If the checker cannot be run that way inside a test, that is a
   DECISION with the measurement.

## Touch-set

`tests/support/repo_paths.py`; `scripts/member_table.py` and `tests/repo/test_member_table.py`;
the member `conftest.py` files if the gate rules them, and the seven `test_member_root.py`;
each guard recon classifies under contract item 3; the nine member-directory sites;
`tests/repo/test_subprocess_env_hygiene.py`; one new standing test for item 4 and one for item
7, with series-neutral names; `scripts/ship_scope.py`, `scripts/assemble_review_packet.py` and
`tools/import_graph.py` where they spell a root.

Not touched: `pyproject.toml`, `uv.lock`, `.importlinter`, `justfile`, the release files (hub
files: a needed change is a DECISION beginning `HUB-HANDOFF`); `.pre-commit-config.yaml`,
`.github/workflows/ci.yaml`, `Containerfile`, `.containerignore`; `tests/suite_plugin.py`; any
file under `src/entropic_substrate` (no module moves, and a hashed reader member never changes
here); `scripts/h_probe_bootstrap.py` (standalone, and its table is the attestation: allowlist
it with that reason); `tests/repo/test_collected_floor.py` floors; `docs/`, `.claude/`.

## Tracer bullet (pytest, CPU)

Plant `packages/entropic-kernel/src/entropic_kernel/planted.py` holding one string import
outside the composition root. Before the change `tests/architecture/test_string_import_ban.py`
stays green, which is the defect. After it, RED. Remove the file, green, `git status` clean.

## Guard teeth (each RED, each restored byte-identical; both arms)

- every converted guard, per contract item 5;
- the standing test of item 4: a new file that spells `src/entropic_substrate` RED; an
  allowlist row for a file that no longer spells a root RED;
- the dotted resolver: a package name under no member is refused by name; a scan of a package
  directory emptied in a scratch copy RED on the at-least-one-file rule;
- the two roots: from a member test in a bare-directory run, the member root is the member
  and the workspace root is the repository; a member `conftest.py` that differs from its
  siblings by one byte RED;
- the uv guard's two arms and the search-path arm above.

## Recon questions

1. Classify each of the 32 and each of the nine: scans all source, scans all tests, scans one
   named package (name it), or holds a root only inside sample text. Quote the line.
2. Which walkers were missed by the three spellings measured here (for example a root built
   from `REPO_ROOT / "src"` on one line and a package name on another)?
3. Which of the "one named package" scans can go vacuous today, that is, pass when the
   directory is empty or absent?
4. How do the seven member tests run in the bare-directory gate, and what is on their path?
   Quote `tests/architecture/test_member_gates.py`.
5. Is there any caller outside tests of `repo_paths` or of a tests-root spelling in `scripts`
   and `tools`?

## Handoff

The lane commits its own work on `refactor/workspace/m3-member-roots`, test first, in as many
commits as it needs. It reports: the classification table, the collected counts per tier
before and after with no id lost, each converted guard with its planted path and observed RED,
the final allowlist with reasons, and the offline gate's tail. The scope guard decides whether
the live gate runs; if it selects the full gate, run it once, one container at a time.

## Out of scope

The residue ratchet, the forwarder count, the file-length ceiling, new tiers and floors, and
the FOR-1898 decision (slice 2b, FOR-1905); moving any module (M4); the import ban (FOR-1896);
the spec loader (FOR-1895); FOR-1903 (the guard's non-literal argv elements).

## Rulings during the run (conductor; settled)

Recorded here on 2026-12-10 because two review stages of run `wf_a6d3b30a-07b` could not trace
the first of them: it had reached the implementer only. A ruling exists once it is written at
the seam that reads it, and for a reviewer that seam is this file.

1. **The mapping-coverage guard judges the residue's modules only (ruled 2026-12-09).** The
   implement stage stopped on `tests/architecture/test_mapping_coverage.py`: read across every
   member, three series package markers have no entry in `tools/mapping.json`. Ruled: the guard
   reads every member's part of the root package and judges the modules the residue holds, with
   ownership derived from the member table and never from a name. Reasons: at the parent tip
   the guard read the residue's directory and nothing else, so its domain is unchanged
   (a reviewer measured 397 modules judged before and after, none lost, none gained) and only
   the way it finds the root moved; `tools/mapping.json` is a recorded artifact with its own
   provenance and is not amended; a hard-coded residue directory is what this slice removes.
   The guard still goes RED on a sixth top-level package in the residue. A new top-level name
   under a member is governed by the member table and the old-prefix scan. This is the one
   converted all-source guard that a file planted under a member root does NOT turn RED, by
   this ruling; contract item 5 and acceptance row A4 read accordingly. The guard's own comment
   block carries the ruling as its third admissible exclusion. It is a conductor ruling.
2. **Acceptance row A11 is read against what the record store keeps (ruled 2026-12-10).** The
   per-tree record store is pruned to branch-tip trees whenever a push-stage gate runs, so a
   record for an intermediate commit of this lane cannot be read back afterwards. Measured
   2026-12-09: records present for the two newest trees then, absent for the lane's first three.
   A11 is met when every commit's record read passed at the time it was made (quoted by the
   stage that made it) and the exit gate at the certified tip is green; the push gate re-runs
   any absent record at publish. A reviewer's re-derivation on those three trees passed every
   tier it could judge; the integration tier needs the DVC payload, which an isolation worktree
   does not hold, and that is not a finding.
3. **Acceptance row A8, "no time bound", means no assertion on elapsed time (ruled
   2026-12-10).** A hang guard on a child process that equals the constant
   `tests/architecture/test_member_gates.py` already uses is admissible. It is never raised to
   make a test pass.
4. **Deferred to slice 2b (FOR-1905), not findings against this slice:** a standing arm, for
   each converted guard beyond the string-import ban and the uv-subprocess guard, that fails
   when the guard's scan narrows to the residue's root; and the bare-folder-name comparison in
   `tests/repo/test_suite_stages.py::_folders_with_tests`. The one-time plants of contract
   item 5 stand for this slice.
5. **A member's tests collect with no workspace above them (ruled 2026-12-10).** The second
   integration check, at `accf732b`, found that the member `conftest.py` resolves both roots
   when it is imported and raises when no ancestor `pyproject.toml` declares
   `[tool.uv.workspace]`. A member directory copied out on its own then fails at collection,
   where the parent tip passed. That breaks the lift property the plan requires of a member
   (R5, R8, R14), and the shape came from this brief's own recommendation in contract item 1,
   which said where the workspace root is found and did not say what happens when there is
   none. Ruled: the member root never depends on a workspace; the workspace root is resolved
   only when a test asks for it, and then refuses by name if there is none. The seven files stay
   byte-identical. Arms: a member directory copied alone into a scratch directory collects and
   passes its tests, with the parent tip as the control; a test that asks for the workspace
   root there is refused by name; inside the repository both answers are unchanged.
6. **Where the live gate is judged (ruled 2026-12-10).** `just container-test` needs the DVC
   payload, which only the launch checkout holds. A gate check that runs in an isolation
   worktree therefore does not judge the live gate, and its absence there is neither a finding
   nor a stop. The live gate for this slice is judged at the launch checkout: by the validation
   stage at the certified tip, and again by the publish recipe, which the scope guard sends
   down the full gate for this stack. Relayed evidence so far: the lane ran it green at
   `1399b3a4` and a gate check ran it green at `02b1963e`; only tests and this brief have
   changed since.
