# M3 workspace skeleton and spec door: exit evidence, 2026-12-15

Horizon M3 of the platform refactor, Linear `FOR-1732`. This file is the record the horizon's
oracle asks for: the exit tip, the exit and oracle clauses, the mutation proofs, the gates, the
review loop and every ruling. Labels: `[M]` measured by the M3 conductor in the M3 worktree,
2026-12-05 to 2026-12-15 UTC; `[R]` relayed from a lane worker, a review lens, the engine or
another session and not re-run by the conductor. Nothing here is estimated.

What this file cannot hold is listed last: the merge of its own pull request, the merge of the
fix below it and the trunk's CI after both. Those are recorded on Linear `FOR-1732`.

## Exit tip

| fact | value | evidence |
| --- | --- | --- |
| trunk tip the horizon started from | `2e7fb3415a54a69f6a4f36b277e37fd17716fa34` | `[M]` `git rev-parse` at session start and again by `git ls-remote` before the merge |
| stack tip that was merged | `d122ff74e70a97b7ff9397fb2e524acfa187f737`, tree `48e1ce446997920bed9646306ba38cde64bfb0b9` | `[M]` `git rev-parse` |
| trunk tip after the merge | `a13c3937bffeb64b05967d1740f887b67ee32607` | `[M]` `git ls-remote` |
| tree of that tip | `48e1ce446997920bed9646306ba38cde64bfb0b9` | `[M]` equal to the stack tip's tree; `git diff --quiet` between the two exits 0 |
| trunk CI at that tip | "Lint + typecheck + unit tests (CPU)" completed, success, 2026-12-15T17:47:55Z to 2026-12-15T18:00:32Z | `[M]` GitHub check runs API |
| pinned platform spec digest | `c3c4033435bb1efd0b2d52840c79462b169c0b81062677843ecc8f78e5120b7a` | `[M]` printed by `python -m entropic_platform.spec.schema platform.toml`, unchanged by the fix |

One fix and one docs sweep follow the merged stack and travel with this record: see "The review
loop".

## The stack

Eight branches, merged into the trunk by one `gt merge` from the tip on 2026-12-15, 17:33:29Z to
17:47:32Z, standard merge commits.

| slice | branch | pull request | head published | merge commit | issue |
| --- | --- | --- | --- | --- | --- |
| 0 | `refactor/charter/m3-status-active` | 487 | `8a914d5cb0d835999841dd9af6263f2cbfd8a427` | `accac29a193fdc1f27ac3b205b536bfc12e1200e` | FOR-1892 |
| 1a | `refactor/workspace/m3-namespace-switch` | 488 | `e7d39e219fbb9b4022bed997e81223ce5fc91387` | `79dc36ade44d5ccfcec9265b448503ce66ecf634` | FOR-1897 |
| 1b | `refactor/workspace/m3-workspace-members` | 489 | `4c1b4013a52920114dc97064b5765f041d893807` | `633b1ccc30954ea6d8c66dd58dcc5f5f99dc0ba6` | FOR-1893 |
| 2a | `refactor/workspace/m3-member-roots` | 490 | `2257ac150089ca5ea051d3b8d603e3caf8699eb5` | `4db90b1ec4bf444b1d3a24e60f5eb6b11a3a9506` | FOR-1894 |
| 2b | `refactor/workspace/m3-ratchets` | 491 | `b9e7375b852db469e34fd345f7294a6333de2cd1` | `2e6e2aa93d8fb6a1df3db48cb89e6d115ebb044d` | FOR-1905 |
| 4 | `refactor/workspace/m3-import-ban` | 492 | `04ddf78fe71eade68e6206b33306229865a8d4d6` | `c6a2df6620d18f4c1d02bc76747c4cc1070f1752` | FOR-1896 |
| 3 | `refactor/workspace/m3-spec-door` | 493 | `45502a58a2bafb9087fea333d0c0c71ace1c4866` | `153631bd5f5ceabd7b9b81ea5fe5ac7830d61556` | FOR-1895 |
| 2c | `fix/tooling/m3-export-stage-children` | 494 | `d122ff74e70a97b7ff9397fb2e524acfa187f737` | `a13c3937bffeb64b05967d1740f887b67ee32607` | FOR-1898 |

Graphite rebased the branches while it merged, so the second parents on the trunk differ from
the published heads. The equal tree is the certificate, not the hashes.

## Exit, clause by clause

| clause | evidence |
| --- | --- |
| seven members and the residue resolve under one lockfile | `[M]` a fresh worktree at `d122ff74`, `uv sync --all-packages` with uv 0.13.5: exit 0, 232 packages resolved, eight distributions installed, `uv.lock` unchanged |
| each empty member's gate runs from a bare directory | `[M]` `tests/repo/test_member_roots.py` and `tests/architecture/test_member_gates.py`, in the run quoted below. Since slice 3 the kernel and the platform hold code; "bare" means the member's own directory with its declared workspace dependencies beside it |
| the strict spec loader refuses duplicates, unknown keys, non-finite values and datetimes | `[M]` `packages/entropic-kernel/tests/unit/spec`, in the run quoted below, one refused and one accepted text per case |
| `platform.toml` carries the tool pins and the image digest | `[M]` the file holds the image reference and digest, `runpodctl` with its version and hash, and `pysbd`; `tests/repo/test_platform_spec_parity.py` holds each equal to its second copy |
| the liftable-root import ban is in force | `[M]` `lint-imports`: 5 kept, 0 broken |
| the namespace shared by five members resolves under every gate tool | `[M]` `tests/architecture/test_shared_namespace_under_each_tool.py`, in the run quoted below |

The run quoted, `[M]` at `c0eca504201cc0e078684d940226b5f05047f2ba`, 2026-12-15: those files with
`tests/identity` and `tests/architecture/test_liftable_root_import_ban.py`, 343 passed, and
`lint-imports` 5 kept, 0 broken.

## Oracles

| # | clause | evidence |
| --- | --- | --- |
| 1 | a changed pin turns the identity tier red | `[M]` at `45502a58`: one character of the `runpodctl` version changed, 20 failed and 19 passed across the identity tier and the parity test; a reformat of the file stays green; restored byte-identical |
| 2 | `uv sync --all-packages` from a fresh worktree | `[M]` at `d122ff74`, the first row of the exit table. The environment did not exist before, the worktree was clean after, and the namespace resolved over six portions: five members and the residue |
| 3 | the import ban red under mutation | `[M]` at `8fe13574`: `import entropic_substrate.kernel` planted in the kernel root, the kernel contract BROKEN and exit 1, KEPT on revert. At `04ddf78f`: a header option that weakens every contract gives 15 failed while plain `lint-imports` still prints 5 kept, so the standing test is what catches it |
| 4 | the nested `CLAUDE.md` sentinel recorded PRESENT or ABSENT | `[M]` PRESENT, on demand. Three fresh `claude -p` runs from the checkout, client 2.1.341, root-file control present in each: nested token absent with no tool call, present after one read of a file under that member, absent after a read under another member. Five earlier runs in a scratch directory are VOID: their control failed |
| 5 | import-linter, basedpyright, deptry and pytest each shown to resolve the shared namespace | `[M]` green at the tip by the standing test of the last exit clause; `[R]` each arm shown red by the first lane. Named limit, operator ruling 5: deptry cannot tell the five sharing members apart, so import contracts bind imports between them |

## Gates

| tip | instrument | result |
| --- | --- | --- |
| `d122ff74` | `just check` | `[M]` exit 0, 13335 passed, 2 skipped, 0 type errors, 5 contracts kept |
| `d122ff74` | `scripts/run_exit_gate.py` over `just pc-ci` | `[M]` ok, certified tip equal to the tested tip, tree clean |
| `d122ff74` | `just container-test`, then `just logger-smoke-image` | `[M]` 43, 3 and 3 passed; both log emitters PASS in the pinned image |
| `d122ff74` | `mise exec -- just give-it-to-God`, the publish | `[M]` exit 0, the same full gate again, then eight pull requests READY |
| each published head | GitHub CI | `[M]` success on all eight before the merge |

## The review loop

Budget five fix rounds. Used one.

Before the merge: 23 threads, all from CodeRabbit, on pull requests 487 to 491. Codex completed
a review of all eight heads with no finding. The conductor judged every finding at the stack tip
with a direct probe and a control.

| disposition | threads |
| --- | --- |
| major, not valid: the path bootstrap keeps the whole workspace, not one member directory. CodeRabbit withdrew it | 1 |
| minor, not valid: the series-member test already goes red in both cases described. CodeRabbit withdrew both | 2 |
| already covered higher in the stack | 1 |
| already filed, `FOR-1903` | 1 |
| prose, corrected in the docs sweep | 3 |
| valid, minor or trivial, filed as `FOR-1922` to `FOR-1935` | 15 |

After the merge the threads were read again, as the standing lesson asks. Codex had posted one
P2 on pull request 493, 95 seconds after it merged, comment `4934048712`.

| round | reviewer and severity | finding | fix |
| --- | --- | --- | --- |
| 1 | Codex P2 | a schema whose constructor or `__post_init__` rewrites a validated value loads, so an unlisted version can pass and two different files can give one digest | `41e8fa3c5c34c1ad256bfaee4ada6ced2bb5d69b` |

Confirmed `[M]` before the fix, with two more symptoms of the same cause: a value left half-built
loaded, and a `ValueError` from schema code left the loader as a second exception type. No schema
in the tree has such a hook. The fix compares the finished value with the parsed file, by identity,
after the root is built. Tests first: 9 red of 41, then 41 passed.

CodeRabbit never reviewed pull requests 492 to 494: it reported its review limit. Codex is the
only remote reviewer of the import ban, the spec door and the export-stage isolation. No review was
dismissed and no paid review was taken. No published branch was rewritten.

## Mutation proofs the conductor ran

| guard | mutation | result |
| --- | --- | --- |
| built-value comparison, `41e8fa3c` | comparison removed; equality for identity; class check removed; only `TypeError` caught | 8, 1, 1 and 1 failed; control 41 passed |
| export-stage interpreter, `d7c8c57a` | the stage handed the checkout's interpreter | 14 failed, 33 passed; control 47 passed |
| its site-directory check, `d122ff74` | the first or the second directory left unchecked | exactly that directory's arm red |
| its host-site refusal, `d122ff74` | the lookup blind to a bare namespace directory | exactly that arm red |
| import ban, `04ddf78f` | header option planted; scratch child without `-S` | 15 failed; its pin failed |
| identity pin, `45502a58` | one pin changed | 20 failed |

Every mutated file was restored byte-identical.

## Operator rulings heard for M3

Words are verbatim. "First-hand" means typed or chosen by the operator in the M3 session.

| # | how heard | question | the operator's words |
| --- | --- | --- | --- |
| 1 | first-hand | D1, the spec format for `platform.toml` | "Adopt as amended (Recommended)" |
| 2 | first-hand | D26, deptry's blind spot inside the shared namespace | "lets look for another reputable tool else fall back to own roots for the five"; replaced by ruling 5 |
| 3 | first-hand | how to build the shared namespace while the image is frozen | "PEP 420 plus a mask mount (Recommended)" |
| 4 | first-hand | one line of `.pre-commit-config.yaml`, plan row D37 | "Yes, that one line (Recommended)" |
| 5 | first-hand | D26 again, given a modular monolith | "Accept, bind by contract (Recommended)" |
| 6 | first-hand | how to run the suites on a loaded host | "Allow the 4-worker cap (Recommended)" |
| 7 | relayed | ledger loop from 30 to 60 minutes | "Yes, 60 minutes" |
| 8 | first-hand | the image build context after the workspace table | plan row D38 |
| 9 | first-hand | one line of `.github/workflows/ci.yaml`, plan row D39 | "Yes, that one line (Recommended)" |
| 10 | first-hand | the seven member roots on the `Containerfile` path line, plan row D40 | "Yes, that one line" |
| 11 | first-hand | repair FOR-1898 inside M3 | "Repair in M3" |
| 12 | first-hand | the `Containerfile` comment above `COPY packages/` | "Yes, comment only" |
| 13 | first-hand | resume the FOR-1898 run after a permission denial | "Yes, resume" |
| 14 | first-hand | rerun a post-commit stage whose failed record came from a worktree without test data | "Run it here" |
| 15 | first-hand | the first publish of the stack | "Publish it" |

Ruling 15 was not needed: R26 and the brief already granted the first publish. The conductor
asked anyway and the certified stack waited about 19 hours. That delay is the conductor's error.

## Decisions the conductor made

| decision | why |
| --- | --- |
| one `.containerignore` line in slice 1b | a consequence of ruling 8: without it the ruled copy line copies nothing |
| `uv.lock` written by uv 0.11.6, the image's version, not the host's 0.13.5 | the host's version rewrites the lock's header and unrelated markers; uv 0.11.6 reads both `[M]` |
| seeded standard-library permutations for the canonical scheme's property test | the plan's wording named `hypothesis`, which is not a dependency |
| `entropic_platform.spec.schema` has one entry point | it prints the digest and is the re-pin instrument; nothing else outside tests reads the module yet |
| slice 2c closed by one conductor sweep in place of a third review round | all findings were minor and in tests. One lens had read FAIL on one of them, where the standing rule assumes a pass |
| an isolation guard's redirect is not a permission denial | it names the equivalent to run and withholds nothing; the review evidence after it was admitted |
| review findings judged by the conductor alone | no separate verification lanes were run, which the triage card asks for |

## The vehicle

The repo-local `.claude/workflows/td-phase-lifecycle.cascade.js`, by absolute path,
`phase.mode: arch`, `policy.publishMode: defer`, one cascade at a time.

| slice | run id | how it ended | subagent tokens `[R]` |
| --- | --- | --- | --- |
| 0 | none | conductor commits | none |
| 1a | `wf_8091a154-ae4`, `wf_fd96bc70-240` | DECISION at the design gate, then CERTIFIED | not summed |
| 1b | `wf_8800a02a-bf2`, `wf_6a72d948-5cd`, `wf_e629eb60-d7a` | two stops ruled by the conductor and the operator, then CERTIFIED | not summed |
| 2a | `wf_a6d3b30a-07b` | CERTIFIED after resumes | at least 10.6 million |
| 2b | `wf_72e72e6c-527` | CERTIFIED in one launch | 5.8 million |
| 4 | `wf_9872834e-a20` | hub hand-off, then CERTIFIED | 3.5 million |
| 3 | `wf_fbcc9f83-9aa` | hub hand-off, then CERTIFIED | 4.1 million |
| 2c | `wf_1b5d18ea-003` | three stops, then one conductor sweep. No engine validation stage ran; the conductor ran its three gates | 5.4 million |

Two stages returned before the exit-gate runner they had started finished. Neither return was
taken as a certificate: the validation stage's own finished run was.

## Defects found on the way

| defect | where it went |
| --- | --- |
| a child of an export stage loaded the checkout's code, so a record could vouch for code the commit lacks | fixed in the horizon, slice 2c |
| an exit gate run from a worktree without test data writes a failed record every worktree shares | `FOR-1919` |
| a fixer stage can return while its commit's post-commit stage runs | `FOR-1920` |
| uv floats to its latest version on the host and in CI while the image pins one | `FOR-1900` |
| the pinned image cannot import the members, because its path is baked in | `FOR-1899`, narrowed to that half, M4 |

## Leftovers filed

Under "Bug squashing (second pass)" unless a milestone is named: `FOR-1900` to `FOR-1903`,
`FOR-1907` to `FOR-1911`, `FOR-1915` to `FOR-1935`. For M4: `FOR-1899`, `FOR-1906`, `FOR-1912`,
`FOR-1913` and `FOR-1914`, the last one a decision for M4's design gate. The docs sweep in this branch
answers the comments on `FOR-1902`; its two original sites stay open, because one is a byte of
`Containerfile` and the other may be a hashed reader member.

## Collected floors

Raised to what the tree under this commit collects `[M]`, `--collect-only` over each tier and stage.

| stage | floor before | floor now |
| --- | --- | --- |
| pre-commit | 9531 | 9926 |
| post-commit | 1357 | 2945 |
| pre-push | 9667 | 10080 |
| post-ship | 1693 | 3288 |
| check | 11339 | 13347 |
| check-fast | 10867 | 12867 |

## Series-prefixed file names, the R27 count

Instrument `[M]`, M2's rule: over `git ls-tree -r`, a file name counts when one of its `_`, `-`
or `.` separated words, the extension excluded, is `e`, `d` or `h` followed by optional digits.

571 at the start of M3 and 571 at the fix commit, the same files: `tests` 279, `src` 198, `docs`
31, `configs` 24, `results` 18, `.claude` 15, `scripts` 4, `tools` 2. M3 moved no series file, so
none sits inside a series member yet. The charter asks for zero outside the series' own members
at M12.

## Not verified

- CodeRabbit never read pull requests 492 to 494.
- The sentinel result holds for client 2.1.341 only.
- Token totals and agent counts are the engine's own report. Slices 1a and 1b were not summed.
- The findings behind the leftovers filed before 2026-12-15 were measured when filed, not again at
  the exit tip.
- The merge of the fix and of this record, and the trunk's CI after them: on Linear `FOR-1732`.

## Final ledger snapshot, 2026-12-15

- Trunk `a13c3937bffeb64b05967d1740f887b67ee32607`. Above it, not merged when this was written:
  the fix `41e8fa3c5c34c1ad256bfaee4ada6ced2bb5d69b`, the docs sweep
  `c0eca504201cc0e078684d940226b5f05047f2ba` and the commit that holds this file.
- Oracle clauses evidenced 5 of 5. Slices merged 8 of 8. Issues Done 9 of 9 by Linear's own state:
  it closed `FOR-1732` and `FOR-1895` when their pull requests merged, before this record existed
  and before the fix landed.
- Open decisions that block M3: none. For M4's design gate: `FOR-1914`.

The full ledger is `.claude/state/M3-LEDGER.md` in the M3 worktree, untracked by design.
