# m2-s4-wire-family-catalog (FOR-1820): a generated wire-family catalog and a define-once lint, ratcheted

Horizon M2, contract `wire-family-catalog-and-define-once-lint`. Vehicle:
`td-phase-lifecycle.cascade.js`, arch mode, publish deferred to the conductor. Branch
`refactor/identity/m2-wire-family-catalog`, parent `refactor/tests/m2-identity-tier`. Every
anchor below was measured on 2026-12-03 and re-measured at the parent tip
`9caa84b5d6549f2cb7f6fa93aeaa780444277ef7` with the same counts.

## Why

Ruling R18 resets every wire family to a new name at `-v1`, one family at a time, as each
horizon moves the code that owns it. Two questions then need a mechanical answer at every tip:
which families exist, and is each one defined in one place? Today neither has one. A family name
is a string literal written wherever it is needed, and 78 of them are written more than once. A
second spelling can drift from the first, and after a reset a stale spelling keeps reading as a
valid family.

The operator ruled the shape (plan register row D3, closed by R18): the literals STAY in code;
"a generated catalog and a define-once lint are the single home, not enumeration modules"
(`docs/plans/series-plugin-topology.plan.md:148` and `:668`). Preflight answer Q19, default (a):
M2 introduces both, ratcheted to the families renamed so far, because a full lint is red on day
one.

## Measured state

Measured by an AST scan of every `*.py` under `src`, `tools` and `scripts`, over string
constants that match `^[a-z][a-z0-9]*(-[a-z0-9]+)*-v[0-9]+$`.

| fact                                | value                                                                                                                                                                                    |
| ----------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| literal occurrences                 | 345: `src` 342, `scripts` 2, `tools` 1                                                                                                                                                   |
| distinct names                      | 226                                                                                                                                                                                      |
| names written more than once        | 78                                                                                                                                                                                       |
| names written in more than one file | 48                                                                                                                                                                                       |
| most repeated                       | `h-predictive-evaluation-v1` 7 times in 7 files; `h-training-step-v2` 6 in 6; `h-generation-receipt-v3` 5 in 3; `h-journal-shard-v2` 5 in 3                                              |
| occurrences inside reader members   | 129, in 35 of the 57 member files                                                                                                                                                        |
| families reset so far               | three, each written exactly once, all in `src/entropic_substrate/kernel/identity/reader_manifest.py`: `reader-manifest-v1`, `reader-identity-checkpoint-v1`, `reader-identity-source-v1` |
| an existing narrow pin              | `tests/unit/kernel/identity/test_reader_manifest.py::test_each_family_label_is_defined_exactly_once_under_src_tools_and_scripts` counts those three over `src`, `tools` and `scripts`    |
| the relayed figures                 | "348 literals, 130 of them in 34 reader members" came from the source review and are RETRACTED in favour of the measured 345, 129 and 35                                                 |

The pattern is syntactic. Whether every matching name is a wire family is NOT measured: a model
name or a dataset revision can match it. The recon classifies before the catalog relies on it.

## Rulings (conductor, 2026-12-03; settled, do not re-raise)

1. **No literal moves.** This slice edits no file under `src/`. 129 of the literals live in
   reader members; touching one moves the reader identity. If any step seems to need a `src`
   edit, stop with DECISION.
2. **The catalog is generated, never written by hand.** One script reads the tree by AST and
   writes the catalog; one test regenerates it in memory and fails on any difference from the
   committed file. The catalog is a tracked artifact so a reviewer sees a family appear, move or
   change count in the diff.
3. **The lint is a test, not a hook.** It lives under `tests/repo` and runs in the stages that
   tier already runs. `.pre-commit-config.yaml` is not edited.
4. **Ratchet, in the safe direction only.** Three rules:
   - a family in the RESET set is written exactly once across `src`, `tools` and `scripts`;
   - a family outside the reset set may be written as many times as the committed catalog
     records and no more, so a count may fall and may not rise;
   - a family the catalog does not hold fails the lint until the catalog is regenerated, and a
     new family is admitted only with one definition.
     The reset set today is the three reader families. A later horizon that resets a family adds
     its new name to that set in the same change.
5. **Standard library only** for the generator, like `scripts/member_table.py`: it runs before
   the project environment is trusted and imports nothing first-party.
6. **Series-neutral names** for every file, identifier and test this slice adds (R27, plan row
   D33). The catalog's rows hold existing family names verbatim, branded or not.
7. **Conductor-owned edits, not the lane's:** `CLAUDE.md`, `scripts/CLAUDE.md`,
   `.github/workflows/ci.yaml`, `.pre-commit-config.yaml`, `docs/plans/**`,
   `docs/identity/read-old-table.md`, `docs/identity/replay-recipe.md`, the briefs and the sprint
   manifest. The lane lists each line it would have changed.
8. **Floors.** The lane may not change an existing number in
   `tests/repo/test_collected_floor.py`. New tests raise counts, which a floor allows.

## Contract

| # | row                                                                                                                                                |
| - | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1 | One generator, one committed catalog, one drift test: the committed catalog equals what the generator produces from the tree it is committed with. |
| 2 | Every name the catalog holds is classified: a wire family, or a named exclusion with its reason. Nothing matches the pattern and escapes both.     |
| 3 | Each reset family is written exactly once; a second spelling anywhere under `src`, `tools` or `scripts` is RED.                                    |
| 4 | No family's count rises and no uncatalogued family appears without a regeneration that a reviewer sees.                                            |
| 5 | The catalog says, per family, where it is defined and how many times, so "where is the one home of X" has a mechanical answer.                     |
| 6 | No file under `src/` changes and the reader manifest digest is unchanged.                                                                          |

## Questions the design gate must answer in ONE pass

Answer every one, and enumerate every unruled corner you can see. A one-row DECISION with other
corners visible is a gate defect.

1. **What counts.** Is the syntactic pattern the right inclusion rule? List every matching name
   that is not a wire family, by reading its use, and say how each is excluded: by exact name
   with a reason, never by a looser pattern. Are there wire families the pattern misses, such as
   a name built by an f-string or held in a tuple of parts?
2. **Catalog shape and home.** One file. Give the path, the format and the exact row schema,
   with a family name and a version of its own (it is a wire format too, and R18 applies to it).
   Sorted how, so that the diff of a regeneration is minimal.
3. **Definition against use.** A family is written at its definition and often again at a
   comparison or in a refusal message. Can the scan tell the two apart mechanically? If it
   cannot, say so and keep the ratchet on raw counts; do not guess.
4. **Reset set.** Where is the set declared so that it is named once, and what makes a horizon
   that resets a family unable to forget the addition? Tie it to something that horizon must
   touch anyway.
5. **Tests as a root.** Should `tests/` be scanned? Tests write family names as expected values
   by design. Recommend and justify.
6. **Stage.** Which stages run the lint and the drift test, and does the commit stage need to
   reach them when a staged path changes a family literal? Say what `unit_scope` returns today
   for such a path and whether that is acceptable, given post-commit and pre-push.
7. **Overlap.** The narrow three-label pin in `test_reader_manifest.py`: keep, fold into the
   lint, or delete? One home for one rule.
8. **Old-prefix scan.** Does a catalog file that holds every family name trip
   `tests/architecture/test_no_old_prefix.py` or the secrets hook? Measure, do not assume.

## Acceptance

- D1. The generator runs from a bare interpreter (`python -I scripts/<name>.py`) and imports
  nothing first-party and nothing outside the standard library, pinned by an AST test.
- D2. The drift test is GREEN on the committed catalog; a one-character edit of the catalog is
  RED; a new family literal added to a throwaway copy of a source file is RED until regenerated.
- D3. Reset rule: a second spelling of `reader-manifest-v1` in a throwaway file under `tools/`
  is RED, naming the family and both sites.
- D4. Ratchet rule: one more spelling of a family that is already written several times is RED;
  removing a spelling and regenerating is GREEN with the count lower.
- D5. Every name matching the pattern is either a catalog family or a named exclusion with a
  reason; a test recomputes the set and compares.
- D6. `git diff --stat <parent>..HEAD -- src` is empty;
  `tools/regime_rows.py --python 3.12.15 --torch 2.13.0 --pysbd 0.3.4` still prints a
  `reader-manifest-v1` digest beginning `dc4cc42255ea67c1`.
- D7. The catalog's totals equal the lane's own measurement, quoted beside the conductor's:
  345 occurrences, 226 names, 78 written more than once. Any difference is explained by name.
- D8. `uv run basedpyright`, `ruff check`, `ruff format --check` and `lint-imports` are green;
  `tests/repo/test_freeze_predicate.py`, `tests/repo/test_collected_floor.py`,
  `tests/repo/test_member_table.py` and `tests/architecture/test_no_old_prefix.py` are green.
- D9. GUARD TEETH, each applied, observed RED with the failing test named, restored
  byte-identical, with the unmutated control GREEN: the reset rule removed; the ratchet
  comparison inverted; the drift test pointed at a stale catalog; an exclusion dropped; the
  scan narrowed to `src` only.
- D10. Every file, identifier and test name this slice adds is series-neutral.
- D11. The report lists each conductor-owned line the lane would have changed.

## Handoff

The lane commits its own work on the phase branch as follow-up commits (Conventional Commits,
`FOR-1820` in the subject, title 72 characters or fewer, body wrapped at 72, no attribution
lines), reads the tree-keyed post-commit record after each, and returns GREEN with the full
40-hex tip and the exit runner's JSON verbatim.

## Out of scope

- Renaming, moving or deduplicating any family literal. The ratchet only stops the count rising.
- Any change under `src/`.
- A hook or CI change.
- Families reset by later horizons; each adds its own name to the reset set.

## Rulings after the build (conductor, 2026-12-03)

Run `wf_e9a18bc9-d49`; design gate CONSTRAIN in one pass, 17 constraints; lane tip
`79355b674a06661c1848b45faaeb56daca2deb49`; conductor sweep
`1753df18e98610e1edded2971e57e4669902e392`. Review round 2 stopped on a question about what the
catalog covers.

| #  | ruling                                                                                                                                                                                                                                                                                                                                                                                                        | why                                                                                                                                                                                                                                                                                                                                                                                                      |
| -- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 9  | Names the code BUILDS at run time stay outside the catalog. The generator says so in its docstring, and the lint pins today's four build sites as an exact set (`BUILT_NAME_SITES`): two step and two checkpoint schema names of the D ladder, built from a prefix in `historical/d_ladder/d_ladder_artifacts.py` and `d_ladder_execution.py`. Contract row 5 is NOT met for those names, and that is stated. | Folding `+` chains into the template group makes the skeleton `{}-checkpoint-v1`, which the template rule reads as able to build `reader-identity-checkpoint-v1`; exempting it would open a hole in the one rule a regeneration cannot clear. Spelling the names as constants is a `src` edit in code that R18 has a later horizon rewrite anyway. The exact set makes that horizon unable to miss them. |
| 10 | RESTATED, ruling 4: the ratchet no longer rests on the generated catalog. `SPELLING_CEILINGS`, held by hand in the lint, names the 74 families written more than once today with their counts, checked by exact equality. Every family outside it is written once.                                                                                                                                            | MEASURED by three lenses: a new name written twice or three times and then regenerated left every test green, because the catalog is generated from the same tree. A regeneration cannot edit a hand-held table.                                                                                                                                                                                         |
| 11 | Each reset family is bound to its home file (`RESET_HOMES`), and the reset set must hold the three families the kernel's reader manifest defines.                                                                                                                                                                                                                                                             | The narrow pin this lint replaced bound the home; the fold dropped that arm. Emptying the reset set left every test green.                                                                                                                                                                                                                                                                               |
| 12 | A name is a wire family when it labels something a reader admits or an artifact records. The three reader families qualify although their strings are also hashed: the two written ids are stored in artifacts under those names, and ruling D30 names all three as families. The eight excluded derivation tags are hashed and labelled nowhere.                                                             | The integration lens noted that both groups are hash-domain tags; the difference is whether the name is also a label on a written artifact.                                                                                                                                                                                                                                                              |
| 13 | Not counted, by design, and written in the generator: a versioned name that is the prefix of a longer constant (a hash tag written `name-v1:`), and labels spelled with underscores.                                                                                                                                                                                                                          | The inclusion rule is syntactic and whole-constant; widening it is a classification pass for a later slice, not a ratchet.                                                                                                                                                                                                                                                                               |
| 14 | The lint runs in the repo tier: post-commit (recorded by tree, read by the push), post-ship, `check` and CI. It does not run in the commit stage or directly at pre-push.                                                                                                                                                                                                                                     | The pin it replaced sat in the unit tier. The push still refuses a failed post-commit record, so a second spelling cannot be pushed; it can be committed.                                                                                                                                                                                                                                                |
| 15 | `tests/repo/test_rewrite_path_refs.py` leaves the generated catalog out of its live-file list.                                                                                                                                                                                                                                                                                                                | MEASURED by the lane and re-run by a lens: with the catalog swept, the worker-command proof counted 9 files, not the 8 it pins. A generated file is regenerated by the moving change, never rewritten.                                                                                                                                                                                                   |
| 16 | The bytes form counts: `b"reader-manifest-v1"` is a second spelling.                                                                                                                                                                                                                                                                                                                                          | MEASURED by the integration lens; fixed by the lane in `79355b67`.                                                                                                                                                                                                                                                                                                                                       |

Raised with the operator, not blocking: ruling 9 leaves four family names outside the "single
home" that R18 promises until the D ladder's own horizon. The alternative is a `src` edit now in
two files that are not reader members.

Operator ruling heard first-hand on 2026-12-03 and applied in the same commit as this section:
"You're clear to edit the ci.yaml for the comment correction. Keep it comment changes under one
docs sweep commit though." The comment above the Python pin in `.github/workflows/ci.yaml` and
its twin in `mise.toml` now say the door pin is regime-free and why the patch stays exact; no
step, version or key changed.
