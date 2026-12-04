# M2 identity door: exit evidence, 2026-12-04

Horizon M2 of the platform refactor, Linear `FOR-1731`. This file is the record the horizon's
oracle asks for: the exit tip, the oracle clauses, the mutation proofs, the gates, the review
loop and every ruling, each with the command or the words that produced it. Labels: `[M]`
measured by the M2 conductor in the M2 worktree, 2026-12-02 to 2026-12-04 UTC; `[R]` relayed
from a lane worker, a review lens or another session and not re-run by the conductor. Nothing
here is estimated.

What this file cannot hold is listed last: the merge of this file's own pull request and the
trunk's CI after it are later than this commit and are recorded on Linear `FOR-1731`.

## Exit tip

| fact | value | evidence |
| --- | --- | --- |
| trunk tip the horizon started from | `bc948588f383abeea61216b7860553dbf7f9eb03` | `[M]` `git rev-parse origin/refactor/platform-topology` at session start; trunk CI success at 2026-12-02T15:31:53Z |
| trunk tip the published stack sat on | `1adcfc7bed197a1edaddf83655fb8da4ad157f73` | `[M]` the trunk moved twice during the horizon; the stack was rebased onto `ea7de7d42ba288329f475208e8b651fa96d6aa32` and then onto `1adcfc7b`, patch ids equal across both, 15 of 15 on the second |
| stack tip that was merged | `37446e44dc7d7a93f94df49f4e0609936b809006`, tree `48c37a1a4e35118b540d5726047f4c020159fcfb` | `[M]` `git rev-parse 37446e44^{tree}` before the merge |
| trunk tip after the merge | `89210474a27872d1aaba691acae29a3fc434d7d9` | `[M]` `git ls-remote --heads origin refactor/platform-topology` |
| tree of that tip | `48c37a1a4e35118b540d5726047f4c020159fcfb` | `[M]` `git rev-parse 89210474^{tree}` equals the stack tip's tree, and `git diff --stat 37446e44 89210474` is empty. The merge rebased the commits, so the hashes on the trunk differ from the stack's |
| trunk CI at that tip | "Lint + typecheck + unit tests (CPU)" completed, success, 2026-12-04T05:47:55Z to 06:03:52Z | `[M]` GitHub check runs API |
| pinned reader manifest digest | `dc4cc42255ea67c13de867ec28bc27a41ec49ffbd5f6c823a9005669bd9f6a76` | `[M]` unchanged from the door commit through every later commit of the stack |

## The stack

Five branches, merged into the trunk by one `gt merge` from the tip on 2026-12-04, standard
merge commits.

| # | branch | pull request | head merged | merge commit | issue |
| --- | --- | --- | --- | --- | --- |
| 0 | `refactor/charter/m2-status-active` | 479 | `e573cfb8d61264927284e82d12d5b58429a2eb42` | `c20654908281ca7c81f79dbdc32cd42eea936fe9` | FOR-1816 |
| 1 | `refactor/infra/m2-attestation-prefix-table` | 480 | `a9a61bd04562da23cc2a2d24d4be57298da33d3b` | `dbe94a50dc8c4a7cb2d33045cbbda22627c4178f` | FOR-1817 |
| 2 | `refactor/identity/m2-identity-door` | 481 | `5a1739e8382c78e66fc4f18d7ed53098eb97cc2b` | `c86f2ee6737237391ebac5595c80201e5e7c182e` | FOR-1818 |
| 3 | `refactor/tests/m2-identity-tier` | 484 | `9caa84b5d6549f2cb7f6fa93aeaa780444277ef7` | `b10111facdcffc7f96aea01db7dd11f061457d74` | FOR-1819 |
| 4 | `refactor/identity/m2-wire-family-catalog` | 485 | `37446e44dc7d7a93f94df49f4e0609936b809006` | `89210474a27872d1aaba691acae29a3fc434d7d9` | FOR-1820 |

## Contracts

| contract | what landed | pinned by |
| --- | --- | --- |
| reader-identity-door-v1 | each layer declares its reader members as data in a `reader_members.py`; `composition/reader_root.py` composes one frozen `ReaderIdentity` and every reader takes it as a required parameter; the kernel value module `kernel/identity/reader_manifest.py` defines the families `reader-manifest-v1`, `reader-identity-checkpoint-v1` and `reader-identity-source-v1`; the pin is the regime-free manifest digest; checkpoint family 57 members, source family 7 | `tests/identity/test_identity_epoch.py`, `tests/unit/kernel/identity/test_reader_manifest.py`, `tests/unit/composition/test_reader_identity_has_no_ambient_source.py`, `tests/architecture/test_reader_door_hygiene.py` |
| string-import-ban | zero `import_module` call nodes under `src` and `tools` outside the composition root; one named exclusion under `scripts/`, the three calls of `scripts/logger_smoke.py`, filed as Linear `FOR-1866` | `tests/architecture/test_string_import_ban.py` |
| attestation-prefix-table | one table of source attestation prefixes read by the bootstrap and by the worker; an empty prefix is refused by name on both sides | `tests/unit/ladder/run/worker/test_source_attestation.py`, `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py` |
| identity-tier | a test kind `identity` in `scripts/member_table.py` and the folder `tests/identity/`; the door test runs at commit on any identity input, on an edit of a gate script, on a file in the tier and on any file the door imports, staged deletions included; it runs at pre-push always | `tests/repo/test_suite_stages.py`, `tests/repo/test_collected_floor.py`, `tests/architecture/test_no_old_prefix.py` |
| non-member-import-review | each of the 22 direct non-member imports of a checkpoint member is a member or a reasoned exclusion: 3 became members, 19 are exclusions, and the door's own value module is a twentieth exclusion row; three guards against a later role change of an excluded module, a use-surface pin on every row, a kind check on port and names-only rows, and a review digest on four judgment rows | `tests/architecture/test_reader_import_review.py` |
| wire-family-catalog-and-define-once-lint | `scripts/wire_family_catalog.json`, generated by `scripts/wire_family_catalog.py` from an AST scan of `src`, `tools` and `scripts`; a lint that holds every family to its hand-held spelling count, binds each reset family to its home file, pins the four run-time-built D ladder sites as an exact set, and lets the stem of a reset family be written once | `tests/repo/test_wire_family_catalog.py`, 70 tests |

## Oracles

The plan's oracle, clause by clause. Clauses 1 to 3 are one script of eight arms that edits a
file, runs the door tests, reads which written ids moved and restores the file byte-identical.

| # | clause | evidence |
| --- | --- | --- |
| 1 | the identity test goes red on a one-byte member edit | `[M]` at `3d97a17fee7a193415365892cc8b9517bbd7f89c`: one byte in `kernel/artifacts.py`, a member of both families, RED and all three ids moved; one byte in `ladder/run/runner.py`, a checkpoint-only member, RED and the manifest and checkpoint ids moved. Controls GREEN: the live tree, and one byte in the non-member `ladder/run/worker_log_events.py` |
| 2 | red on a manifest shape edit | `[M]` same run: a member row dropped from the kernel layer, RED, 5 failed; a row's family changed in the ladder layer, RED, 2 failed |
| 3 | red on a re-ordered composition | `[M]` same run: two layers swapped, RED, 4 failed; two rows swapped inside a layer, refused at composition with `ValueError: layer 'kernel' rows are not in ascending dotted-name order` |
| 4 | zero `import_module` call nodes outside composition | `[M]` at `89210474`: `tests/architecture/test_string_import_ban.py` passes. An independent AST count of `import_module` and `__import__` call nodes reads zero under `src` and `tools`, and three under `scripts`, all in `scripts/logger_smoke.py` at lines 113, 122 and 129, the named exclusion |
| 5 | each of the 22 direct non-member imports is a member or a reasoned exclusion | `[M]` at `89210474`: `tests/architecture/test_reader_import_review.py` passes, 83 passed for the two files of clauses 4 and 5 together. The layer manifests hold 57 member rows, the three new members among them, and 20 exclusion rows: the 19 of the approved table plus `kernel.identity.reader_manifest`, the value module the door created, which did not exist when the 22 were counted |

Clauses 1 to 3 were first run at `3d97a17f` on 2026-12-03 and run again `[M]` at the merged trunk tip `89210474a27872d1aaba691acae29a3fc434d7d9` on 2026-12-04T05:50Z, with the door test at its new path `tests/identity/test_identity_epoch.py`: 8 arms, all as expected and restored, and the three written ids unchanged at `dc4cc42255ea67c1`, `6c6cd00dd0aea24a` and `c4326d8730272e42` in their first 16 characters, read with `tools/regime_rows.py --python 3.12.15 --torch 2.13.0 --pysbd 0.3.4`.

The exit sentence's last clause, "test paths are gone from member comments", is pinned by the
test-path scan in `tests/architecture/test_reader_door_hygiene.py`.

## Gates at each published tip

Every publish was one run of the bare command `mise exec -- just give-it-to-God`. The scope
guard chose the full gate each time. All rows `[M]`.

| publish | tip of the top branch | `just check` | live container gate | logger smoke in the image | post-ship |
| --- | --- | --- | --- | --- | --- |
| first, pull requests 479 to 481 | `5a1739e8382c78e66fc4f18d7ed53098eb97cc2b` | 12089 passed, 2 skipped | 43, 3 and 3 passed | PASS twice | 2290 passed |
| second, adds 484 and 485 | `792418ab60e06732c0a8a3276d5a5303f8e8c198` | 12162 passed, 2 skipped | 43, 3 and 3 passed | PASS twice | 2368 passed |
| fix round 1 | `af57aea42bcfa85c3e73f155fb0fb34667b35362` | 12164 passed, 2 skipped, 598.08 s | 43, 3 and 3 passed | PASS twice | 2370 passed |
| fix round 2 | `5c31e36df38129877667756c0396142eff4010aa` | 12167 passed, 2 skipped | 43, 3 and 3 passed | PASS twice | 2373 passed |
| fix round 3 | `d46d23d6c5ebdf4f28269538df1bddb44a3cb9b9` | 12170 passed, 2 skipped, 789.68 s | 43, 3 and 3 passed | PASS twice | 2376 passed |
| fix round 4 | `37446e44dc7d7a93f94df49f4e0609936b809006` | 12173 passed, 2 skipped, 474.13 s | 43, 3 and 3 passed | PASS twice | 2379 passed |

The two skips are the two CUDA-only cases. CI check "Lint + typecheck + unit tests (CPU)" read
success on all five pull request heads before the merge.

Publishes that did not publish, each recorded when it happened:

| when | what stopped it | handling |
| --- | --- | --- |
| 2026-12-03, three attempts | exit 125 before any container started: a Homebrew operation near 14:57Z removed `python@3.14` and left `podman-compose` with a dangling interpreter | operator ruling 17, `brew reinstall podman-compose`, then verified |
| 2026-12-03 | exit 75: another session held the host suite lock | waited on the lock, then relaunched; exit 75 means queued, not failed |
| 2026-12-04, round 4 | one live test failed: the MLflow server closed two artifact uploads and the capture lane raised `TelemetryGap` | nothing was pushed; no bound or retry changed; one re-run alone on an idle host passed. 1 failure in 7 live-gate runs, cause not established, filed as `FOR-1869` |

## The review loop

Budget five fix rounds, a door horizon under ruling R26. Used four. Every finding was verified
by the conductor before its fix was pushed, by a failing test first in every case but one: for
`d46d23d6` in round 3 the test and the rule were written in one step and the red arm was shown
by mutation afterwards. Every fix is a follow-up commit on the stack tip, so no published branch
was rewritten.

| round | reviewer and severity | thread | finding | fix |
| --- | --- | --- | --- | --- |
| 1 | Codex P2 | PR 485, comment `4794273267` | a template field may be empty, so a template could spell a reset family | `57cb14aae73f4b4360fef357678cb819a6c70ec0` |
| 1 | CodeRabbit Minor | PR 484, comment `4794305119` | a staged deletion of a file the door imports did not select the door at commit | `af57aea42bcfa85c3e73f155fb0fb34667b35362` |
| 2 | Codex P2 | PR 485, comment `4794637179` | a mixed version suffix built a reset family | `5c31e36df38129877667756c0396142eff4010aa` |
| 2 | CodeRabbit Minor | PR 485, comment `4794683500` | two version fields in one template | same commit |
| 3 | CodeRabbit Minor | PR 485, comment `4794683537` | the percent-format scan missed `%i` and the mapping-key form | `315328169a85f9ff2f91e9b88d29443804532304` |
| 3 | Codex P2 | PR 485, comment `4794888354` | a builder whose version suffix arrives at run time | `d46d23d6c5ebdf4f28269538df1bddb44a3cb9b9` |
| 4 | Codex P2 | PR 485, comment `4795192375` | a builder nested in a `+` chain produced no text | `37446e44dc7d7a93f94df49f4e0609936b809006` |
| 4 | CodeRabbit Minor, two | PR 485, comments `4795227520` and `4795227529` | a nested format spec, and the nested builder again | same commit |

Round 4 changed the design. Four rounds had each found one more way to assemble a name, so the
rule now reads the other way: the stem of a reset family, its name without the version, may be
written as a whole constant only in the family's home file. Measured first on the live tree:
each of the three stems appears in exactly one string constant under `src`, `tools` and
`scripts`. The module docstring states the accepted residue, a stem split across pieces and a
name that comes from data, and Linear `FOR-1873` owns it.

State at the merge `[M]`:

- Codex at `37446e44`: review completed, no findings, no unresolved findings.
- CodeRabbit approved pull requests 479, 480, 484 and 485, and replied on both round 4 threads
  after reading `37446e44`.
- CodeRabbit never reviewed pull request 481: it reported its review limit. Under operator
  ruling 14 the conductor posted `@codex review` there; Codex passed it twice with no findings.
- Every thread on the five pull requests has a reply that names its disposition. Four Codex
  threads on pull request 485 still read unresolved on GitHub although answered and fixed:
  `4794273267`, `4794637179`, `4794888354`, `4795192375`. No review was dismissed.

## Mutation proofs

All `[M]`. Each arm states what it expects, runs, and restores the file byte-identical.

| what | base | arms | result |
| --- | --- | --- | --- |
| the oracle, clauses 1 to 3 | `3d97a17fee7a193415365892cc8b9517bbd7f89c` | 8, two of them controls | all as expected and restored |
| conductor sweep of slice 2, four adversarial-lens guard pins | door branch before `3d97a17f` | 27 | all as expected and restored |
| conductor sweep of slice 3, the tier move's pins | `a6ff1e34188821d0e0ce04fa17d67d11f3ceba62` | 14 | all as expected and restored |
| conductor sweep of slice 4, the ratchet that regeneration cannot clear | `79355b674a06661c1848b45faaeb56daca2deb49` | 23 | all as expected and restored |
| fix rounds 1 to 3 | each fix's parent | one regression test per finding | RED before the fix and GREEN after, with one exception: for `d46d23d6` the test and the rule landed together, and its red arm was shown by mutation after the fix |
| fix round 4, the stem rule | `d46d23d6c5ebdf4f28269538df1bddb44a3cb9b9` | 5: the stem count check, the home check, bytes constants ignored, nested builder text dropped, the format-spec reduction reverted | each RED and restored |

That exception is a process slip, not a different standard: TDD in this repository means the
failing test comes first. RETRACTED 2026-12-04, review of pull request 486, comment
`4796186765`: the first version of this file said every finding was verified by a failing test
before its fix, in the section above and in this table, which contradicted this paragraph.

## Operator rulings heard for M2

Words are verbatim. "First-hand" means typed by the operator in the M2 session; "relayed" means
passed on by the sprint-tracking session and recorded as relayed.

| # | how heard | question | the operator's words |
| --- | --- | --- | --- |
| 1 | relayed | may M2 force-push its own stack on review rounds, through the publish recipe only | "Yes, every round" |
| 2 | first-hand | door question 1, what each artifact binds after M2 | "#1: aligned with rec" |
| 3 | first-hand | door question 2, family names under R18 | "2. aligned with rec" |
| 4 | first-hand | door question 3, where the pod worker's process starts | "3. the whole point of the refactor is to archive or delete the old branded filenames or rename them so that their platform agnostic where branding need not apply for instance *-series would apply or need to keep its branding for say h-series specific work but probe_launch goes generic. Does this help? communicate this need to the top level agent as well please so we're on the same page for the duration of the refactor sprint." |
| 5 | first-hand | door question 4, the rule for the 22 direct non-member imports | "4. aligned with recs" |
| 6 | relayed | the conductor's reading of ruling 4, shown as a table | "Bingo, the timing of the generic naming is left to you decide, more so by the end of the refactor, the idea is to have ideally dead code isolated and pending removal by end of session with a delete, and from a fresh repo perspective, all code migrated into the organization discussed in the plan, with new files used across the src/ or old files renamed into the new generics format/naming convention per workspace. That help?" |
| 7 | first-hand | name the new pod worker entry `composition.entrypoints.pod_worker` | "Yes, pod_worker" |
| 8 | relayed | whether "end of session" in ruling 6 means the end of the refactor or of each horizon | "end of the refactor, not per horizon. You got it right, that's a miss on my part." |
| 9 | relayed | an end-state line in the repo `CLAUDE.md` and a working ledger updated by a 30-minute loop | "Yes, relay it" |
| 10 | first-hand | add the neutral-names end-state bullet and the ledger pointer to the repo `CLAUDE.md` | "confirmed with the claude.md edit as relayed." |
| 11 | first-hand | approve the membership table: 3 new members, 19 exclusions | "Approved! that helps a ton. The role change blindspot is a gotcha though, so how can we guard against that?" |
| 12 | first-hand | add the three role-change guards to the door slice | "Yes, all three" |
| 13 | first-hand | add `identity` to the tier list in `CLAUDE.md` when slice 3 lands | "Yes, add it" |
| 14 | first-hand | CodeRabbit reported its review limit on pull request 481 | "ah, when coderabbit hits its limits, fallback to `@codex review` please" |
| 15 | first-hand | the `.pre-commit-config.yaml` lines that describe pre-push as unit plus e2e | "what about the .pre-commit-config.yaml lines? ah, stale paths. You're auth'd to update the lines with stale paths. or was there something else?" |
| 16 | first-hand | the comment above the Python pin in `.github/workflows/ci.yaml` | "You're clear to edit the ci.yaml for the comment correction. Keep it comment changes under one docs sweep commit though." |
| 17 | first-hand | may the conductor run `brew reinstall podman-compose` | "Yes, reinstall it" |
| 18 | first-hand | leave the four run-time-built D ladder family names outside the catalog until that code's own horizon | "Yes, pin and defer" |

The operator also started the 30-minute ledger loop by typing the `/loop` line in the M2
session on 2026-12-02.

One question is unanswered and is the operator's: asked 2026-12-04T04:41Z, whether a later
finding that is only a split-stem construction may be answered as accepted residue. It did not
block: Codex found nothing at the round 4 head, so no fifth round was owed.

## Decisions the conductor made

Below the seam, each reported when made.

| decision | why |
| --- | --- |
| slice 1 design gate: widen the success fixture of `test_d_ladder_worker_runtime.py` and nothing else non-additive; message strings stay byte-identical | the gate returned a decision that moved no frozen contract |
| slice 2: the door commit and the re-pin are the conductor's; the lane handed over 112 staged paths and never committed a member byte | identity re-pins are conductor work |
| slices 2, 3 and 4: one conductor sweep of verified pins after a review stop on tests-only minors, gated at the sweep tip, no larger review budget | the standing sweep rule; no behavioural defect was open in any of the three |
| slice 3: the secrets baseline was re-keyed with the pinned v1.5.0 `detect-secrets` binary in `scan --baseline` mode, path and line numbers only | the brief's ruling that the hook rewrites the baseline on a rename was false; the lane measured that the hook refuses a renamed file. RETRACTED in the brief |
| slice 3: acceptance restated from "same total" to "no node lost"; the door is selected for all 7 files it imports directly; narrowing is widen-only | the collected total rose by 9 new tests and lost none |
| slice 4: run-time-built names pinned as an exact set, hand-held spelling ceilings, each reset family bound to its home | the review found that regeneration cleared the ratchet; confirmed by operator ruling 18 |
| fix round 4: replace case-by-case builder scans with the stem rule | a fourth occurrence of one finding class is a seam, not a case |
| CodeRabbit's Minor on pull request 484 fixed in the horizon | valid, small and inside the slice's own rule, although a Minor may be filed |
| slices 3 and 4 as two sequential cascades, no fanout | both write the stage table and the collected floor |

## The vehicle

The repo-local workflow engine `.claude/workflows/td-phase-lifecycle.cascade.js`, launched by
absolute path, `phase.mode: arch`, `policy.publishMode: defer`, one cascade at a time.

| slice | vehicle | run id | how it ended |
| --- | --- | --- | --- |
| bookkeeping, FOR-1816 | conductor commits by hand | none | three commits |
| 1, FOR-1817 | arch cascade | `wf_b7f611a0-6e0` | pass 1 stopped at the design gate for a decision the conductor ruled; pass 2 CERTIFIED and VALIDATED; 17 agents `[R]` |
| 2, FOR-1818 | arch cascade, one conductor door commit, lane and fixer follow-ups | `wf_e3b09477-f6a` | design gate CONSTRAIN with 20 constraints; implementer handed the re-pin to the conductor; three resumes; ended BLOCKED at review on four tests-only minors; conductor sweep |
| 3, FOR-1819 | arch cascade | `wf_6512ce29-0e8` | ended at review round 1 on the acceptance wording; conductor ruling and sweep |
| 4, FOR-1820 | arch cascade | `wf_e9a18bc9-d49` | ended at review round 2; conductor sweep, then operator ruling 18 |

The local CodeRabbit leg of the first cascade was BLOCKED, not clean: the CLI was logged out.
That is not a pass, and the remote reviews above are the review of record.

## Defects found on the way

| defect | where it went |
| --- | --- |
| since M1 a commit that touches only a reader member selected no door test at commit: 57 of 57 member files escaped, measured with the real hook at `597d4f86` `[R]` | fixed in the horizon by the commit-scope rule of slices 2 and 3; the project memory entry that claimed the hook enforced it was retracted |
| the app's worktree hook does not pull the two DVC gate fixtures, so a fresh worktree fails the integration tier loud | `dvc pull` of both pointers in the M2 worktree; noted for M3's brief |
| the post-commit hook prints Passed for a failed stage | known; the per-tree record under `suite-records` is the verdict |
| `@coderabbitai resolve` resolves every CodeRabbit thread, including two posted a minute earlier and not yet addressed | both treated as open, fixed and answered; no blanket resolve since |
| a Homebrew operation removed the interpreter `podman-compose` ran on | operator ruling 17 |
| the 5 s wait for a real child in `test_h_probe_process.py` failed in 2 of 6 full unit runs | `FOR-1868`; no bound raised |
| the live gate discards the MLflow server's log on failure | `FOR-1869` |

## Leftovers filed

Seventeen issues, one per finding, each naming the pull request, the thread or lens, and the
commit it was observed at. Sixteen are under the milestone "Bug squashing (second pass)".

| issue | finding |
| --- | --- |
| `FOR-1859` | `_FILE_UNDER` is keyed on literal prefixes and raises KeyError on a renamed prefix |
| `FOR-1860` | no test pins that `hardware.py` gains no second prefix collection |
| `FOR-1861` | the value pin's docstring says it is the only test that names values |
| `FOR-1862` | whether a git subprocess timeout in the bootstrap reads as `bootstrap_source_refused` |
| `FOR-1863` | `scripts/` is a deferred root, so a bootstrap edit runs no unit test at commit |
| `FOR-1864` | the reader identity is composed before three entry points know they need it |
| `FOR-1865` | `composition/entrypoints/pod_worker.py` declares no `__all__` |
| `FOR-1866` | retire the `scripts/logger_smoke.py` exclusion of the string-import ban |
| `FOR-1867` | `worker_execution.py` compares against a `sentence_prediction` folder that no longer exists |
| `FOR-1868` | the 5 s wait for a real child fails under host load |
| `FOR-1869` | the live gate should keep the MLflow server's log on failure |
| `FOR-1870` | the wire-family lint runs at no blocking local stage |
| `FOR-1871` | versioned labels spelled with underscores or dots are in no catalog row |
| `FOR-1872` | whether hash-domain tags are families |
| `FOR-1873` | a reset family's stem split across pieces, or read from data, is not seen |
| `FOR-1874` | five dead-code candidates named by the post-ship report |
| `FOR-1875`, milestone M11 | spell the four run-time-built D ladder family names as constants; operator ruling 18 |

Not filed, recorded here only: the lane commit `a6ff1e34` of slice 3 carries no `FOR-1819` in
its subject. Fixing it would rewrite published history.

## Series-prefixed file names, the R27 count

Instrument `[M]`: over `git ls-files` at `37446e44`, a file name counts when one of its
`_`, `-` or `.` separated words, the extension excluded, is `e`, `d` or `h` followed by
optional digits.

| area | files |
| --- | --- |
| `tests` | 279 |
| `src` | 198 |
| `docs` | 31 |
| `configs` | 24 |
| `results` | 18 |
| `.claude` | 15 |
| `scripts` | 4 |
| `tools` | 2 |
| total | 571 |

No series member exists yet, so by the letter of the charter every one of these is outside its
member. M2 added 26 files and none of them carries a series prefix. This is the first count;
the charter asks for zero outside the series' own members at M12.

## Not verified

- CodeRabbit never read pull request 481. Codex is the only remote reviewer of the door itself.
- The cause of the two failures of the 5 s child wait, and of the one live-gate failure.
- Who ran the Homebrew operation that removed `python@3.14`.
- The findings of `FOR-1860`, `FOR-1862`, `FOR-1871` and `FOR-1872` are relayed from review
  lenses and were not re-measured at the exit tip.
- Agent counts and token totals of the cascades are relayed from the engine's own report.
- This file's own pull request, its merge and the trunk's CI after it: on Linear `FOR-1731`.
