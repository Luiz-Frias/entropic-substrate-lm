# m2-s3-identity-tier (FOR-1819): the door test moves to an identity tier

Horizon M2, contract `identity-tier`. Vehicle: `td-phase-lifecycle.cascade.js`, arch mode,
publish deferred to the conductor. Branch `refactor/tests/m2-identity-tier`, parent
`refactor/identity/m2-identity-door`. Every anchor below was measured at the parent tip
`5a1739e8382c78e66fc4f18d7ed53098eb97cc2b` on 2026-12-03 and carries its evidence.

## Why

The door test pins the reader identity of four layers at once. It lives in
`tests/unit/core/observation`, the unit folder that mirrors ONE package of ONE layer. Two things
follow, and both get worse at M3 when the package becomes a workspace of members:

- A unit tier mirrors its own member's package. A test that binds composition, core, kernel and
  ladder mirrors none of them, so no member's unit tier can own it after the split.
- The same file also carries three tests about the architecture mapping, which have nothing to
  do with the identity. A reader of the door test cannot tell which failures mean "the identity
  moved".

The plan states the target: "Tooth 1 moves to a workspace identity tier that the commit stage
runs on any member path, and pins regime-free manifests"
(`docs/plans/series-plugin-topology.plan.md:368`), and the tests table row "identity tier: the
door test runs at commit on any member path" (`:607`).

## What already holds (landed in slice 2, do not rebuild)

| clause of the contract                                           | where                                                                                          | evidence                                                                                                                                                 |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| the commit stage runs the door test on any reader identity input | `scripts/suite_stages.py:296-402`, commits `58775a6d` and `e7c4300f`                           | `tests/repo/test_suite_stages.py:457-593`: 57 members and 6 identity modules each select the door folder; one end-to-end arm through the real hook entry |
| the pin is a regime-free manifest digest                         | `tests/unit/core/observation/test_identity_epoch.py:1203` `test_the_manifest_digest_is_pinned` | conductor's oracle run, 8 arms, 2026-12-03                                                                                                               |

What is left is the MOVE and the SPLIT. This slice changes no file under `src/`.

## Measured state

| fact                                              | value                                                                                                                                                                                                                                                                                  | evidence                                                                   |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| door file                                         | `tests/unit/core/observation/test_identity_epoch.py`, 1323 lines, 16 tests                                                                                                                                                                                                             | `wc -l`; `pytest --collect-only`                                           |
| its classes                                       | `TestSourceDerivedComponentsFrozenAtP0` `:1111` (4 tests), `TestReaderIdentityDoorShape` `:1140` (9 tests), `TestMappingCoversEveryGraphNodeAtThisEpoch` `:1256` (3 tests)                                                                                                             | `grep -n "^class "`                                                        |
| its imports                                       | `json`, `sys`, `repo_paths`, `composition.reader_root`, two codecs under `core.observation`, `kernel.identity.reader_manifest`, `kernel.runtime.checkpoint`                                                                                                                            | `:901-911`                                                                 |
| siblings that stay                                | `test_observation.py`, `test_permuted_byte_codec.py` in the same folder                                                                                                                                                                                                                | `ls`                                                                       |
| test kinds                                        | `KINDS = ("unit", "repo", "integration", "architecture", "e2e", "fault", "live")`; one member `residue` with all seven                                                                                                                                                                 | `scripts/member_table.py`                                                  |
| stage table                                       | derived from kinds: `pre-commit` unit not slow; `post-commit` repo, integration, architecture, e2e, fault not slow; `pre-push` unit and e2e; `post-ship` repo, integration, architecture, fault; `check` and `check-fast` every kind                                                   | `scripts/suite_stages.py:103-127`                                          |
| the one name of the door folder                   | `IDENTITY_DOOR_TEST_FOLDER = "tests/unit/core/observation"`                                                                                                                                                                                                                            | `scripts/suite_stages.py:310`; its comment says this slice edits that line |
| users of that constant                            | `unit_scope` `:399-402`; `tests/repo/test_suite_stages.py:457` `_DOOR`, and `:487` joins it with the file name                                                                                                                                                                         | `grep -n`                                                                  |
| member-table guards                               | a declared folder must exist, an undeclared folder under a tests root is refused, a kind outside the vocabulary is refused                                                                                                                                                             | `tests/repo/test_member_table.py:65`, `:76`, `:103`                        |
| collected floor                                   | a tier or stage with a count and no floor is RED ("no floor recorded"); floors only rise                                                                                                                                                                                               | `tests/repo/test_collected_floor.py:139-147`                               |
| floor margins today                               | `tests/unit` 9755 collected against floor 9600; `pre-commit` 9685 against 9531; `pre-push` 9822 against 9667; `tests/architecture` 626 against 499                                                                                                                                     | `pytest --collect-only -q` at the parent tip                               |
| by-name references to the door file under `tests` | `tests/architecture/test_no_old_prefix.py:74` and `:380`; `tests/repo/test_suite_stages.py:487`; comments at `tests/unit/composition/entrypoints/test_cli_surface.py:15` and `tests/unit/historical/d_ladder/test_worker_source_anchor.py:35`; the file's own docstring `:861`, `:881` | `grep -rn test_identity_epoch tests`                                       |
| references the conductor owns                     | `docs/h1/preregistration-skeleton.md:318`, `.github/workflows/ci.yaml:48` (a comment), `.secrets.baseline:716-726`, the Tests paragraph of `CLAUDE.md:331`                                                                                                                             | `grep -rn`                                                                 |
| historical references that stay as written        | dated rows of `docs/identity/read-old-table.md` and older plans                                                                                                                                                                                                                        | they record where the file was on their date                               |
| pinned digest                                     | `reader-manifest-v1` = `dc4cc422…9f6a76` from `tools/regime_rows.py --python 3.12.15 --torch 2.13.0 --pysbd 0.3.4`                                                                                                                                                                     | run at the parent tip                                                      |

## Rulings (conductor, 2026-12-03; settled, do not re-raise)

1. **The tier is a test kind.** The identity tier is a new kind named `identity`, with the folder
   `tests/identity/` under today's one member. It is declared in `scripts/member_table.py` and
   every stage that should run it gets it from `tier_paths`, never from a literal. The design
   gate adjudicates the exact shape inside this ruling (see the questions).
2. **The file moves, it is not rewritten.** `git mv` to `tests/identity/test_identity_epoch.py`,
   so history follows. The file keeps its name, which is series-neutral. Its amendment-history
   docstring, the two identity classes and the pin literal move with it unchanged.
3. **The mapping-coverage class leaves.** The three tests of
   `TestMappingCoversEveryGraphNodeAtThisEpoch` move to a new file under `tests/architecture/`
   with a series-neutral name, taking only the helpers they use. No test file imports another
   test file to get them.
4. **No source file changes.** `git diff --stat <parent>..HEAD -- src` is empty. No reader
   member, manifest row or pin literal is edited, so this slice needs no re-pin and the lane
   commits its own work. If any step seems to need a `src` edit, stop with DECISION.
5. **The import rewriter stays dry run.** `scripts/rewrite_path_refs.py` is never run with
   `--apply`. The by-name references under `tests` and `scripts` are few and are edited by hand.
6. **Floors.** `tests/repo/test_collected_floor.py` is conductor-owned. This slice may ADD the
   one key the new tier needs, set to the count the lane measured, and may change nothing else
   in that file. If an existing floor would have to drop for the test to pass, stop with
   DECISION and quote every stage's collected count before and after.
7. **Conductor-owned edits, not the lane's:** `CLAUDE.md`, `.github/workflows/ci.yaml`,
   `docs/h1/preregistration-skeleton.md`, `docs/identity/read-old-table.md`, `docs/plans/**`, the
   briefs and the sprint manifest. The lane lists each line it would have changed in its report.
8. **Secrets baseline.** The moved file is keyed by path in `.secrets.baseline`. Let the pinned
   prek hook rewrite the baseline and stage what it writes. `detect-secrets` is not in the venv;
   never hand-edit hashes and never pass `--no-verify`.

## Contract

| # | row                                                                                                                                                                       |
| - | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | The door test's two identity classes are collected from the identity tier and from nowhere else.                                                                          |
| 2 | The three mapping-coverage tests are collected from `tests/architecture` and from nowhere else.                                                                           |
| 3 | The commit stage still runs the door test's folder for every reader identity input and for an edit of either gate script; the folder is still named in exactly one place. |
| 4 | `check`, `check-fast` and `pre-push` select the identity tier on every run.                                                                                               |
| 5 | The member table declares the tier; its three guards stay green and each still has teeth.                                                                                 |
| 6 | Every test collected at the parent tip is collected at the new tip: the same node count, with 16 node ids changed and none lost.                                          |
| 7 | The manifest digest is unchanged and no file under `src/` is touched.                                                                                                     |

## Questions the design gate must answer in ONE pass

Answer every one, and enumerate every unruled corner you can see. A one-row DECISION with other
corners visible is a gate defect.

1. **Shape of the tier.** Is `identity` an eighth entry of `KINDS` on the `residue` row, or does
   the table need a notion of a tier that belongs to the workspace and to no member? State which
   shape survives M3 (seven members under one lockfile) without a second move of this file, and
   which is the smallest change today. If the answer needs a new field on `Member` or a second
   table, say so and give the exact shape.
2. **Stage membership.** For each of the six stages, is the identity tier in `Stage.paths`?
   The commit stage is staged-scope: say whether `unit_scope` may return a folder outside the
   `pre-commit` stage's own paths, by reading how the hook entry consumes it, and what must
   change if it may not.
3. **One name.** How is the door folder derived from the table so that it is still named once
   and `IDENTITY_DOOR_TEST_FOLDER` (or its successor) cannot drift from the tier?
4. **The split.** Which helpers and constants do the three mapping tests read from the door
   file today, line by line, and where does each go? Name the new file.
5. **Selection by the old path.** Does anything select or exclude the door test by its old path
   besides the anchors above: a hook, the justfile, CI, the xdist policy, the suite plugin, the
   old-prefix scan's exclusion table?
6. **Floors.** Which floor keys must be added, and does any existing key drop below its floor?
   Give the counts.
7. **The other three tests in the door file.** `TestSourceDerivedComponentsFrozenAtP0` pins the
   checkpoint format version, the tau eras and two codec construction digests. They are epoch
   pins, not reader identity. Do they stay in the identity tier with the door, and why?

## Acceptance

- C1. `git diff --name-status <parent>..HEAD` shows the door file as a rename into
  `tests/identity/`; the old path is gone; `tests/unit/core/observation` still holds its two
  other files and they are still collected.
- C2. The mapping-coverage class is absent from the door file and its three tests pass from a
  file under `tests/architecture`.
- C3. `pytest --collect-only -q` over every tier gives the same total as at the parent tip.
  The lane quotes both totals and the list of node ids that changed.
- C4. `tests/repo/test_member_table.py`, `tests/repo/test_suite_stages.py` and
  `tests/repo/test_collected_floor.py` are green. The floor file's diff is additions only.
- C5. The identity teeth of slice 2 pass against the new folder without being weakened: every
  member the live manifests name and each of the six identity modules selects the door folder
  for a change set holding only that path; a non-member does not.
- C6. ONE end-to-end arm through the real hook entry, in a scratch clone under the session
  scratchpad and never in this checkout's index: a staged one-byte edit of `kernel/artifacts.py`
  makes `python scripts/suite_stages.py pre-commit` exit 1 naming
  `test_the_manifest_digest_is_pinned`; the control without the edit exits 0.
- C7. `grep -rn "tests/unit/core/observation/test_identity_epoch" scripts tests src tools justfile`
  finds nothing.
- C8. `tools/regime_rows.py` still prints the digest beginning `dc4cc42255ea67c1`;
  `git diff --stat <parent>..HEAD -- src` is empty.
- C9. `uv run basedpyright`, `ruff check`, `ruff format --check` and `lint-imports` are green;
  `tests/repo/test_freeze_predicate.py` and the two reader door hygiene files are green.
- C10. Every file, identifier and test name this slice adds is series-neutral (R27, plan row
  D33); `tests/architecture/test_reader_door_hygiene.py` stays green.

## Guard teeth (each applied, observed RED with the failing test named, restored byte-identical)

- Delete the tier's declaration from the member table with the folder still on disk: the
  undeclared-folder guard is RED.
- Declare the tier with the folder absent (in a throwaway tree): the missing-folder guard is RED.
- Point the door-folder name back at the old folder: the scope teeth of
  `tests/repo/test_suite_stages.py` are RED.
- Drop the identity tier from `pre-push` or from `check`: a stage-table pin is RED.
- Remove the new tier's floor key: the floor test is RED with "no floor recorded".
- Control arm for each: the unmutated tree is GREEN on the same test.

## Tracer bullet (pytest, CPU)

Failing test first, shown by a direct run and never by a commit attempt: a stage-table pin that
expects the identity tier in `check` and the door file at its new path. Then the move, then the
split, then the references.

## Handoff

The lane commits its own work on the phase branch as follow-up commits (Conventional Commits,
`FOR-1819` in the subject, title 72 characters or fewer, body wrapped at 72, no attribution
lines), reads the tree-keyed post-commit record after each, and returns GREEN with the full
40-hex tip and the exit runner's JSON verbatim. Its report lists, for the conductor: the floor
key it added with the measured count, every stage's collected count before and after, and each
conductor-owned line it would have changed.

## Out of scope

- Any change under `src/`, any reader member, any manifest row, the pin literal.
- The wire-family catalog and the define-once lint (slice 4, FOR-1820).
- The workspace split itself (M3). This slice only makes sure the file does not need a second
  move when it happens.
- Renaming any existing file other than moving the door file.

## Rulings after the build (conductor, 2026-12-03)

Recorded here because the first review round stopped on this brief's own wording. Run
`wf_6512ce29-0e8`; lane tip `a6ff1e34188821d0e0ce04fa17d67d11f3ceba62`; conductor sweep
`b9e54cc9f5beb0c1ac4e4bbaa06ba8b5904afed7`.

| #  | ruling                                                                                                                                                                                                                                                                                                                                                                                     | why                                                                                                                                                                                                                                                                                                                |
| -- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 9  | RETRACTED: ruling 8 said the pinned hook rewrites the secrets baseline. It does so for a line-number shift inside a known file and refuses a rename. The lane re-keyed the entry with the hook's own pinned v1.5.0 binary in update mode.                                                                                                                                                  | Measured by the lane; the conductor read the diff: one path key, two `filename` fields, two line numbers and `generated_at`; no hash changed, nothing added or removed.                                                                                                                                            |
| 10 | RESTATED, contract row 6 and acceptance C3: "the same total" becomes "no node lost". 12140 nodes at the parent; 16 node ids moved (13 to `tests/identity`, 3 to `tests/architecture/test_mapping_coverage.py`); 9 added by the lane's fix and 6 by the conductor's sweep, all in `tests/repo/test_suite_stages.py` and `tests/architecture/test_no_old_prefix.py`; 12155 at the sweep tip. | "Same total" was a proxy for "nothing lost". The proxy broke the moment a fix legitimately added guards.                                                                                                                                                                                                           |
| 11 | RESTATED, contract row 3: the commit stage also runs the door folder for any first-party file the door folder's Python files import directly. Seven files today: the two codecs, `kernel/runtime/checkpoint.py`, the two identity modules and two package `__init__` files. The set is derived by parsing the door folder and is never listed by hand.                                     | The integration check measured that an edit of a pinned codec passed the commit stage once the door left the codec's mirror folder. Three of the seven select the door for the first time; that is additive and cannot hide a stale pin, and narrowing the set would need the hand-written list this slice avoids. |
| 12 | DECLARED narrowing, not patched: a change set that only widens (`uv.lock`, `pyproject.toml`, a test support file) runs the whole unit tier and no longer the door, because the door sits outside it.                                                                                                                                                                                       | No pin's own source loses its trigger, pre-push and `just check` still run the tier in full, and the design gate measured this case and ruled against a path list (constraints 3 and 19).                                                                                                                          |
| 13 | A table with no identity tier, or with several, stops the commit scope on ANY staged path.                                                                                                                                                                                                                                                                                                 | A hook that cannot find the door must not pass quietly. Pinned through `unit_scope`.                                                                                                                                                                                                                               |
| 14 | The subject of `a6ff1e34` carries no issue id and stays as it is.                                                                                                                                                                                                                                                                                                                          | gitlint passed; a reword of a lane commit is not worth a history rewrite. The pull request title carries the id.                                                                                                                                                                                                   |

Operator rulings heard first-hand in the M2 session on 2026-12-03 and applied in the same
commit as this section: "Yes, add it" (add `identity` to the tier list in `CLAUDE.md`), and
"You're auth'd to update the lines with stale paths" (the two comments and one hook name in
`.pre-commit-config.yaml` that described the stages; no `id`, `stages` or `args` changed).

Not changed, and raised with the operator: the comment at `.github/workflows/ci.yaml:47-49`. It
names the door test's old path, and it also says the door test keys on the Python and torch
versions, which stopped being true when the pin became regime-free in slice 2.
