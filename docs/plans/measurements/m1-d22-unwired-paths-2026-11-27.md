# M1 D22: source paths that only tests construct, 2026-11-27

Plan rows D19 and D22, Linear FOR-1762. Trunk tip 3799b6d7. Label `[M]` marks a measured fact with the command named. All paths are under `src/entropic_substrate/`.

Ruling one: operator, M1 session, 2026-11-27: delete rows 1 to 11 and 16, keep rows 12 to 15.

Ruling two: operator, M1 session, 2026-11-28, after the deletions lane stopped on row 4 and the evidence below was shown: keep row 4 in M1. Its disposition belongs to horizon M9, which owns the `Isolation` port and the factory-only evidence mint.

Outcome: 11 rows deleted, 5 rows kept. Rows 12 to 15 are H1 groundwork. Row 4 has no production constructor and is the only caller of a mint that live tests depend on.

## Method

| Step | Command or instrument | Class |
| --- | --- | --- |
| Production references | `git grep -nE "<leaf names and symbols>" -- src scripts tools justfile compose.yaml 'Containerfile*' pyproject.toml configs .importlinter` at trunk tip, dotted-name strings included | [M] |
| Importer scan | recon `imp.py`, ast over every tracked `*.py`, imports plus dotted string literals | [M] |
| Reader-identity members | `_READER_MODULES` read from `ladder/run/checkpoint.py` (54 entries) and `ladder/capture/capture.py` (7 entries); none of the 16 rows is a member | [M] |
| Identity oracle | `tools/regime_rows.py --python 3.12.15 --torch 2.13.0 --pysbd 0.3.4`, stdout compared byte for byte before and after | [M] |
| Dead-code report | `scripts/dead_code_report.py` before and after | [M] |

Result of the identity oracle: both rows identical before and after, `cmp` exit 0. `git diff HEAD --stat` over the 54 member files is empty.

## The 16 rows

| # | Path | Lines at tip | Production references found | Tests removed or repointed | Ruling |
| --- | --- | --- | --- | --- | --- |
| 1 | `ladder/capture/adapters/mlflow_strict.py` | 207 | none in src, scripts, tools, justfile, compose, Containerfile, pyproject, configs, importlinter; two docstring mentions in `d1_observability.py` [M] | 11 tests removed from `tests/unit/ladder/capture/reader/test_sinks.py`; `tests/repo/test_ship_scope.py` parameter removed; `StrictMlflowSink` removed from `tests/support/observability_conformance_config.py` | deleted |
| 2 | `ladder/capture/adapters/d1_tracking.py` | 275 | only import is `d1_observability.py:9`, used as the default inside `D1MlflowObserver`; `d1_tracking_descriptor` named only in docstrings [M] | `test_d1_tracking.py` removed whole, 5 tests; 1 test removed from `test_d1_zero_cosine.py`; two trainer tests repointed to read the journaled `resource_work` snapshot directly; typing fixture in `test_tracking_sinks.py` keeps its door negative with a journal-event-typed stand-in | deleted |
| 3 | `ladder/capture/adapters/d1_observability.py`, only `D1MlflowObserver`, `D1MlflowMetricClient`, `D1EventMetricExtractor` and what only they used | 246, about 100 removed | none for the three classes; the kept classes `D1JournalObserver`, `AuthoritativeJournalOnlyObserver`, `ObservedD1Journal` have production callers [M] | 6 tests removed from `test_d1_observability.py`; one rewritten against a failing journal observer; one renamed | trimmed |
| 4 | `ladder/review/d1_external_analysis_adapter.py` | 450 | none [M] | not changed | kept by ruling two, disposition at M9 |
| 5 | `ladder/review/d1_external_review_adapter.py` | 463 | none [M] | `test_d1_external_review_adapter.py` removed whole, 21 tests; adapter rows removed from `test_strict_json_adoption_analyze_review_file.py` | deleted |
| 6 | `ladder/run/provider/d1_build_cloud_adapter.py` | 105 | none [M] | `test_d1_build_cloud_adapter.py` removed whole, 5 tests; one decoder row removed from `test_strict_json_adoption_run.py` | deleted |
| 7 | `ladder/capture/records/d1_terminal_defect_capture.py` | 258 | none; the live readers are `d1_terminal_defect_query.py` and `reader/telemetry.py`, different modules [M] | `test_d1_terminal_defect_capture.py` removed whole, 6 tests | deleted |
| 8 | `ladder/register/d1.py` | 91 | none; the importers were tests only [M] | `D1Arm` and `MatchedEncoderPairSpec` imports repointed to `kernel/identity/d1_primitives.py` in `test_ladder_spec.py`, `test_ladder_runtime.py`, `test_d1_facade.py`; the other facade names repointed to `d1_provenance`, `d1_stabilization`, `d1_family`; the facade parameter removed from `test_d1_stabilization.py` | deleted |
| 9 | `ladder/gate/d1_verdict.py` | 80 | none, zero importers [M] | none needed | deleted |
| 10 | `ladder/analyze/codec_equivariance.py` | 262 | none [M] | `test_codec_equivariance.py` removed whole, 7 tests | deleted |
| 11 | `ladder/analyze/field_head_audit.py` | 491 | only row 10 [M] | `test_field_head_audit.py` removed whole, 24 tests | deleted |
| 12 | `ladder/analyze/h1_observations.py` | 776 | none | untouched | kept, H1 groundwork |
| 13 | `ladder/register/rungs/h1_pilot.py` | 287 | none | untouched | kept, H1 groundwork |
| 14 | `ladder/run/h_probe_resume.py` | 295 | none | untouched | kept, H1 groundwork |
| 15 | `ladder/run/host_pair_verifier.py` | 286 | none | untouched | kept, H1 groundwork |
| 16 | `ladder/run/construction/ladder_matching.py` | 93 | none [M] | `test_ladder_matching.py` removed whole, 3 tests | deleted |

## Row 4: why it is kept

| Fact | Evidence |
| --- | --- |
| The adapter has no production constructor | `git grep -nE "DockerD1ExternalAnalysisAdapterV2" -- src scripts tools justfile` finds only the defining file [M] |
| Fourteen live tests obtain their enforced isolation attestation only by calling `_adapter(...).run(...)` from `tests/unit/ladder/review/test_d1_external_analysis_adapter_v2.py` | `test_d1_blind_review_packet.py` imports it at line 14 and `test_d1_real_arm_verdict_assembly.py` at line 11; they hold 12 and 2 tests [M] |
| The adapter is the only caller of the private mint | `git grep -n _mint_external_isolation` finds the definition in `d1_execution_receipt.py:324`, the adapter call at `d1_external_analysis_adapter.py:310`, and one test reference [M] |
| The adapter test file and the receipt test file lean on each other | the adapter test imports `_implementation` from `test_d1_analysis_receipt.py`, which names the adapter test in a comment at line 64 [M] |
| Deleting the adapter therefore forces a choice | either drop live blind-review and verdict-assembly coverage, or mint the attestation from test code, which changes how a typestate guard is exercised |

The module stays, nothing in it changed, and it stays in the dead-code report. The operator ruled it kept on 2026-11-28. The debt ledger carries it to M9.

## Stale reader-member comments

The member files were searched for every deleted module leaf and symbol, at the trunk tip.

| Path:line | Text |
| --- | --- |
| none | no member file names a deleted thing in a comment or docstring [M: `git grep -nE` over the 54 member paths] |

Non-member comments updated: `ladder/capture/adapters/composite.py`, `ladder/capture/ports/run_descriptor.py` two sites, `ladder/capture/ports/metric_sink.py`, each with a dated `RETRACTED 2026-11-27 (D22)` line.

## Left as record

| Path | Why |
| --- | --- |
| `tools/mapping.json` | historical old-name to new-package move map, keyed on pre-refactor dotted names; its `dest` values are packages, not files |
| `CHANGELOG.md` | generated release history |
| `docs/e1-5c-head-audit-findings.md` | dated findings record naming the old module path |
| `docs/architecture.md` | living map; the `field_head_audit.py` row is marked `(deleted 2026-11-27, D22)` |
| `.claude/workflows/**` briefs and manifests | records of past sprints |

## Symbols no longer referenced by other src files

Not deleted, reported for the debt ledger. Each name was imported by a deleted module and is now mentioned by no src file other than the one defining it [M]. In-file use was not checked.

| Symbol | Where it lives |
| --- | --- |
| `SubprocessD1CommandRunner` | `ladder/run/provider/d1_command_runner.py` |
| `build_four_arm_drafts` | `ladder/register/d1_family.py` |
| `DataOrderAttestation` | `ladder/register/d1_provenance.py` |
| `D1CloudReviewRequest`, `D1CloudReviewResponse` | `ladder/review/d1_review_execution.py` |
| `_PROB_EPS` | `core/substrate/field_encoder.py` |
