# m3-s2c-export-stage-children (FOR-1898): a child of an export stage never loads the checkout's code

Horizon M3, slice 2c. Parent tip `45502a58a2bafb9087fea333d0c0c71ace1c4866` (`refactor/workspace/m3-spec-door`, CERTIFIED and
VALIDATED by run `wf_fbcc9f83-9aa`). Vehicle: arch cascade, publish deferred, lane commits: no hub
file is in the touch-set.

Markers: `[M]` measured by the conductor at the parent tip, `[R]` relayed.

## Why

A post-commit or pre-push stage tests a throwaway export of one commit with this checkout's
interpreter. That interpreter's environment carries editable path entries that point back into
the checkout. Since the shared root became a namespace (slice 1a), an owned module that is
ABSENT from the export resolves from the checkout in any child process a test starts, because
a new interpreter re-reads those entries and runs no origin probe. The stage then vouches for
code the commit does not hold. It needs a tree that differs from the checkout: a dirty
checkout, or the pre-push export of a commit below the checked-out branch. Both happen in
every stacked lane.

Slice 1b widened it: the environment now holds eight editable entries, one per member and one
for the residue `[M]`. Slice 3 met the same mechanism in a second instrument (the copied-out
member test) and closed it there.

## Rulings (settled; do not re-raise)

Every ruling for this slice is in this file. If a stage needs one that is not here, it stops
with DECISION; the conductor writes it here before anything resumes.

- **Operator, 2026-12-10, heard first-hand** in answer to "Repair the export-stage child
  fall-through (FOR-1898) inside M3?": "Repair in M3" (ruling 11, plan row D40). The
  alternative, accepting the residual with CI as the backstop, is closed.
- **Worker cap** (operator, 2026-12-05, heard first-hand: "Allow the 4-worker cap
  (Recommended)"): every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`. No
  bound, timeout or retry count changes.
- **Conductor, this slice:**
  1. **The property.** In an export stage, the stage's own interpreter and every child a test
     starts from it with `sys.executable` resolve an owned import root only from the export.
     An owned module absent from the export fails to import in the child. An owned module the
     export holds loads from the export. Third-party packages still resolve.
  2. **The checkout's environment is never changed.** No editable entry is removed, no
     package is uninstalled or re-synced, the environment is not rebuilt. It is the
     conductor's instrument and every other session's.
  3. **The mechanism is the design gate's**, inside ruling 1 and 2. Three candidates are
     named below with what is known of each. A fourth is admissible if it meets the property.
  4. **What the mechanism does not cover is stated, never implied.** A child started with a
     flag that changes path setup (`-S`, `-E`, `-I`), or a tool started by name from `PATH`,
     is either covered and shown, or listed by name as not covered with the reason, in the
     code comment and in the test.
  5. **The origin probe is not touched.** `tests/suite_plugin.py` stays byte-identical. The
     path bootstrap in `tests/import_isolation.py` is unchanged or made stricter, never
     looser.
  6. **No stage gets a time bound, and none is raised.** The cost of the mechanism is
     measured and reported with both sides from the same host state: one export stage of the
     same commit before and after. It is a report, not a gate.
  7. **A stage run on the live checkout** (`run_stage(cwd=repo)`) has no second tree to fall
     through to. Whether it shares the mechanism is the design gate's; if it does not, the
     test shows the export path and the live path apart.
  8. **Side effects of losing path files are measured, not assumed.** The environment's
     site directory holds two path files that run code at start-up besides the editable
     ones: `_pynvml_redirector.pth` and `distutils-precedence.pth` `[M]`. If the mechanism
     stops them running in a stage, recon shows which tests, if any, depend on either. A test
     that does is a DECISION with the test named. It is never skipped or marked.
  9. **Comments that call the residual accepted are corrected** where this slice makes them
     false, each with a dated RETRACTED line (house rule 4). Known sites: the allowlist reason
     in `tests/repo/test_roots_come_from_the_member_table.py:299` `[M]`. Briefs of earlier
     slices are the conductor's to annotate, not the lane's.
  10. The naming rule is a standing test. Every name this lane writes carries no series
      token.
  11. A member's tests collect and pass when the member is copied out with exactly its
      declared workspace dependencies (slice 3, ruling 12); the standing arms stay green.
  12. The live gate is judged at the launch checkout, by the validation stage and the publish
      recipe. A stage in an isolation worktree does not run `just container-test`, copies no
      payload, and cannot judge the integration tier.
  13. Per-tree post-commit records are pruned to branch tips. "No time bound" means no
      assertion on elapsed time.
  14. `scripts/suite_stages.py` is one of the two identity gate scripts: an edit selects the
      identity door at commit. That is expected and is not a finding. No hashed reader member
      changes and `_PINNED_MANIFEST_DIGEST` stays byte-identical.
  15. **Ruling 2 and every "never `uv sync`" sentence bind the launch checkout's environment
      only** (added 2026-12-14). A stage that works in its own isolation worktree finds no
      environment there and builds one with the engine's install command, `uv sync
      --all-groups`, run inside that worktree. That is the expected first step of such a
      stage. It is not a breach of ruling 2, of the invariant that carries it or of the scope
      text. Operator, 2026-12-14, heard first-hand in answer to "Resume the stopped FOR-1898
      cascade run, which repeats `uv sync --all-groups` inside a fresh review worktree?":
      "Yes, resume". What stays banned: any command that changes the launch checkout's
      environment, and `uv run` without `--no-sync` in the launch checkout.
  16. **Every refusal the mechanism raises has a standing arm, both sides** (house rule 5;
      added 2026-12-14). That covers each `StageEnvironmentError` raised in
      `scripts/suite_stages.py` `[M]`, the check in `build_stage_interpreter` that the new
      interpreter's site directories lie inside the environment it built included, and each
      refusal of the verification step. With the check removed its arm is RED; restored, green.
  17. **The environment-unchanged arm (acceptance A6) reads the path files, their names and
      their bytes, and nothing a normal run changes** (added 2026-12-14). It gives the same
      answer on a virgin environment and on a used one, with bytecode writing on or off. A
      listing that a bytecode cache directory can change is not that arm.
  18. **No name that nothing reads is left behind** (added 2026-12-14). Ruling 6 gives no
      stage a time bound, so a constant that names one and is read by nothing
      (`STAGE_TIMEOUT_SECONDS` in `tests/repo/test_export_stage_children.py:45` `[M]`) is
      removed.
  19. **A stage that commits stays in its turn until `git commit` has exited, its
      post-commit stage included** (added 2026-12-14). That stage writes the tree's record
      under the git common dir. A stage that returns while it runs kills it and leaves the
      tree with no record (FOR-1920). After the commit exits, the stage reads
      `<git common dir>/suite-records/<tree>.json` for the tree of `HEAD` and quotes it. An
      absent or a failed record is reported as it is, never as green.
  20. **A stage in an isolation worktree never produces a post-commit record** (added
      2026-12-14). Such a worktree holds no DVC payload, so an export made from it cannot
      judge the integration tier, and a record it writes lands in the store every worktree
      shares (FOR-1919). Before it runs the exit gate there, a stage reads the record for the
      tip tree. With a passing record it proceeds. With none, or with a failed one, it does
      not run the exit gate: it stops with DECISION and quotes what it found. No stage deletes
      or rewrites a record.
  21. **Operator, 2026-12-14, heard first-hand** in answer to "Run the post-commit stage for
      tip `d7c8c57a` at this checkout, replacing the failed suite record: run it here, or
      hold?": "Run it here". The record for tree `b306fa99f90e` had been written at 18:57Z by
      a review stage's exit gate in a payload-less worktree ("2 failed, 955 passed"). The
      conductor ran the stage at the launch checkout at 20:07Z and the record now reads
      "2943 passed" `[M]`. That is no precedent: any other failed record is the operator's to
      rule on.
  22. **No stage writes git configuration**, in any repository, scratch ones included; a hook
      holds that for the operator (added 2026-12-14). A probe that would need it is not run:
      the lane's standing test carries acceptance rows A1 to A3. A denial by a hook or by the
      permission classifier is a stop with DECISION that quotes it, and the stage does nothing
      further toward the same evidence.

## Measured state

- The stage runner `[M]`: `scripts/suite_stages.py` `run_stage` (line 712) starts
  `[sys.executable, "-m", "pytest", ...]` with `_clean_env()` (the caller's environment minus
  `GIT_*`) and `PYTHONPATH` set to the export's source roots. `export_run` (line 776) adds a
  detached worktree of the commit under a temporary directory, runs the stage there and
  removes it. `stream_stage` (line 734) is the same child with its output on the terminal.
  Callers: the post-commit path (line 829), the pre-push path for a commit that is not HEAD
  (line 864) and for HEAD on the live checkout (line 862), and the `run` command (lines 908
  and 918).
- The environment `[M]`: its site directory holds eight `__editable__.*.pth` files, each one
  line naming a source root inside this checkout, plus the two start-up path files of ruling
  8.
- The pytest process itself is already protected `[M]`: `tests/import_isolation.py`
  `prune_foreign_roots` drops every `sys.path` entry outside the tree under test that holds
  an owned root, before anything owned is imported, and the origin probe in
  `tests/suite_plugin.py` refuses a session that loaded an owned module from elsewhere.
- A precedent at the parent tip `[M]`: `tests/repo/test_member_roots.py` `_lone_env` gives
  its child the roots it names, then the environment's `purelib` and `platlib` as plain path
  entries, and starts the child with site processing off. A directory that reaches the path
  that way is not scanned for path files, so no editable entry applies and third-party
  packages still resolve. It covers that one child; a grandchild started without the flag
  re-reads the path files.
- From the ticket `[R, FOR-1898, measured 2026-12-05 on scratch copies, Python 3.12.15]`: with
  a namespace checkout environment and a namespace export on `PYTHONPATH`, the shared root's
  search path lists the export first and then every checkout directory, and a module absent
  from the export loads from the checkout.
- Tests of the stage runner live in `tests/repo/test_stage_table_travels.py` `[M]`.

## Candidates (not ruled; the design gate chooses and says why)

- **A thin interpreter per export.** A virtual environment created for the export whose one
  path file names the checkout environment's site directory as a plain entry. `sys.executable`
  in the stage is then that interpreter, so children inherit the isolation with no flag.
  To measure: creation time per export, tools started by name from `PATH`, anything that
  reads `sys.prefix` or `VIRTUAL_ENV`, the two start-up path files.
- **Site processing off for the stage's interpreter**, as the precedent does. Known limit: a
  child started without the flag re-reads the path files, so by itself it does not meet
  ruling 1.
- **A start-up hook on the export's path** that every child imports and that drops foreign
  owned roots, the way the bootstrap does for the pytest process. To measure: children
  started with `-S`, `-E` or `-I`, and ordering against the path files.

## Contract (settled)

1. The property of ruling 1, as a standing test under `tests/repo`: on a scratch repository
   and a scratch export that lacks one owned module the checkout side holds, a planted test
   run through the real stage runner starts `[sys.executable, "-c", "import <that module>"]`
   and the import FAILS; the control module the export holds imports and reports a file
   under the export. With the mechanism removed the test is RED.
2. A grandchild arm: the child starts another `sys.executable` child the same way; the same
   result, or the limit is named under ruling 4.
3. Third-party resolution: the same child imports `pytest` and one compiled third-party
   package the suite uses, and both load.
4. The flag arms of ruling 4, each shown or named.
5. Every caller of the stage runner that tests an export goes through the mechanism: the
   post-commit path and the pre-push path for a commit below HEAD. Shown by one arm each.
6. The cost report of ruling 6.
7. The corrections of ruling 9.

## Touch-set

`scripts/suite_stages.py`; its tests (`tests/repo/test_stage_table_travels.py` or a new
series-neutral file beside it); `tests/import_isolation.py` only to make it stricter;
`tests/repo/test_roots_come_from_the_member_table.py` for the one reason string;
`scripts/CLAUDE.md` for the sentence that describes the stages.

Not touched: `tests/suite_plugin.py`; `.pre-commit-config.yaml`, `.github/workflows/ci.yaml`,
`justfile`, `pyproject.toml`, `uv.lock`, `Containerfile`, `.containerignore`, `.importlinter`,
`platform.toml`, the release files; the floors in `tests/repo/test_collected_floor.py`;
`tests/identity/`; any file under `src/entropic_substrate` or `packages/*/src`; `docs/` and
`.claude/`.

## Tracer bullet (pytest, CPU)

In a scratch repository with two commits, where the older commit lacks a module the newer one
adds: run the post-commit stage for the older commit from a checkout of the newer one, with a
planted test whose child imports that module. Before the change the child imports it from the
checkout and the stage is green. After the change the child fails to import it and the stage
is red by that test.

## Guard teeth (each RED, each restored byte-identical; both arms)

- the mechanism removed from the stage runner: the standing test RED;
- the mechanism applied to the stage's interpreter but not inherited: the grandchild arm RED;
- the control: a module the export holds still imports, from the export;
- a third-party package made unreachable by the mechanism: the resolution arm RED;
- one caller left on the old path: its arm RED.

## Recon questions

1. Which tests in the tiers the stages run start a child interpreter, and how: with
   `sys.executable`, with which flags, or a tool by name? Count them by form.
2. How long does each candidate add to one export stage on this host? Both sides, same
   commit, same host state.
3. Does any test depend on `_pynvml_redirector.pth` or `distutils-precedence.pth` having run?
4. What reads `sys.prefix`, `sys.base_prefix` or `VIRTUAL_ENV` in the stage path or in a test
   the stages run?
5. Do pytest's plugins that load by entry point still load under each candidate?
6. Does `scripts/run_exit_gate.py` or any gate recipe start a stage another way than through
   `run_stage`, `stream_stage` or `export_run`?

## Out of scope

The image's import path and FOR-1899; one pinned `uv` version (FOR-1900); the behavioural
per-guard arm (FOR-1906); FOR-1901 to FOR-1918; moving any module (M4); member `CLAUDE.md`
files.
