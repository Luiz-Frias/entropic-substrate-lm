# M1 rails before motion: exit evidence, 2026-11-28

Horizon M1 of the platform refactor, Linear `FOR-1730`. This file is the record the horizon's
oracle asks for: the gates, the oracles and the mutation proofs, each with the command that
produced it. Labels: `[M]` measured by the M1 conductor in the M1 worktree on 2026-11-28 UTC;
`[R]` relayed from a lane worker's report and not re-run by the conductor. Nothing here is
estimated.

What this file cannot hold is listed last: CI at the final tip, later review rounds and the
merge are later than this commit and are recorded on the Linear issue.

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
| import-rewriter-dry-run | `import a.b`, `from a.b import x` and `from a import submodule` are rewritten by `ast` from one path mapping; dotted names in strings and other files as whole tokens; the dry run reports per form and writes nothing | `tests/repo/test_rewrite_path_refs.py` |
| string-target-resolution-test | every string patch target in the suite is bound in the module it names; 72 first-party targets resolved | `tests/architecture/test_string_patch_targets.py` |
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

## Mutation proofs

74 one-line mutations, each applied to the file named, the named tests run serially, and
the file restored byte-identical. All `[M]`. One row was NOT RED on its first run: the test
could not tell a mirrored scope from a widened one. The test was strengthened and the same
mutation then went RED; both rows are kept.

| contract | mutation | file | change, one line | result | tests that went RED |
| --- | --- | --- | --- | --- | --- |
| publish recipe (R26) | `gitg-and-chain` | `scripts/give_it_to_god.sh` | `just check just container-test just logger-smoke-image` to `just check && just container-test && just logger-smoke-image` | RED: 2 failed, 18 passed, 1 warning in 4.96s | `test_a_red_step_of_the_full_gate_stops_before_the_submit` |
| publish recipe (R26) | `gitg-ai` | `scripts/give_it_to_god.sh` | `gt submit --stack --publish` to `gt submit --ai --stack --publish` | RED: 4 failed, 16 passed, 1 warning in 2.99s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready` and 1 more |
| publish recipe (R26) | `gitg-no-publish` | `scripts/give_it_to_god.sh` | `gt submit --stack --publish` to `gt submit --stack` | RED: 4 failed, 16 passed, 1 warning in 2.77s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_stack_off_the_live_stack_runs_the_static_gate_then_publishes_ready`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready` and 1 more |
| publish recipe (R26) | `gitg-arm-renumber` | `scripts/give_it_to_god.sh` | `3)` to `4)` | RED: 6 failed, 14 passed, 1 warning in 2.50s | `test_a_red_step_of_the_full_gate_stops_before_the_submit`, `test_a_stack_on_the_live_stack_runs_the_full_gate_then_publishes_ready`, `test_any_other_scope_exit_publishes_nothing_and_is_the_exit_code` and 1 more |
| publish recipe (R26) | `gitg-other-exit-swallowed` | `scripts/give_it_to_god.sh` | `exit "${scope}"` to `true` | RED: 4 failed, 16 passed, 1 warning in 3.55s | `test_any_other_scope_exit_publishes_nothing_and_is_the_exit_code` |
| publish recipe (R26) | `gitg-no-lock` | `justfile` | `uv run python tests/suite_lock.py give-it-to-God -- bash scr` to `bash scripts/give_it_to_god.sh` | RED: 1 failed, 19 passed, 1 warning in 3.04s | `test_the_recipe_holds_the_suite_lock_around_the_whole_script` |
| publish recipe (R26) | `gitg-scope-pattern` | `scripts/ship_scope.py` | `"scripts/give_it_to_god.sh",` to `` | RED: 1 failed, 19 passed, 1 warning in 3.14s | `test_a_change_to_the_publish_gate_itself_takes_the_full_gate` |
| publish recipe (R26) | `gitg-no-errexit` | `scripts/give_it_to_god.sh` | `set -euo pipefail` to `set -uo pipefail` | RED: 5 failed, 15 passed, 1 warning in 4.01s | `test_a_failed_submit_is_the_exit_code_and_skips_the_post_step`, `test_a_red_static_gate_stops_before_the_submit`, `test_a_red_step_of_the_full_gate_stops_before_the_submit` |
| stage-table-single-source | `stage-table-rehardcode-unit` | `scripts/suite_stages.py` | `"pre-commit": Stage(tiers("unit"), "not slow"),` to `"pre-commit": Stage(("tests/unit",), "not slow"),` | RED: 1 failed, 81 passed, 1 warning in 10.39s | `test_the_stage_table_grows_by_a_new_members_tiers` |
| stage-table-single-source | `stage-table-live-leaks` | `scripts/suite_stages.py` | `"pre-push": Stage(tiers("unit", "e2e"), None),` to `"pre-push": Stage(tiers("unit", "e2e", "live"), None),` | RED: 2 failed, 80 passed, 1 warning in 10.38s | `test_the_push_stage_runs_unit_and_e2e_including_slow`, `test_the_stage_table_grows_by_a_new_members_tiers` |
| stage-table-single-source | `scope-mirror-ignores-members` | `scripts/suite_stages.py` | `for package, unit in member_table.mirrors(members=members):` to `for package, unit in member_table.mirrors():` | NOT RED, test strengthened, see next row: 82 passed, 1 warning in 10.49s | none |
| stage-table-single-source | `scope-deferred-ignores-members` | `scripts/suite_stages.py` | `prefixes = deferred_prefixes(members=members)` to `prefixes = deferred_prefixes()` | RED: 1 failed, 81 passed, 1 warning in 11.43s | `test_the_commit_scope_mirrors_a_new_members_package` |
| stage-table-single-source | `export-judged-by-caller-table` | `scripts/suite_stages.py` | `table = export_table(export, stage_name)` to `table = ExportTable(STAGES[stage_name], ("src",), travelled=` | RED: 13 failed, 69 passed, 1 warning in 9.91s | `test_a_broken_table_is_recorded_as_a_failed_tree`, `test_a_commit_older_than_the_travelling_table_is_judged_by_this_checkout_and_named`, `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` and 2 more |
| stage-table-single-source | `export-broken-table-falls-back` | `scripts/suite_stages.py` | `if done.returncode != 0: tail` to `if done.returncode != 0: return here tail` | RED: 2 failed, 80 passed, 1 warning in 10.58s | `test_a_broken_table_is_recorded_as_a_failed_tree`, `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `decode-accepts-unknown-keys` | `scripts/suite_stages.py` | `set(loaded) != {"schema", "source_roots", "stages"}` to `not {"schema", "source_roots", "stages"} <= set(loaded)` | RED: 1 failed, 81 passed, 1 warning in 10.67s | `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `decode-accepts-empty-stage` | `scripts/suite_stages.py` | `if not paths:` to `if False:` | RED: 1 failed, 81 passed, 1 warning in 11.23s | `test_a_commit_whose_own_table_cannot_be_read_fails_and_runs_nothing` |
| stage-table-single-source | `export-ignores-source-roots` | `scripts/suite_stages.py` | `sources=source_paths(export, table.source_roots))` to `sources=source_paths(export))` | RED: 1 failed, 81 passed, 1 warning in 11.54s | `test_an_export_is_judged_by_the_table_of_the_commit_it_exports` |
| stage-table-single-source | `predates-not-named` | `scripts/suite_stages.py` | `if not table.travelled:` to `if False:` | RED: 2 failed, 80 passed, 1 warning in 10.44s | `test_a_commit_older_than_the_travelling_table_is_judged_by_this_checkout_and_named` |
| stage-table-single-source | `shipscope-ignores-members` | `scripts/ship_scope.py` | `for package in member_table.package_dirs(members=members)` to `for package in member_table.package_dirs()` | RED: 1 failed, 81 passed, 1 warning in 13.48s | `test_the_ship_scope_patterns_grow_by_a_new_members_roots` |
| stage-table-single-source | `shipscope-drops-live-tier` | `scripts/ship_scope.py` | `*(f"{tier}/*" for tier in member_table.tier_paths("live", me` to `` | RED: 2 failed, 80 passed, 1 warning in 11.44s | `test_the_ship_scope_patterns_are_unchanged_for_todays_layout`, `test_the_ship_scope_patterns_grow_by_a_new_members_roots` |
| stage-table-single-source | `deadcode-ignores-members` | `scripts/dead_code_report.py` | `return tuple(root / package for package in member_table.pack` to `return tuple(root / package for package in member_table.pack` | RED: 1 failed, 81 passed, 1 warning in 12.26s | `test_the_dead_code_report_covers_every_members_package` |
| stage-table-single-source | `table-unknown-kind-dropped` | `scripts/member_table.py` | `raise ValueError(message)` to `pass` | RED: 1 failed, 81 passed, 1 warning in 16.83s | `test_a_kind_outside_the_vocabulary_is_refused_not_dropped` |
| stage-table-single-source | `scope-mirror-ignores-members` | `scripts/suite_stages.py` | `for package, unit in member_table.mirrors(members=members):` to `for package, unit in member_table.mirrors():` | RED: 1 failed, 15 passed, 1 warning in 0.29s | `test_the_commit_scope_narrows_to_a_new_members_own_mirror_folder` |
| collected-test-floor | `floor-count-drop-unit` | `tests/repo/test_collected_floor.py` | `"tests/unit": (9606, 9537),` to `"tests/unit": (9607, 9537),` | RED: 2 failed, 7 passed, 1 warning in 24.84s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-fast-count-drop` | `tests/repo/test_collected_floor.py` | `"tests/fault": (80, 74),` to `"tests/fault": (80, 75),` | RED: 2 failed, 7 passed, 1 warning in 23.14s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-tier-dropped-from-stage` | `scripts/suite_stages.py` | `"post-ship": Stage(tiers("repo", "integration", "architectur` to `"post-ship": Stage(tiers("repo", "integration", "architectur` | RED: 1 failed, 8 passed, 1 warning in 23.49s | `test_every_declared_tier_is_run_in_full_by_some_stage_or_is_the_full_gate_tier` |
| collected-test-floor | `floor-tests-deleted` | `tests/unit/kernel/codec/test_strict_json.py` | `def test_` to `def no_longer_a_test_` | RED: 3 failed, 6 passed, 1 warning in 23.57s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-file-not-collected` | `tests/unit/kernel/codec/test_strict_json.py` | `from __future__ import annotations` to `from __future__ import annotations __test__ = False` | RED: 3 failed, 6 passed, 1 warning in 23.84s | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| collected-test-floor | `floor-file-moved-outside-every-tier` | `tests/unit/kernel/codec/test_strict_json.py` | `git mv to packages/moved/tests/unit/` to `(moved back)` | RED: 3 failed, 6 passed | `test_each_stage_collects_at_least_the_sum_of_its_tier_floors`, `test_every_tracked_test_file_lies_under_a_declared_tier`, `test_no_tier_collects_fewer_tests_than_its_floor` |
| scope-pattern-self-tests | `scope-shipscope-root-stale` | `scripts/ship_scope.py` | `"scripts/derive_compose_project.sh",` to `"scripts/derive_compose_project_moved.sh",` | RED: 2 failed, 51 passed, 1 warning in 2.16s | `test_every_ship_scope_root_pattern_matches_a_tracked_path`, `test_live_stack_paths_require_the_full_gate` |
| scope-pattern-self-tests | `scope-shipscope-package-stale` | `scripts/ship_scope.py` | `"kernel/runtime/logging.py",` to `"kernel/runtime/logging_moved.py",` | RED: 2 failed, 51 passed, 1 warning in 2.12s | `test_every_ship_scope_package_pattern_matches_inside_some_members_package`, `test_live_stack_paths_require_the_full_gate` |
| scope-pattern-self-tests | `scope-deferred-root-stale` | `scripts/suite_stages.py` | `"notebooks/",` to `"notebook/",` | RED: 1 failed, 52 passed, 1 warning in 2.10s | `test_every_deferred_root_and_name_is_tracked` |
| scope-pattern-self-tests | `scope-deferred-name-stale` | `scripts/suite_stages.py` | `"LICENSE", ".gitignore"}` to `"LICENSE.txt", ".gitignore"}` | RED: 1 failed, 52 passed, 1 warning in 2.13s | `test_every_deferred_root_and_name_is_tracked` |
| scope-pattern-self-tests | `scope-series-vocabulary-stale` | `scripts/logger_smoke.py` | `vocabulary="entropic_substrate.ladder.run.worker_log_events"` to `vocabulary="entropic_substrate.ladder.run.worker_log_events_` | RED: 1 failed, 52 passed, 1 warning in 2.10s | `test_every_series_path_names_tracked_first_party_modules` |
| scope-pattern-self-tests | `scope-series-emitter-stale` | `scripts/logger_smoke.py` | `emitter="entropic_substrate.ladder.run.worker.h_probe_host_l` to `emitter="entropic_substrate.ladder.run.h_probe_host_log:emit` | RED: 1 failed, 52 passed, 1 warning in 2.17s | `test_every_series_path_names_tracked_first_party_modules` |
| scope-pattern-self-tests | `scope-deadcode-root-stale` | `scripts/dead_code_report.py` | `DEFAULT_ROOT_DIRS = ("scripts", "tools", ".github")` to `DEFAULT_ROOT_DIRS = ("scripts", "tooling", ".github")` | RED: 1 failed, 52 passed, 1 warning in 2.06s | `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason` |
| scope-pattern-self-tests | `scope-deadcode-entrypoint-stale` | `scripts/dead_code_report.py` | `ENTRYPOINT_DIRS = ("composition",)` to `ENTRYPOINT_DIRS = ("entrypoints_moved",)` | RED: 1 failed, 52 passed, 1 warning in 2.12s | `test_every_entrypoint_directory_exists_in_some_package` |
| scope-pattern-self-tests | `scope-member-source-root-unseen` | `scripts/member_table.py` | `source_root="src",` to `source_root="source",` | RED: 16 failed, 37 passed, 1 warning in 2.16s | `test_a_module_name_under_no_member_is_not_treated_as_present`, `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason`, `test_every_entrypoint_directory_exists_in_some_package` and 7 more |
| scope-pattern-self-tests | `scope-import-root-unknown` | `scripts/member_table.py` | `import_roots=("entropic_substrate",),` to `import_roots=("entropic_substrate", "entropic_kernel"),` | RED: 3 failed, 50 passed, 1 warning in 2.11s | `test_every_dead_code_root_exists_or_is_allow_listed_with_a_reason`, `test_the_linter_and_the_import_contracts_know_every_import_root`, `test_the_type_check_hook_fires_on_every_members_package` |
| scope-pattern-self-tests | `scope-smoke-mount-missing` | `justfile` | `-v "{{ justfile_directory() }}/src:/app/src:ro"` to `` | RED: 1 failed, 52 passed, 1 warning in 2.09s | `test_the_logger_smoke_image_mounts_every_source_root_it_needs` |
| import-rewriter-dry-run | `rewriter-form-a-off` | `scripts/path_ref_imports.py` | `if alias.name not in modules: continue` to `if True: continue` | RED: 9 failed, 74 passed, 1 warning in 8.12s | `test_a_dry_run_reports_each_form_and_writes_nothing`, `test_a_mapped_package_root_is_not_matched_inside_a_path_string`, `test_a_three_package_move_rewrites_the_whole_tree_and_leaves_no_old_import` and 6 more |
| import-rewriter-dry-run | `rewriter-form-b-off` | `scripts/path_ref_imports.py` | `home = modules.get(module, module)` to `home = module` | RED: 7 failed, 76 passed, 1 warning in 9.16s | `test_a_moved_package_does_not_carry_an_unmoved_sibling`, `test_a_package_move_carries_attributes_of_its_init_and_submodule_imports`, `test_a_three_package_move_rewrites_the_whole_tree_and_leaves_no_old_import` and 4 more |
| import-rewriter-dry-run | `rewriter-form-bsub-off` | `scripts/path_ref_imports.py` | `moved = modules.get(f"{module}.{alias.name}")` to `moved = None` | RED: 10 failed, 73 passed, 1 warning in 11.16s | `test_a_five_name_submodule_import_splits_where_only_some_names_move`, `test_a_package_move_carries_attributes_of_its_init_and_submodule_imports`, `test_a_split_parenthesised_function_local_import_keeps_its_indent` and 7 more |
| import-rewriter-dry-run | `rewriter-kept-sibling-moved` | `scripts/path_ref_imports.py` | `if f"{module}.{alias.name}" in kept: # an unmoved sibling st` to `if False:` | RED: 1 failed, 82 passed, 1 warning in 11.17s | `test_a_moved_package_does_not_carry_an_unmoved_sibling` |
| import-rewriter-dry-run | `rewriter-unknown-root-skipped` | `scripts/path_ref_imports.py` | `raise UnknownSourceRootError(message)` to `return ""` | RED: 2 failed, 81 passed, 1 warning in 11.18s | `test_a_mapped_python_path_under_no_source_root_is_refused_by_name`, `test_the_cli_takes_extra_source_roots_and_prints_each_form` |
| string-target-resolution-test | `string-target-unbound-attr` | `tests/unit/ladder/run/test_h_pair_remote.py` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_e` to `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_e` | RED: 1 failed, 31 passed, 1 warning in 1.31s | `test_every_string_patch_target_in_the_test_suite_resolves` |
| string-target-resolution-test | `string-target-stale-module` | `tests/unit/ladder/run/test_h_pair_remote.py` | `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_e` to `monkeypatch.setattr("entropic_substrate.ladder.run.h_probe_e` | RED: 1 failed, 31 passed, 1 warning in 1.22s | `test_every_string_patch_target_in_the_test_suite_resolves` |
| pytest-plugin-in-place | `plugin-job-back-in-conftest` | `tests/conftest.py` | `pytest_plugins = ["suite_plugin"]` to `pytest_plugins = ["suite_plugin"] def pytest_configure(confi` | RED: 1 failed, 10 passed, 1 warning in 2.56s | `test_the_root_conftest_only_bootstraps_paths_and_loads_the_plugin` |
| pytest-plugin-in-place | `plugin-heavy-import-at-top` | `tests/suite_plugin.py` | `import pytest # Folders` to `import pytest import torch # Folders` | RED: 1 failed, 10 passed, 1 warning in 2.05s | `test_neither_the_conftest_nor_the_plugin_imports_heavy_packages_at_module_level` |
| export-origin-probe | `probe-disabled` | `tests/suite_plugin.py` | `if foreign: listed` to `if False: listed` | RED: 1 failed, 10 passed, 1 warning in 2.70s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name` |
| export-origin-probe | `probe-owned-roots-emptied` | `tests/suite_plugin.py` | `names = {name for member in member_table.MEMBERS for name in` to `names: set[str] = set()` | RED: 3 failed, 8 passed, 1 warning in 2.69s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name`, `test_the_owned_names_are_the_import_roots_and_the_bare_helper_modules`, `test_this_session_loaded_nothing_it_owns_from_outside_the_tree` |
| export-origin-probe | `probe-no-end-check` | `tests/suite_plugin.py` | `yield _refuse_foreign(root, "at session end")` to `yield` | RED: 1 failed, 10 passed, 1 warning in 2.58s | `test_a_session_whose_source_resolves_outside_its_tree_is_refused_by_name` |
| export-origin-probe | `probe-symlink-not-resolved` | `tests/suite_plugin.py` | `if not Path(location).resolve().is_relative_to(home)` to `if not Path(location).is_relative_to(home)` | RED: 1 failed, 10 passed, 1 warning in 2.57s | `test_a_symlink_out_of_the_tree_does_not_hide_where_the_bytes_are` |
| export-origin-probe | `probe-namespace-portions-ignored` | `tests/suite_plugin.py` | `return [str(entry) for entry in getattr(module, "__path__", ` to `return []` | RED: 1 failed, 10 passed, 1 warning in 2.60s | `test_a_namespace_package_with_a_portion_outside_the_tree_is_foreign` |
| d13-equivalence-pins | `d13-golden-omitted-text-guard` | `src/entropic_substrate/core/sentence/segmentation.py` | `if document.text[cursor:start].strip():` to `if False:` | RED: 1 failed, 95 passed, 4 warnings in 1.32s | `test_non_whitespace_between_the_cursor_and_a_later_sentence_is_a_defect` |
| d13-equivalence-pins | `d13-codec-big-endian-refusal` | `src/entropic_substrate/ladder/run/codec_handoff.py` | `sys.byteorder != "little"` to `sys.byteorder != sys.byteorder` | RED: 1 failed, 121 passed, 2 skipped, 4 warnings in 51.18s | `test_the_tensor_digest_refuses_a_big_endian_host` |
| markers-folder-is-kind | `kind-recipe-back-to-marker` | `justfile` | `uv run python scripts/suite_stages.py run check` to `PYTHONPATH=src uv run pytest -m "not integration" -q -n auto` | RED: 1 failed, 43 passed, 1 warning in 46.70s | `test_the_test_recipes_run_gate_stages_of_the_table_and_spell_no_folder` |
| markers-folder-is-kind | `kind-ci-reselects` | `.github/workflows/ci.yaml` | `scripts/suite_stages.py run check -- -n logical` to `scripts/suite_stages.py run check -- -m unit -n logical` | RED: 1 failed, 43 passed, 1 warning in 21.08s | `test_ci_runs_the_same_gate_stage_and_only_adds_pytest_flags` |
| markers-folder-is-kind | `kind-check-includes-needy` | `scripts/suite_stages.py` | `"check": Stage(tiers(*member_table.KINDS), HERMETIC),` to `"check": Stage(tiers(*member_table.KINDS), None),` | RED: 3 failed, 41 passed, 1 warning in 17.69s | `test_a_tier_dropped_from_every_full_stage_is_named`, `test_the_hermetic_gate_leaves_out_only_tests_that_need_something`, `test_the_hermetic_gate_runs_every_tier_and_deselects_only_the_need_marker` |
| markers-folder-is-kind | `kind-check-drops-a-tier` | `scripts/suite_stages.py` | `"check": Stage(tiers(*member_table.KINDS), HERMETIC),` to `"check": Stage(tiers("unit", "repo", "architecture", "e2e", ` | RED: 4 failed, 40 passed, 1 warning in 17.83s | `test_no_stage_selects_fewer_tests_than_its_floor`, `test_the_hermetic_gate_leaves_out_only_tests_that_need_something`, `test_the_hermetic_gate_runs_every_tier_and_deselects_only_the_need_marker` and 1 more |
| markers-folder-is-kind | `kind-marker-reregistered` | `pyproject.toml` | `markers = [ "integration:` to `markers = [ "unit: back again", "integration:` | RED: 2 failed, 42 passed, 1 warning in 17.00s | `test_no_test_file_uses_a_kind_marker`, `test_the_only_registered_markers_are_the_cost_and_the_need_marker` |
| markers-folder-is-kind | `kind-marker-used-again` | `tests/unit/kernel/codec/test_strict_json.py` | `from __future__ import annotations` to `from __future__ import annotations import pytest pytestmark ` | RED: 1 failed, 39 passed, 1 warning, 4 errors in 36.58s | `test_every_tracked_test_file_yields_at_least_one_collected_test`, `test_no_stage_selects_fewer_tests_than_its_floor`, `test_no_test_file_uses_a_kind_marker` and 2 more |
| markers-folder-is-kind | `kind-stream-drops-extra` | `scripts/suite_stages.py` | `[sys.executable, "-m", "pytest", *pytest_argv(stage), *extra` to `[sys.executable, "-m", "pytest", *pytest_argv(stage)],` | RED: 1 failed, 43 passed, 1 warning in 31.55s | `test_a_stage_run_passes_extra_pytest_arguments_after_the_stages_own` |
| markers-folder-is-kind | `kind-stage-floor-drop` | `tests/repo/test_collected_floor.py` | `"check": 11339,` to `"check": 11340,` | RED: 1 failed, 43 passed, 1 warning in 19.93s | `test_no_stage_selects_fewer_tests_than_its_floor` |
| live gate provider pin | `livegate-pin-not-exported` | `scripts/pin_compose_provider.sh` | `export PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` to `PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` | RED: 4 failed, 5 passed, 1 warning in 0.67s | `test_the_live_tests_that_boot_their_own_stack_run_under_the_gates_pin`, `test_the_pin_exports_the_podman_compose_it_finds_on_the_path`, `test_the_pin_wins_over_a_docker_compose_earlier_on_the_path` |
| live gate provider pin | `livegate-pin-resolves-other-provider` | `scripts/pin_compose_provider.sh` | `_pinned_provider="$(command -v podman-compose \|\| true)"` to `_pinned_provider="$(command -v docker-compose \|\| command -` | RED: 2 failed, 7 passed, 1 warning in 0.68s | `test_the_pin_wins_over_a_docker_compose_earlier_on_the_path`, `test_without_podman_compose_the_gate_refuses_by_name_instead_of_using_what_is_there` |
| live gate provider pin | `livegate-pin-falls-back` | `scripts/pin_compose_provider.sh` | `return 1 2>/dev/null \|\| exit 1` to `_pinned_provider="$(command -v docker-compose \|\| true)"` | RED: 1 failed, 8 passed, 1 warning in 0.65s | `test_without_podman_compose_the_gate_refuses_by_name_instead_of_using_what_is_there` |
| live gate provider pin | `livegate-pin-keeps-foreign-preset` | `scripts/pin_compose_provider.sh` | `export PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"` to `export PODMAN_COMPOSE_PROVIDER="${PODMAN_COMPOSE_PROVIDER:-$` | RED: 1 failed, 8 passed, 1 warning in 0.67s | `test_the_pin_replaces_a_different_provider_already_in_the_environment_and_says_so` |
| live gate provider pin | `livegate-no-existence-check` | `scripts/run_container_test.sh` | `if ! podman container exists "$MLFLOW_CONTAINER"; then` to `if false; then` | RED: 1 failed, 8 passed, 1 warning in 0.64s | `test_the_gate_names_a_missing_container_before_it_waits_for_health` |
| live gate provider pin | `livegate-pin-after-compose` | `scripts/run_container_test.sh` | `source "${SCRIPT_DIR}/pin_compose_provider.sh" COMPOSE=(podm` to `COMPOSE=(podman compose -p "$PROJECT" -f compose.yaml) sourc` | RED: 1 failed, 8 passed, 1 warning in 0.63s | `test_the_gate_pins_the_provider_before_its_first_compose_call` |
| review round 1 | `r1-deadcode-explicit-package-base` | `scripts/dead_code_report.py` | `base=REPO_ROOT if is_registered else package.parent,` to `base=REPO_ROOT if chosen is None else package.parent,` | RED: 1 failed, 16 passed, 1 warning in 3.26s | `test_naming_a_registered_package_reports_exactly_what_the_default_run_reports` |
| review round 1 | `r1-rewriter-regroups-across-names` | `scripts/path_ref_imports.py` | `if runs and runs[-1][0] == destination:` to `if any(run[0] == destination for run in runs): next(run for ` | RED: 1 failed, 53 passed, 1 warning in 11.08s | `test_a_split_keeps_the_order_the_names_were_imported_in` |
| review round 1 | `r1-floor-child-inherits-pytest-options` | `tests/repo/test_collected_floor.py` | `if not key.startswith(("GIT_", "PYTEST_"))` to `if not key.startswith("GIT_")` | RED: 1 failed, 11 passed, 1 warning in 14.40s | `test_the_child_collection_ignores_pytest_options_from_the_callers_environment` |
| review round 1 | `r1-livegate-test-path-not-private` | `tests/repo/test_pin_compose_provider.py` | `env = {"PATH": ":".join(str(folder) for folder in path_dirs)` to `env = {"PATH": ":".join([*(str(folder) for folder in path_di` | RED: 1 failed, 9 passed, 1 warning in 0.85s | `test_a_provider_in_a_system_directory_is_only_found_when_that_directory_is_on_the_path` |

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

Ruling R26 itself was relayed in the sprint conductor's brief and is recorded in the plan.

## Decisions the conductor made

| decision | reason |
| --- | --- |
| `just ship-it` and `just ship-it-full` stay, as the two draft-publishing recipes | the fan-out engine and the older briefs under `.claude/workflows` name them; R26 scopes the new recipe to this sprint |
| `integration` stays as a marker | it says what a test NEEDS, a DVC payload or the live stack, not what kind it is; 28 such tests share files and folders with 281 hermetic ones, and the plan gives the data marker to M11 |
| the floor is a floor, not an equality | an equality would make every lane that adds a test edit one hub file |
| pull request 444 is forward-ported as the bottom commit by `git cherry-pick -x 787e862e` | the standing ruling of 2026-09-22; the attribution trailer of the original message was dropped |

## Defects found on the way

| defect | how it was found | what was done |
| --- | --- | --- |
| six commits carried a FAILED post-commit record while the hook line said Passed | the architecture tier was run by hand before the D22 commit | two string literals in new test files read as retired module addresses to `tests/architecture/test_no_old_prefix.py`; fixed in the two commits that introduced them, the stack restacked, every record regenerated and read. Nothing had been published |
| the live gate failed on a healthy server | the first READY publish run stopped at `just container-test` and published nothing | `podman compose` had started dispatching to Docker Compose, which names containers differently; the provider is now pinned and a missing container is named at once, in `refactor/infra/m1-live-gate-provider` |
| `scripts/suite_stages.py post-commit` prints FAIL when the suite lock was held and an older record for the tree exists | the baseline run at the start of the horizon | not fixed here; listed for the second-pass bucket |

## Not verified

- CUDA: two ported hand-off pins are skipped on a host without CUDA, by the ref's own `skipif`. They have not run in this horizon.
- The 19 D13 source mutations the conductor did not re-run.
- The import rewriter has only been applied to copies under a temporary directory, never to this tree.
- CI at the published tip, later review rounds and the merge: they are later than this commit and are on Linear `FOR-1730`.
