# Series Plugin Topology Plan: platform engines, series adapters, digest-bound specs

Written 2026-10-30 on the read-only survey worktree `entropic-substrate-arch-survey-842143` at
`b9c570e0535c228c6bd4ea975ad87749bd6d7030` (main). It records the operator rulings of
2026-10-30 and the target end state for a sprint that starts **only after H1 completes entirely**
(ruling T1; SUPERSEDED 2026-11-27 by R12, the sprint now runs before H1 resumes). Nothing in
this plan authorizes a lane, a pod, or a push. Before the first lane
launches, the repo `CLAUDE.md` gains a north star and horizon section for this initiative
(house rule: no development without both) and a sprint manifest is ratified.

**Amended 2026-11-01 (rung five)** from the corpus review
`docs/reviews/2026-11-01-series-plugin-topology-corpus-review.md`, which read every rules card,
doctrine body, pattern card, playbook and the TypeScript, Rust and Python packs against this
plan. Its amendments are folded below in place, each marked "Amended 2026-11-01"; rulings R8 to
R10 record the operator's answers to D8 to D10; D11 was opened and ruled the same day as R11.

**Amended 2026-11-27 (rung seven)** from the source review
`docs/reviews/2026-11-27-platform-refactor-source-review.md`, which read every file under `src`
and `tests` at `5f6b6dd92b9da007624ce255492f55b779fd4bfd` (v0.12.3, 157 commits past this plan's
SHA), and from the operator's rulings of the same day, recorded as R12 to R25. The section
"Rung seven" near the end restates the context, the topology and the phases, and it governs
wherever an earlier section disagrees. Earlier text is kept and marked RETRACTED or SUPERSEDED
at each point of conflict, so the history of each claim stays readable.

**Evidence labelling.** Every number carries `[M, <source>]` measured or `[E]` estimated. Measured
and estimated values never share a row without a per-row label. The survey this plan reads from
is published as three pages (system, module index, data flows) and its inputs sit under the
project-artifact data directory on the operator's machine; the per-agent journal is
`wf_5c35190f-817`.

---

## Context

The 2026-10-30 architecture survey (12 Sonnet scouts, 12 Opus citation verifiers, 3 Opus flow
tracers, 3 Opus refuters; 30 agents, 702 tool calls `[M, workflow usage]`) measured the package at
`b9c570e0`:

| quantity | value | evidence |
| --- | --- | --- |
| modules under `src/entropic_substrate` | 345 | `[M, ast-grep import extraction, build_graph.py]` |
| module-level internal import edges | 1981 | `[M, same]` |
| cross-layer edges, all downward | 897 | `[M, same; layer_edges]` |
| subpackage two-cycles inside `ladder` | 4 (gate/run, analyze/gate, file/review, file/gate) | `[M, same; subpackage_edges]` |
| debt items with a file citation surviving verification | 129 | `[M, survey.json]` |
| file citations re-checked / bad | 683 / 21 | `[M, survey.json]` |

RETRACTED 2026-11-27 as a description of the current tree: these are the `b9c570e0` counts. At
`5f6b6dd9` the package is 401 files, the `ladder` cycles are five and the tests are tiered; see
"Context restated" under rung seven.

The five-layer contract in `.importlinter` (`kernel < core < ladder < historical|__legacy <
composition`) holds at the layer level. Below it the tree mixes two axes that the contract does
not see:

- **Series axis.** `ladder/run` top level is the H run engine; its subpackages are the D1
  execution lane; `ladder/analyze` is one flat directory of D, H and E analysis grouped by
  filename prefix `[M, module index, lanes ladder-run-core, ladder-run-training,
  ladder-analyze]`. The H worker imports D1-named modules for operator values, the command
  runner, mailbox contracts, object transport, the S3 adapter and the DVC remote reader, so part
  of the D1-named surface is a shared run kernel `[M, lane ladder-run-campaign]`.
- **Status axis.** `historical/` names lifecycle status in a directory. Its two `__init__`
  docstrings say "governed read-only", yet `composition` imports both lanes and
  `ladder/run/provider/provider_launch.py` allowlists the D-ladder worker module as a pod entry
  point `[M, lane historical-configs-scripts]`. Moving code between `historical/` and the active
  tree on each status change is the cost this plan removes.

A third fact drives the engine ruling below: the package carries **three training pipelines and
two pod machineries** that do the same job with different custody. Trainers:
`historical/e_series/train.py` (plain `torch.save` with `format_version`),
`ladder/run/trainer/d1_segment_engine.py` plus `d1_fresh_trainer.py` (a 15-key exact-resume
checkpoint mapping, journal-first), `ladder/run/runner.py` plus `execution.py` (a sealed
`h-training-checkpoint-v2` chain) `[M, data flows page, all three flows]`. Pod machineries:
D1 `ladder/run/campaign` plus `transport` (mailbox over an object store, sequential operator
controller) and H `ladder/run/h_probe_*` plus `worker_*` (hash-bound request, watchdog process,
once-only allocation) `[M, lanes ladder-run-campaign, ladder-run-core]`.

RETRACTED 2026-11-27: "three training pipelines" undercounted at this plan's own SHA. The source
review counts five model-training loops and five checkpoint custodies, plus two probe-fit loops,
and finds that neither pod machinery absorbs the other `[R, source review section 1.1]`.

Six systemic seams explain most of the 129 debt items `[M, system page, Tech debt tab]`:
per-module strict-codec helper copies, nine hand-written SHA-256 validators, eight
twice-declared names, stale measured-claim comments from the hexagonal re-layout, seven
production paths only tests construct, and the four cycles above. The consolidation this plan
asks for is the structural fix for the first three; the debt plan's phases 0 to 2 (correctness,
digest seam, codec seam) are prerequisites and run before this sprint, on the current trunk.

### Where pins and hashes live today

| kind | location | count | evidence |
| --- | --- | --- | --- |
| tool version pins in code | `ladder/run/h_probe_launch.py:40` runpodctl 3.0.1; `ladder/run/provider/d1_runpod_adapter.py:51` runpodctl 2.11.0; `core/sentence/segmentation.py:21` pysbd 0.3.4 | 3, two disagreeing | `[M, grep]` |
| 64-hex digest literals in `src` | `ladder/run/h_probe_launch.py`, `ladder/capture/custody/enwik8.py` | 2 | `[M, grep]` |
| image digest | `docs/deploy-h100.md:12` only | 1 | `[M, grep]` |
| wire schema version strings (`<name>-vN`) | scattered literals; `ladder/run/trace_capture.py` alone holds 24 | 343 | `[M, grep]` |
| reader-identity member lists | 11 files; `ladder/run/checkpoint.py` holds the 52-string tuple | 11 | `[M, grep]` |
| manifest loaders | six YAML loaders across three manifest families (experiment config, D1 launch profile, D-ladder profile); no TOML | 6 | `[M, grep]` |
| operator entry points | `scripts/entrypoints.env`, six names, one pointing into `historical` | 6 | `[M, file]` |
| environment-bound settings | five names | 5 | `[M, grep]` |

RETRACTED 2026-11-27: the checkpoint tuple is 54 strings, not 52 `[M, ast parse at 5f6b6dd9]`;
the schema literals are 348, the 64-hex literals three and the environment names 18 to 21
`[R, source review section 2]`. Two of those names, `ENTROPIC_ALLOW_UNGATED` and
`ENTROPIC_CKPT_TAU_SEMANTICS`, fit none of the three classes in the seam section and need one.

The manifest habit exists. What is missing is one seam stating which values are environment
selection and which are code identity.

---

## Rulings (2026-10-30)

| # | ruling | consequence |
| --- | --- | --- |
| R1 | The ladder protocol (register, run, capture, analyze, review, file, gate) is **platform**. The D1 four-arm family, the D2 to D5 rung specs, the factorial analysis and the D1 filing roles are a **series**. | `platform` is series-neutral; `series/d` holds the D-specific implementations of the platform ports. |
| T1 | The sprint runs as **its own sprint after H1 completes entirely**. | No topology move lands on the H1 trunk. The debt plan's phases 0 to 2 may land before, as rails on the current trunk. SUPERSEDED 2026-11-27 by R12: the trigger needed a confirmatory run and instruments that no H1 phase builds, so it could not fire, and the operator reversed the order. |
| R2 | Series plug in through an **explicit registry in composition**, shaped by the spec files below; no entry-point discovery. | The registry loads `series/*/series.toml`, binds each plugin by an allowlisted module path, and type-checks it against the ports. Amended 2026-11-01: the set of series is a promise, so `SeriesId` is a `StrEnum` in `entropic-cli` and a spec may only name a member of it; the registry refuses two specs with one `id`, checks each spec's `platform_api` against the version `ports.py` exports, binds in order sorted by `id`, wraps a plugin import failure as `PluginLoadError(series_id, cause)` and never a bare `ImportError`, hands a plugin only the ports it implements, and prints the resolved registry with every spec digest at startup without secrets; that record enters the run identity. |
| R3 | Retirement is a **registry flag plus an admission row**. | `series/e` stays where it is when retired; its spec says `status = "retained"` and the admission table refuses new confirmatory runs. Nothing moves between directories on a status change. |
| C1 | Infrastructure values such as hashes and pins are set from **spec files**, not code literals. | `platform.toml` and `series/<x>/series.toml`, strict-loaded, frozen, digest-bound (below). Amended 2026-11-01: every spec carries `spec_version`; the digest is over the canonical JSON of the parsed frozen value, never file bytes; numerics are a code promise and leave the spec (R10). |
| R4 | **Engines are platform; series are adapters.** The training pipeline, the pod machinery and capture are owned once, by the platform, and call out through ports. A series supplies the scientific adapters (model construction, objective, telemetry schema, analysis, filing roles, admission rows) and nothing else: no step loop, no checkpoint I/O, no pod code. | The three trainers and two pod machineries above collapse to one each (phases P3b and P3c). The series packages shrink to what differs between E, D and H. |
| R5 | **Extraction-ready modularity.** The target is a uv workspace whose members mirror a Rust multi-crate repository: each member has its own `pyproject.toml`, declared dependencies, tests and gate, so a member can be copied into another repository with a light refactor. The platform generalizes the infrastructure; a series extends it by swapping adapters. | The directory tree below is the member list. The acceptance test for every member is its own gate run from a bare directory (the validate-from-the-target's-context rule). Amended 2026-11-01: series members are packaging and gate boundaries, not hexagons, and own no `ports` module (tooth 4); each member gate runs `deptry` against its own `pyproject.toml`, the Python half of Cargo's undeclared-dependency refusal; each member carries a `.python-version` at the regime patch version so a lifted member keeps its identity regime; optional adapters are extras, the Python form of a cargo feature. |
| R6 | **The platform is a library for training machinery, not for this repo's series.** Its motive is to be lifted into scratch repositories to try other schedules, curricula, backbones and skeletons, mixture-of-experts machinery, RL environments, fine-tuning and LoRA adapters. It owns what sits around the optimizer step (admission, launch, custody, telemetry, capture, evidence), not what PyTorch does (autograd, modules) or what Ray does (distributed scheduling). | The scientific ports are named by what a training harness needs (`ModelFactory`, `Objective`, `Schedule`, `Source`, `TelemetrySchema`, `AnalysisStrategy`, `FilingRoles`, `Admission`; `Source` replaced `Curriculum` and `Environment` under R9), never by E, D or H. The member gets its own north star and horizon before P1 (house rule), because this ruling widens its bearing beyond the repo's. Amended 2026-11-01: the first scratch consumer is the second consumer under the paved-road rule and names the seam with a review; extraction to a repository with its own owner waits for the third. Consumption modes are R8. |
| R7 | **Each member carries its own `CLAUDE.md`.** Three parts: bearing (the platform member states its own north star and horizon under D7; series members inherit the repo's and name the horizon stage they serve), boundaries (the ports it exposes or implements, the members it may import, the spec files it reads, its gate command), and local rulings (numerics islands, custody rules, series-specific doors). Precedence is the existing scope-first rule: a member file is the most local scope for files under it and wins over the root on conflict, with the conflict named aloud. The root `CLAUDE.md` shrinks to the repo bearing, the member map, and the cross-member rules no single member can own (publish sequence, live gate, secrets). | A lifted member keeps its rules without the old root (R5). Nested loading is documented, not measured in this repo; P1 repeats the 2026-08-14 sentinel measurement before any member relies on it, with the documented `paths:` frontmatter rule under `.claude/rules/` as the fallback (path-scoped, but it does not travel with a copied member). Amended 2026-11-01: the member file names the member's system class and the operator STOP list that class carries (`entropic-kernel` class 1 for numerics and class 5 for the spec loader; `entropic-core` class 1; `entropic-platform/engine` and `/pod` class 2, where contracts, checkpoint wire shape and pipeline promises are the operator's; `entropic-platform/capture` through `/gate` class 4; series members class 1 plus 4, where the algorithm and its parameters are the operator's; `entropic-cli` class 3 and 5), its gate command, and its public surface, the `__all__` of the member root. |
| C2 | **Observability is a platform port family, and the evidence plane stays authoritative.** JSONL plus DVC capture is the only verdict input; every tracker (MLflow today, Trackio and a W&B-compatible adapter next) is a best-effort mirror behind a `Tracker` port, with the fail-loud strict adapter as the one D1 exception. | `MetricSink`, `Tracker`, `ArtifactStore` and `RunRegistry` are ports in `platform/observability`; adapters are `jsonl` (authoritative), `mlflow`, `trackio`, `wandb-compatible`. Line of sight into the platform is a port, not a dependency on one vendor. Amended 2026-11-01: a tracker outcome is a value that never escapes the composite sink as an exception, and the authoritative run record carries `mirrors = [{tracker, status, last_step}]` with status in `ok`, `degraded`, `refused`, so a lagging mirror is a recorded gap and never silence; the D1 strict adapter is the one raise-through member and says so in its name; `RunRegistry` is a projection over the capture ledger and a tracker's own registry mirrors that projection; tracker SDKs sit behind extras and the `mlflow-only-from-adapter` contract generalizes to one contract per tracker SDK. |
| R8 | **Two first-class consumption modes for the platform** (ruled 2026-11-01, closes D8). Default: a scratch repository consumes `entropic-platform` as a pinned dependency (`[tool.uv.sources]` git tag or path) and sends its refactors upstream. Alternate, chosen by the operator per repository: a **lift**, a clone or fork that keeps history, refactored to the new repository's own goals as a new lineage with its own north star and horizon. "Copy and paste" names the shape of the lift recipe, not its mechanism. | The lift recipe is implemented and tested, never optional: P7's copy test proves the member lifts clean, and `docs/platform/lift.md` records the recipe (clone or fork keeping history, re-pin `.python-version` and `platform.toml`, run the member gate from the bare directory, write the lineage's own `CLAUDE.md` bearing). The pinned mode keeps wrap-sibling-never-patch: a consumer-side patch is a defect signal filed upstream. A lifted lineage is a class 6 spike until its own north star and horizon are written; cross-pollination back is by cherry-pick or port, never shared history. |
| R9 | **One `Source` port, two implementation families** (ruled 2026-11-01, closes D9). `Curriculum` is the supervised family: data ordering and sampling with an order digest; its planned pipeline is the bounded FineWeb-Edu capture named in `docs/hierarchical-latent-predictor.plan.md` plus enwik8 for regression and enwik9 as the operator named it on 2026-11-01. `Environment` is the RL family: it stays modular and extensible as a factory over strategies, so an external RL library or a bespoke environment plugs in behind one adapter port. The seam is implemented now; the RL arm is a typed placeholder that refuses by name, never a stub that writes. | `Source` replaces `Curriculum` and `Environment` in the port list (eight ports). `platform/sources/` holds `curriculum/` (the two measured implementations today) and `environment/` with the `EnvironmentAdapter` port, an `EnvironmentFactory` keyed by library, and one placeholder adapter that raises `NotImplementedError` naming the decision-complete ticket filed at P3a and carries an expiry test that goes red when the first RL objective lands without it (the pull-forward rule's admissible deferral). The external environment API the adapter speaks is R11. |
| R10 | **Numerics are a promise, not a selection** (ruled 2026-11-01, closes D10). The FP32 computation islands are repo doctrine and `require_execution_precision` stays a code gate. | `[numerics]` leaves `platform.toml`. The only selectable numerics value is the ambient autocast dtype, in the run profile, branched on compute capability per the hardware playbook; the islands stay FP32 regardless. `TORCH_ALLOW_TF32` and `NVIDIA_TF32_OVERRIDE` are refused by a code gate when set, never read as configuration. |
| R11 | **The RL adapter speaks the Gymnasium contract, with TorchRL as the first adapter** (ruled 2026-11-01, closes D11). The `EnvironmentAdapter` port is shaped on Gymnasium's `reset` and `step` contract with `terminated` and `truncated` kept distinct, the standard the Farama Foundation maintains. TorchRL `EnvBase` is the first concrete adapter: it wraps Gymnasium environments and ships `torchrl.envs.llm.ChatEnv`, `LLMCollector`, `GRPOLoss` and `SFTLoss` under the PyTorch organization, so classic and LLM environments plug in through one adapter and a bespoke environment implements the port directly. Hugging Face TRL waits for the first LLM-RL objective and is consumed for its reward and rollout pieces, never its trainer. | Pins and dates `[M, web 2026-11-01]`: Gymnasium v1.3.0 (2026-04-22) clears the `exclude-newer` anchor of 2026-08-13; v1.4.0 (2026-10-05) needs the anchor advanced forward on its schedule, never backdated; TorchRL's LLM API arrived in 0.9.0 (2025-07-10) and the current release is v0.14.1 (release date not read). Both land as extras of the platform member (`entropic-platform[gymnasium]`, `entropic-platform[torchrl]`) behind the `EnvironmentFactory`, under the official-SDK-adapter form: the client is constructed only in the adapter, vendor types never cross the port, one live probe per adapter. The placeholder adapter under R9 is replaced by the TorchRL adapter when the first RL objective lands; its expiry test is what forces that. |

### Recommended picks awaiting the operator (DECISION-NEEDED register, end of file)

| # | question | recommendation | why |
| --- | --- | --- | --- |
| D1 | Spec format | TOML for `platform.toml` and `series.toml`; experiment hyperparameters stay YAML under each series. Amended 2026-11-01: every spec carries `spec_version`, and the digest is SHA-256 over the canonical JSON of the parsed frozen value (sorted keys, typed scalars), never over file bytes | stdlib `tomllib`, no implicit typing, pins are typed scalars; YAML stays where the three existing manifest families already are; TOML has no canonical serialization, so a byte digest would re-pin on whitespace |
| D2 | Reader-identity member lists | move into `series.toml`; the identity test pins the spec digest; the composed identity is the concatenation of member digests in registry order. Amended 2026-11-01: registry order is sorted by `id`; the composed identity is generated by the identity tool inside the gate and diffed, never hand-edited | the list is selection, the digest is the promise; a spec edit is a deliberate re-pin commit exactly as a tuple edit is today, and no single member has to own a hash that spans members |
| D3 | Wire schema version strings | stay in code beside their codecs; one enumeration module per member gives the 343 literals a single home | a schema version names a record shape the reader promises to accept; putting it in a spec lets a config edit change what evidence is admissible |
| D5 | Unified checkpoint custody | one platform checkpoint format with a sealed chain (the H shape) and a per-series payload slot; E and D payloads become slot contents with their own schema version. Amended 2026-11-01: the slot is a typed port, `CheckpointPayload` with `encode`, `decode` and a per-series `payload_schema` version kept in code beside its codec (D3), because an opaque series-specific mapping is the under-determined-port tell; the unified format is `platform-training-checkpoint-v3`, written only by the engine, with `h-training-checkpoint-v2`, the D1 15-key mapping and the E `format_version` file admitted read-old for one tested rollback window and deleted by a removal PR whose test proves no retained artifact needs them; sealed H0 and H1 checkpoints never migrate, replay at their epoch commit, and P3b and P6 add their rows to `docs/identity/read-old-table.md` | the H chain is the strictest of the three and already carries source and reader identity; the other two have no production confirmatory run open under T1 |
| D6 | Second tracker adapter | Trackio, behind the same `Tracker` port MLflow sits behind; its `wandb.init/log/finish` surface also covers a W&B-compatible adapter for free. Prerequisite added 2026-11-01: the pinned Trackio release must resolve under the `exclude-newer` anchor (`2026-08-13` in `pyproject.toml`), or the anchor advances forward on its schedule, never backdated | local-first, SQLite-backed, no server to stand up in a scratch repo, optional sync to a Hugging Face Space; adopted by alphaXiv OpenResearch on 2026-10-23 `[M, @askalphaxiv post 2026-10-23; alphaXiv/OpenResearch issue 571; huggingface.co/blog/trackio]` |

**Amended 2026-11-27.** The source review tested each pick against the tree; R10's variable is
also corrected there to `TORCH_ALLOW_TF32_CUBLAS_OVERRIDE`, which the gate admits unset or `0`.

| # | status after the review | amended recommendation |
| --- | --- | --- |
| D1 | holds, amended | the loader also refuses `inf`, `nan` and datetimes, which `tomllib` admits; the digest uses one named kernel canonical-JSON scheme; `platform.toml` carries the `runpodctl` binary digest beside its version |
| D2 | wrong as written | membership is a promise, not a selection, and the 54 members span five target members. Each member keeps its list in code as a typed manifest; the composition root composes one frozen kernel value and hands it to the readers; the pinned value is a regime-free manifest digest. No spec carries a module list |
| D3 | ruled 2026-11-27: R18 | reset under new family names; a generated catalog and a define-once lint are the single home, not enumeration modules |
| D5 | reshaped | the typed `CheckpointPayload` port holds. "Readers admit v2" is struck: the loader refuses any other reader identity, and R18 removes read-old adapters everywhere. The proof is restated as decoded-payload equality with reader, measurement and wall fields excluded. Five custodies collapse, not three |
| D6 | holds, deferred | Trackio lands after the courier fix and after the tracker's read-side consumers are re-homed, so the adapter is write-only; its conformance suite is the existing hand-enumerated `MetricSink` contract file, converted |

---

## The seam: selection in specs, promises in code

A spec carries what the operator **selects**: tool and image pins, registry and bucket topology,
which series are active, which run classes they admit on which surface and stage, which module
implements each port, which modules form a reader identity. Code keeps what the package
**promises**: wire-record shapes and their version strings, numerical invariants, the lifecycle
state machine, strict-codec refusals.

Every spec is strict-loaded (duplicate keys and non-finite values refused, unknown keys refused,
exact key sets per table), frozen into a slotted value, and its canonical digest enters run
identity. Editing a pin therefore restates the epoch; it never drifts silently. This is the
Epoch axiom applied to configuration, and it is what makes "configurable" and "sealed"
compatible.

**The digest, defined (amended 2026-11-01).** TOML has no canonical serialization, so the
digest is SHA-256 over the canonical JSON of the parsed, frozen value: sorted keys, typed
scalars, no floats where an integer or string is declared. File bytes are not the identity.
Every spec carries `spec_version = N`; the loader enumerates the versions it admits in code and
refuses others by name, which keeps the additive-extension question answerable the day the
platform is lifted.

**Environment names, classified once (amended 2026-11-01).** The five names read today
`[M, grep at 07129a58]` go three ways. Selection moves into a spec and is digested:
`MLFLOW_EXPERIMENT_NAME` to `platform.toml [observability]`, `ENTROPIC_SUBSTRATE_DEVICE` to the
run profile. Runtime identity injected by the provider (`RUNPOD_POD_ID`) is recorded, never
configured. Numerics promises (`TORCH_ALLOW_TF32`, `NVIDIA_TF32_OVERRIDE`) are refused by a code
gate when set (R10). Secrets stay out of band. Nothing layers silently over a spec: the CLI
prints the effective configuration with its digest at startup.

```toml
# platform.toml (one per deployment regime; digest enters every run identity)
spec_version = 1
[image]
reference = "ghcr.io/<org>/entropic-substrate-lm"
digest = "sha256:<64 hex>"          # today docs/deploy-h100.md:12
[tools]
runpodctl = "3.0.1-551d6a4"          # today two disagreeing code literals
pysbd = "0.3.4"
[topology]
dvc_remote = "r2-entropic-substrate-lm"   # today .dvc/config (stays there; this names it)
object_store_prefix = "s3://entropic-substrate-lm"
[observability]
experiment = "entropic-substrate-lm"  # today the MLFLOW_EXPERIMENT_NAME environment read
# no [numerics] table: the FP32 islands are a code promise (R10, 2026-11-01)
```

```toml
# packages/entropic-series-h/series.toml
spec_version = 1
platform_api = 1                     # checked against the version ports.py exports (R2)
id = "h"                             # must be a member of entropic_cli.SeriesId (R2)
status = "active"                    # active | retained | retired  (ruling R3)
[entrypoints]
worker = "entropic_series_h.worker"                        # today scripts/entrypoints.env
[plugin]
module = "entropic_series_h.plugin"                        # allowlisted by the registry
[telemetry]
lane_tag_prefix = "h-"               # today the MLflow schema tag partition in capture
[[admission]]                        # today ladder/run/admission.py (H only)
run_class = "probe"
surface = "pod"
stages = ["warmup", "prediction"]
[reader_identity]                    # D2: today the 52-string tuple in ladder/run/checkpoint.py
checkpoint = ["entropic_series_h.carrier", "entropic_series_h.law", "..."]
source = ["..."]
```

---

## Target topology (end state): a uv workspace

```text
pyproject.toml                 workspace root: [tool.uv.workspace] members, one lockfile
platform.toml                  pins and topology (ruling C1)
packages/
  entropic-kernel/             values, strict codecs, lifecycle FSM, spec loader and digest
                               depends on: stdlib, pyyaml (torch-light; checkpoint format guard only)
  entropic-core/               byte_substrate (today core/substrate + geometry), corpus, latent,
                               observation, sentence, probe; depends on: kernel, torch
  entropic-platform/           the reusable infrastructure; depends on: kernel, core
    engine/                    ONE training pipeline: phase schedule, checked optimizer step,
                               atomic checkpoint + seal chain + journal, evaluation admission,
                               resource meter (today three trainers)
    pod/                       ONE pod machinery: launch spec, provider port, watchdog, worker
                               command, mailbox and object transport (today two machineries)
    observability/             MetricSink, Tracker, ArtifactStore, RunRegistry ports (ruling C2);
                               adapters jsonl (authoritative), mlflow, trackio, wandb-compatible
                               (today ladder/capture/adapters + reader/sinks.py)
    capture/ analyze/ review/ file/ gate/   series-neutral evidence protocol (ruling R1)
    ports.py                   the Protocols below
    providers/                 infra adapters: runpod, r2/s3, docker, local (one each)
  entropic-series-e/           scientific adapters for E + configs + tests; depends on: platform
  entropic-series-d/           D1 family, D2-D5 rung specs, factorial, filing roles; depends on: platform
  entropic-series-h/           sentence carrier, law, probes, K-checks, h_preservation; depends on: platform
  entropic-cli/                composition: registry, entry points, wiring; depends on: everything
tests are per member (packages/<m>/tests), not one tree
every member carries CLAUDE.md (bearing, boundaries, local rulings; ruling R7)
```

Dependencies bind twice: each member's `pyproject.toml` declares what it may import, and the
import-linter contracts restate it at module level (`kernel < core < platform < series < cli`,
`series.*` mutually independent, `platform` forbidden from importing any series), because Python
does not refuse an undeclared import at runtime the way Cargo does. Per-member `pyright` and
per-member tests give each crate its own gate. `historical/` and `scripts/entrypoints.env`
retire in the last phase.

SUPERSEDED 2026-11-27 in four places; "Topology, restated" under rung seven governs. The
platform depends on the kernel only and never imports core (R13). The kernel is standard library
only. One `ports.py` becomes a ports file per cell behind one series-facing module. The layer
order is `kernel < platform < series < cli` with core beside the platform, imported by the
series and never by the platform.

### Placement under R4: what is an engine, a port, an adapter

| owner | what it is | what collapses into it at `b9c570e0` `[M, module index]` |
| --- | --- | --- |
| platform engines (one each) | training pipeline; pod machinery; capture and readers | E `train.py`, D1 `d1_segment_engine.py` + `d1_fresh_trainer.py`, H `runner.py` + `execution.py`; D1 `campaign/` + `transport/`, H `h_probe_*` + `worker_*` |
| platform scientific ports | `ModelFactory` (spec to module plus parameter attestation); `Objective` (forward, loss, step metrics, evaluation; called once per step, never per op, so the hot loop keeps its static shape); `Schedule` (learning-rate and phase schedule); `Source` (next batch for a step with its order digest; `Curriculum` is the supervised family and `Environment` the RL family behind `EnvironmentAdapter`, R9); `TelemetrySchema` (run_start and run_end shapes, lane tag, admissibility); `AnalysisStrategy` (admit, aggregate, report, check suite); `FilingRoles`; `Admission` (run classes by surface by stage) | `ladder/run/construction`, `core/substrate.build_model`; the three trainers' step and eval bodies; the warmup/cosine schedule in `d1_training_step` and the H `RunSchedule`; `SequenceSampler` and the H sentence batch sampler, plus the refusing RL placeholder under R9; the capture lane partition; `d1_factorial`, `h_aggregate`, `series.py`; the D1 13-role bundle and `ladder_filing`; `ladder/run/admission.py` and the D1 confirmatory matrix in `ladder/register/d1_confirmatory_matrix.py` (corrected 2026-11-01: the port has two implementations, not "H only") |
| platform observability ports (ruling C2) | `MetricSink` (the step-row door), `Tracker` (mirror of params, tags, metrics, artifacts to a dashboard), `ArtifactStore` (checkpoints and bundles by content hash), `RunRegistry` (run identity, status, lineage) | `ladder/capture/adapters/{jsonl,mlflow,mlflow_strict,composite}.py`, `reader/sinks.py` descriptor seam, the DVC custody in `capture/custody`, the MLflow run search in `h_wave_monitor` |
| platform infra ports | `Provider` (create, observe, delete), `ObjectStore`, `Isolation` (docker runner) | `d1_runpod_adapter`, `h_runpod_transport`, the S3 adapter, `DockerD1ExternalAnalysisAdapterV2` |
| series adapters | implementations of the scientific ports only | E byte substrate and nats-per-byte eval; D1 four-arm family and factorial; H sentence carrier, law, K1 to K7 |
| provider adapters | implementations of the infra ports | runpod (one, not two runpodctl pins), r2/s3, docker, local |
| tracker adapters | implementations of the observability ports | jsonl (authoritative, always on), mlflow (today), trackio (D6), wandb-compatible |

### Observability: line of sight into the platform

The evidence doctrine in `docs/architecture.md` "Evidence plane" does not change: JSONL plus DVC
capture is authoritative, the admissible readers are the only read side, and a tracker is a
best-effort operational mirror that never feeds a verdict. What changes is that the mirror is a
port. Today the mirror is one vendor wired in three places (the MLflow adapter, the strict D1
chain that only tests construct, and the REST wave monitor) `[M, lane ladder-capture; lane
composition]`. In the end state:

- `MetricSink` stays the step-row door every engine writes through; `CompositeSink` fans out to
  the authoritative JSONL adapter plus zero or more tracker adapters.
- `Tracker` carries params, tags, scalar metrics and artifact references to a dashboard. The
  MLflow adapter implements it today; Trackio is the second adapter (D6) because its
  `wandb`-shaped API is also the W&B surface, it needs no server in a scratch repository, and it
  can publish a dashboard to a Hugging Face Space when a run should be shared.
- `ArtifactStore` and `RunRegistry` name what the DVC custody and the run descriptor seam
  already do, so a lifted platform can bind them to a local directory, R2, or a tracker's own
  artifact store without touching the engine.
- The lane partition on the MLflow `schema` tag becomes a `TelemetrySchema` concern, so a
  tracker that has no tags (file-only TensorBoard, for instance) still partitions correctly.
- Amended 2026-11-01: a tracker outcome is a value. The composite sink records
  `mirrors = [{tracker, status, last_step}]` in the authoritative run record, so a mirror that
  fell behind is a recorded gap rather than silence (the Artifact axiom). `RunRegistry` is a
  projection over the capture ledger, never a second source of truth. Tracker SDKs are extras
  of the platform member, and the jsonl adapter is never optional.

Comparison for orientation, not a dependency: Thinking Machines' Tinker exposes a managed
fine-tuning service as a few primitives (forward-backward, optimizer step, sample, save state)
with LoRA adapters on top. The platform engine's port set is the open, self-hosted analogue of
that primitive set plus the evidence and custody machinery this repo already has; it is not a
training framework and does not compete with PyTorch or Ray.

Typestate survives unchanged: the lifecycle FSM stays in kernel, factory attestation stays the
only way to mint filing-eligible values, and adapters are passed into platform factories rather
than discovered. The registry's own typestate is `SeriesSpec` (parsed, digest known) to
`AdmittedSeries` (status and admission rows checked against `platform.toml`) to `BoundSeries`
(plugin module imported from the allowlist and type-checked against `ports.py`). Amended
2026-11-01, the Python form named: the three are frozen, slotted, `init=False` classes under
`entropic_cli.registry`, minted only by the registry's own factories, the form this tree already
uses in 14 places `[M, grep at 07129a58]`; each transition is a method that returns the next
class; the runtime guard stays because Python cannot make the static guarantee. The compile-fail
lane is a `tests/typing/` fixture tree run by basedpyright with
`reportUnnecessaryTypeIgnoreComment` on, so an expected-error comment goes red when the guard
weakens; the kernel lifecycle FSM becomes a total transition function with `assert_never`.

### What stands in the way of the copy test today

- The 52-member checkpoint reader identity spans kernel, core and ladder `[M, lane
  core-hseries-engine: 22 members in core/sentence alone]`, so no single member owns the hash.
  D2 resolves this: each member's spec lists its own reader members and the composed identity
  is the concatenation in registry order.
- `kernel/runtime/config.py` value types (`ModelConfig`, `DataConfig`) are consumed by
  `core/latent/state.py`, `ladder/run/construction` and `ladder/capture/custody/build.py`
  `[M, lane kernel, corrected claim]`, so the E-era config is a shared contract, not E-owned.
  The value types stay in kernel; the `EXPERIMENTS` registry and `E15_PREREGISTRATIONS` move
  to `entropic-series-e`.
- Two cross-lane private imports under pyright suppressions (`ladder/run/campaign/
  d1_operator_evidence.py` into a capture private; `ladder/file/ladder_filing.py` into
  `ladder_campaign._TOKEN`) `[M, lanes ladder-run-campaign, ladder-review-file]` are exactly
  the edges a member boundary refuses; each becomes a public port or disappears.
- `tests/` is one directory of 456 files `[M, find]`; splitting it per member is part of each
  move, not a sweep at the end.

RETRACTED 2026-11-27, three of the four bullets. The tuple is 54 members and includes four
composition modules, and D2 no longer resolves it (see the amended D2). `ModelConfig` is the
argument of E's block factory and not a neutral kernel type, so it moves out of the kernel beside
`build_block` `[R]`. The tests were re-laid out into tier folders on 2026-11-22 and number 484
files `[M, find at 5f6b6dd9]`.

### Four teeth that make it bind (three until 2026-11-01)

1. `tests/identity/test_identity_epoch.py` (or its per-member successor) pins the canonical digest of
   `platform.toml` and of every `series.toml` beside the module-set digests it pins today, so a
   pin edit is a deliberate re-pin commit. Amended 2026-11-01: a `hypothesis` round trip proves
   the digest is stable under key reordering and whitespace and changes on any value edit.
2. `.importlinter` gains the `platform` never imports `series` contract and a mutual
   independence contract across `series.*`; both proven by mutation before they ship. Amended
   2026-11-01: the mutation includes the string-import form, because this repo measured that the
   layers contract stays green on `importlib.import_module` shims (the `.importlinter` header);
   a prek ast-grep rule therefore refuses `importlib.import_module` and `__import__` outside
   `entropic_cli`, itself proven by mutation; and a forbidden contract keeps series out of
   platform submodules, so a series may import `entropic_platform` and `entropic_platform.ports`
   only, the Python approximation of `pub(crate)`.
3. A prek hook strict-loads every spec at commit; a spec that fails to load blocks the commit
   and never degrades to a default. Note added 2026-11-01: this and the ast-grep rule edit
   `.pre-commit-config.yaml`, which is an operator ask under the non-negotiable rule; P1 lists
   both as decisions, not lane actions.
4. Added 2026-11-01: a test fails if any `entropic-series-*` member contains a `ports` module or
   a Protocol class whose name ends in `Port`; only the platform owns ports.

**Amended 2026-11-27.** Tooth 1 moves to a workspace identity tier that the commit stage runs on
any member path, and pins regime-free manifests. Tooth 2 is red on day one until identity
composition leaves the run layer (M2); its ast-grep rule must match the call node, because both
sites use `from importlib import import_module` `[M, ladder/run/checkpoint.py:6]`. Tooth 4 gains
the plugin-internal disposition for a strategy Protocol that one series owns and no other member
imports (row D24), and the core role Protocols of R13 are its second named exception. The
file-ceiling baseline is 1256 lines, not 1007 `[M, wc -l]`. Four teeth are added:

5. A collected-test floor across every tests root: a test moved out of the stage table's reach
   turns a gate red.
6. An export-origin probe: the post-commit export refuses a module whose file is outside it.
7. A residue ratchet: the count of modules not yet in a member only falls.
8. A forwarder count of zero at every horizon tip.

---

## Phases

SUPERSEDED 2026-11-27: the horizons M0 to M12 under rung seven replace this table, its waves and
its proof list. The text below is kept as the record of the 2026-10-30 ordering and of the
2026-11-01 amendments, several of which the horizons carry forward by reference.

Sizes are file counts from the survey's series attribution `[M, survey.json series tables]`
unless marked `[E]`. The order is forced by three facts: the member layout must exist before any
file moves, so each file moves once, straight into its final member; forwarders at old import
paths ride for exactly one wave (the w2 ruling of 2026-09-23); and each series move that touches
reader-identity members ends in one deliberate re-pin commit the conductor owns.

| phase | content | size | rail |
| --- | --- | --- | --- |
| P0 | `CLAUDE.md` north star and horizon section; Linear project; sprint manifest ratified; the debt plan's phases 0 to 2 landed (three correctness fixes, digest seam, codec seam) | docs plus about 30 modules `[E]` | gate before any lane |
| P1 | workspace skeleton: root `pyproject.toml` with the members, each member an empty distribution with its own `pyproject.toml`, `tests/` and `CLAUDE.md` (R7), one lockfile proven by `uv sync`; the nested `CLAUDE.md` sentinel measurement; `kernel/spec` loader and digest; `platform.toml` with the three tool pins, the image digest, registry and topology names; reconcile the two runpodctl pins | about 10 modules plus 8 manifests plus 7 member rule files `[E]` | proves digest-in-identity, the member gate and nested rule loading end to end before anything moves |
| P2 | `platform/pod` carved from the D1-named shared kernel: operator values, command runner, mailbox contracts, object transport, S3 adapter, DVC remote reader; forwarders at old paths | 6 modules, 40+ importers `[M, lane ladder-run-campaign inbound]` | pure rename plus import rewrite |
| P3a | `platform/ports.py` and the registry; `series.toml` for e, d, h in place; bind the three existing trainers and analyses behind the scientific ports without moving them; `platform/observability` ports with the jsonl and mlflow adapters moved behind `MetricSink` and `Tracker`, and the Trackio adapter added (D6) with the same conformance test the MLflow adapter passes | 3 trainers, 3 analyses, construction; 4 sink adapters `[M, lane ladder-capture]` | arch-gated; typestate must survive review; the tracker conformance test is the proof that line of sight is a port |
| P3b | ONE training engine: unify the three pipelines under D5 (sealed chain with a per-series payload slot); series keep only `ModelFactory` and `Objective` | 3 trainers, 3 checkpoint custodies, the journal and seal modules `[M, lanes ladder-run-core, ladder-run-training]` | the phase with scientific risk: identity-bearing custody; its own design gate; bitwise-equal tiny-fixture proof per series before P4 |
| P3c | ONE pod machinery: the H shape (hash-bound request, watchdog, once-only allocation) absorbs the D1 campaign controller's attempt flow and billing closure behind the `Provider` and `ObjectStore` ports | D1 `campaign/` + `closure/` + `transport/` (about 45 files), H `h_probe_*` + `worker_*` (about 20) | arch-gated; the D1 sequential queue and checkpoint CAS become engine features, not D1 features |
| P4 | `entropic-series-e` | 45 files | no reader-identity members; may run beside P2 |
| P5 | `entropic-series-d` and the protocol split under R1: register, review, file, gate go to platform; D1 roles, family, rungs, factorial stay with D | about 190 files | two D1 capture manifests embed hashed module strings `[M, lane ladder-capture debt]`: one re-pin commit |
| P6 | `entropic-series-h` | 65 files, 22 in the checkpoint reader tuple `[M, lane core-hseries-engine]` | one reader re-pin commit; last for that reason |
| P7 | import-linter contracts, delete forwarders, retire `historical/` and `entrypoints.env`, per-member bare-directory gate, shrink the root `CLAUDE.md` to the repo bearing, member map and cross-member rules (R7), docs sweep of the stale measured-claim paths | contracts, two rule files, comments | starts red unless P2 to P6 are clean |

Waves: P1 then P2 serial (P2 needs the member layout and the spec loader); P3a, P3b, P3c serial
and arch-gated, in that order; P4 may run beside P2 or P3a (file-disjoint); P5 and P6 serial,
each ending in the conductor's re-pin; P7 serial. The 456 test files are the hidden cost: every
move rewrites test imports and relocates the test, which is why the forwarders exist.

**Vehicles, hub owners and the open-door rule (amended 2026-11-01).** Vehicles follow the
measured bands in `pick-vehicle-by-size`: P1, P3a, P3b and P3c are one cascade-arch lane each
(a door or a design judgment); P2 and P4 are mechanical and run as one lane or hand-authored
under the measured band; P5 and P6 are one lane each plus the conductor's re-pin; P7 is one
lane. Every hub file has one owning stack per wave: P1 owns `pyproject.toml`, `uv.lock`,
`.importlinter`, `platform.toml`, `tests/identity/test_identity_epoch.py` and the
`.pre-commit-config.yaml` ask, and declares all seven members up front so the root manifest and
the lockfile are touched once; later phases add to their own member only. P1 also updates the
worktree-create hook to `uv sync --all-packages`, because a fresh worktree with one package root
installed fails the member gates with errors that look like base defects. P1, P3b, P5 and P6
each move a door (configuration, checkpoint custody, reader identity twice) and bind
`pull-forward-at-open-door`: every producer and consumer of the door is truthful at the lane's
tip, with no stub reader and no placeholder status.

### What each phase must prove

- P1: a changed pin in `platform.toml` turns the identity test red; a malformed spec blocks a
  commit through the prek hook; the runpodctl version used by the H launch and the D1 adapter is
  one value; `uv sync` resolves the workspace and each empty member's gate runs from a bare
  directory; a sentinel token placed only in `packages/entropic-platform/CLAUDE.md` is answered
  PRESENT by a fresh `claude --print` asked from the repo root while a platform file is being
  read, with a control question answered from the root file (the 2026-08-14 method); an ABSENT
  result routes R7's local rulings through `.claude/rules/` with `paths:` frontmatter instead.
  Added 2026-11-01: each empty member's gate runs `deptry` and basedpyright over its
  `tests/typing/` fixtures; the file-ceiling lint is set to the tightest threshold the tree fits
  (largest file today 1007 lines `[M]`) and only ratchets down; `uv sync --all-packages` from a
  fresh worktree installs every member root.
- P2: the H worker and the D1 operator both import the platform modules; the old paths forward;
  `just check` green at the tip.
- P3a: each of the three trainers runs its existing tiny smoke through the scientific ports with
  no behaviour change (bitwise-equal checkpoint payload on the tiny fixture); the registry
  refuses a plugin module outside the allowlist and a plugin missing a port.
- P3b: one engine runs the E, D1 and H tiny fixtures; each produces the same telemetry records
  as the retired trainer (compared through the admissible reader, never by eye); the re-pin
  commit carries the measured before and after reader digests; resume from a sealed chain works
  for all three payload slots. Added 2026-11-01: the engine's run loop is one function readable
  top to bottom with no policy branching of its own, every series difference entering through a
  port call at a named point (thin means linear and total, not scattered); the engine member
  passes the file ceiling.
- P3c: a D1 tiny campaign and an H tiny probe both launch through the one machinery against the
  local provider adapter; the watchdog tears down a pod whose controller dies (the measured
  idle-burn failure of 2026-08-21 must be the test).
- P4 to P6: the per-series tiny tracer or smoke runs after the move produce the same telemetry
  records as before; the re-pin commit carries the measured before and after digests; the
  member's own gate is green from a bare directory.
- P7: both new import-linter contracts go red under a one-line mutation and green on revert,
  recorded in the PR body; every member passes the copy test (clone the member directory alone
  with its `pyproject.toml`, `CLAUDE.md`, spec and tests, `uv sync`, run its gate, and ask the
  sentinel question from inside it with no root file present).

---

## Rung seven (2026-11-27): source review, rulings and horizons

Where this section and an earlier one disagree, this section governs, and the earlier text
carries a dated marker at the point of conflict. Its evidence is the source review
`docs/reviews/2026-11-27-platform-refactor-source-review.md`, which read every file under `src`
and `tests` at `5f6b6dd9` and had every finding re-checked by an adversarial pass. Labels here:
`[M, <source>]` measured by the conductor; `[R]` relayed from that review after its verifier
confirmed or corrected it, not re-read by the conductor; `[E]` estimated. Nothing in this
section authorizes a lane, a pod, a tag or a push.

### Context restated at `5f6b6dd9`

| quantity | value | evidence |
| --- | --- | --- |
| commits on main since this plan's SHA | 157 | `[M, git rev-list --count b9c570e0..5f6b6dd9]` |
| files and lines under `src/entropic_substrate` | 401 files, 103,140 lines | `[M, ast facts 2026-11-27]` |
| Python files and lines under `tests` | 484 files, 129,971 lines, in tier folders: unit 400, repo 35, integration 7, architecture 6, e2e 6, live 6, fault 2, support 19 | `[M, find and ast facts 2026-11-27]` |
| Protocol classes under `src` | 97 | `[M, ast facts 2026-11-27]` |
| checkpoint reader identity members | 54: composition 4, core 22, kernel 2, ladder 26 | `[M, ast parse of _READER_MODULES]` |
| how the two reader identities are built | by string import of each member, hashing `name:digest`; the only four `import_module` lines under `src` | `[M, ladder/run/checkpoint.py:6, :139; ladder/capture/capture.py:4, :44]` |
| largest source file | 1256 lines, `ladder/run/object_worker.py` | `[M, wc -l]` |
| model-training loops and checkpoint custodies | five each, plus two probe-fit loops | `[R]` |
| subpackage two-cycles inside `ladder` | five; the fifth is register and run through `ladder/register/rungs/h1_pilot.py` | `[R]` |
| wire schema version literals | 348, of which 130 sit in 34 reader members | `[R]` |
| planned ports that have no Protocol in `src` today | 7 of 15 | `[R]` |
| test-to-test import edges | 387 onto 94 providers | `[M, tests/architecture/test_test_import_budget.py:31]` |

### What the review changes

| the plan assumed | the tree shows | consequence |
| --- | --- | --- |
| one reader re-pin, at P6 | the identity hashes 54 files by dotted name and bytes, and 49 of them reference `entropic_substrate.*` `[R]` | every horizon that touches a member re-pins; the identity door moves to the front (M2) |
| tooth 2 can ship at P7 | the run layer string-imports composition to build its own identity `[M]` | tooth 2 is red on day one until identity composition moves to the composition root |
| D2: member lists are selection and belong in `series.toml` | the 54 members span five target members and membership decides what evidence is admissible `[R]` | member lists are a promise and stay in code as typed manifests; the root composes them |
| D5: readers admit the old checkpoint beside the new | the H checkpoint embeds the reader identity and the loader refuses any other `[M]` | replay at the epoch commit is the only window; R18 makes that the rule everywhere |
| P2 is a pure rename of six modules | nine modules, a provenance edge, and six reader members change bytes `[R]` | P2 becomes part of the planes horizon (M5) with a re-pin |
| three trainers, two pod machineries | five loops and five custodies; neither pod machinery absorbs the other, each has a guard the other lacks `[R]` | the engine horizon is two cells, custody and step engine; the pod horizon merges guards instead of picking a winner |
| C2: every tracker is a mirror | on E and H the tracker is the courier that carries the authoritative JSONL off the pod `[R]` | fix the courier first; only then is the mirror claim true and a second tracker safe |
| tests are one directory to split per move | tests are tiered, mirror `src` by directory, and the stage driver knows `tests/<tier>` literals only `[M]` | a moved test can fall out of every stage with all guards green; rails land before any move (M1) |

### Rulings (2026-11-27)

| # | ruling | consequence |
| --- | --- | --- |
| R12 | **The refactor runs now, before H1 resumes** (replaces T1). In-flight H1 work is shelved with a state note and re-implemented on the new platform. **Freeze:** while any reader-identity member is in motion, no H1 registration is sealed, no H capture is admitted, no image is re-pinned and no H pod is created. | `docs/h1/shelved-state-2026-11-27.md` is the state note. The calendar coupling to H1 is gone; the invariant that no evidence is sealed under a moving identity stays, as a predicate a repo-tier test enforces (M0). H1 resumes from the closing tip with its briefs re-anchored. |
| R13 | **Core is the series-neutral science kit.** A module belongs in core only if all three hold: a new initiative could use it unchanged; it knows nothing of runs, checkpoints, batch custody, files or pods; its correctness is a mathematical statement checkable against an oracle. Failing the first sends it to its series. Failing the second sends it to the platform behind a port. | The platform never imports core. Core shrinks: `core/sentence` is H science, most of `core/latent` is D science, `core/substrate` is E science apart from the shared block, and the sampler and recovery records are harness pieces that land in the platform. Core may own role Protocols as structural contracts with no registry and no factory, the one named exception to "only platform members own ports". |
| R14 | **Hybrid import naming.** The liftable set is imported as `entropic_kernel` and `entropic_platform`. Core, the three series and the cli stay under `entropic_substrate`. The library's real name belongs to the later extraction initiative, and the lift recipe carries the scripted rename. | A file landing in kernel or platform renames once, as it lands. A file landing elsewhere keeps the `entropic_substrate` root, which becomes a namespace shared by five members; the tooling proof for that is an M3 obligation and row D26. The contract "the two liftable roots never import `entropic_substrate`" is the lift boundary. |
| R15 | **Sprint shape.** One long-lived refactor trunk off main. Horizon stacks merge to the trunk; the trunk merges to main at horizon exits. All three series run through the platform ports with tiny-fixture parity. Done is every horizon below, exited. | Merges stay the operator's. Superseded 2026-11-27 by R26 for a horizon stack into the trunk only; the trunk into `main` is unchanged. Rebasing the shelved H1 refs is deferred past the refactor. |
| R16 | **Every reach item is in the sprint**, in this priority: member `CLAUDE.md` files and the lift recipe; the `Source` port and the RL seam; the foreign fine-tuning fixture; the Trackio adapter. | Each has a horizon below. Priority orders them when two compete for the same rail; none is optional. |
| R17 | **The tests refactor is part of the plan, with four teeth:** a `tests/typing/` compile-fail lane; a contract test and a fake for every port; `hypothesis` round trips for every codec and digest; member gates with `deptry`, the file ceiling and mutation-proven import contracts. | "Tests refactor" below. A unit test has no destination of its own: it goes where its mirrored source directory goes. |
| R18 | **Wire schema versions reset** (closes D3). Every wire contract gets a new family name at `-v1`. Clean break: no read-old adapter anywhere. One epoch tag on the last pre-refactor commit, plus a replay recipe, is how older evidence is read. | A reset never reuses an old family name at an old number. Sealed evidence replays at the epoch tag and never migrates. The 348 literals are not moved into enumeration modules, because that narrows the reader identity `[R]`: a generated catalog and a define-once lint give them one home, and each family is renamed in the horizon that moves its owning codec, so each literal changes once. This displaces the compat-window default for persisted artifacts, which would keep read-old for one rollback window; the ruling wins and the conflict is named here. |
| R19 | **The platform has a fine-tuning cell.** Two ports compose into `ModelFactory`: `Spine`, a library-neutral frozen module with an identity digest and a map of its adaptable layers, and `AdapterMethod`, a closed enumeration. Standard LoRA and X-LoRA are built in the sprint; mixture-of-experts LoRA is a typed placeholder that refuses by name, with a decision-complete ticket and an expiry test. A checkpoint payload is the adapter delta plus a reference to the base identity. | Spines: `autogluon/chronos-bolt-tiny` gates in CI on a path filter and weekly; a small causal language model is a second explicit path, never a fallback; `mistralai/Timestral-5M`, `amazon/chronos-2` and TimesFM 2.5 run on a monthly or quarterly cadence. No spine is switched silently on error. The operator ruled on 2026-11-27 that Timestral is included for research, to exercise the shape and not for production use, and noted that its license, listed as "other", is read before the first job downloads it. The three spines come from three libraries and Timestral is not a Transformers model `[M, Hugging Face Hub model cards 2026-11-27]`, which is why `Spine` hands the adapter a plain module and never a library type. |
| R20 | **Hardware gates.** CPU in FP32 always gates, bitwise. Metal gates when the machine is macOS. CUDA gates when CUDA is detected. | A regime that is absent is printed as not run. It is never a silent skip and never counted as a pass. |
| R21 | **Fine-tuning rubric.** Baseline for every method: the base digest is unchanged, only adapter parameters train, the checkpoint is a delta, a CPU re-run and a resume are bitwise equal, telemetry is read through the admissible reader, and one contract suite runs over every method. On top: a learning check with a pre-registered margin; merge equivalence within a stated tolerance; a swap by spec alone that changes the identity digest; cross-backend tolerance against the CPU reference with regime rows. | This is the D7 oracle's foreign fixture, made specific. |
| R22 | **X-LoRA on Chronos is a bounded research component.** Research agents iterate in Blocks.team agent sessions, in a fork or scratch repository and never in this one. It ends when the one-engine horizon reaches its exit gate, or earlier on the kill rule: if it needs a whole scratch repository instead of a fork with modifications, it is dropped for time series and returned to later as research. | It never extends a horizon. Setup, aligned 2026-11-27: the Blocks key lives in Doppler, the fork is connected to the Blocks workspace, and one throwaway session measures the real machine size, because the vendor's pages disagree on it `[M, blocks.team pages 2026-11-27]`. X-LoRA in PEFT is documented for transformer-architecture models only `[M, PEFT docs 2026-11-27]`, so it is the method at risk on these spines. |
| R23 | **Mode.** Design gates and doors are live; the build between them is autonomous. Decisions are front-loaded in the register below. Every design gate and door sends a push notification. Widening inside the path of scope is preferred, unless review shows debt that would outlive the refactor. Bug-squashing is a second pass after the refactor, except CodeRabbit major findings and Codex P0 to P2 findings. Review-fix loops are budgeted: three rounds for a horizon of mechanical moves, five for a horizon that moves a door; non-blocking findings drain to the second-pass bucket in one sweep per phase. | Spend, merges, tags and live experiments return to live under any clearance. Superseded 2026-11-27 by R26 for the merge of a horizon stack into the trunk only; spend, tags, live experiments and the trunk into `main` are unchanged. The second-pass bucket is the Linear milestone "Bug squashing (second pass)" in project `P-FOR-45`, one issue per finding, each naming its horizon, its pull request and thread, and the commit it was observed at (added 2026-11-28, horizon M0). |
| R24 | **One version for the whole workspace during the refactor.** Per-member versions arrive as the last step, one appended commit at the trunk tip after the closing horizon. | Release automation keeps one lane until that commit. |
| R25 | **The freeze is full, and the refactor closes with a thread-intact check** (ruled 2026-11-27 with D14). No H pod of any kind runs until the closing identity pin. At the close, an H pod run that already has results is run again on the refactored tree, and the two are compared end to end: pipeline stages, the telemetry read through the admissible reader, the stderr readout and the logs. | One of M12's quality checks. It is a functional comparison, not a bitwise one, because R18 renames every wire family. It spends money, so it needs a fresh GO with the balance said aloud, and its pod is torn down when its own run ends. |
| R26 | **Publish READY, triage per stack, and the conductor merges a horizon stack** (ruled 2026-11-27). The operator's words, relayed to the M1 conductor in the sprint conductor session's brief and not heard first-hand: "From here on, have the agents use `just give-it-to-God` instead of `just ship-it` and `just *-full` variants. so that they can have the PR's marked ready, plus go through the /stacked-sprint-ceremony loops of /pr-stack-comment-triage per stack at the end of each milestones stack. and merge after the review-fix budgets are exhausted and remaining findings / bugs are recorded, deduped, and filed within Linear under the bug squashing milestone." | Publishing is `just give-it-to-God`. The recipe did not exist in this repository at ruling time `[M, just --dry-run give-it-to-God answered "justfile does not contain recipe", 2026-11-27]`; horizon M1 adds it as one tracked recipe that publishes pull requests READY and keeps the live gate reachable. Each horizon stack ends with the `stacked-sprint-ceremony` stage 5 loop of `pr-stack-comment-triage` under the R23 budget; whatever is left when the loop ends is deduplicated against existing issues and filed, one issue per finding, under "Bug squashing (second pass)". The conductor then merges the stack with standard merge commits (D27). **What is never among those leftovers** (added 2026-11-28 after review of pull request 458): a CodeRabbit major finding or a Codex P0 to P2 finding. R23's exception stands unchanged: those are fixed inside their horizon and are not filed. If one is still open when the budget ends, the stack does not merge and the conductor stops with DECISION-NEEDED; that stop is the sprint conductor's reading of the two rulings together, taken as the safe branch, and not the operator's words. It was met twice, both at M1 on 2026-11-28. The round 3 push drew one Codex P2 and a further case on three major threads of the import rewriter, the conductor stopped, and the operator ruled a fourth round for that horizon in preference to filing them (ruling 8 in `docs/plans/measurements/m1-rails-evidence-2026-11-28.md`). The round 4 push then drew two Codex P2 and a further case on two of those threads; the conductor stopped again and the operator ruled a fifth round that closes the class of finding instead of the cases, then merge, with this exit: a rewriter finding raised after that push is filed under `FOR-1765` without another stop unless it is a regression of the change (ruling 9 there). The two rulings extend M1's budget by two rounds and nothing else. **Conflict named:** this supersedes "Merges stay the operator's" in R15 and the word "merges" in R23's "return to live under any clearance", and it replaces `just ship-it` and `just ship-it-full` in "How the sprint runs" and in house rule 1 of the repo `CLAUDE.md`, which carries its own dated retraction from the commit that adds the recipe and keeps the live gate requirement for it. **Scope, as the sprint conductor read it; a reading, not the operator's words:** the delegation covers a horizon stack into `refactor/platform-topology` only. The trunk into `main`, tags, force-pushes and anything touching `main` still need the operator's own greenlight on that action. **The submit line** (added 2026-11-28; the operator's words of 2026-11-27, relayed by the sprint conductor and not heard first-hand): "its basically the `just ship-it` but `--publish` instead of `--stack`". The recipe submits with `gt submit --publish --no-edit --no-interactive --always`. Without `--stack` gt submits the current branch and the branches below it, so the recipe is run from the top of what is meant to be published. Everything `ship-it` wraps around its submit stays: the suite lock, the scope check, the static gate, `just post-ship`. **The live-stack arm:** what the recipe does when `scripts/ship_scope.py` says the stack touches the live stack. Slim `ship-it` refuses there and names `ship-it-full`, which this ruling retires for agents. The recipe as written runs `just check`, `just container-test` and `just logger-smoke-image` itself and then submits; that is the sprint conductor's recommendation and not a ruling. **Ruled by the operator on 2026-11-28, heard first-hand by the M1 conductor:** run the full gate, then submit. It was chosen over refusing as slim `ship-it` does and over the static gate alone; ruling 7 in `docs/plans/measurements/m1-rails-evidence-2026-11-28.md`. **Review channel, preflight question Q6, ruled (b) by the operator** (relayed by the sprint conductor): `.coderabbit.yaml` reviews pull requests whose base matches `^refactor/.*$`, trunk commit `65ab8d1a12b939d7905246e28d008fba8e4f9b88`. Observed on the M1 stack `[M, 2026-11-28]`: CodeRabbit reviewed pull requests 457 to 461 at their first publish and answered "Review limit reached" on the rest; `@codex review` stays the fallback. **Fix stack rulings, 2026-11-30** (the import rewriter's five High fixes, FOR-1783 and FOR-1786 to FOR-1789, stacked on the scope guard and the FOR-1780 watchdog clock seam): (1) heard first-hand by the M1 session and relayed to the rewriter session: asked "Should the scope guard measure a stack against the trunk it is stacked on?", the operator answered "Yes, fix the guard"; a one-off waiver for one publish was the alternative and was not chosen. `scripts/ship_scope.py` without `--base` now measures against `origin/<the trunk gt names>`, an explicit `--base` still wins, a trunk that cannot be resolved falls back to `origin/main`, the wider diff, and the guard lists itself among the live-stack files, so a change to it takes the full gate. (2) relayed from the sprint-tracking session through two sessions, not heard first-hand: asked "Bottom the fix stack with the wall-clock test fix, then the guard base change?", the operator answered "Yes, that order". (3) relayed the same way, not heard first-hand: asked "May the fix stack merge into `refactor/platform-topology` once its review loop is clean: 'Yes, merge it' or 'Ask me then'?", the operator answered "Yes, merge it". The relaying sessions read it, in their words and not the operator's, as this one stack only, with standard merge commits, never `main`, a tag or a force-push, clean in this ruling's own terms, and merged by the M1 session after its own check of the exit tip, not by the session that built the stack. (4) heard first-hand by the M1 session and relayed to the rewriter session: asked "Which FOR-1780 fix: a tests-only hang bound at 60 s, or the clock seam under `src/`?", the operator answered "Src clock seam". The grant covers `src/entropic_substrate/ladder/run/h_probe_process.py` and the tests only; the 60 s bound was not ruled and does not ship. The accepted gap, in the words of the table the operator saw: "a child hung before its body: ended by nothing", until FOR-1804 makes the child's imports torch-free. (5) heard first-hand by the M1 session and relayed to the rewriter session: asked "The rewriter fix stack (PRs 470 to 476, already published READY) has review round 1 fixed locally. Pushing it rewrites the remote branches of PRs 471 to 476, because fixes committed low in the stack restacked the branches above. May the side session force-push those six branches of its own stack through `just give-it-to-God`?", the operator answered "Yes, every round (Recommended)", the option that reads "Covers each review-round push of this one stack until it merges or stops. Only its own PR branches 471 to 476 plus 470 if a later fix lands there, only through `just give-it-to-God` after the full gate. Nothing on the trunk, main or anyone else's branch." The scope line above that reserves force-pushes for the operator was the sprint conductor's reading, not the operator's words; this ruling is the operator's own word, for this stack only. It does not cover `gt submit --force`, a bare `gt submit`, a hand-run `git push --force`, any other branch or stack, the trunk, `main` or tags. (6) heard first-hand by the M1 session on 2026-12-01 and relayed to the rewriter session: asked "The rewriter fix stack (PRs 470 to 476) has spent its three review rounds, and the round-3 push drew two Codex P2 findings, so by R26 it does not merge without your ruling. Finding A (PR 472) is older than this stack: a move that also renames a module makes `--apply` refuse one import the dry run said it would rewrite. Finding B (PR 473) is a regression this stack introduced: a destination initializer that re-exports from the old package now blocks a rewrite the trunk does correctly. Both refuse and report; neither writes wrong output. What should happen?", the operator answered "Fix B, file A (Recommended)", the option that reads "One extra round fixes the regression B inside the stack. A is filed under FOR-1765. After that push, a new finding is filed without another stop unless it is a regression of that change, then I merge. Same shape as your M1 ruling 9." A is FOR-1805. **Superseded 2026-12-01 by ruling 8, for B only:** round 4's fix for B (`b48d4245`) is reverted in round 5 and B is filed; the "file A" half of ruling 6 stands. **Conductor ruling, 2026-12-01: the M1 conductor's own, not the operator's words** (relayed to the rewriter session; the operator was told before the round 4 push and may overrule it): round 4 also fixes CodeRabbit's major finding on pull request 475, thread 4763167381. The text check's shape walk recorded a list of names by its length, so a string rewrite that turns text into `global x` over `global y` was written. The conductor's basis, in its words: the merge grant for this stack fixes CodeRabbit majors in the stack and never files them, ruling 6 chose to fix what this stack broke, and this is a wrong write by the stack's own round 3 commit, so it adds no round and no push. Measured `[M, 2026-12-01]`: CodeRabbit's case and two further cases of the same class (`x = True` matching `x = 1`, a `**` entry's place in a dict) write at `922dbebf` and at the trunk `7b578301`, which has no text check, and are refused at `7e9a8848`, before the walk became iterative in `909f344f`. The fix closes the class: every field that is not a node is recorded as `ast.dump` spells it, and `ast.dump` is the test-time oracle. The round 4 exit, restated by the conductor: a finding on that push is filed without another stop unless it is a regression of a round 4 change, decided by measurement at `922dbebf` and at the new tip; a finding of any origin that is a wrong write the trunk does not make is a stop to the conductor, not a filing. (7) heard first-hand by the M1 session on 2026-12-01 and relayed to the rewriter session: asked "Round 4 of the import-rewriter fix stack fixed both findings but its own change added a crash: a file holding a very large hex number aborts an --apply run partway, leaving some files rewritten and some not. The trunk does not crash there. Your extra round is spent. What should happen?", the operator answered "Fix it, round 5 (Recommended)", the option that reads "One more push with a one-function fix on PR 475, test first. Nothing else rides along. Same exit rule after the push: new findings are filed, a regression of that change stops again, then I merge." Measured by the M1 session before it asked `[M, 2026-12-01, Python 3.12.15]`: `7b578301` and `922dbebf` exit 0 with no file stale; `8fb8e8cb` exits 1 on the 4300-digit `ValueError` with the first file rewritten and the rest stale. (8) heard first-hand by the M1 session on 2026-12-01 and relayed to the rewriter session: asked "Round 4's fix for finding B on PR 473 also regressed: with two source files mapped to one destination, the import rewriter writes a wrong import again, the same wrong write the trunk makes and round 3 had refused. Your round-5 ruling said nothing else rides along. What should round 5 carry besides the crash fix?", the operator answered "Undo the B fix (Recommended)", the option that reads "Revert round 4's change for B. The tool refuses that case again with a needs-a-human note, as after round 3. B is filed under FOR-1765 beside FOR-1806, which is the same kind of over-refusal. Round 5 then adds no new logic beyond the crash fix." The option not chosen read "Keep the B fix and make the tool refuse any mapping that sends two source files to one destination." Ruling 8 supersedes the "Fix B" half of ruling 6 for B only. The merge and what followed `[M, 2026-12-02]`: the operator dismissed the change requests on 475 and 476; the M1 session's first merge command, a compound that entered the rewriter session's worktree, was denied by the permission classifier and nothing ran; the operator then typed "you're cleared to gt merge", heard first-hand, and one `gt merge --cwd` from the stack tip matched the worktree's own permission rule. Seven two-parent merge commits, 470 to 476, ended at trunk `bc948588f383abeea61216b7860553dbf7f9eb03` on 2026-12-02T15:18:35Z, tree `2bcdc073eb8780772a223ab1806b968570d3c062`, equal to the exit tip `35aa3de3623b5b4a54fda4b984a70243513afa63` with 0 files differing; trunk CI at that commit passed at 15:31:53Z. A Codex P2 was posted on pull request 474 at 15:14:17Z, 44 seconds after that pull request merged, and reproduces as a regression of FOR-1787's first commit (`4370f89e` on the stack, `e7fe9cda` in the trunk): with `src/pkg.py` mapped to `src/pkg/new.py`, `from pkg import new` is rewritten to `from pkg.new import new` at `7b578301` and left unchanged with exit 0 and no report from `4370f89e` to `35aa3de3`, while the control moved to `src/other/new.py` is rewritten at every commit `[M, 2026-12-02, Python 3.12.15]`. Filed as FOR-1814; its text face, measured while fixing it, is FOR-1815. (9) heard first-hand by the M1 session on 2026-12-02: asked "Fix the late regression FOR-1814 now, before any horizon applies the rewriter?", the operator answered "Fix it now". The M1 session had recommended one small pull request that fails closed with exit 3, and builds it on a branch off the trunk tip. (10) heard first-hand by the M1 session on 2026-12-02, typed while that fix was being committed: "you're cleared to merge pending a +3 review-fix budget for majors\|P0's from CR\|Codex. Don't want to get caught in a loop, but do want to be meticulous here since the whole refactor rides on getting these right, no?" It covers the FOR-1814 fix pull request only. Asked back and not answered when this was written: whether a Codex P1 or P2 that is a silent wrong write also counts as must-fix within that budget. (11) answers it, heard first-hand by the M1 session on 2026-12-02 after `8ce17de2` recorded the question as open: asked "Should a Codex P1 or P2 that is a silent wrong write also count as must-fix in the +3 budget?", the operator answered "yes, count those. Good call." A P1 or P2 that only over-refuses, exit 3 where exit 0 would have been right, is filed. The fix for FOR-1814 is pull request 477: `from X import leaf` is reported and left when `X` was a plain module and `X.leaf` is one of the mapping's destinations, decided from the path pairs with no file read. (12) relayed to the FOR-1815 fix session in its brief by the sprint-tracking session, not heard first-hand: asked on 2026-12-02 "FOR-1815: fix it as a report before the gate opens, or open now with a hand-check rule?", the operator answered "Fix first, but not necessarily needs a human per msg. Could we exit 2 or feed the error back to you? or wait why is it either or? got it, I think I understand the behavior, more so not understanding why it couldn't handle both? or is it a time thing?"; then, asked "Start a FOR-1815 fix session that uses the base revision as the clock?", the operator answered "Yes, start it". The sprint-tracking session's reading, in its words and not the operator's: no horizon runs the tool with `--apply` until FOR-1815 is fixed and merged into the trunk, and the tool resolves both sides of the move itself where it can, with a report only where it cannot. (13) heard first-hand by the FOR-1815 fix session on 2026-12-02, typed while it was reading the code: "you're cleared for a force-push and the merge once done, pending major and P0,1,2 findings+fixes. If blocked, send a macos notification >> a push notification if you can." That session reads it, in its words and not the operator's, as: review-round pushes of its own one-branch stack through `just give-it-to-God`, and one `gt merge` of that stack into `refactor/platform-topology` once CodeRabbit majors and Codex P0 to P2 findings are fixed; never `main`, a tag or anyone else's branch. The fix for FOR-1815 judges such a name by the tree the move started from, a whole file at a time: in a string, a comment or any other file, a moved name in front of one of the mapping's destinations is rewritten when the swept file is that tree's copy of it, left when the file is that copy as the sweep writes it, and reported as `needs a human` in any other file. What differs from the shape the question named, each the fix session's own decision unless marked: (a) the tree is the parent of the one commit that introduced the destination, found from the destination's full history, and not `BASE` as typed, because a file committed between `BASE` and the move is not as `BASE` holds it and was still written before the move `[M, 2026-12-02]`, which also gives `--mapping-json` its tree with no new option; (b) the git reading is a new file, `scripts/path_ref_clock.py`, and `scripts/path_ref_checks.py` gains one public function that reads an initializer from bytes; (c) a reported name leaves the rest of its file to be rewritten; (d) the shape's other half, "a line added or changed since is left as it is and not reported", is not built, and the first half is built per file and not per line; ruled by the operator in (14) below. Three cuts were each given to an independent reviewer on a frozen snapshot before anything was published, and each review's findings were re-run by the fix session `[M, 2026-12-02]`. The first cut left a line in silence when a commit on top of the move held it: a line written before the move on another branch and rebased onto it was left stale with exit 0, the same for a squash and for a file renamed after the move. Commit order is not writing order, so a repository can show that a file was there before a move and cannot show that a line was written after one. Both cuts judged lines one at a time, and that produced wrong writes however lines were told apart: a second sweep rewrote the first sweep's output where it equalled another old line; a name split across the pieces of a string literal, or across two lines of one, took its head from a line written after the move, where `ea7de7d4` refuses the file; a rebased line was taken for the sweep's own output. The third cut judged whole files and its review still reproduced two wrong writes, both closed and pinned: a plain rewrite of `pkg` in a file edited after the move produced the file's old copy byte for byte, which the next sweep rewrote again, so the sweep now runs once more over its own output and refuses a file that would change; and a subpackage that stayed was taken for an attribute when the moved initializer had a module-level `__getattr__`, so the tree before the move is asked whether the name was a real submodule. That review also showed the documented sweep-before-the-move order writing `pkg.new.new.new` once the references and the move were committed apart, so a move that is not committed now has no tree and such names are only reported until it is. As built, a correct reference to the new home written after the move is reported, and so is a stale one in a file changed since the move, while a sweep's mapping still holds that move. A fourth review, of the cut that judged whole files, still reproduced a wrong write, re-run by the fix session `[M, 2026-12-03]`: git was asked whether the object at a path exists, and a clone made without its old blobs answered no for a module the tree lists, so a subpackage that stayed was rewritten; it also showed `--apply` exiting 0 and the `--check` after it exiting 3, 28 s where `ea7de7d4` takes 0.7 s on 300 files that hold no such name, and a chain mapping refused. The fix session then built a report-only variant, never rewriting such a name and reporting it only where the moved module itself binds a name of that spelling, and put the choice to the operator with the measurements beside it. (14) heard first-hand by the fix session on 2026-12-03, answered in its question dialog: asked "FOR-1815: the clock shape you approved drew a reproduced wrong write in each of four independent reviews. Which fix should I publish?" with the options "Report-only (Recommended)", "Report-only, grouped", "Keep the dating build" (described as "Rewrite such names in files unchanged since before a committed move, using git history. Known open wrong write in partial clones, exit code flips between identical sweeps, and 28 s against 0.7 s on 300 ordinary files.") and "Hand-check rule, no fix", the operator answered "Keep the dating build". The fix session's reading, in its words and not the operator's: the shape is ruled and the known defects are not waived, so the fourth review's findings were fixed before the first publish: what a tree holds is read from the tree and its files through one git process with lazy fetching off (0.6 s on the same 300 files `[M]`), a sweep that writes a name the next one reports says so and exits 3 as that one will, and the check of the sweep's own output asks only whether such a name would be rewritten again. Filed as FOR-1822 and not fixed: two self-nested moves swept one after the other and then under one cumulative mapping leave a correct file reported on every sweep. The report-only variant is kept outside the repository. Before the dialog the conducting session confirmed, relayed and not heard first-hand by the fix session, that report-only had not been ruled earlier: it was the button not chosen in (12).  Known limit, pinned and not a ruling: text that names the destination and was committed before the move is rewritten, as `7b578301` rewrote it. Measured before the fix `[M, 2026-12-02, ea7de7d4, Python 3.12.15]`: the control moved to `src/other/new.py` rewrote to `other.new.new` with exit 0; the module moved beneath its own name and the package moved under itself both left `"pkg.new"` unchanged in a string, a comment and a YAML value with exit 0 and no report. The same shape in an expression is not reported, at `ea7de7d4` and after this fix: filed as FOR-1821. **A second DECISION-NEEDED, not ruled:** with no tree to ask, a package moved under itself is judged by the initializers on disk. Two FOR-1787 pins sweep a directory with no git and with the moved initializer at neither its old nor its new path, and expect text to be left unreported; reporting it there, as the import of the same name already is, fails exactly those two pins `[M]`. The third review showed the same fallback leaving a stale name with exit 0 in a depth-1 clone when the move had emptied the initializer, which `ea7de7d4` does as well `[M]`. The fix keeps the pins and pins the limit; the alternative reports every such name whenever there is no tree, and changes those two pins. Review round 1 of pull request 478 `[M, 2026-12-03]`: Codex found nothing at `00e360de`; CodeRabbit asked for changes with 2 Major and 8 Minor; and a fifth independent review of the same commit, on a frozen snapshot, found one more wrong write the trunk does not make. Five were reproduced as silent wrong writes at `00e360de` and fixed test first in that pull request, each pinned and each with a mutation that turns its pin red: a shallow clone whose history hid an earlier introduction of the destination; a name the path rule itself wrote being dated as old text; a folder that stood at the destination path taken for the move; a `git replace` ref answering for the old copy; and a folder of a plain module's own name beside it before the move. The rest were filed under `FOR-1765` with a reply on each thread, FOR-1823 to FOR-1835, three of them the trunk's own behavior (FOR-1829, FOR-1834, FOR-1835). Two sentences of `scripts/CLAUDE.md` written by that pull request were measured false by the fifth review and are retracted there: that a second sweep exits the same (FOR-1830, FOR-1831) and that git is started a bounded number of times (FOR-1833). Why the guard changed `[M, 2026-11-30]`: the rewriter fixes at `c9547010` measured 521 files and exit 3 against `origin/main`, every live-stack file among them landed by M0 and M1, and 5 files and exit 0 against the trunk; three READY publishes of them stopped in the live gate or the push hook and published nothing. (15) relayed by the sprint-tracking session on 2026-12-03 and not heard first-hand by the fix session that records it: asked "is the rewriter `--apply` gate open now, or does FOR-1834 get fixed first?", the operator answered "Fix FOR-1834 first". That session's reading, in its words and not the operator's: the gate stays closed until FOR-1834 is Done and merged into the trunk, and whether it is then open is the operator's to say. FOR-1834 as fixed `[M, 2026-12-03, 1adcfc7b, Python 3.12.15, git 2.56.0, fixtures only, the tool never run on this repository]`: a sweep of `.` after `pkg.py` moved to `pkg/new.py` on a branch named `pkg` rewrote four files under `.git` with exit 3, and the same sweep of `src docs` left `.git` alone with exit 0; the walk now passes over every `.git` entry and everything beneath one below the root swept, judged as spelled and as resolved with letter case ignored, changes no exit code, and says one line on stderr for a target named inside one. Two independent reviews of earlier cuts, each on a frozen copy with the trunk tool as control, reproduced breaks that were fixed and pinned before anything was committed: a named chain of 994 links raised RecursionError, a root kept at `.git/wt` lost a link spelled through `.git/WT`, and the walk resolved every file in full (7.1 s against the trunk's 0.49 to 0.59 s on 20,000 files; 0.81 to 0.96 s as built). The first review also showed a root that is itself inside a git directory still swept, as on the trunk. A guard for it read by hand was taken out of the FOR-1834 change after the second review showed it disagreeing with git on two shapes and raising PermissionError on a `.git` that cannot be searched, and the case was filed as FOR-1837. (16) heard first-hand by the fix session on 2026-12-03: asked "Keep the root-inside-`.git` guard out of this fix, filed as FOR-1837, or put it back in?", the operator answered "put it back in but as a branch on top of it for a small stack." The fix session's reading, in its words and not the operator's: two branches on the trunk, the FOR-1834 walk guard and the FOR-1837 root guard stacked on it. As built on the second branch `[M, 2026-12-03, fixtures only]`: each folder swept is put to `git rev-parse --is-inside-git-dir`, with the variables a hook exports set aside and only where a folder at or above it holds a `HEAD` git would read one from; a folder git places inside a git directory holds nothing but metadata, under any name, and a linked worktree is swept wherever it is kept; only a plain `false` or no repository is a no, and a refusal is read as metadata; pinned against git's own answer on nine root shapes. A first cut of that branch asked once, for the root; an independent review of it at `a35f3a89` reproduced a bare clone's own worktree refused, a FIFO named `HEAD` hanging the sweep, and a refusal read as a no, each now pinned. Review round 1 of pull requests 482 and 483: CodeRabbit raised one Major on 482, reproduced and fixed test first (a link through a `.git` that is itself a link to a folder of another name), and Codex found nothing on either. The stderr line, the two-name rule and asking git instead of imitating it are the fix session's choices, not rulings. A measured limit, not ruled and filed as FOR-1836: the same dry run still lists `.dvc/config`, an object under `.dvc/cache`, `.hg/hgrc`, a file under `.venv` and the `config` of a bare repository kept in the tree, so the rule to name the trees and never the repository root stands after FOR-1834. |

### Topology, restated

The platform member is a rosette: one center, ring cells, and planes each cell touches through
one thin port. A seventh port on a cell means a conflated port or a cell to split. The series
face one module, `entropic_platform.ports`; each cell keeps its own ports file behind it, because
one file holding seventeen named ports fails that count `[R]`.

| member | import root | depends on | holds |
| --- | --- | --- | --- |
| `entropic-kernel` | `entropic_kernel` | standard library only | zero-carry values, the strict codec, two named canonical schemes, digest types, the spec loader, paths, and a `testing` extra with the pytest plugin. `config.py`, `checkpoint.py` and `logging.py` leave first `[R]` |
| `entropic-platform` | `entropic_platform` | kernel | the cells and planes below, `ports.py`, and `testing` with a fake per port, a toy series and the contract suites |
| `entropic-core` | `entropic_substrate.core` | kernel, torch | the science kit of R13; no registry, no factory |
| `entropic-series-e`, `-d`, `-h` | `entropic_substrate.series.<id>` | platform, core | plugin cells: they implement platform ports and own none; a strategy Protocol internal to one series is allowed (row D24) |
| `entropic-cli` | `entropic_substrate.cli` | everything | the one composition root: registry, `SeriesId`, command service, every process main, reader identity composition; the only place a string import is legal |
| residue | `entropic_substrate.*` not yet in a member | everything landed | a migration vehicle counted by path; its module count only falls, and it is zero at close |

| cell or plane | kind | owns | notes |
| --- | --- | --- | --- |
| engine | center | `ModelFactory`, `Objective`, `Source`, `PhasePlan`, `LearningRateLaw`, `StepHook` | `Schedule` in the 2026-10-30 list fused a learning-rate law with a phase plan `[R]` |
| custody | ring | `Journal` with append and seal, `CheckpointPayload`, phase-start admission | split from the engine so readers can build one without the other `[R]` |
| tuning | ring | `Spine`, `AdapterMethod` | R19; composes into `ModelFactory` |
| pod | ring | `Workload`, `ControlLedger`, `Guard`; a lifecycle with `Succeeded`, `Failed` and `ExhaustedPending` | two guards per pod `[R]` |
| register | ring | run-class admission, roster, preregistration | `Admission` in the 2026-10-30 list was three capabilities `[R]` |
| capture and analyze | ring | `TelemetrySchema` with a typed record envelope, `AnalysisStrategy` | |
| review, file, gate | ring | the arm set as a series parameter, `FilingRoles` cut thin, a factory-only filed-evidence mint | filed evidence is a public dataclass today, so the typestate claim fails at the gate until this lands `[R]` |
| sources | ring | the curriculum family and the refusing environment family behind `Source` | R9, R11; `Source` is cut thin now: next batch, snapshot, restore, order digest |
| observability | plane | `MetricSink` emit with a typed envelope; `Tracker` as an adapter-side mirror | one emit port for every cell; four peer ports was the quadratic shape |
| storage | plane | `ArtifactStore`, `ObjectStore` | capability-shaped; D1's DVC-named ports are not promoted verbatim `[R]` |
| infra | plane | `Provider`, `Billing`, `ProcessRunner`, `GitFacts`, `Isolation` | eighteen Protocols collapse to about four `[R]` |

Port groupings above are `[E]`; the M6 design gate fixes them. Walls with measured traffic get a
contract directory owned by the cell on the stable side: engine to series, engine to pod, pod to
host, custody to readers, evidence to series. The protocol order from register to gate is a thin
wall, held by folders and import direction once seven misfiled modules move `[R]`. Where each of
the 401 files lands is the review's section 3.5, and its target column is unverified scout
classification; each horizon's gate re-measures its own touch-set before a file moves.

### Horizons

These replace phases P0 to P7. Five rules order them: the identity door comes before any reader
member moves; a module moves only when everything it imports has moved or dies in the same
horizon; unification comes before the series move, so a split file is written once at its final
address; no forwarder exists at any horizon tip, only between a lane tip and its zip rewrite; and
each member-touching horizon ends in one conductor re-pin.

| horizon | done enough when | oracle | door | reader re-pin |
| --- | --- | --- | --- | --- |
| M0 flush, freeze, charter | the freeze predicate, and the north star and horizon for this initiative, are in the repo `CLAUDE.md`; the sprint manifest is ratified with corrected H1 statuses; the epoch tag exists; the debt plan's phases are a tracked ledger | a repo-tier test goes red when an H1 result pointer or a filled preregistration identity row appears while the manifest is open; every unmerged ref is classified by patch equivalence before any delete | none; records R12 | none |
| M1 rails before motion | a moved or unregistered test turns a standing gate red; the stage table travels with the tree; the import rewriter handles all three import forms and string patch targets on a dry run; paths ruled dead are gone | `just check` and the pre-push stages green at a pinned SHA; `tools/regime_rows.py` output byte-identical before and after; mutation proofs for the collected-test floor and the export-origin probe | none | none, proven by the oracle |
| M2 identity door | no module outside the composition root string-imports; each layer declares its reader manifest in code; the root composes one frozen `ReaderIdentity` and hands it to every reader; the pinned value is a regime-free manifest digest; test paths are gone from member comments | the identity test goes red on a one-byte member edit, a manifest shape edit and a re-ordered composition; zero `import_module` call nodes outside composition; each of the 22 direct non-member imports is a member or a reasoned exclusion | the reader identity function, under new family names per R18 | the door itself |
| M3 workspace skeleton and spec door | seven members and the residue resolve under one lockfile; each empty member's gate runs from a bare directory; the strict spec loader refuses duplicates, unknown keys, non-finite values and datetimes; `platform.toml` carries the tool pins and the image digest; the liftable-root import ban is in force; the namespace shared by five members resolves under every gate tool | a changed pin turns the identity tier red; `uv sync --all-packages` from a fresh worktree; the import ban red under mutation; the nested `CLAUDE.md` sentinel measurement recorded PRESENT or ABSENT; import-linter, basedpyright, deptry and pytest each shown to resolve the shared namespace | configuration | none if the loader lands at its final kernel path |
| M4 kernel and core members | `entropic_kernel` imports only the standard library; one digest type, one commit type and two named canonical schemes exist and the clone definitions are deleted; core holds only what passes R13 | the kernel gate passes in an environment without torch, yaml or loguru; golden vectors per canonical scheme; the residue count falls | none; the two schemes are pinned, never merged | yes |
| M5 platform planes and the shared pod kernel | the nine D1-named shared modules are series-free platform leaves; `ObjectStore`, `ArtifactStore`, `GitFacts`, `ProcessRunner` and `MetricSink` each ship a fake and a contract test; no host pod file imports torch for a key-set check | the import closure of the RunPod adapter and of the H worker excludes every D module; the contract suite green over each real adapter and its fake; the live gate green | none | yes |
| M6 ports, registry, testing kit | all 97 Protocols carry a disposition; each surviving platform port has a fake, a contract test and a named second option; the registry binds E, D and H in place through typed specs; a toy series runs through every port; `Spine` and `AdapterMethod` are shaped; the RL placeholder refuses by name | registry tests for its fitness functions; a `tests/typing/` fixture per typestate; each series tiny smoke equal through the admissible reader; the census of exact-type collaborator pins reads zero | the run-start record and the platform API version | yes, one batched commit |
| M7 one custody, one engine | one run function, linear and total, drives E, D1 and H as phase tuples; one sealed chain with typed payload slots is the only checkpoint written; the five loops are deleted or retired by ruling | per series: decoded payload tensors, optimizer moments, RNG and source snapshot equal to the retired trainer's, with reader, measurement and wall fields excluded; resume from a seal reproduces the next-batch order digest; the engine file passes the ceiling | checkpoint custody, a new family at `-v1`, written only by the engine | yes |
| M8 one pod machinery | D1 and H launch through one lifecycle, one provider adapter and two guards per pod; teardown is verified by observed absence; H observability files leave the pod through object custody after the run finishes | against the shipped fake provider: a pod with no progress inside its sealed budget ends `ExhaustedPending` and is torn down; a dead controller's pod is deleted by the guard; a run with the tracker refused still yields an admissible metrics file | the launch door, a new family at `-v1` | yes |
| M9 evidence protocol split | register, analyze, review, file and gate form a directed graph with no cycle; filed evidence is factory-only and the gate mints from it; alias custody, the attempt ledger and the factorial terms are generic over a series arm set | a layers contract over the protocol subpackages red under mutation; a compile-fail fixture for hand-built filed evidence; replay equality on every retained D1 fixture | the D reader-identity field family and the D1 capture manifests | one D-side re-pin |
| M10 fine-tuning cell and foreign fixture | LoRA, and X-LoRA if its spike survived, train an adapter on `chronos-bolt-tiny` and on the causal language model through the one engine; the delta checkpoint resumes; the periodic job can run the three larger spines | the R21 rubric under the R20 gates; the CI job on its path filter and weekly schedule; the mixture-of-experts placeholder's expiry test | none | none |
| M11 series members | each series member holds only adapters, specs, configs and tests; no series imports another; each member's gate is green from a bare directory | per-series tiny tracer or smoke equal through the admissible reader; the member copy test | reader identity keys for the H members | yes, H lane only |
| M12 composition root, teeth, lift, close | the residue is deleted; `historical/` and `entrypoints.env` are gone; every contract and tooth is in force; member `CLAUDE.md` files are complete; `docs/platform/lift.md` and its scripted rename pass the copy test; the Trackio adapter is write-only behind `Tracker`; the plan-versus-actual audit is filed; the freeze is lifted by a filed ruling | each import-linter contract red under a one-line mutation and green on revert; residue and forwarder counts are zero; no pre-reset family name remains outside the replay recipe; a fresh image builds and its regime row is captured after the freeze lift, under an operator GO; the thread-intact pod comparison of R25 | the image regime and the closing identity pin | the closing pin |
| finally | per-member versions | one appended commit at the trunk tip | release lanes | none |

| shape | horizons |
| --- | --- |
| serial rails | M0, M2, M3, M4 kernel then core, M6, M7, M8, M12 |
| parallel lanes inside one horizon | M1 three lanes; M5 three lanes; M11 three lanes |
| beside the M7 to M8 rail, after M6 | M9, and M10 once M7 exits, only when the conductor has measured touch-set disjointness; same axis means stop |
| conductor only | every re-pin commit, every zip rewrite, every hub file |
| outside this repository | the X-LoRA spike of R22, from M6 until M7's exit |

Old phase to horizon: P0 becomes M0; P1 splits into M1 and M3; P2 becomes part of M5; P3a is M6;
P3b is M7; P3c is M8; the protocol half of P5 is M9; P4, the D half of P5 and P6 are M11; P7 is
M12. M2 and M10 are new.

### Tests refactor

| piece | what | horizon |
| --- | --- | --- |
| collected-test floor | a standing gate that enumerates every tests root and fails when a stage's collected count drops or a file is selected by no stage | M1, before any move |
| export-origin probe | the post-commit export refuses any module whose file is outside the export | M1 |
| pytest plugin | the suite lock, markers, git isolation, RNG and logging leave `tests/conftest.py` | M1 in place; M4 into `entropic_kernel.testing` |
| identity tier | the door test runs at commit on any member path | M2 |
| workspace and member roots | the path helper offers both; each of its 78 importers picks one `[R]`. RETRACTED 2026-12-05: 78. Counted at trunk `2e7fb341` by a read-only scout for the M3 conductor: 99 files import `repo_paths`, every one by bare name, unit 39, repo 38, architecture 11, integration 4, live 6, support 1 `[R, grep -rl repo_paths over *.py]` | M3 |
| testing kit | port fakes, a toy series and contract suites in `entropic_platform.testing`; thirty or more per-file doubles collapse `[R]` | M5 and M6 |
| edge budget to a ban | cross-member test-to-test edges reach zero; the ratchet becomes a path-keyed ban | by M6 |
| string targets | 43 string monkeypatch targets in 11 files are rewritten with each move; a test asserts each resolves to its defining module `[R]` | every move |
| typing lane | a `tests/typing/` fixture per typestate, run by basedpyright with unused-ignore reporting on | M6 onward |
| round trips | `hypothesis` round trips for each codec and each digest scheme | M4 onward |
| workspace tier | architecture, repo, e2e, live, identity and cross-member scans stay at the root | shaped at M3, populated as members land |
| data marker | the four integration files that read DVC fixtures carry a named marker the copy test deselects, never a skip | M11 |
| path-anchored config | the basedpyright hook pattern, ruff excludes, the secrets baseline and three recipes key on `src/` and `tests/` | M3; the hook file is an operator ask |

### How the sprint runs

- **Vehicles.** A horizon that moves a door or needs a design judgment runs as one arch-gated
  lane: M2, M3, M6, M7, M8, M9. Mechanical horizons run as fanout lanes with one conductor zip:
  M1, M5, M11.
- **Publishing.** `just stack` then `just ship-it`, or `just ship-it-full` where the stack
  touches the paths that recipe names. No push to main, tag or merge without a greenlight on
  that action. Amended 2026-11-27 by R26: `just stack` then `just give-it-to-God`, pull requests
  READY; the conductor merges a horizon stack into the trunk once its triage loop is terminal.
- **Gates.** Each horizon exit names the SHA its green claim is pinned to and the instrument
  that produced it.
- **Second pass.** Findings that do not block drain into one tracked bucket per phase and are
  worked after M12.

---

## Risks

| risk | likelihood / impact | mitigation |
| --- | --- | --- |
| Reader-identity re-pins land while an H confirmatory lineage is open | low under T1, high if T1 slips | T1: nothing moves until H1 completes; P6 is last |
| Unified checkpoint custody (D5) silently changes what a resumed run restores | medium / high | P3b's bitwise-equal proof per series and resume test per payload slot; the old readers stay as read-old adapters for one tested rollback window (compat policy for persisted artifacts) |
| Specs become casual config and pins drift | medium / high | teeth 1 and 3; the identity test is the same instrument that guards module sets today |
| The protocol split under R1 leaves D1 roles half in platform | medium / medium | P3a's design gate lists every `d1_*` module with its destination member before P5 starts; the module index is the inventory |
| Forwarders outlive their wave and become a second `__legacy` | medium / medium | one wave, then P7 deletes them; a test counts forwarders and fails above zero after P7 |
| Workspace members drift into importing each other through the shared lockfile | medium / medium | per-member pyright and import-linter contracts; the copy test in P7 catches it structurally |
| Test import rewrites exceed the lane budget | high / low | mechanical rewrite by tool with a dry run first, per the bulk-edit default |
| A file-bytes digest re-pins identity on whitespace, or a parsed-value digest hides a type change (added 2026-11-01) | medium / medium | the digest is over canonical JSON of the typed frozen value (D1); tooth 1's round trip pins both directions |
| An environment variable layers silently over a spec after the move (added 2026-11-01) | medium / high | the five names are classified once (seam section); the CLI prints the effective configuration and its digest at startup; numerics names are refused, not read |

**Amended 2026-11-27.** Row one's mitigation cited T1 and is replaced by the freeze predicate of
R12. Row two's read-old adapters are struck by R18. Row five's "one wave" becomes zero
forwarders at every horizon tip. The source review's section 6 adds eleven risks, each with the
test that proves its mitigation; they bind here by reference. Three more follow from the rulings:

| risk | likelihood / impact | mitigation |
| --- | --- | --- |
| An H1 seal, capture or pod opens under an intermediate identity | low under the freeze / high | the repo-tier freeze test of M0, red when an H1 result pointer or a filled preregistration identity row appears while the manifest is open |
| The clean break of R18 strands evidence because the epoch tag or the replay recipe is missing or wrong | low / high | M0 creates the tag before any wire name changes; M12 replays one H0 capture and one retained D1 fixture from the recipe alone, on a fresh clone |
| The `entropic_substrate` namespace shared by five members defeats a gate tool | medium / medium | M3 proves import-linter, basedpyright, deptry and pytest each resolve it before any file relies on it; a failure is row D26, never a workaround |
| The X-LoRA spike pulls the engine horizon off its path | medium / low | R22: it runs outside this repository and ends at M7's exit or on the kill rule |

---

## DECISION-NEEDED register

| # | decision | recommendation | status |
| --- | --- | --- | --- |
| D1 | spec format | TOML for platform and series specs; YAML stays for experiment hyperparameters. Amended 2026-11-27: the loader also refuses `inf`, `nan` and datetimes; one named kernel canonical-JSON scheme; the `runpodctl` binary digest joins the pins | ruled 2026-12-05, heard first-hand by the M3 conductor. Asked "D1, spec format for platform.toml: adopt the plan's amended recommendation before the loader's shape is frozen?", the operator answered: "Adopt as amended (Recommended)". The option as shown to them: "TOML read with stdlib tomllib; the loader refuses unknown keys, inf, nan and every datetime (tomllib already refuses duplicates); every spec carries spec_version; the digest is SHA-256 over one named canonical-JSON scheme of the parsed frozen value, never file bytes. New names under R18: family platform-spec-v1, scheme kernel-canonical-json-v1. YAML stays for experiment hyperparameters." Measured before asking `[M, 2026-12-05, Python 3.12.15]`: `tomllib` refuses a duplicate key and a duplicate table by itself; it admits `inf`, `nan`, `-inf` and every datetime form, and reads `1e400` as `inf`, so the overflow spelling is refused with the other non-finite values. Was: open; the review found it holds |
| D2 | reader-identity member lists in `series.toml` | RETRACTED 2026-11-27: yes, with the spec digest pinned by the identity test. Amended recommendation: no. Member lists stay in code as one typed manifest per member, composed at the composition root into one frozen kernel value, pinned as a regime-free manifest digest, under new family names per R18 | ruled 2026-11-27: the amended recommendation, as the first door (M2) |
| D3 | wire schema version strings | stay in code; reset under new family names at `-v1`, clean break, one epoch tag plus a replay recipe; a generated catalog and a define-once lint instead of enumeration modules | ruled 2026-11-27: R18 |
| D4 | start trigger | H1 filed complete (its exit in `CLAUDE.md` Horizon). Replaced 2026-11-27: the flush of M0 done and the freeze predicate in force | ruled T1; superseded 2026-11-27 by R12 |
| D5 | unified checkpoint custody | the H sealed chain with a per-series payload slot. Amended 2026-11-27: custody and step engine are two cells; no read-old adapters (R18); proof by decoded-payload equality with reader, measurement and wall fields excluded; three engine doors are row D17 | open; gates M7 |
| D6 | second tracker adapter | Trackio behind the `Tracker` port; W&B-compatible surface comes with it. Amended 2026-11-27: write-only, after the courier fix of row D19, in M12 | open; in scope by R16 |
| D7 | platform member north star and horizon | written before P1, in the member's own `CLAUDE.md`, stating the library bearing of R6 and the reach (which harness shapes it must host before it is sufficient); separate from the repo's north star and horizon, which stay in the root file. Amended 2026-11-01: the horizon names its oracle, the three series tiny fixtures plus one foreign fixture (a LoRA fine-tune of a tiny public checkpoint, the smallest shape R6 names) run through the one engine with telemetry compared through the admissible reader; the Tinker sentence becomes a four-row parity matrix (forward-backward, optimizer step, sample, save state) or is removed; the horizon closes with the plan-versus-actual audit | ruled 2026-10-30: separate documents |
| D8 | how a scratch repository consumes the platform | both modes first class: pinned dependency by default, lift (clone or fork keeping history, refactored to the new repository's goals) as the operator's alternate; the lift recipe is implemented and tested, never optional | ruled 2026-11-01: R8 |
| D9 | fold `Curriculum` and `Environment` into one `Source` port | yes; `Curriculum` is the supervised family with the FineWeb-Edu, enwik8 and enwik9 pipeline planned; `Environment` is the RL family behind an `EnvironmentAdapter` port and factory, implemented now as a typed refusing placeholder with an expiry test | ruled 2026-11-01: R9 |
| D10 | remove `[numerics]` from `platform.toml` | yes; the FP32 islands are a code promise, `require_execution_precision` stays a gate, the ambient dtype is the only selectable numerics value and lives in the run profile | ruled 2026-11-01: R10 |
| D11 | which external environment API the `EnvironmentAdapter` speaks (opened 2026-11-01 under R9) | shape the port on Gymnasium's `reset`/`step` contract with `terminated` and `truncated` kept distinct, the de facto standard maintained by the Farama Foundation; make TorchRL `EnvBase` the first concrete adapter, because it wraps Gymnasium environments and ships `torchrl.envs.llm.ChatEnv`, `LLMCollector`, `GRPOLoss` and `SFTLoss` for LLM post-training under the PyTorch organization, so classic and LLM environments plug in through one adapter and a bespoke environment implements the port directly; defer Hugging Face TRL to the first LLM-RL objective, consuming its reward and rollout pieces rather than its trainer. Measured 2026-11-01 `[M, web]`: Gymnasium v1.4.0 released 2026-10-05 and v1.3.0 on 2026-04-22, so v1.3.0 clears the `exclude-newer` anchor and v1.4.0 needs it advanced; TorchRL's LLM API arrived in 0.9.0 on 2025-07-10 and the current release is v0.14.1 (release date not read) | ruled 2026-11-01: R11, the recommendation as written |
| D12 | L4d, the closed PR 435 at `35b0b687`: land it before any move, or keep it shelved (opened 2026-11-27) | keep it shelved under R12, and have the M6 and M7 design gates read the ref as the measured second consumer of the engine's evaluation hook. The source review dissents and recommends landing it first: it is two commits behind main and ten of its sixteen source files are split targets, so resuming means re-implementing about 445 lines by hand `[R]`. Against landing: no green exists at that head, its review ran eight rounds against a budget of five, it needs the live gate and a release, and R18 resets its evaluation record family anyway | ruled 2026-11-27: kept shelved, read as design input |
| D13 | the two tests-only refs, the L4e golden and the FOR-1713 pins (opened 2026-11-27) | port both into M1 as rails by cherry-pick with relocation. They change no source, cost no re-pin, and are the equivalence proofs for moving segmentation and the codec hand-off | ruled 2026-11-27: port both as rails in M1 |
| D14 | does the freeze of R12 also hold the DH-34 quote pods until the closing pin (opened 2026-11-27) | yes | ruled 2026-11-27: yes, a full freeze, with the closing check of R25 |
| D15 | names: the refactor trunk branch and the epoch tag, and who creates the tag (opened 2026-11-27) | trunk `refactor/platform-topology`; tag `epoch-pre-platform-refactor` on the main commit the trunk branches from, created and pushed by the operator or under an explicit greenlight on that action | ruled 2026-11-27: both names adopted; the operator greenlit the conductor to create and push that one tag |
| D16 | the charter: a north star and horizon for this initiative in the repo `CLAUDE.md`, and the platform member's own under D7 (opened 2026-11-27) | the conductor drafts both in M0 from R6, R12 to R25 and the horizons; neither lands without the operator's approval of the text | ruled 2026-11-27: the conductor drafts, the operator approves |
| D17 | engine doors (opened 2026-11-27): durability cadence; evaluate before or after the seal; E's RNG custody | per-step append with a seal-time digest; seal, then evaluate bound to that seal; E adopts full custody for new writes | ruled 2026-11-27 as a provisional default, confirmed at the M7 design gate |
| D18 | pod doors (opened 2026-11-27): one launch door carrying a provider deadline, one `runpodctl` pin, opaque request bytes and a single run as a pair of one; D1 onto H's one-way request; pending billing as `ExhaustedPending`; the stall budget as a sealed field | yes to each; measure `--terminate-after` and the billing listing on the pinned `runpodctl` before the gate | ruled 2026-11-27 as a provisional default, confirmed at the M8 design gate |
| D19 | C2 reshaped (opened 2026-11-27): fix the courier before any second tracker; turn the tracker startup abort into a refused mirror row afterward; one thin emit port; delete the strict D1 chain that only tests construct | yes to each; scope the courier fix to H, since E pods are credential-free by ruling | ruled 2026-11-27 as a provisional default, confirmed at the M5 and M8 gates |
| D20 | evidence protocol (opened 2026-11-27): the filing minimum; whether H1 files through the platform protocol; the authority trust model | the kernel's three identities plus a series-declared custody profile, not D1's thirteen roles; yes; the factory-token model | ruled 2026-11-27 as a provisional default, confirmed at the M9 design gate |
| D21 | the kernel cut (opened 2026-11-27): standard library only; `ModelConfig` beside `build_block`; `Codec` as a platform port; the hand-written strict codec kept over a validation library | yes to each, with the last recorded as a named deviation in the kernel member's `CLAUDE.md` | ruled 2026-11-27 as a provisional default, confirmed at the M4 gate |
| D22 | paths only tests construct (opened 2026-11-27): wire each, or delete | delete unless a constructing production caller is named; the M1 gate lists every one by path before deleting | ruled 2026-11-27: delete, with the list shown to the operator first |
| D23 | tests (opened 2026-11-27): member-rooted rootdir; the pytest plugin in `entropic_kernel.testing`; folder is kind, with `slow` the only cost marker; one workspace CI job; three edits to `.pre-commit-config.yaml` | yes to each; the hook file edits are asks made at M1 and M3 with the exact diff shown, never lane actions | ruled 2026-11-27: adopted as a bundle; each hook file edit is still its own ask |
| D24 | may a series own a strategy Protocol that is not a platform port (opened 2026-11-27) | yes, as plugin-internal: tooth 4 refuses `ports` modules and any Protocol another member imports | open; gates M6 |
| D25 | facts only the operator holds (opened 2026-11-27): does sealed D1 evidence exist that must still replay; is the D2 to D5 lane alive; what runs E field pre-training after `historical/` retires; where is the debt plan; should the detail-preservation instruments be filed as an H1 ticket now | retire D2 to D5 under R3 unless a capture exists; bind E field pre-training to the one engine as an E adapter; commit the debt plan's phases as a tracked ledger in M0; file the ticket | ruled 2026-11-27: no sealed D1 evidence exists; D2 to D5 retire under R3; E field pre-training becomes an E adapter on the one engine with a parity check before the old loop is deleted; the debt ledger is committed and the H1 ticket filed in M0 |
| D26 | fallback if a gate tool cannot resolve the `entropic_substrate` namespace shared by five members (opened 2026-11-27 under R14) | measure first, in M3. On a failure, give the failing members their own roots and keep R14's boundary, the two liftable roots, unchanged | measured and ruled 2026-12-05: the namespace stays shared, with one named limit. Measured by the M3 conductor on a scratch export of trunk `2e7fb341` with the root `__init__.py` deleted and seven members added `[M, uv 0.13.5, import-linter 2.13 with grimp 3.15, basedpyright 1.39.9 and hook 1.40.1, pytest 9.1.1, deptry 0.25.1, Python 3.12.15]`: `uv lock` and `uv sync --all-packages` resolve all eight distributions; the interpreter sees six portions of `entropic_substrate`; import-linter with `root_packages = entropic_substrate` unchanged analyses every portion and went BROKEN on each of four planted cross-member imports and KEPT on each revert; basedpyright reported seven of seven deliberate type errors on names imported across portions, in both directions; pytest resolved every portion from the root, from three member directories and with no activated environment. deptry is the exception: it polices third-party imports and both liftable roots (an undeclared `torch` in the kernel and an undeclared `entropic_substrate` in the platform each exit 1), and inside the namespace it cannot attribute a module to a distribution. A member importing its own module is reported as a transitive dependency; with `known_first_party` or `--experimental-namespace-package` that goes, and an undeclared import of another member in the namespace then exits 0; a dotted `package_module_name_map` entry does not help. Also measured: a member file under a subpackage the residue still owns as a regular package is not importable, so a subpackage moves whole. Two rulings, both heard first-hand by the M3 conductor. First, asked "D26: deptry cannot tell apart the five members that share entropic_substrate (measured). Is that a namespace failure, or an accepted limit?", the operator typed: "lets look for another reputable tool else fall back to own roots for the five". The conductor read tach's documentation (`tach-org/tach`, which says `import namespace.package` is validated by full module path) and ran nothing: the command that would install and run tach and FawltyDeps in the scratch copy was refused by the permission classifier and was not retried. The operator then asked "wait, the whole point of breaking out the refactor and organizing it in the workspace layout is so the repo stays modular as a monolith vs being a pure monorepo?"; answered yes from R5 as amended, R14 and R24. Second, asked "D26, given the workspace is a modular monolith (one lockfile, one version, only kernel and platform ever lifted): how should deptry's blind spot inside the shared namespace close?", the operator answered: "Accept, bind by contract (Recommended)", the option that reads "Replaces your earlier answer. Keep the shared namespace. deptry polices third-party imports everywhere and the two liftable roots fully (measured). Cross-member imports among core, the three series and cli are bound by import-linter contracts, each proven red by mutation. The blind spot is recorded in the plan as a named limit. No new tool." **The named limit:** inside `entropic_substrate`, an undeclared dependency of one member on another is refused by an import-linter contract or by nothing; deptry does not see it. Was: open; decided only if M3's measurement fails |
| D27 | merge method for horizon pull requests into the refactor trunk (preflight Q4, opened 2026-11-27) | merge commits, never squash, matching the operator's standing default and how pull request 445 landed | ruled 2026-11-28: standard merge commits. The operator's words, relayed to the M0 conductor by the sprint conductor session and not heard first-hand: "Merge method, lets run with std merges throughout so that they land on the refactor branch." The trunk into `main` was not ruled separately and follows the same standing default |
| D28 | when the open dependency pull requests land (preflight Q14, opened 2026-11-27) | hold until after the refactor; measured 2026-11-28, six of the eight touch `pyproject.toml` or `uv.lock` and two touch only `.github/workflows/ci.yaml` | ruled 2026-11-28: all eight (pull requests 11 and 19 to 25) and the open vulnerability alerts stay untouched for the whole sprint, and land as one stack after M12 and MF and before the bug-squashing pass, tracked as `FOR-1745`. The operator's words, relayed the same way: "Aligned on the dependabot PR stack sequenced post-refactor, before bug squashing. Hold on the alerts too." Reason given: the repository is research with no downstream consumer and handles no untrusted data today |
| D29 | what each artifact binds after the identity door (opened 2026-12-02, horizon M2 door question 1) | keep what each binds today: one frozen `ReaderIdentity`, composed once at the composition root, carries two families with their memberships unchanged, 54 files for the checkpoint reader and 7 for the source reader `[M, AST read of both tuples at bc948588]`; the id written into an artifact still hashes the regime strings, Python and torch for a checkpoint, Python and pysbd for a source capture; the test pins one regime-free manifest digest and the per-regime tables leave the test. Not chosen: one union identity, which voids a source capture on an edit to any of 54 files; dropping the regime from the written id, which lets a checkpoint resume under another torch build with no refusal | ruled 2026-12-02, heard first-hand by the M2 conductor. The operator's words: "#1: aligned with rec" |
| D30 | family names of the identity door under R18 (opened 2026-12-02, door question 2) | `reader-manifest-v1` for the pinned regime-free digest; `reader-identity-checkpoint-v1` and `reader-identity-source-v1` for the ids written into artifacts. No series letter, because D2 makes the value a kernel value. No new name is a substring of a retired one (`h-checkpoint-reader-v1`, `-v2`, `h-source-reader-v2`, `-v3`). The artifact schemas `h-training-checkpoint-v2` and `h-source-capture-v2` keep their names until the horizon that moves their codec, so each literal changes once | ruled 2026-12-02, heard first-hand. The operator's words: "2. aligned with rec" |
| D31 | where the pod worker's process starts (opened 2026-12-02, door question 3) | a thin entry under `composition/entrypoints/` composes the identity and calls the existing worker main with it; the launch string and the `scripts/entrypoints.env` value change once, in M2. Measured: the H worker's main is `entropic_substrate.ladder.run.worker_command` (`scripts/entrypoints.env:3`, `ladder/run/h_probe_launch.py:522`), the layers contract (`.importlinter:42-50`) forbids the run layer from importing composition, and 4 of the 54 members are composition modules, so a main in the run layer can only cover them by string import | ruled 2026-12-02, heard first-hand by the M2 conductor, in two answers. First the naming principle of row D33, which the conductor read as the recommendation with a series-neutral name for the entry. Then, asked "Name the new pod worker entry `composition.entrypoints.pod_worker`?" because the name is carried in the launch argv and in `entrypoints.env`, the operator answered: "Yes, pod_worker". The entry module is `entropic_substrate.composition.entrypoints.pod_worker` |
| D32 | the rule for the 22 direct non-member imports of the checkpoint members (opened 2026-12-02, door question 4) | the operator rules the rule, the conductor applies it and shows the table before the door commit. A module is a member when its bytes can change an artifact this reader writes or admits, or the numbers a resumed run computes. It is a recorded exclusion, with its reason in code beside the manifest, when it is only a port or a names-only vocabulary, logging or a tracking mirror, transport of bytes already addressed by digest, or host-side values off the read path. A standing test recomputes the set and fails on a module that is neither. Measured: 22 distinct modules, 64 import edges, none from the source reader's seven `[M, AST at bc948588]` | ruled 2026-12-02, heard first-hand. The operator's words: "4. aligned with recs" |
| D33 | **R27, neutral names** (ruled 2026-12-02, for the whole sprint): which files keep series branding | the operator's words, heard first-hand by the M2 conductor in answer to door question 3: "the whole point of the refactor is to archive or delete the old branded filenames or rename them so that their platform agnostic where branding need not apply for instance \*-series would apply or need to keep its branding for say h-series specific work but probe_launch goes generic. Does this help? communicate this need to the top level agent as well please so we're on the same page for the duration of the refactor sprint." Shown a table of the conductor's reading, the operator answered in the sprint-tracking session, relayed and not heard first-hand by the M2 conductor: "Bingo, the timing of the generic naming is left to you decide, more so by the end of the refactor, the idea is to have ideally dead code isolated and pending removal by end of session with a delete, and from a fresh repo perspective, all code migrated into the organization discussed in the plan, with new files used across the src/ or old files renamed into the new generics format/naming convention per workspace. That help?" Asked whether "end of session" there means the end of the refactor or of each horizon, the operator answered, relayed the same way: "end of the refactor, not per horizon. You got it right, that's a miss on my part." | ruled 2026-12-02. **The reading that binds later horizons, the agents' words and not the operator's:** every file a horizon creates or lands in the kernel, the platform or the composition root carries a series-neutral name; branding (h, d1, e) stays only on series-specific science in a series member; an existing branded platform file takes its neutral name when it lands at its final address in the horizon that owns the move, which is R14's rename once as it lands; when a rename happens is the conducting agent's call inside its touch set, and it is reported; the end state is the operator's: at the closing tip a fresh clone shows the plan's organization under neutral names, with dead code isolated and then removed by an explicit delete. This is not a licence to rename outside a horizon's touch set |
| D34 | the membership table under D32, shown before the door commit (opened 2026-12-02 by the M2 design gate, run `wf_e3b09477-f6a`) | three of the 22 become checkpoint members, so that family is 57 and the source family stays 7: `core.probe.predictive_probe` (its `ProbeConfig` fields build the admitted record schema), `core.probe.predictive_score_gain` (its arithmetic produces written numbers; FOR-1596 had moved it out of a member as a de-duplication), `ladder.capture.custody.fineweb` (its revision pin is checked and written). The other 19 are recorded exclusions in six categories: logging 2, tracking mirror 4, port 2, names-only vocabulary 3, transport of digest-addressed bytes 4, host-side value 4. Tie-break applied to every row: a value or rule in a module's own bytes that decides an artifact or computed numbers makes it a member; a fact of the executing host that members record as observed does not. Exclusion rows enter no digest; each run still attests its whole source tree against its commit | ruled 2026-12-02, heard first-hand by the M2 conductor. The operator's words: "Approved! that helps a ton. The role change blindspot is a gotcha though, so how can we guard against that?" |
| D35 | the guard against an excluded module's role changing later (opened 2026-12-02 by the operator's question in D34) | three guards on the exclusion rows, none of which enters the reader identity or voids evidence. G1, the use-surface pin, on every row: the row lists the exact names members bind from the module, a test recomputes the list from the member files and fails on a difference in either direction, and a member that binds an excluded module as a whole is refused. G2, the kind check, on port and names-only rows: a bound name must be a Protocol, or a literal constant, a `Literal` alias or an enum with no methods; the kernel value module's row is the one named exemption. G3, the review digest, on exactly four judgment rows (`ladder/run/worker/hardware.py`, `ladder/capture/resource/resource_meter_runtime.py`, `ladder/run/campaign/d1_operator_values.py`, `ladder/run/worker/d1_predecessor_loader.py`): the row carries the file's digest as last reviewed, and a byte change asks for a dated re-review under D32. A re-review that concludes MEMBER goes to the operator. Accepted residue: a behaviour change under an unchanged name in the ten clear rows | ruled 2026-12-02, heard first-hand. Asked "Add the three role-change guards to the door slice?" with "Only the first two" as the alternative, the operator answered: "Yes, all three" |
| D36 | how the shared namespace is built while the image is frozen (opened 2026-12-05 by the M3 pre-gate measurement; answers preflight question Q7) | PEP 420: `src/entropic_substrate/__init__.py` is deleted, the version lives in `pyproject.toml` only, and `kernel/runtime/paths.py`, an exclusion row and not a reader member, stops reading the package root's `__file__`. The `logger-smoke-image` recipe gains one empty read-only mount over the image's installed copy of the package. Measured `[M, 2026-12-05, the pinned image of docs/deploy-h100.md:12, one container at a time]`: with the trunk tree mounted the image imports `/app/src/entropic_substrate`; with a tree that has no root `__init__.py` it imports its own installed copy under `dist-packages`, ignores the mount, fails to find `kernel.identity.reader_manifest` and loads a stale `ladder.run.worker_command`; with the empty mount over that copy it imports the mounted tree and `scripts/logger_smoke.py run --status active` passes twice. Not chosen: deferring the image smoke until M12's fresh image with the host smoke as substitute; an identical `__init__.py` in every sharing member, under which a module deleted from the tree would resolve silently to the image's stale copy | ruled 2026-12-05, heard first-hand by the M3 conductor. Asked "The frozen image ignores a mounted namespace tree (measured). How should the shared namespace be built so the image logger smoke stays truthful?", the operator answered: "PEP 420 plus a mask mount (Recommended)". The image itself is not rebuilt or re-pinned; the freeze of R12 and R25 stands |
| D37 | the first M3 edit of `.pre-commit-config.yaml` under D23 (opened 2026-12-05) | change the basedpyright hook's pattern at line 148 from `files: ^(src/entropic_substrate/\|scripts/)` to `files: ^(src/entropic_substrate/\|packages/[^/]+/src/\|scripts/)`, so the commit hook also fires on member source; `tests/repo/test_scope_patterns.py` requires the pattern to match every member row | ruled 2026-12-05, heard first-hand by the M3 conductor. Asked "Hook file ask (D23): may I change line 148 of .pre-commit-config.yaml from `files: ^(src/entropic_substrate/\|scripts/)` to `files: ^(src/entropic_substrate/\|packages/[^/]+/src/\|scripts/)`?", the operator answered: "Yes, that one line (Recommended)". That one line, once, as a conductor commit; every other hook file edit is still its own ask |
| D38 | the image build context after the workspace table (opened 2026-12-09 by the integration gate check of run `wf_8800a02a-bf2`, reproduced by the conductor with uv 0.11.6: the project install at `Containerfile:75` exits 0 at `e7d39e21`, exits 1 at `bdcdc9bb` with "`entropic-kernel` references a workspace in `tool.uv.sources` ... but is not a workspace member", and exits 0 once the context holds `packages/`) | full cut inside slice 1b (FOR-1893): one line `COPY packages/ ./packages/` before the project install; `packages` joins the source attestation table in both statements (`scripts/h_probe_bootstrap.py` and `ladder/run/worker/hardware.py`) with their pins; the test that ties the `COPY` list to that table is pulled forward from slice 4 (FOR-1896); `hardware.py` is a judgment row, so its change takes a dated re-review under D32 and D35 and moves no reader identity digest. Text only: no image is built, pulled, re-pinned or published and no pod is created, so R12 and R25 are untouched. The gap that stays open, members copied but not importable in a built image, is FOR-1899 behind a standing placeholder test, owned by M4. RETRACTED 2026-12-09: the conductor's "the image's dependency layer is unaffected", read as a claim about the whole build; it was measured for the export step at `Containerfile:57` only | ruled 2026-12-09, heard first-hand by the M3 conductor. Asked "The workspace change breaks the image build's install step (Containerfile:75, latent under the freeze, reproduced). The fix is a text-only Containerfile edit with no rebuild or re-pin. How should M3 repair it?", the operator answered: "Full cut now in slice 1b (Recommended)". The grant is this one `Containerfile` line; every other byte of that file is still its own ask |
| D39 | CI's type-check step after the workspace table (opened 2026-12-08 by the slice 1b lane: CI ran `basedpyright src scripts` while the local recipe ran it bare, so `[tool.basedpyright] include` reached the members locally and CI read none) | `.github/workflows/ci.yaml` line 87 changes from `uv run --no-sync basedpyright src scripts` to `uv run --no-sync basedpyright`; `tests/repo/test_suite_tiers.py` pins both command lines bare, shown RED before the edit and RED again with a path planted on the local recipe | ruled 2026-12-09, heard first-hand by the M3 conductor. Asked "May I change .github/workflows/ci.yaml line 87 from `uv run --no-sync basedpyright src scripts` to `uv run --no-sync basedpyright`, so CI type-checks the workspace members?", the operator answered: "Yes, that one line (Recommended)". Landed as a conductor commit, `f07a436b`; every other CI file edit is still its own ask |
| D40 | The image's import path once a member holds code (opened 2026-12-10 by the M3 conductor while preparing slice 3: the spec loader is the first code in a workspace member, and `tests/repo/test_image_member_import_gap.py` goes red the moment a member holds code the image can neither install nor reach) | the one line `ENV PYTHONPATH=/app/src` in `Containerfile` gains the seven member source roots, each as `/app/packages/<member>/src`, in member-table order; no other byte of the file, no build, no re-pin. Measured by the conductor in a scratch build context (uv 0.11.6, at `b9e7375b`): with that path all seven roots resolve and the project install writes nothing under `packages/`, so the source attestation still matches; installing the members instead writes `egg-info` under an attested prefix. The line fixes the next image built from the file. The image pinned in `docs/deploy-h100.md` was built 2026-10-28 and still carries `PYTHONPATH=/app/src` (`podman image inspect`, nothing run), so FOR-1899 narrows to the pinned image's half and stays open for horizon M4 | ruled 2026-12-10, heard first-hand by the M3 conductor. Asked "May I add the seven member source roots to the Containerfile's PYTHONPATH line?", the operator answered: "Yes, that one line". Every other `Containerfile` byte is still its own ask. One more was asked and granted the same day: asked "May I also correct the Containerfile comment above COPY packages/, comment text only?", the operator answered: "Yes, comment only"; the sentences there that called the members not importable in this image are retracted in place with a dated line, by a conductor commit above the slice 3 hand-off. Same day, asked "Repair the export-stage child fall-through (FOR-1898) inside M3?", the operator answered: "Repair in M3"; FOR-1898 is a lane of this horizon |

Rulings are recorded here, in this file, on the commit that records them; chat is transport.
