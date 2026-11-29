# M1 rails before motion: exit evidence, 2026-11-28

Horizon M1 of the platform refactor, Linear `FOR-1730`. This file is the record the horizon's
oracle asks for: the gates, the oracles and the mutation proofs, each with the command that
produced it. Labels: `[M]` measured by the M1 conductor in the M1 worktree on 2026-11-28 UTC;
`[R]` relayed from a lane worker's report and not re-run by the conductor. Nothing here is
estimated.

What this file cannot hold is listed last: CI at the final tip, any answer to this commit's own
push and the merge are later than this commit and are recorded on the Linear issue.

## Baseline

| fact | value | evidence |
| --- | --- | --- |
| trunk tip the horizon started from | `3799b6d7810ff481cf03c241f91db463f0bb7493` | `[M]` `git rev-parse origin/refactor/platform-topology` at session start |
| `just check` at that tip | exit 0, 11175 passed, 3 import contracts kept | `[M]` one run, 619 s |
| `just pc-ci` at that tip, base `origin/main` | exit 0 | `[M]` one run. Its pre-push stage verified nothing: a published tip has no unpublished commit |
| trunk CI at that tip | `Lint + typecheck + unit tests (CPU)` completed, success | `[M]` GitHub check runs API |
| trunk tip the stack is based on | `65ab8d1a12b939d7905246e28d008fba8e4f9b88` | `[M]` the sprint conductor pushed one commit to the trunk during the horizon, `chore(tooling): review refactor/* base branches`; the stack was restacked onto it with `gt restack` before anything was published |

## The stack

Thirteen branches on trunk tip `65ab8d1a12b939d7905246e28d008fba8e4f9b88`, published as pull requests 457 to 469 on
2026-11-28 with `just give-it-to-God`. This table names branches and pull requests, not commits:
a review fix restacks every branch above it and changes their hashes. The pinned tip of each
publish is on Linear `FOR-1730`.

| # | branch | pull request | first commit's subject | issue |
| --- | --- | --- | --- | --- |
| 1 | `refactor/hooks/m1-forward-port-pr-444` | 457 | docs(hooks): FOR-1724 retract the "plugin already runs uv sync" claim | FOR-1753 |
| 2 | `refactor/charter/m1-status-r26` | 458 | docs(plans): record ruling R26 and mark horizon M1 active | FOR-1753 |
| 3 | `refactor/tooling/m1-give-it-to-god` | 459 | chore(tooling): add give-it-to-God READY publish recipe | FOR-1754 |
| 4 | `refactor/tests/m1-member-table` | 460 | refactor(tooling): derive stage and scope paths from member table | FOR-1755 |
| 5 | `refactor/tests/m1-collected-floor` | 461 | test(repo): add the collected-test floor | FOR-1756 |
| 6 | `refactor/tests/m1-scope-self-tests` | 462 | test(repo): pin every scope pattern to a tracked path | FOR-1757 |
| 7 | `refactor/tooling/m1-import-rewriter` | 463 | feat(tooling): rewrite import forms and string targets on a dry run | FOR-1759 |
| 8 | `refactor/tests/m1-suite-plugin` | 464 | refactor(tests): move conftest jobs to a plugin with an origin probe | FOR-1758 and FOR-1760 |
| 9 | `refactor/tests/m1-d13-equivalence-pins` | 465 | test(h1): port the L4e golden and the FOR-1713 hand-off pins | FOR-1761 |
| 10 | `refactor/cleanup/m1-d22-deletions` | 466 | refactor(ladder): delete the paths only tests construct (D22) | FOR-1762 |
| 11 | `refactor/tests/m1-folder-is-kind` | 467 | refactor(tests): select gates by folder and drop the unit marker | FOR-1758 |
| 12 | `refactor/infra/m1-live-gate-provider` | 468 | fix(infra): pin the live gate to the compose provider it measures | FOR-1763 |
| 13 | `refactor/charter/m1-exit` | 469 | docs(plans): record M1 exit evidence and mark the horizon done | FOR-1730 |

## Contracts

| contract | what landed | pinned by |
| --- | --- | --- |
| collected-test-floor | every tracked test file lies under a declared tier; every tracked test file yields a collected test; per-tier and per-stage floors on what pytest really collects | `tests/repo/test_collected_floor.py` |
| stage-table-single-source | `scripts/member_table.py` is the one table of member roots; the stage driver, ship scope, dead-code report and the logger smoke registry test derive from it; an exported commit is judged by its own `table` output | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py` |
| scope-pattern-self-tests | every guard pattern, deferred root, series path and report root names a tracked path or sits in a reasoned allow-list; the type checker, linter, import contracts and pytest see every member root | `tests/repo/test_scope_patterns.py` |
| import-rewriter-dry-run | from one path mapping, `import a.b as m`, `from a.b import x` and `from a import submodule` are rewritten by `ast`; dotted names in strings, comments and other files as whole tokens; the dry run reports per form and writes nothing. Since review round 5 an unaliased `import a.b` and every expression that names a moved module are reported for a human and never rewritten. RETRACTED 2026-11-29: this row said `import a.b` is rewritten, true until round 5 | `tests/repo/test_rewrite_path_refs.py` |
| string-target-resolution-test | a string patch target passed in one of the four call forms the scan recognises is bound in the module it names; 72 first-party targets resolved. RETRACTED 2026-11-29: this row said "every string patch target in the suite"; the forms the scan does not see are on Linear `FOR-1766` | `tests/architecture/test_string_patch_targets.py` |
| export-origin-probe | a session is refused when a module the tree owns was loaded from outside the tree pytest was started in | `tests/repo/test_suite_plugin.py` |
| pytest-plugin-in-place | the suite lock, git isolation, determinism and logging jobs moved from `tests/conftest.py` to `tests/suite_plugin.py`, loaded by name | `tests/repo/test_suite_plugin.py`, `tests/repo/test_suite_lock.py` |
| markers-folder-is-kind | gates select by folder through the stage table's `check` stage; the `unit` marker is removed from 458 files; `slow` is the cost marker and `integration` the need marker | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py` |
| d13-equivalence-pins | the L4e segmentation golden and the FOR-1713 hand-off pins, relocated to the tier layout | `tests/unit/core/sentence/test_segmentation_golden.py`, `tests/unit/ladder/run/test_h_codec_handoff.py`, `tests/unit/ladder/run/test_h_pair_request.py`, `tests/architecture/test_progress_writer_structure.py` |
| d22-deletions | 11 of 16 measured unwired paths deleted, 5 kept by two operator rulings | `docs/plans/measurements/m1-d22-unwired-paths-2026-11-27.md` |

The publish recipe of ruling R26, `just give-it-to-God`, is pinned by
`tests/repo/test_give_it_to_god.py` and `tests/repo/test_pr_authoring.py`. The live gate's
compose provider pin, found by this horizon's own exit gate, is pinned by
`tests/repo/test_pin_compose_provider.py`.

## Oracles

| oracle | result | evidence |
| --- | --- | --- |
| reader identity, regime rows | byte-identical before and after the deletions, 229 bytes | `[M]` `tools/regime_rows.py --python 3.12.15 --torch 2.13.0 --pysbd 0.3.4`, stdout of an export of the commit before and of the tree after, compared with `cmp` |
| the two rows | `_CHECKPOINT_REGIME_TABLE[('3.12.15', '2.13.0')]` begins `258ec53bb9c9ee76` and `_SOURCE_REGIME_TABLE[('3.12.15', '0.3.4')]` begins `2e140f6e277307d6`: the first 16 hex digits of each. The full values are the ones pinned in `tests/unit/core/observation/test_identity_epoch.py` | `[M]` same run |
| reader-identity member files | no byte changed across the whole stack | `[M]` `git diff --stat` from the trunk tip to the stack tip over the 54 member files is empty, re-run after the review fixes |
| what the hermetic gate selects | the old `-m unit` set was 11,334 tests; `check` selects 11,339: the same tests, minus 9 pins this change rewrote, plus their 13 replacements and the one test that carried no marker, `tests/e2e/test_logger_smoke.py::test_every_active_series_path_records_what_it_emits` | `[M]` `pytest --collect-only -q` before and after on one tree, node ids compared with `comm` |
| what the live gate selects | `-m integration` is 49 tests before and after | `[M]` same method |
| dead-code report | 13 modules before the deletions, 5 after: the four H1 groundwork modules and the kept analysis adapter | `[M]` `scripts/dead_code_report.py` |
| post-commit stage, every commit of the stack | PASS, read from the per-tree record, not from the hook line | `[M]` `suite-records/<tree>.json` for each commit |
| `just pc-ci` against the trunk, before the provider pin | exit 0 at `676ee2fd0cd20a9bacd41ddf244daf08c4fb31fe`, tree clean | `[M]` one run, 395 s. prek prints nothing from a passing hook, so what its pre-push stage ran is not in the log |
| `just check`, before the provider pin | 11337 passed, 2 skipped, 3 import contracts kept, at `676ee2fd` | `[M]` inside the first `just give-it-to-God` run, 537 s |
| live gate, default compose provider | FAILED at `676ee2fd`: health wait timed out with the server answering 200; nothing was published | `[M]` the same run |
| live gate, `PODMAN_COMPOSE_PROVIDER` set to podman-compose | exit 0 at `676ee2fd`: 43 passed, 3 passed, 3 passed | `[M]` one control run of `just container-test` |

## Gates at the first published tip

All `[M]`, at stack tip `5419a7d8d0ee44fb514725860505dd4ab4e90a44`, tree clean, on 2026-11-28.

| gate | result |
| --- | --- |
| `just pc-ci`, base the trunk | exit 0 |
| `just check`, inside `just give-it-to-God` | 11346 passed, 2 skipped, 3 import contracts kept |
| `just container-test`, provider pinned | 43 passed, 3 passed, 3 passed across its three phases |
| `just logger-smoke-image` | PASS on both active series paths |
| `gt submit --stack --publish` | pull requests 457 to 469 created, pre-push hook passed |
| `just post-ship` | 1702 passed; dead-code report lists the 5 kept modules |

## Review round 1

Reviewers: Codex on all thirteen pull requests, each at its head commit. CodeRabbit on 457 to
461; on 462 to 469 it answered "Review limit reached" and offered a paid on-demand review, which
was not triggered. Six inline findings, each checked against the stack tip.

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 458 | CodeRabbit, major | R26 and R23 together do not say what happens to a major finding left when the budget ends | confirmed | fixed in `refactor/charter/m1-status-r26`: R26 says such a finding is never a leftover |
| 458 | CodeRabbit, minor | `CLAUDE.md` does not name the publish supersession | superseded | pull request 459, the next in the stack, adds the dated retraction to house rule 1; R26 now points at it |
| 460 | Codex, P2 | `dead_code_report.py --package src/entropic_substrate` reads entrypoint roots under `src/` | confirmed, reproduced: 7 modules against 5 | fixed in `refactor/tests/m1-member-table` |
| 461 | CodeRabbit, minor | the floor's child collection inherits `PYTEST_ADDOPTS` | confirmed | fixed in `refactor/tests/m1-folder-is-kind`, which holds the file's current version |
| 463 | Codex, P2 | a split import regroups names and changes import order | confirmed, reproduced | fixed in `refactor/tooling/m1-import-rewriter`: contiguous runs keep the order |
| 468 | Codex, P2 | the provider pin tests search `/usr/bin` and `/bin` | test hardening, not reproducible on this host | fixed in `refactor/infra/m1-live-gate-provider` |

## Review round 2

Corpus: the comments posted after the round 1 fixes were published at stack tip
`57291e2e9275a6c5eaacb7630a03f2f53318410c`. Codex reviewed all thirteen new heads and found one
thing. CodeRabbit's hourly allowance had reset, so it also reviewed 460, 461, 464, 465, 466
and 469, some of them at their round 1 heads. Ten new inline comments.

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 460 | CodeRabbit, minor | a root file's `from pkg import leaf` is not an edge in the dead-code report | confirmed | fixed in `refactor/tests/m1-member-table`: root Python files are parsed for imports |
| 460 | CodeRabbit, minor | the explicit default package loses the repository base | duplicate | the round 1 Codex finding, already fixed |
| 460 | CodeRabbit, major | package patterns applied to every member make the per-pattern test fail for a member that lacks a subtree | superseded | pull request 462 replaces that test with a per-template check across members; the old test does not exist at the tip |
| 460 | CodeRabbit, minor | the test's relative `--package` spelling depends on the working directory | test hardening | fixed: the directory is pinned, with a control from another directory |
| 461 | CodeRabbit, reply | will not mark the `PYTEST_ADDOPTS` finding addressed on 461 while the fix is in 467 | superseded | the tip has the fix |
| 463 | Codex, P2 | an import of only an unmoved sibling is counted as a rewrite, so `--check` stays red | confirmed, reproduced | fixed in `refactor/tooling/m1-import-rewriter` |
| 465 | CodeRabbit, minor | the writer scan misses annotated bindings and slots | test hardening | fixed in `refactor/tests/m1-d13-equivalence-pins`, walrus bindings included |
| 469 | CodeRabbit, minor | this record spells the recipe in lower case | not valid | the only lower-case spelling is the branch name `refactor/tooling/m1-give-it-to-god`; every command says `give-it-to-God` |
| 469 | CodeRabbit, minor | the mutation rows lack their test command | confirmed | fixed here: the procedure and the files run are stated |
| 469 | CodeRabbit, minor | both sides of a mutation are cut to the same prefix | confirmed | fixed here: the full text of both sides is recorded |

## Review round 3

Corpus: the comments posted after the round 2 fixes were published at stack tip
`9c3efb69f05bff59a0a0d05a935e8eb1cf26e26b`. 37 new inline comments: two replies from
CodeRabbit on its own earlier threads, and 35 findings. Codex left three, all on 463.
CodeRabbit left 27 on 463, two on 465 and three on 469. This was the third round of a budget
of three, so the loop ends here. RETRACTED 2026-11-28: it did not end here. The answer to this
round's push left findings open that may not be filed, and the operator ruled a fourth round;
see "Review round 4".

Fixed in this round, 15 comments:

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 463 | Codex, P2, twice; CodeRabbit, minor | an excluded file's unresolved import still fails the sweep with exit 3 | confirmed, reproduced | fixed in `refactor/tooling/m1-import-rewriter`: the exclude globs are consulted before an unresolved reference is recorded |
| 463 | Codex, P2; CodeRabbit, major | an unaliased `import old.mod` rewritten to another top-level package strands a bare use of `old` | confirmed, reproduced | fixed: the statement is reported and left, and that module's dotted names in the same file are left with it |
| 463 | CodeRabbit, major | `from pkg import name` is redirected although `pkg/__init__.py` binds `name` to something other than the submodule | confirmed, reproduced in 6 forms | fixed: the initializer is read by `ast`; such a statement is reported and left |
| 463 | CodeRabbit, major | a relative import is skipped silently even when the move breaks it | confirmed, reproduced in 4 cases | fixed: the target is resolved before and after the mapping and reported when it differs; relative imports are never rewritten |
| 463 | CodeRabbit, major | a shorter mapped prefix rewrites a kept descendant | confirmed, reproduced | fixed: each key is held back from every kept name below it, not only its direct children |
| 463 | CodeRabbit, minor | the exit codes in `scripts/CLAUDE.md` do not match the code | confirmed | fixed: 0 clean, 1 pending under `--check`, 3 unresolved only, 2 invalid mapping |
| 463 | CodeRabbit, minor | a mapping may produce a module name no import can spell | confirmed, reproduced | fixed: refused by name, exit 2 |
| 463 | CodeRabbit, minor | a directory without `__init__.py` that keeps an unmoved file is not treated as kept | confirmed, reproduced | fixed |
| 465 | CodeRabbit, minor | the writer scan misses a walrus used as the schema value | test hardening | fixed in `refactor/tests/m1-d13-equivalence-pins` |
| 469 | CodeRabbit, minor | collapsed whitespace makes a multi-line mutation unreadable | confirmed | fixed here: line breaks are written `\n` and indentation is kept |
| 469 | CodeRabbit, minor | a corrected guard is described as a re-run of one mutation | confirmed | fixed here: the row and the paragraph say a different line was mutated |
| 469 | CodeRabbit, minor | the file-move row cannot be reproduced by the text procedure | confirmed | fixed here: its own procedure is stated |

Each of the four major findings and the Codex P2 findings has a mutation row below, labelled
`r3-rewriter-*`. No CodeRabbit major and no Codex P0 to P2 finding from any round is left
unfixed at this commit. RETRACTED 2026-11-28: true only of the comments posted before that
commit was pushed. The reviewers' answer to the push opened one Codex P2 and a further case on
three of the major threads; "Review round 4" has them.

Not fixed in the horizon, 20 comments, every one minor or trivial. By ruling R26 they are
filed, after a check against the stack tip and a duplicate search, under the milestone
"Bug squashing (second pass)". The issue numbers are in "Review round 4".

| pull request | comments | subject |
| --- | --- | --- |
| 463 | 15 | the string patch target scan in `tests/architecture/test_string_patch_targets.py`: shapes of patch call and of binding the scan does not read |
| 463 | 1 | the package-pair refusal names a recovery step that does not resolve it |
| 463 | 2 | cost of offset conversion and of applying edits on very large files; no measurement exists |
| 463 | 1 | the dry-run test compares content, so it cannot tell "no write" from "wrote the same bytes" |
| 465 | 1 | the writer scan tracks an alias for the whole module, not per function |

### The publish recipe's submit line, changed in the round 3 push

Not a review finding. Two messages from the sprint conductor, written on 2026-11-27, reached
the M1 session only on 2026-11-28 at 17:39 UTC, after three publishes `[M, the session's
message queue]`. They relayed the operator's own shape for the recipe: "its basically the
`just ship-it` but `--publish` instead of `--stack`". The recipe had been written with
`gt submit --stack --publish`. It now submits with
`gt submit --publish --no-edit --no-interactive --always`, in `refactor/tooling/m1-give-it-to-god`,
test first: 4 tests RED against the old line, then GREEN, and two mutation rows below,
`r3-gitg-*`. The three earlier publishes were run from the stack tip, where the two lines
publish the same branches, so nothing published differs. The earlier rows `gitg-ai` and
`gitg-no-publish` were measured against the old line and are kept as measured.

The same messages asked for two more things. Preflight question Q6, ruled (b) by the operator,
is recorded beside R26 in the plan. And the recipe's behaviour on the needs-full exit was to be
put to the operator before the recipe lands: it was, and the answer is ruling 7 below.

## Review round 4

A round beyond the budget, by operator ruling 8 below. Corpus: what the reviewers posted after
the round 3 fixes were published at stack tip `68d7060475c7506a2e51e19d67d13e18f025d475`.
Codex reviewed all thirteen heads: no findings on twelve, one new P2 on 463. CodeRabbit posted
six replies on its round 3 threads on 463 and one new finding on 465.

Why the stack was not merged at that tip: ruling R26, as worded on 2026-11-28, says a
CodeRabbit major or a Codex P0 to P2 finding is never a leftover. The conductor stopped with
DECISION-NEEDED and the operator chose a fourth round over filing them.

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 463 | Codex, P2; CodeRabbit on a major thread | a sweep after the move finds the importing file at its new path, treats it as unmoved, and misses its broken relative import | confirmed, reproduced: exit 0 and no diagnostic on a temporary tree | fixed in `refactor/tooling/m1-import-rewriter`: a relative import is judged under every identity the file may have, its source name and its destination name, and one broken reading reports it |
| 463 | CodeRabbit on a major thread | an import of the old root inside another function is accepted as keeping the module-level binding | confirmed, reproduced | fixed: only an unconditional module-level import counts |
| 463 | CodeRabbit on a major thread | a star import in the package initializer hides what a name is bound to | confirmed, reproduced | fixed: a star import makes the name ambiguous, so the statement is reported and left |
| 463 | CodeRabbit, minor | the documented exit codes omit what a dry run without `--check` returns; "every string patch target" overstates the scan | confirmed | fixed in the same commit: the codes are documented in the order the code tests them, and the claim is narrowed |
| 465 | CodeRabbit, minor | an alias made by an unpacking assignment is not followed by the writer scan | confirmed, reproduced with the file's own `scan` | filed as Linear `FOR-1779` |
| 463 | CodeRabbit, two replies | withdraws its recommendation to drop the count floor; will not mark the annotation nit addressed | no action | both were already excluded with reasons on `FOR-1764` |

Before the fix all four probes of the residual cases behaved as the reviewers said; after it
each exits 3 with a `needs a human` line. Ten new tests were RED before the fix. The four
mutation rows are below, labelled `r4-rewriter-*`.

The leftovers of round 3 were filed between the two rounds: Linear `FOR-1764` to `FOR-1778`,
two parents and thirteen children, after a read-only verification lane classified each of the
twenty against the tip: 14 confirmed, 2 test hardening, 2 measurement gated, 1 not valid and
1 annotation nit. The last two were not filed; their reasons are on `FOR-1764`.

## Review round 5

A second round beyond the budget, by operator ruling 9 below. Corpus: what the reviewers posted
after the round 4 fixes were published at stack tip `ff8ad06fec4dca2c55dc2162e6e5edca5160ee6b`:
17 comments. CI was green on all thirteen heads at that tip.

Why the stack was not merged at that tip: the answer opened two new Codex P2 findings and a
further case on two of CodeRabbit's major threads, all on the import rewriter of pull request
463, and all four reproduced on temporary trees with the file changed or accepted and no
diagnostic. Two pushes in a row had each drawn four blocking findings, every one beside the
previous fix. The conductor stopped with DECISION-NEEDED and recommended one round that closes
the class instead of the cases; the operator chose it over filing the four and merging.

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 463 | Codex, P2 | `import pkg; from pkg import a; print(pkg.a)` becomes `print(newpkg.a)` with nothing binding `newpkg` | confirmed, reproduced | closed by the rule below: the expression is reported and left |
| 463 | Codex, P2 | `import pkg.a` with the use spelled `pkg . a`: the import is rewritten, the expression is not | confirmed, reproduced | closed by the rule below: neither is rewritten, both are reported |
| 463 | CodeRabbit on a major thread | a module-level peer import placed after the bare use is accepted as keeping the root bound | confirmed, reproduced | closed by the rule below: no peer import is consulted any more |
| 463 | CodeRabbit on a major thread; rated minor by the same reviewer on 464 | a star import inside a `match` case or an `except*` block of an initializer is not seen | confirmed, reproduced | fixed: the initializer check reads every node, see below |
| 463 | CodeRabbit, minor | the scanner's docstrings still say "every" string patch target and list no call forms | confirmed | fixed: the module docstring lists the four recognised forms and both docstrings are narrowed |
| 464 | CodeRabbit, minor, outside the diff | the relative-import check gives the old identity the destination file's package status, a false `needs a human` when an `__init__.py` becomes a module | confirmed, reproduced: exit 3 on an import that still resolves | not fixed: it fails closed and needs the path pairs, not the dotted names; filed as Linear `FOR-1781` |
| 469 | CodeRabbit, minor | two historical mutation rows cannot be reproduced from this tree | confirmed | the paragraph on historical rows under "Mutation proofs" names every such row, measured |
| 469 | CodeRabbit, minor | `livegate-pin-after-compose` moves the pin below the array assignment, not below a compose call | confirmed | the requested mutation was run and is tabled as `livegate-pin-after-up`; it goes RED at the same first assertion, see the note under "Mutation proofs" |
| 457 to 469 | CodeRabbit, pre-merge description check | the pull request bodies carry no "Gate evidence" section | confirmed: each body holds the commit message and no template section | not in this commit: the section is added to each body by hand after the round 5 publish, and the outcome is on `FOR-1730` |

### The rule that replaced the cases

Rounds 3 and 4 taught the rewriter, case by case, when rewriting an expression was safe: no
bare use of the old root, a peer import keeping it bound, a root that did not change. Each rule
read part of what a file binds, and each review found a case just past the part read.

In a Python file the tool now edits two things and nothing else:

- an import statement whose local names stay bound to the same thing: `import a.b as m`,
  `from a.b import x`, `from a import submodule`;
- text inside string literals and comments, found with the tokenizer and checked span by span
  against the source.

It edits no expression. Every expression that names a moved module in full is found by `ast`,
however its dots are spelled, and reported as `needs a human`: an attribute chain, a decorator,
an annotation written as code or quoted. An unaliased `import old.mod` is reported with them,
because it binds the top-level name and every use of that name is an expression. A Python file
that does not parse is reported and left alone. RETRACTED by this round: the stranded-root and
peer-import rules of rounds 3 and 4, and "an unparseable file is still token-rewritten"; the
tests that pinned them were replaced by tests of the rule.

The initializer check changed shape the same way. It no longer lists statement kinds. Any node
that spells the name where it could bind it counts, wherever it sits, as does a star import and
a `__getattr__` bound outside a class.

This is stricter than the rule put to the operator, which kept rewriting an expression or an
unaliased import when the top-level package did not change. The conductor ruled the stricter
form, below the seam: the same-package case has the same two holes, a spaced spelling and a
local name that shadows the package, and `[M]` this tree holds no unaliased dotted import of
either root, so the stricter form costs nothing here.

What it costs, `[M]` at this tree: nothing for a move of any submodule. A move of the root
package initializer itself would report 9 unaliased `import entropic_substrate` statements and
7 expressions, all of them `entropic_substrate.__file__`.

`[M]` after the change, through the command line on temporary trees: each of the four cases
above exits 3 with a `needs a human` line and the expression untouched. The three real-tree
proofs pass with their pinned numbers unchanged. 41 new or changed test cases were RED before
the code they test; 2 more, for a file that spells the name only with spaces, were added with
the fix that needed them and are proven by the mutation `r5-contiguous-prefilter-back`.

Two limits the change does not close:

- a reference through a local alias, `r.runner.go()` after `from old import pkg as r`, names no
  moved module in full. `[M]` on a temporary tree: exit 0 and no report. The tool never found
  these; filed as Linear `FOR-1782`;
- a string outside an annotation is text whatever evaluates it later, `eval` or `typing.cast`.
  The tool cannot tell such a string from a patch target. Documented in the tool, not filed.

### The reviewers' answer to the round 5 push

Published at stack tip `ad0cb35d6a185897577771870c2ab0f9c8809399`: `just pc-ci` exit 0, and
`just give-it-to-God` exit 0 on its first run, with `just check` at 11453 passed and 2 skipped,
the live gate at 43, 3 and 3 passed, the logger smoke PASS and the post step at 1809 passed.
CI completed with success on all thirteen heads. All `[M]`.

The answer, 12 comments, `[M]`. Codex reviewed all thirteen heads and raised two P2 findings
on 463. CodeRabbit closed the peer-import thread, approved 466 and raised three minors.

| pull request | reviewer, severity | finding | class | disposition |
| --- | --- | --- | --- | --- |
| 463 | Codex, P2 | after a move, the initializer of a moved package is looked for at its old path only, so an export it binds is redirected to the submodule: `from pkg import a` becomes `from newpkg import b as a` | confirmed, reproduced: exit 0 and the statement rewritten. Not a regression: the same at `25ef7ad9`, the commit before round 5 | filed as Linear `FOR-1783`, by ruling 9 |
| 463 | Codex, P2 | a relative import that climbs past the top of the destination package is read as clean | confirmed, reproduced: exit 0 and no report. Not a regression: the same at `25ef7ad9`. Nothing is rewritten | filed as Linear `FOR-1784`, by ruling 9 |
| 463 | CodeRabbit, minor, on a thread | the scanner's docstring says its count floor catches any lost call form; it catches one only when the count falls under the floor | confirmed by reading | filed as Linear `FOR-1785` |
| 469 | CodeRabbit, minor | the Contracts row of this file still says `import a.b` is rewritten | confirmed | fixed in this commit, with a dated RETRACTED note in the row |
| 469 | CodeRabbit, minor | the Contracts row of this file still says "every string patch target" | confirmed | fixed in this commit, with a dated RETRACTED note in the row |

Ruling 9 decides the two P2: a rewriter finding raised after the round 5 push is filed unless
it is a regression of the round 5 change. Each was run at the round 5 commit and, as a
control, at the commit before it, with the same result at both. Neither is in the class round
5 closed: one is a statement the tool only ever reports on, the other is where a moved
initializer is looked for. `FOR-1783` is the one that rewrites wrongly and is filed at high
priority: it should be fixed before the rewriter is applied to this tree after a move that
carries a package initializer.

This commit changes this file only. What the reviewers say of its push is answered on the pull
request and filed if valid, with no further push; that outcome is on Linear `FOR-1730`.

## Mutation proofs

117 runs tabled. All `[M]`. 115 rows are one run of the same procedure: replace the text in the first
column of the pair with the text in the second, in the file named; run
`PYTHONPATH=src python -m pytest <tests run> -q --disable-warnings -p no:cacheprovider`
serially from the repository root; restore the file and compare its SHA-256 with the original.
A row counts as RED only when pytest exits 1 and names at least one failed test. Each text is
shown as it was matched: a line break is written `\n` and the indentation after it is kept;
only the whitespace before the first character and after the last is dropped.

Two rows are a different procedure. `livegate-pin-after-up` replaces two texts in one run, and
its row shows both. The other moves a file and replaces no text:
`floor-file-moved-outside-every-tier`. Its steps were: `git mv` the file named in the row to
`packages/moved/tests/unit/`, run the same pytest command over
`tests/repo/test_collected_floor.py`, then `git mv` the file back to its original path. The
ledger row records the file byte-identical after the move back.

Historical rows. A row records what was proven when its text was live. `[M]` at this commit
the text of 8 tabled rows is no longer in the tree, so they cannot be re-run from it: `gitg-ai`
and `gitg-no-publish` (the submit line changed in round 3; the `r3-gitg-*` rows are their
successors), `floor-count-drop-unit` and `floor-fast-count-drop` (later branches of the stack
re-measured the floor numbers), the NOT RED row of `r2-rewriter-counts-unchanged-statement` (its
guard was removed, as told below), and `r3-rewriter-stranded-root-off`,
`r4-rewriter-peer-any-scope` and `r4-rewriter-star-export-ignored` (round 5 replaced the code
they mutate; `r5-unaliased-import-rewritten` and `r5-export-star-ignored` guard what took its
place). Each ran at the tree its branch had then. Those commits were rewritten by later
restacks and are on no branch; the ledger row of each keeps the hash it ran at. A row also
names the tests that failed then, and round 5 renamed or replaced some of those tests.

The row `livegate-pin-after-up` is the mutation a reviewer asked for: the pin moved below the
gate's first `up -d --build`. It goes RED at the test's first ordering assertion, the one that
compares the pin with the array assignment, exactly as `livegate-pin-after-compose` does. The
test's second ordering assertion cannot fail alone while the array is assigned before it is
used; no mutation of the pin isolates it.

The 22 rows of round 5 are the runs at the round 5 commit. 14 runs of the same mutations
made before the change's last restructuring, all RED, are in the ledger and not tabled.

3 runs were NOT RED on their first try, and each is kept. In two the test was too weak: the
scope test could not tell a mirrored scope from a widened one, and a control test could not
tell a stand-alone package from a member. Each test was strengthened and the same mutation
then went RED. The third is not a re-run of one mutation: the guard `if len(edits) == planned:`
was redundant beside a second condition, so removing it changed nothing. That guard was
deleted, the from-import count was given the condition it needed, and the RED row with the
same label mutates that new condition, which is a different line.

| group | mutation | file | text replaced | replaced by | tests run | result | tests that went RED |
| --- | --- | --- | --- | --- | --- | --- | --- |
| publish recipe (R26) | `gitg-and-chain` | `scripts/give_it_to_god.sh` | `just check\n    just container-test\n    just logger-smoke-image` | `just check && just container-test && just logger-smoke-image` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 2 failed, 18 passed, 1 warning in 4.96s | `test_a_red_step_of_the_full_gate_stops_before_the_submit` |
| publish recipe (R26) | `gitg-ai` | `scripts/give_it_to_god.sh` | `gt submit --stack --publish` | `gt submit --ai --stack --publish` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 4 failed, 16 passed, 1 warning in 2.99s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_ready_publish_does_not_regenerate_pr_titles_with_ai` |
| publish recipe (R26) | `gitg-no-publish` | `scripts/give_it_to_god.sh` | `gt submit --stack --publish` | `gt submit --stack` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 4 failed, 16 passed, 1 warning in 2.77s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_ready_publish_marks_the_whole_stack_ready_noninteractively` |
| publish recipe (R26) | `gitg-arm-renumber` | `scripts/give_it_to_god.sh` | `3)` | `4)` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 6 failed, 14 passed, 1 warning in 2.50s | `test_a_red_step_of_the_full_gate_stops_before_the_submit`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_any_other_scope_exit_publishes_nothing_and_is_the_exit_code`, `test_the_needs_full_arm_is_keyed_on_the_scope_guards_own_exit_code` |
| publish recipe (R26) | `gitg-other-exit-swallowed` | `scripts/give_it_to_god.sh` | `exit "${scope}"` | `true` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 4 failed, 16 passed, 1 warning in 3.55s | `test_any_other_scope_exit_publishes_nothing_and_is_the_exit_code` |
| publish recipe (R26) | `gitg-no-lock` | `justfile` | `uv run python tests/suite_lock.py give-it-to-God -- bash scripts/give_it_to_god.sh` | `bash scripts/give_it_to_god.sh` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 1 failed, 19 passed, 1 warning in 3.04s | `test_the_recipe_holds_the_suite_lock_around_the_whole_script` |
| publish recipe (R26) | `gitg-scope-pattern` | `scripts/ship_scope.py` | `"scripts/give_it_to_god.sh",` | (nothing: the text is removed) | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 1 failed, 19 passed, 1 warning in 3.14s | `test_a_change_to_the_publish_gate_itself_takes_the_full_gate` |
| publish recipe (R26) | `gitg-no-errexit` | `scripts/give_it_to_god.sh` | `set -euo pipefail` | `set -uo pipefail` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 5 failed, 15 passed, 1 warning in 4.01s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_red_static_gate_stops_before_the_submit`, `test_a_red_step_of_the_full_gate_stops_before_the_submit` |
| stage-table-single-source | `stage-table-rehardcode-unit` | `scripts/suite_stages.py` | `"pre-commit": Stage(tiers("unit"), "not slow"),` | `"pre-commit": Stage(("tests/unit",), "not slow"),` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 10.39s | `test_the_stage_table_grows_by_a_new_members_tiers` |
| stage-table-single-source | `stage-table-live-leaks` | `scripts/suite_stages.py` | `"pre-push": Stage(tiers("unit", "e2e"), None),` | `"pre-push": Stage(tiers("unit", "e2e", "live"), None),` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 2 failed, 80 passed, 1 warning in 10.38s | `test_the_push_stage_runs_unit_and_e2e_including_slow`, `test_the_stage_table_grows_by_a_new_members_tiers` |
| stage-table-single-source | `scope-mirror-ignores-members` | `scripts/suite_stages.py` | `for package, unit in member_table.mirrors(members=members):` | `for package, unit in member_table.mirrors():` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | NOT RED: 82 passed, 1 warning in 10.49s. The test was strengthened; the next row with this label is the re-run of the same mutation | none |
| stage-table-single-source | `scope-deferred-ignores-members` | `scripts/suite_stages.py` | `prefixes = deferred_prefixes(members=members)` | `prefixes = deferred_prefixes()` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 11.43s | `test_the_commit_scope_mirrors_a_new_members_package` |
| stage-table-single-source | `export-judged-by-caller-table` | `scripts/suite_stages.py` | `table = export_table(export, stage_name)` | `table = ExportTable(STAGES[stage_name], ("src",), travelled=True)` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 13 failed, 69 passed, 1 warning in 9.91s | `test_a_broken_table_is_recorded_as_a_failed_tree`, `test_a_commit_older_than_the_travelling_table_is_judged_by_this_checkout_and_named`, `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing`, `test_an_export_is_judged_by_the_table_of_the_commit_it_exports`, `test_each_commit_of_a_stack_that_changes_the_layout_gets_its_own_table` |
| stage-table-single-source | `export-broken-table-falls-back` | `scripts/suite_stages.py` | `if done.returncode != 0:\n        tail` | `if done.returncode != 0:\n        return here\n        tail` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 2 failed, 80 passed, 1 warning in 10.58s | `test_a_broken_table_is_recorded_as_a_failed_tree`, `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `decode-accepts-unknown-keys` | `scripts/suite_stages.py` | `set(loaded) != {"schema", "source_roots", "stages"}` | `not {"schema", "source_roots", "stages"} <= set(loaded)` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 10.67s | `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `decode-accepts-empty-stage` | `scripts/suite_stages.py` | `if not paths:` | `if False:` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 11.23s | `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `export-ignores-source-roots` | `scripts/suite_stages.py` | `sources=source_paths(export, table.source_roots))` | `sources=source_paths(export))` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 11.54s | `test_an_export_is_judged_by_the_table_of_the_commit_it_exports` |
| stage-table-single-source | `predates-not-named` | `scripts/suite_stages.py` | `if not table.travelled:` | `if False:` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 2 failed, 80 passed, 1 warning in 10.44s | `test_a_commit_older_than_the_travelling_table_is_judged_by_this_checkout_and_named` |
| stage-table-single-source | `shipscope-ignores-members` | `scripts/ship_scope.py` | `for package in member_table.package_dirs(members=members)` | `for package in member_table.package_dirs()` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 13.48s | `test_the_ship_scope_patterns_grow_by_a_new_members_roots` |
| stage-table-single-source | `shipscope-drops-live-tier` | `scripts/ship_scope.py` | `*(f"{tier}/*" for tier in member_table.tier_paths("live", members=members)),` | (nothing: the text is removed) | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 2 failed, 80 passed, 1 warning in 11.44s | `test_the_ship_scope_patterns_are_unchanged_for_todays_layout`, `test_the_ship_scope_patterns_grow_by_a_new_members_roots` |
| stage-table-single-source | `deadcode-ignores-members` | `scripts/dead_code_report.py` | `return tuple(root / package for package in member_table.package_dirs(members=members))` | `return tuple(root / package for package in member_table.package_dirs())` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 12.26s | `test_the_dead_code_report_covers_every_members_package` |
| stage-table-single-source | `table-unknown-kind-dropped` | `scripts/member_table.py` | `raise ValueError(message)` | `pass` | `tests/repo/test_member_table.py`, `tests/repo/test_stage_table_travels.py`, `tests/repo/test_suite_stages.py` | RED: 1 failed, 81 passed, 1 warning in 16.83s | `test_a_kind_outside_the_vocabulary_is_refused_not_dropped` |
| stage-table-single-source | `scope-mirror-ignores-members` | `scripts/suite_stages.py` | `for package, unit in member_table.mirrors(members=members):` | `for package, unit in member_table.mirrors():` | `tests/repo/test_member_table.py` | RED: 1 failed, 15 passed, 1 warning in 0.29s | `test_the_commit_scope_narrows_to_a_new_members_own_mirror_folder` |
| collected-test-floor | `floor-count-drop-unit` | `tests/repo/test_collected_floor.py` | `"tests/unit": (9606, 9537),` | `"tests/unit": (9607, 9537),` | `tests/repo/test_collected_floor.py` | RED: 2 failed, 7 passed, 1 warning in 24.84s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-fast-count-drop` | `tests/repo/test_collected_floor.py` | `"tests/fault": (80, 74),` | `"tests/fault": (80, 75),` | `tests/repo/test_collected_floor.py` | RED: 2 failed, 7 passed, 1 warning in 23.14s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-tier-dropped-from-stage` | `scripts/suite_stages.py` | `"post-ship": Stage(tiers("repo", "integration", "architecture", "fault"), None),` | `"post-ship": Stage(tiers("repo", "integration", "architecture"), None),` | `tests/repo/test_collected_floor.py` | RED: 1 failed, 8 passed, 1 warning in 23.49s | `test_every_declared_tier_is_run_in_full_by_some_stage_or_is_the_full_gate_tier` |
| collected-test-floor | `floor-tests-deleted` | `tests/unit/kernel/codec/test_strict_json.py` | `def test_` | `def no_longer_a_test_` | `tests/repo/test_collected_floor.py` | RED: 3 failed, 6 passed, 1 warning in 23.57s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-file-not-collected` | `tests/unit/kernel/codec/test_strict_json.py` | `from __future__ import annotations` | `from __future__ import annotations\n__test__ = False` | `tests/repo/test_collected_floor.py` | RED: 3 failed, 6 passed, 1 warning in 23.84s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-file-moved-outside-every-tier` | `tests/unit/kernel/codec/test_strict_json.py` | (no text: the file is moved, see the procedure above) | (the file is moved back) | `tests/repo/test_collected_floor.py` | RED: 3 failed, 6 passed | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_lies_under_a_declared_tier`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| scope-pattern-self-tests | `scope-shipscope-root-stale` | `scripts/ship_scope.py` | `"scripts/derive_compose_project.sh",` | `"scripts/derive_compose_project_moved.sh",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 2 failed, 51 passed, 1 warning in 2.16s | `test_every_ship_scope_root_pattern_matches_a_tracked_path`, `test_live_stack_paths_require_the_full_gate` |
| scope-pattern-self-tests | `scope-shipscope-package-stale` | `scripts/ship_scope.py` | `"kernel/runtime/logging.py",` | `"kernel/runtime/logging_moved.py",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 2 failed, 51 passed, 1 warning in 2.12s | `test_every_ship_scope_package_pattern_matches_inside_some_members_package`, `test_live_stack_paths_require_the_full_gate` |
| scope-pattern-self-tests | `scope-deferred-root-stale` | `scripts/suite_stages.py` | `"notebooks/",` | `"notebook/",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.10s | `test_every_deferred_root_and_name_is_tracked` |
| scope-pattern-self-tests | `scope-deferred-name-stale` | `scripts/suite_stages.py` | `"LICENSE", ".gitignore"}` | `"LICENSE.txt", ".gitignore"}` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.13s | `test_every_deferred_root_and_name_is_tracked` |
| scope-pattern-self-tests | `scope-series-vocabulary-stale` | `scripts/logger_smoke.py` | `vocabulary="entropic_substrate.ladder.run.worker_log_events",` | `vocabulary="entropic_substrate.ladder.run.worker_log_events_moved",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.10s | `test_every_series_path_names_tracked_first_party_modules` |
| scope-pattern-self-tests | `scope-series-emitter-stale` | `scripts/logger_smoke.py` | `emitter="entropic_substrate.ladder.run.worker.h_probe_host_log:emit",` | `emitter="entropic_substrate.ladder.run.h_probe_host_log:emit",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.17s | `test_every_series_path_names_tracked_first_party_modules` |
| scope-pattern-self-tests | `scope-deadcode-root-stale` | `scripts/dead_code_report.py` | `DEFAULT_ROOT_DIRS = ("scripts", "tools", ".github")` | `DEFAULT_ROOT_DIRS = ("scripts", "tooling", ".github")` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.06s | `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason` |
| scope-pattern-self-tests | `scope-deadcode-entrypoint-stale` | `scripts/dead_code_report.py` | `ENTRYPOINT_DIRS = ("composition",)` | `ENTRYPOINT_DIRS = ("entrypoints_moved",)` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.12s | `test_every_entrypoint_directory_exists_in_some_package` |
| scope-pattern-self-tests | `scope-member-source-root-unseen` | `scripts/member_table.py` | `source_root="src",` | `source_root="source",` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 16 failed, 37 passed, 1 warning in 2.16s | `test_a_module_name_under_no_member_is_not_treated_as_present`, `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason`, `test_every_entrypoint_directory_exists_in_some_package`, `test_every_series_path_names_tracked_first_party_modules`, `test_every_ship_scope_package_pattern_matches_inside_some_members_package`, `test_live_stack_paths_require_the_full_gate`, `test_ruff_resolves_every_members_source_and_tests_root`, `test_the_logger_smoke_image_mounts_every_source_root_it_needs`, `test_the_type_check_hook_fires_on_every_members_package`, `test_the_type_checker_sees_every_members_source_root` |
| scope-pattern-self-tests | `scope-import-root-unknown` | `scripts/member_table.py` | `import_roots=("entropic_substrate",),` | `import_roots=("entropic_substrate", "entropic_kernel"),` | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 3 failed, 50 passed, 1 warning in 2.11s | `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason`, `test_the_linter_and_the_import_contracts_know_every_import_root`, `test_the_type_check_hook_fires_on_every_members_package` |
| scope-pattern-self-tests | `scope-smoke-mount-missing` | `justfile` | `-v "{{ justfile_directory() }}/src:/app/src:ro"` | (nothing: the text is removed) | `tests/repo/test_scope_patterns.py`, `tests/repo/test_ship_scope.py` | RED: 1 failed, 52 passed, 1 warning in 2.09s | `test_the_logger_smoke_image_mounts_every_source_root_it_needs` |
| import-rewriter-dry-run | `rewriter-form-a-off` | `scripts/path_ref_imports.py` | `if alias.name not in modules:\n                    continue` | `if True:\n                    continue` | `tests/repo/test_rewrite_path_refs.py`, `tests/architecture/test_string_patch_targets.py` | RED: 9 failed, 74 passed, 1 warning in 8.12s | `test_a_dry_run_reports_each_form_and_writes_nothing`, `test_a_mapped_package_root_is_not_matched_inside_a_path_string`, `test_a_three_package_move_rewrites_the_whole_tree_and_leaves_no_old_import`, `test_bare_package_root_import_follows_only_when_the_root_itself_is_mapped`, `test_form_a_import_is_rewritten_with_and_without_alias`, `test_p1_moving_the_worker_command_finds_every_live_reference`, `test_p2_applying_to_a_copy_of_the_referencing_files_leaves_no_old_name`, `test_p2_one_module_in_all_three_import_forms_and_a_patch_target_is_found`, `test_the_cli_takes_extra_source_roots_and_prints_each_form` |
| import-rewriter-dry-run | `rewriter-form-b-off` | `scripts/path_ref_imports.py` | `home = modules.get(module, module)` | `home = module` | `tests/repo/test_rewrite_path_refs.py`, `tests/architecture/test_string_patch_targets.py` | RED: 7 failed, 76 passed, 1 warning in 9.16s | `test_a_moved_package_does_not_carry_an_unmoved_sibling`, `test_a_package_move_carries_attributes_of_its_init_and_submodule_imports`, `test_a_three_package_move_rewrites_the_whole_tree_and_leaves_no_old_import`, `test_apply_is_idempotent_and_leaves_python_parseable`, `test_form_b_from_import_keeps_names_aliases_comments_and_layout`, `test_form_b_star_import_follows_its_module`, `test_p2_applying_to_a_copy_of_the_referencing_files_leaves_no_old_name` |
| import-rewriter-dry-run | `rewriter-form-bsub-off` | `scripts/path_ref_imports.py` | `moved = modules.get(f"{module}.{alias.name}")` | `moved = None` | `tests/repo/test_rewrite_path_refs.py`, `tests/architecture/test_string_patch_targets.py` | RED: 10 failed, 73 passed, 1 warning in 11.16s | `test_a_five_name_submodule_import_splits_where_only_some_names_move`, `test_a_package_move_carries_attributes_of_its_init_and_submodule_imports`, `test_a_split_parenthesised_function_local_import_keeps_its_indent`, `test_a_split_that_would_drop_an_inner_comment_is_reported_not_guessed`, `test_apply_is_idempotent_and_leaves_python_parseable`, `test_p2_applying_to_a_copy_of_the_referencing_files_leaves_no_old_name`, `test_submodule_import_is_split_when_names_land_in_different_packages`, `test_submodule_import_is_split_when_only_some_names_move`, `test_submodule_import_moves_with_its_module`, `test_submodule_import_of_a_renamed_leaf_keeps_the_old_local_name_bound` |
| import-rewriter-dry-run | `rewriter-kept-sibling-moved` | `scripts/path_ref_imports.py` | `if f"{module}.{alias.name}" in kept:  # an unmoved sibling stays where it is` | `if False:` | `tests/repo/test_rewrite_path_refs.py`, `tests/architecture/test_string_patch_targets.py` | RED: 1 failed, 82 passed, 1 warning in 11.17s | `test_a_moved_package_does_not_carry_an_unmoved_sibling` |
| import-rewriter-dry-run | `rewriter-unknown-root-skipped` | `scripts/path_ref_imports.py` | `raise UnknownSourceRootError(message)` | `return ""` | `tests/repo/test_rewrite_path_refs.py`, `tests/architecture/test_string_patch_targets.py` | RED: 2 failed, 81 passed, 1 warning in 11.18s | `test_a_mapped_python_path_under_no_source_root_is_refused_by_name`, `test_the_cli_takes_extra_source_roots_and_prints_each_form` |
| string-target-resolution-test | `string-target-unbound-attr` | `tests/unit/ladder/run/test_h_pair_remote.py` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_events.admit_worker_runtime", admit)` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_events.admit_worker_runtime_gone", admit)` | `tests/architecture/test_string_patch_targets.py` | RED: 1 failed, 31 passed, 1 warning in 1.31s | `test_every_string_patch_target_in_the_test_suite_resolves` |
| string-target-resolution-test | `string-target-stale-module` | `tests/unit/ladder/run/test_h_pair_remote.py` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_events.admit_worker_runtime", admit)` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_events_moved.admit_worker_runtime", admit)` | `tests/architecture/test_string_patch_targets.py` | RED: 1 failed, 31 passed, 1 warning in 1.22s | `test_every_string_patch_target_in_the_test_suite_resolves` |
| pytest-plugin-in-place | `plugin-job-back-in-conftest` | `tests/conftest.py` | `pytest_plugins = ["suite_plugin"]` | `pytest_plugins = ["suite_plugin"]\n\n\ndef pytest_configure(config: pytest.Config) -> None:\n    pass` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.56s | `test_the_root_conftest_only_bootstraps_paths_and_loads_the_plugin` |
| pytest-plugin-in-place | `plugin-heavy-import-at-top` | `tests/suite_plugin.py` | `import pytest\n\n# Folders` | `import pytest\nimport torch\n\n# Folders` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.05s | `test_neither_the_conftest_nor_the_plugin_imports_heavy_packages_at_module_level` |
| export-origin-probe | `probe-disabled` | `tests/suite_plugin.py` | `if foreign:\n        listed` | `if False:\n        listed` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.70s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name` |
| export-origin-probe | `probe-owned-roots-emptied` | `tests/suite_plugin.py` | `names = {name for member in member_table.MEMBERS for name in member.import_roots}` | `names: set[str] = set()` | `tests/repo/test_suite_plugin.py` | RED: 3 failed, 8 passed, 1 warning in 2.69s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name`, `test_the_owned_names_are_the_import_roots_and_the_bare_helper_modules`, `test_this_session_loaded_nothing_it_owns_from_outside_the_tree` |
| export-origin-probe | `probe-no-end-check` | `tests/suite_plugin.py` | `yield\n    _refuse_foreign(root, "at session end")` | `yield` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.58s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name` |
| export-origin-probe | `probe-symlink-not-resolved` | `tests/suite_plugin.py` | `if not Path(location).resolve().is_relative_to(home)` | `if not Path(location).is_relative_to(home)` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.57s | `test_a_symlink_out_of_the_tree_does_not_hide_where_the_bytes_are` |
| export-origin-probe | `probe-namespace-portions-ignored` | `tests/suite_plugin.py` | `return [str(entry) for entry in getattr(module, "__path__", ())]` | `return []` | `tests/repo/test_suite_plugin.py` | RED: 1 failed, 10 passed, 1 warning in 2.60s | `test_a_namespace_package_with_a_portion_outside_the_tree_is_foreign` |
| d13-equivalence-pins | `d13-golden-omitted-text-guard` | `src/entropic_substrate/core/sentence/segmentation.py` | `if document.text[cursor:start].strip():` | `if False:` | `tests/unit/core/sentence/test_segmentation_golden.py` | RED: 1 failed, 95 passed, 4 warnings in 1.32s | `test_non_whitespace_between_the_cursor_and_a_later_sentence_is_a_defect` |
| d13-equivalence-pins | `d13-codec-big-endian-refusal` | `src/entropic_substrate/ladder/run/codec_handoff.py` | `sys.byteorder != "little"` | `sys.byteorder != sys.byteorder` | `tests/unit/ladder/run/test_h_codec_handoff.py` | RED: 1 failed, 121 passed, 2 skipped, 4 warnings in 51.18s | `test_the_tensor_digest_refuses_a_big_endian_host` |
| markers-folder-is-kind | `kind-recipe-back-to-marker` | `justfile` | `uv run python scripts/suite_stages.py run check` | `PYTHONPATH=src uv run pytest -m "not integration" -q -n auto` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 1 failed, 43 passed, 1 warning in 46.70s | `test_the_test_recipes_run_gate_stages_of_the_table_and_spell_no_folder` |
| markers-folder-is-kind | `kind-ci-reselects` | `.github/workflows/ci.yaml` | `scripts/suite_stages.py run check -- -n logical` | `scripts/suite_stages.py run check -- -m unit -n logical` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 1 failed, 43 passed, 1 warning in 21.08s | `test_ci_runs_the_same_gate_stage_and_only_adds_pytest_flags` |
| markers-folder-is-kind | `kind-check-includes-needy` | `scripts/suite_stages.py` | `"check": Stage(tiers(*member_table.KINDS), HERMETIC),` | `"check": Stage(tiers(*member_table.KINDS), None),` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 3 failed, 41 passed, 1 warning in 17.69s | `test_a_tier_dropped_from_every_full_stage_is_named`, `test_the_hermetic_gate_leaves_out_only_tests_that_need_something`, `test_the_hermetic_gate_runs_every_tier_and_deselects_only_the_need_marker` |
| markers-folder-is-kind | `kind-check-drops-a-tier` | `scripts/suite_stages.py` | `"check": Stage(tiers(*member_table.KINDS), HERMETIC),` | `"check": Stage(tiers("unit", "repo", "architecture", "e2e", "fault", "integration"), HERMETIC),` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 4 failed, 40 passed, 1 warning in 17.83s | `test_no_stage_selects_fewer_tests_than_its_floor`, `test_the_hermetic_gate_leaves_out_only_tests_that_need_something`, `test_the_hermetic_gate_runs_every_tier_and_deselects_only_the_need_marker`, `test_the_stage_table_grows_by_a_new_members_tiers` |
| markers-folder-is-kind | `kind-marker-reregistered` | `pyproject.toml` | `markers = [\n  "integration:` | `markers = [\n  "unit: back again",\n  "integration:` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 2 failed, 42 passed, 1 warning in 17.00s | `test_no_test_file_uses_a_kind_marker`, `test_the_only_registered_markers_are_the_cost_and_the_need_marker` |
| markers-folder-is-kind | `kind-marker-used-again` | `tests/unit/kernel/codec/test_strict_json.py` | `from __future__ import annotations` | `from __future__ import annotations\nimport pytest\npytestmark = pytest.mark.unit` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 1 failed, 39 passed, 1 warning, 4 errors in 36.58s | `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_stage_selects_fewer_tests_than_its_floor`, `test_no_test_file_uses_a_kind_marker`, `test_no_tier_collects_fewer_tests_than_its_floor`, `test_the_hermetic_gate_leaves_out_only_tests_that_need_something` |
| markers-folder-is-kind | `kind-stream-drops-extra` | `scripts/suite_stages.py` | `[sys.executable, "-m", "pytest", *pytest_argv(stage), *extra],` | `[sys.executable, "-m", "pytest", *pytest_argv(stage)],` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 1 failed, 43 passed, 1 warning in 31.55s | `test_a_stage_run_passes_extra_pytest_arguments_after_the_stages_own` |
| markers-folder-is-kind | `kind-stage-floor-drop` | `tests/repo/test_collected_floor.py` | `"check": 11339,` | `"check": 11340,` | `tests/repo/test_suite_tiers.py`, `tests/repo/test_collected_floor.py`, `tests/repo/test_member_table.py` | RED: 1 failed, 43 passed, 1 warning in 19.93s | `test_no_stage_selects_fewer_tests_than_its_floor` |
| live gate provider pin | `livegate-pin-not-exported` | `scripts/pin_compose_provider.sh` | `export PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` | `PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` | `tests/repo/test_pin_compose_provider.py` | RED: 4 failed, 5 passed, 1 warning in 0.67s | `test_the_live_tests_that_boot_their_own_stack_run_under_the_gates_pin`, `test_the_pin_exports_the_podman_compose_it_finds_on_the_path`, `test_the_pin_wins_over_a_docker_compose_earlier_on_the_path` |
| live gate provider pin | `livegate-pin-resolves-other-provider` | `scripts/pin_compose_provider.sh` | `_pinned_provider="$(command -v podman-compose \|\| true)"` | `_pinned_provider="$(command -v docker-compose \|\| command -v podman-compose \|\| true)"` | `tests/repo/test_pin_compose_provider.py` | RED: 2 failed, 7 passed, 1 warning in 0.68s | `test_the_pin_wins_over_a_docker_compose_earlier_on_the_path`, `test_without_podman_compose_the_gate_refuses_by_name_instead_of_using_what_is_there` |
| live gate provider pin | `livegate-pin-falls-back` | `scripts/pin_compose_provider.sh` | `return 1 2>/dev/null \|\| exit 1` | `_pinned_provider="$(command -v docker-compose \|\| true)"` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 8 passed, 1 warning in 0.65s | `test_without_podman_compose_the_gate_refuses_by_name_instead_of_using_what_is_there` |
| live gate provider pin | `livegate-pin-keeps-foreign-preset` | `scripts/pin_compose_provider.sh` | `export PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` | `export PODMAN_COMPOSE_PROVIDER="${PODMAN_COMPOSE_PROVIDER:-${_pinned_provider}}"` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 8 passed, 1 warning in 0.67s | `test_the_pin_replaces_a_different_provider_already_in_the_environment_and_says_so` |
| live gate provider pin | `livegate-no-existence-check` | `scripts/run_container_test.sh` | `if ! podman container exists "$MLFLOW_CONTAINER"; then` | `if false; then` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 8 passed, 1 warning in 0.64s | `test_the_gate_names_a_missing_container_before_it_waits_for_health` |
| live gate provider pin | `livegate-pin-after-compose` | `scripts/run_container_test.sh` | `source "${SCRIPT_DIR}/pin_compose_provider.sh"\nCOMPOSE=(podman compose -p "$PROJECT" -f compose.yaml)` | `COMPOSE=(podman compose -p "$PROJECT" -f compose.yaml)\nsource "${SCRIPT_DIR}/pin_compose_provider.sh"` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 8 passed, 1 warning in 0.63s | `test_the_gate_pins_the_provider_before_its_first_compose_call` |
| review round 1 | `r1-deadcode-explicit-package-base` | `scripts/dead_code_report.py` | `base=REPO_ROOT if is_registered else package.parent,` | `base=REPO_ROOT if chosen is None else package.parent,` | `tests/repo/test_member_table.py` | RED: 1 failed, 16 passed, 1 warning in 3.26s | `test_naming_a_registered_package_reports_exactly_what_the_default_run_reports` |
| review round 1 | `r1-rewriter-regroups-across-names` | `scripts/path_ref_imports.py` | `if runs and runs[-1][0] == destination:` | `if any(run[0] == destination for run in runs):\n            next(run for run in runs if run[0] == destination)[1].append(name)\n        elif False:` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 53 passed, 1 warning in 11.08s | `test_a_split_keeps_the_order_the_names_were_imported_in` |
| review round 1 | `r1-floor-child-inherits-pytest-options` | `tests/repo/test_collected_floor.py` | `if not key.startswith(("GIT_", "PYTEST_"))` | `if not key.startswith("GIT_")` | `tests/repo/test_collected_floor.py` | RED: 1 failed, 11 passed, 1 warning in 14.40s | `test_the_child_collection_ignores_pytest_options_from_the_callers_environment` |
| review round 1 | `r1-livegate-test-path-not-private` | `tests/repo/test_pin_compose_provider.py` | `env = {"PATH": ":".join(str(folder) for folder in path_dirs)}` | `env = {"PATH": ":".join([*(str(folder) for folder in path_dirs), str(path_dirs[0].parent / "usr-bin")])}` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 9 passed, 1 warning in 0.85s | `test_a_provider_in_a_system_directory_is_only_found_when_that_directory_is_on_the_path` |
| review round 2 | `r2-deadcode-root-submodule-import` | `scripts/dead_code_report.py` | `names += [node.module, *[f"{node.module}.{alias.name}" for alias in node.names]]` | `names += [node.module]` | `tests/repo/test_dead_code_report.py` | RED: 1 failed, 7 passed, 1 warning in 1.45s | `test_an_outside_python_file_that_imports_a_submodule_by_name_is_a_root` |
| review round 2 | `r2-deadcode-relative-package-cwd` | `scripts/dead_code_report.py` | `is_registered = chosen is None or chosen.resolve() in {path.resolve() for path in registered}` | `is_registered = chosen is None or chosen.as_posix().endswith("src/entropic_substrate")` | `tests/repo/test_member_table.py` | NOT RED: 18 passed, 1 warning in 3.42s. The test was strengthened; the next row with this label is the re-run of the same mutation | none |
| review round 2 | `r2-deadcode-relative-package-cwd` | `scripts/dead_code_report.py` | `is_registered = chosen is None or chosen.resolve() in {path.resolve() for path in registered}` | `is_registered = chosen is None or chosen.as_posix().endswith("src/entropic_substrate")` | `tests/repo/test_member_table.py` | RED: 1 failed, 17 passed, 1 warning in 3.55s | `test_a_relative_package_named_from_another_directory_is_not_mistaken_for_a_member` |
| review round 2 | `r2-rewriter-counts-unchanged-statement` | `scripts/path_ref_imports.py` | `if len(edits) == planned:` | `if False:` | `tests/repo/test_rewrite_path_refs.py` | NOT RED: 55 passed, 1 warning in 11.10s. The guard was redundant and was removed; the RED row with this label mutates the condition that replaced it, a different line | none |
| review round 2 | `r2-scan-ignores-annotated-binding` | `tests/architecture/test_progress_writer_structure.py` | `if isinstance(node, ast.AnnAssign \| ast.NamedExpr) and isinstance(node.target, ast.Name):` | `if isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):` | `tests/architecture/test_progress_writer_structure.py` | RED: 2 failed, 31 passed, 4 warnings in 7.58s | `test_the_scan_flags_each_shape_of_inline_writer` |
| review round 2 | `r2-scan-ignores-annotated-slot` | `tests/architecture/test_progress_writer_structure.py` | `if _is_schema(node.value, self.names) and _is_schema_slot(node.target):` | `if False:` | `tests/architecture/test_progress_writer_structure.py` | RED: 1 failed, 32 passed, 4 warnings in 6.36s | `test_the_scan_flags_each_shape_of_inline_writer` |
| review round 2 | `r2-scan-ignores-walrus` | `tests/architecture/test_progress_writer_structure.py` | `if isinstance(node, ast.AnnAssign \| ast.NamedExpr) and isinstance(node.target, ast.Name):` | `if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):` | `tests/architecture/test_progress_writer_structure.py` | RED: 1 failed, 32 passed, 4 warnings in 6.28s | `test_the_scan_flags_each_shape_of_inline_writer` |
| review round 2 | `r2-rewriter-counts-unchanged-statement` | `scripts/path_ref_imports.py` | `if module in modules and any(destination != module for destination, _names in runs):` | `if module in modules:` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 54 passed, 1 warning in 10.34s | `test_an_import_of_only_an_unmoved_sibling_is_not_counted_as_a_rewrite` |
| review round 3 | `r3-scan-walrus-as-value` | `tests/architecture/test_progress_writer_structure.py` | `return _is_schema(node.value, names)` | `return False` | `tests/architecture/test_progress_writer_structure.py` | RED: 2 failed, 33 passed, 4 warnings in 6.59s | `test_the_scan_flags_each_shape_of_inline_writer` |
| review round 3 | `r3-rewriter-ambiguous-export-off` | `scripts/path_ref_imports.py` | `and ambiguous_export(layout, module, alias.name)` | `and False` | `tests/repo/test_rewrite_path_refs.py` | RED: 6 failed, 80 passed, 1 warning in 10.84s | `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected` |
| review round 3 | `r3-rewriter-stranded-root-off` | `scripts/path_ref_imports.py` | `return leftover_root_reference(tree, top, modules)` | `return None` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 85 passed, 1 warning in 10.46s | `test_an_unaliased_import_that_changes_its_root_binding_is_not_rewritten_if_the_root_is_used` |
| review round 3 | `r3-rewriter-stale-relative-off` | `scripts/path_ref_imports.py` | `if stale_relative(node, file_module, is_init=is_init, modules=modules, kept=kept):` | `if False:` | `tests/repo/test_rewrite_path_refs.py` | RED: 4 failed, 82 passed, 1 warning in 10.70s | `test_a_relative_import_is_reported_only_when_it_stops_resolving` |
| review round 3 | `r3-rewriter-kept-descendant-guard-off` | `scripts/rewrite_path_refs.py` | `guard = rf"(?!\.(?:{'\|'.join(map(re.escape, below))})(?!\w))" if below else ""` | `guard = ""` | `tests/repo/test_rewrite_path_refs.py` | RED: 3 failed, 83 passed, 1 warning in 10.44s | `test_a_moved_package_does_not_carry_an_unmoved_sibling`, `test_a_shorter_mapped_prefix_does_not_rewrite_a_kept_descendant`, `test_an_unmoved_namespace_subpackage_is_kept_with_its_old_package` |
| review round 3 | `r3-rewriter-excluded-reports-unresolved` | `scripts/rewrite_path_refs.py` | `if not excluded:  # a file left stale on purpose owes the sweep nothing` | `if True:` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 85 passed, 1 warning in 10.50s | `test_an_excluded_file_adds_nothing_to_unresolved_or_the_exit_code` |
| review round 3 | `r3-gitg-stack-back` | `scripts/give_it_to_god.sh` | `gt submit --publish --no-edit` | `gt submit --stack --publish --no-edit` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 4 failed, 16 passed, 1 warning in 1.67s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_ready_publish_is_ship_it_with_publish_in_place_of_stack` |
| review round 3 | `r3-gitg-publish-dropped` | `scripts/give_it_to_god.sh` | `gt submit --publish --no-edit` | `gt submit --no-edit` | `tests/repo/test_give_it_to_god.py`, `tests/repo/test_pr_authoring.py` | RED: 4 failed, 16 passed, 1 warning in 1.54s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_ready_publish_is_ship_it_with_publish_in_place_of_stack` |
| review round 4 | `r4-rewriter-destination-identity-off` | `scripts/path_ref_checks.py` | `found += [(old, new) for old, new in modules.items() if new == file_module and old != new]` | `found += []` | `tests/repo/test_rewrite_path_refs.py` | RED: 2 failed, 98 passed, 1 warning in 13.14s | `test_a_moved_file_swept_at_its_new_path_is_judged_by_where_it_came_from` |
| review round 4 | `r4-rewriter-source-identity-off` | `scripts/path_ref_checks.py` | `if file_module in modules:\n        found.append((file_module, modules[file_module]))` | `if False:\n        found.append((file_module, modules[file_module]))` | `tests/repo/test_rewrite_path_refs.py` | RED: 5 failed, 95 passed, 1 warning in 10.95s | `test_a_path_that_is_both_a_source_and_a_destination_is_judged_both_ways`, `test_a_relative_import_is_reported_only_when_it_stops_resolving` |
| review round 4 | `r4-rewriter-peer-any-scope` | `scripts/path_ref_imports.py` | `for other in getattr(tree, "body", []):` | `for other in ast.walk(tree):` | `tests/repo/test_rewrite_path_refs.py` | RED: 4 failed, 96 passed, 1 warning in 10.86s | `test_a_peer_import_that_is_not_a_module_level_statement_does_not_keep_the_root` |
| review round 4 | `r4-rewriter-star-export-ignored` | `scripts/path_ref_checks.py` | `if alias.name == "*":  # binds whatever its source exports: not readable here\n                kinds.append("other")` | `if alias.name == "*":  # binds whatever its source exports: not readable here\n                pass` | `tests/repo/test_rewrite_path_refs.py` | RED: 4 failed, 96 passed, 1 warning in 10.83s | `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected` |
| review round 5 | `r5-unaliased-import-rewritten` | `scripts/path_ref_imports.py` | `if alias.asname is None:` | `if False:` | `tests/repo/test_rewrite_path_refs.py` | RED: 11 failed, 134 passed, 1 warning in 17.72s | `test_an_aliased_import_is_rewritten_beside_an_unaliased_one_that_is_not`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten`, `test_an_expression_under_a_kept_sibling_is_not_reported`, `test_an_unaliased_import_inside_a_function_is_reported_at_its_own_line`, `test_an_unaliased_import_of_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-expressions-not-reported` | `scripts/rewrite_path_refs.py` | `for line, moved in code_references(tree, dotted.pattern)` | `for line, moved in code_references(tree, dotted.pattern)[:0]` | `tests/repo/test_rewrite_path_refs.py` | RED: 21 failed, 124 passed, 1 warning in 17.68s | `test_a_report_only_sweep_exits_three_and_check_does_not_call_it_pending`, `test_a_string_beside_a_quoted_annotation_is_still_text`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten`, `test_an_expression_under_a_kept_sibling_is_not_reported`, `test_an_unaliased_import_inside_a_function_is_reported_at_its_own_line`, `test_strings_and_comments_in_a_python_file_are_rewritten_as_text` |
| review round 5 | `r5-text-is-the-whole-file` | `scripts/rewrite_path_refs.py` | `for start, end in spans:` | `for start, end in [(0, len(result.text))] if wanted else []:` | `tests/repo/test_rewrite_path_refs.py` | RED: 29 failed, 116 passed, 1 warning in 18.94s | `test_a_moved_package_does_not_carry_an_unmoved_sibling`, `test_a_path_in_a_python_string_is_rewritten_and_one_spelled_as_code_is_not`, `test_a_report_only_sweep_exits_three_and_check_does_not_call_it_pending`, `test_a_string_beside_a_quoted_annotation_is_still_text`, `test_an_aliased_import_is_rewritten_beside_an_unaliased_one_that_is_not`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten`, `test_an_expression_under_a_kept_sibling_is_not_reported`, `test_an_import_of_only_an_unmoved_sibling_is_not_counted_as_a_rewrite`, `test_an_unaliased_import_inside_a_function_is_reported_at_its_own_line`, `test_an_unaliased_import_of_a_moved_module_is_reported_never_rewritten`, `test_an_unmoved_namespace_subpackage_is_kept_with_its_old_package`, `test_strings_and_comments_in_a_python_file_are_rewritten_as_text` |
| review round 5 | `r5-fstring-literal-not-text` | `scripts/path_ref_checks.py` | `frozenset({token.COMMENT, token.STRING, token.FSTRING_MIDDLE})` | `frozenset({token.COMMENT, token.STRING})` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.53s | `test_strings_and_comments_in_a_python_file_are_rewritten_as_text` |
| review round 5 | `r5-comment-not-text` | `scripts/path_ref_checks.py` | `frozenset({token.COMMENT, token.STRING, token.FSTRING_MIDDLE})` | `frozenset({token.STRING, token.FSTRING_MIDDLE})` | `tests/repo/test_rewrite_path_refs.py` | RED: 4 failed, 141 passed, 1 warning in 17.62s | `test_a_comment_inside_a_rewritten_import_statement_is_text_as_well`, `test_a_path_in_a_python_string_is_rewritten_and_one_spelled_as_code_is_not`, `test_a_string_beside_a_quoted_annotation_is_still_text`, `test_strings_and_comments_in_a_python_file_are_rewritten_as_text` |
| review round 5 | `r5-unreadable-file-token-rewritten` | `scripts/rewrite_path_refs.py` | `return path_ref_imports.ImportResult(text, unresolved=[f"{label}: {reason}"])` | `return path_ref_imports.ImportResult(*_rewrite_tokens(text, rules), unresolved=[f"{label}: {reason}"])` | `tests/repo/test_rewrite_path_refs.py` | RED: 4 failed, 141 passed, 1 warning in 17.57s | `test_a_token_the_tokenizer_misplaces_leaves_the_file_alone`, `test_an_unparseable_python_file_is_left_alone_by_the_path_form_too`, `test_an_unparseable_python_file_is_reported_and_left_alone`, `test_imports_the_tool_rewrote_into_something_unparseable_are_not_written` |
| review round 5 | `r5-span-check-off` | `scripts/path_ref_checks.py` | `if text[start:end] != tok.string:` | `if False:` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 18.64s | `test_a_token_the_tokenizer_misplaces_leaves_the_file_alone` |
| review round 5 | `r5-contiguous-prefilter-back` | `scripts/rewrite_path_refs.py` | `if dotted is None and not any(rule.pattern.search(text) for rule in rules):` | `if not any(rule.pattern.search(text) for rule in rules):` | `tests/repo/test_rewrite_path_refs.py` | RED: 56 failed, 89 passed, 1 warning in 9.52s | `test_a_five_name_submodule_import_splits_where_only_some_names_move`, `test_a_moved_file_swept_at_its_new_path_is_judged_by_where_it_came_from`, `test_a_name_that_demonstrably_is_the_submodule_is_still_redirected`, `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected`, `test_a_path_that_is_both_a_source_and_a_destination_is_judged_both_ways`, `test_a_relative_import_is_reported_only_when_it_stops_resolving`, `test_a_split_keeps_the_order_the_names_were_imported_in`, `test_a_split_of_an_import_that_shares_its_line_is_reported_not_guessed`, `test_a_split_parenthesised_function_local_import_keeps_its_indent`, `test_a_split_that_would_drop_an_inner_comment_is_reported_not_guessed`, `test_adjacent_names_with_one_destination_still_share_a_statement`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten`, `test_submodule_import_is_split_when_names_land_in_different_packages`, `test_submodule_import_is_split_when_only_some_names_move`, `test_submodule_import_moves_with_its_module`, `test_submodule_import_of_a_renamed_leaf_keeps_the_old_local_name_bound` |
| review round 5 | `r5-annotation-string-is-text` | `scripts/path_ref_checks.py` | `if not any(first <= at < last for first, last in code):` | `if True:` | `tests/repo/test_rewrite_path_refs.py` | RED: 5 failed, 140 passed, 1 warning in 17.22s | `test_a_string_beside_a_quoted_annotation_is_still_text`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-annotation-not-reported` | `scripts/path_ref_checks.py` | `for quoted in quoted_annotations(tree):\n        if isinstance(quoted.value, str):` | `for quoted in quoted_annotations(tree)[:0]:\n        if isinstance(quoted.value, str):` | `tests/repo/test_rewrite_path_refs.py` | RED: 6 failed, 139 passed, 1 warning in 17.57s | `test_a_string_beside_a_quoted_annotation_is_still_text`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-annotation-column-in-characters` | `scripts/path_ref_checks.py` | `at = (row, len(held[row - 1][:column].encode()))` | `at = (row, column)` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.44s | `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-annotation-return-forgotten` | `scripts/path_ref_checks.py` | `_ANNOTATION_FIELDS = ("annotation", "returns", "bound")` | `_ANNOTATION_FIELDS = ("annotation", "bound")` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 16.74s | `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-annotation-bound-forgotten` | `scripts/path_ref_checks.py` | `_ANNOTATION_FIELDS = ("annotation", "returns", "bound")` | `_ANNOTATION_FIELDS = ("annotation", "returns")` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 16.95s | `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-annotation-type-alias-forgotten` | `scripts/path_ref_checks.py` | `if isinstance(node, ast.TypeAlias):` | `if False:` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.13s | `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten` |
| review round 5 | `r5-chain-yielded-in-pieces` | `scripts/path_ref_checks.py` | `attributes: list[str] = []\n        while isinstance(node, ast.Attribute):\n            attributes.append(node.attr)\n            node = node.value` | `attributes: list[str] = []\n        while False:\n            attributes.append(node.attr)\n            node = node.value` | `tests/repo/test_rewrite_path_refs.py` | RED: 15 failed, 130 passed, 1 warning in 17.90s | `test_a_report_only_sweep_exits_three_and_check_does_not_call_it_pending`, `test_an_expression_that_names_a_moved_module_is_reported_never_rewritten`, `test_an_expression_under_a_kept_sibling_is_not_reported`, `test_an_unaliased_import_inside_a_function_is_reported_at_its_own_line`, `test_strings_and_comments_in_a_python_file_are_rewritten_as_text` |
| review round 5 | `r5-export-reads-count` | `scripts/path_ref_checks.py` | `not reads\n            and not isinstance` | `True\n            and not isinstance` | `tests/repo/test_rewrite_path_refs.py` | RED: 2 failed, 143 passed, 1 warning in 17.28s | `test_a_name_that_demonstrably_is_the_submodule_is_still_redirected` |
| review round 5 | `r5-export-top-level-only` | `scripts/path_ref_checks.py` | `stack += [(child, inner) for child in ast.iter_child_nodes(node)]` | `stack += [(child, inner) for child in ast.iter_child_nodes(node) if node is tree]` | `tests/repo/test_rewrite_path_refs.py` | RED: 14 failed, 131 passed, 1 warning in 17.31s | `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected` |
| review round 5 | `r5-export-getattr-ignored` | `scripts/path_ref_checks.py` | `watched = {name} if in_class else {name, "__getattr__"}` | `watched = {name}` | `tests/repo/test_rewrite_path_refs.py` | RED: 2 failed, 143 passed, 1 warning in 17.43s | `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected` |
| review round 5 | `r5-export-class-getattr-counted` | `scripts/path_ref_checks.py` | `watched = {name} if in_class else {name, "__getattr__"}` | `watched = {name, "__getattr__"}` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.21s | `test_a_name_that_demonstrably_is_the_submodule_is_still_redirected` |
| review round 5 | `r5-export-parameter-counted` | `scripts/path_ref_checks.py` | `isinstance(node, ast.arg \| ast.Constant)` | `isinstance(node, ast.Constant)` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.16s | `test_a_name_that_demonstrably_is_the_submodule_is_still_redirected` |
| review round 5 | `r5-export-string-counted` | `scripts/path_ref_checks.py` | `isinstance(node, ast.arg \| ast.Constant)` | `isinstance(node, ast.arg)` | `tests/repo/test_rewrite_path_refs.py` | RED: 1 failed, 144 passed, 1 warning in 17.23s | `test_a_name_that_demonstrably_is_the_submodule_is_still_redirected` |
| review round 5 | `r5-export-star-ignored` | `scripts/path_ref_checks.py` | `alias.name == "*"  # binds whatever its source exports: not readable here\n        or (` | `False\n        or (` | `tests/repo/test_rewrite_path_refs.py` | RED: 6 failed, 139 passed, 1 warning in 17.27s | `test_a_package_export_that_is_not_the_submodule_is_reported_not_redirected` |
| live gate provider pin | `livegate-pin-after-up` | `scripts/run_container_test.sh` | `source "${SCRIPT_DIR}/pin_compose_provider.sh"` and, below it, `"${COMPOSE[@]}" up -d --build` | (nothing: the text is removed) and `"${COMPOSE[@]}" up -d --build\nsource "${SCRIPT_DIR}/pin_compose_provider.sh"` | `tests/repo/test_pin_compose_provider.py` | RED: 1 failed, 9 passed, 1 warning in 1.11s | `test_the_gate_pins_the_provider_before_its_first_compose_call` |

Relayed from the lane workers, `[R]`: 21 source mutations for the D13 pins, each RED, of which
the conductor re-ran two (`d13-*` above); the import rewriter worker's own mutation rows, of
which the conductor re-ran five (`rewriter-*` above) and two for the string targets.

## Operator rulings heard in the M1 session

| # | ruling | date |
| --- | --- | --- |
| 1 | point the session's worktree branch at the trunk tip: it had been cut from `main`, which carried pull request 444's two commits the trunk lacked | 2026-11-27 |
| 2 | branch prefix `refactor/<scope>/<slug>` for the M1 stack, preflight question Q5 | 2026-11-27 |
| 3 | D22: delete rows 1 to 11 and 16 of the 16 measured unwired paths, keep rows 12 to 15 | 2026-11-27 |
| 4 | D22 row 4, the Docker analysis adapter: keep it in M1, disposition at M9 | 2026-11-28 |
| 5 | approve the one-step edit of `.github/workflows/ci.yaml` so CI runs the stage table's `check` stage | 2026-11-28 |
| 6 | fix the live gate by pinning the compose provider in `scripts/run_container_test.sh`, as one more branch of this stack | 2026-11-28 |
| 7 | `just give-it-to-God`, when `scripts/ship_scope.py` says the stack touches the live stack: run the full gate, then submit. Chosen over refusing as slim `ship-it` does, and over the static gate alone | 2026-11-28 |
| 8 | a fourth review-fix round for the open rewriter findings, beyond the budget of three, chosen over filing them and merging | 2026-11-28 |
| 9 | a fifth review-fix round that closes the class of rewriter findings instead of the cases, then merge; a rewriter finding raised after that push is filed under `FOR-1765` without another stop unless it is a regression of the change. Chosen over filing the four open findings and merging | 2026-11-28 |

Ruling R26 itself was relayed in the sprint conductor's brief and is recorded in the plan.

## Decisions the conductor made

| decision | reason |
| --- | --- |
| `just ship-it` and `just ship-it-full` stay, as the two draft-publishing recipes | the fan-out engine and the older briefs under `.claude/workflows` name them; R26 scopes the new recipe to this sprint |
| `integration` stays as a marker | it says what a test NEEDS, a DVC payload or the live stack, not what kind it is; 28 such tests share files and folders with 281 hermetic ones, and the plan gives the data marker to M11 |
| the floor is a floor, not an equality | an equality would make every lane that adds a test edit one hub file |
| pull request 444 is forward-ported as the bottom commit by `git cherry-pick -x 787e862e` | the standing ruling of 2026-09-22; the attribution trailer of the original message was dropped |
| the rewriter reports every expression and every unaliased import of a moved module, not only those whose top-level package changes | stricter than the rule put to the operator for ruling 9; the same-package case has the same holes, and this tree holds no unaliased dotted import to lose, see "Review round 5" |

## The vehicle

The horizon was hand-conducted. It did not run through the `mass-patch-fanout` lifecycle
engine, which the operator expected each horizon to implement through `[R, the sprint
conductor, 2026-11-28]`; the M1 brief named no vehicle. Measured by the sprint conductor from
the M1 session's transcript, `[R]`: no Workflow call, six subagent spawns (five Sonnet lanes
for recon and drafting, one Opus read-only verifier for the round 3 leftovers) and one
`pr-stack-comment-triage` skill call. The drafting lanes worked in scratch copies of the tree
under the session's scratchpad, not in git worktrees, and handed back patches. The conductor
applied, tested and committed every one, serially.

Engine stages that therefore did not run before publish: the rotated fresh-reviewer rounds,
the L2 gate-conformance and cross-branch integration checks, the local CodeRabbit loop, and
the validate stage. What did run is what this file records: the conductor's mutation proofs,
`just pc-ci`, `just check` and the live gate at each published tip, and five rounds of remote
review by Codex and CodeRabbit. This file does not claim those stand in for the stages that
did not run.

## Defects found on the way

| defect | how it was found | what was done |
| --- | --- | --- |
| six commits carried a FAILED post-commit record while the hook line said Passed | the architecture tier was run by hand before the D22 commit | two string literals in new test files read as retired module addresses to `tests/architecture/test_no_old_prefix.py`; fixed in the two commits that introduced them, the stack restacked, every record regenerated and read. Nothing had been published |
| the live gate failed on a healthy server | the first READY publish run stopped at `just container-test` and published nothing | `podman compose` had started dispatching to Docker Compose, which names containers differently; the provider is now pinned and a missing container is named at once, in `refactor/infra/m1-live-gate-provider` |
| `scripts/suite_stages.py post-commit` prints FAIL when the suite lock was held and an older record for the tree exists | the baseline run at the start of the horizon | not fixed here; listed for the second-pass bucket |

## Not verified

- CUDA: two ported hand-off pins are skipped on a host without CUDA, by the ref's own `skipif`. They have not run in this horizon.
- The 19 D13 source mutations the conductor did not re-run.
- The lifecycle engine's reviewer rounds, L2 checks, local CodeRabbit loop and validate stage: they did not run, see "The vehicle".
- The import rewriter has only been applied to copies under a temporary directory, never to this tree.
- The new rewriter checks have only run on synthetic trees: this tree has no relative import and no ambiguous package export for them to meet.
- The rewriter's report-only paths have met this tree only in a dry run of three mappings, where they reported nothing. No mapping that moves the root package initializer has been swept.
- `FOR-1783` and `FOR-1784` are open: a sweep after a move that carries a package initializer can redirect an export wrongly, and a relative import that climbs past the destination package is not reported.
- CI at the final tip, any answer to this commit's own push and the merge: they are later than this commit and are on Linear `FOR-1730`.
