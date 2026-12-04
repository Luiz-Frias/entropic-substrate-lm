# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## North star

Build and test a **codec-separated hierarchical latent predictor** that generates text by
predicting the next continuous chunk representation in a sequence. A boundary encoder
constructs latent vectors or sets of vectors from observed text; the main Transformer or
state-space spine advances on that chunk sequence; a local decoder realizes predicted
latents as text. Start with declared sentence boundaries. Paragraph, document-context,
learned-boundary, and recursive levels must earn their value through controlled experiments.

The deployment destination is roughly **500M total parameters, with an upper design envelope
of 1B**, counting every deployed encoder, spine, and decoder parameter once. Training-only
teachers, external pretraining data, and resource costs are accounted for separately. This
is a target, not a measured capability, resource quote, or spending authorization.

Latents remain continuous rather than being forced through an alphabet-sized probability
state. Future laws may induce Fisher geometry for their dynamics, but sensitivity to output
change is not itself evidence of useful prediction. Compare signed predictive improvement,
off-target disturbance, information preservation, and measured resources separately.
Codec separation is an architectural contract; codec equivariance and a meaningful
predictive manifold remain hypotheses to test, not assumptions.

The approved construction tests sentence-vector normalization and spine normalization as
independent 2×2 axes. A magnitude-preserving carrier must not contain a hidden final UnitNorm
or RMS overwrite. No probability-floor/square-root substitution is permitted in the main
latent path. The law is directional plus log-magnitude, with unused magnitude integrated out
for the spherical interface; its Fisher pullback shapes updates rather than becoming state.
Normalization, density, and Fisher math establish their own FP32 computation islands.

The forward contract is `docs/hierarchical-latent-predictor.plan.md`, linked from
`docs/architecture.md`. Existing E-series evidence and D-series construction/registration
identities keep their original scope. The old D-ladder is retained as mechanistic groundwork,
not relabelled as an implemented or scientifically validated chunk-level generator.

## Horizon

**Frozen 2026-11-27.** H1 and every later stage wait until the platform refactor closes (ruling
R12). The freeze, what enforces it and how it lifts are in "Platform refactor initiative" below.

The programme is complete only when a model within the declared deployment envelope has
reproducible generation and held-out evaluation, and each retained mechanism has its own
controlled evidence. The approved H0–H5 itinerary is run in sequence; a stage is sufficient
only when its exit below is filed, and no stage may borrow eligibility from an earlier one.
Stages may narrow or retire mechanisms; the final model need not contain every proposed one.
The 2026-10-26 review (`docs/reviews/2026-10-26-hypothesis-understanding.md` for the thesis,
`docs/reviews/2026-10-26-systems-checklist.md` for the source audit) orders the infrastructure
each stage needs before its confirmation; that order binds here. H2 and H3 are the scientific
center; a useful hierarchy without useful Fisher consumption is a legitimate narrower outcome.

- **H0, complete tracer.** Done enough when one causal sentence-level encoder → predicted
  latent → text decoder path generates multiple continuations without access to future target
  latents, survives checkpoint/resume, and traverses capture, fresh-session analysis, arm-blind
  review, filing, and an explicit gate on one lineage. Posture 2026-10-26: both carriers
  completed 1K-step runs with completion receipts, a declared pause at global 500 resumed to
  1000, and the K1–K7 check suite passes inside the image regime; filed `tracer_complete`
  after two arm-blind review rounds (`docs/h0/verdict-final-probe-2026-10-26.md`).
  A passing forward call or teacher-forced reconstruction alone is not completion.
- **H1, preservation.** Done enough when the declared 2×2 of sentence-vector and spine
  normalization runs as a factorial with actual codec sharing, observation admission, an
  excluded pilot, pilot-powered seed planning, independent review, filing, and successor
  eligibility per cell. Gate before confirmation: the independent detail-preservation
  instruments (entities, numbers, negation, relations, order) exist and are validated, or the
  planned exit is revised before registration. Numerical rank is not detail preservation.
  The open scientific choices in `docs/h1/preregistration-skeleton.md` are operator-owned.
- **H2, predictive value.** Done enough when hierarchy and future-law supervision have
  separate conclusions. Gate: a boundary-matched flat byte control and a hierarchical
  language-only arm exist beside the future-law arm, effects are separated by design, and any
  theory-dependent interaction is registered before the run.
- **H3, geometry.** Done enough when Fisher consumption shows signed observable benefit and
  measured off-target disturbance against the isotropic member within every eligible
  construction, with resources measured. Gate: the signed-benefit and disturbance instruments
  exist; sensitivity, solve correctness, and component influence are not benefit.
- **H4, interface and scale.** Done enough when coupled permutation correctness, separate
  paired recoded training, and a larger Transformer study show which conclusions transfer.
  Gate: newly powered regimes, with shared-configuration and equal-budget fair-tuning lanes kept
  separate, and explicit resource quotes before spend.
- **H5, deployment.** Done enough when the retained model near 500M total parameters meets
  registered prediction, fidelity, rollout, and resource criteria under an independently
  reviewed verdict. Gate: the same transfer and resource-envelope instruments as H4, quoted,
  not estimated.

Each scientific stage requires excluded pilots, a committed preregistration, a pilot-powered
paired seed matrix, authoritative capture, fresh-session analysis, arm-blind review where
possible, and filed decisions. Retain the agreed 95% familywise decision standard, secondary
3-sigma report on the same sealed data, and 90% planned-power target. Exact estimands, margins,
corpus, sampling laws, and new construction identities must be sealed before confirmation.
The target parameter count does not authorize a GPU run or fix a training-data budget.

Reuse existing numerical and evidence machinery only after verifying the new composition.
Do not infer new-stage eligibility from old E/D results or local test fixtures. Preserve
registered collapse as valid negative evidence and unexpected invariants as execution defects.
The `Auditable compute-to-quality telemetry` dependency is reused, not duplicated. Quantum
hardware, topology capstones, and unregistered modality expansion are not implied by this goal.

## Platform refactor initiative (2026-11-27)

The operator ruled on 2026-11-27 that the platform refactor runs before H1 resumes (ruling R12).
This section is that initiative's own north star and horizon. The repo north star and horizon
above are unchanged and still govern the science; this initiative changes how the code is
packaged, never what is claimed. The plan of record is
`docs/plans/series-plugin-topology.plan.md`, section "Rung seven", and where this section and
that one disagree the plan governs. Nothing here authorizes a pod, spend, a tag, a merge or a
push to `main`.

### North star

Turn the monolith `src/entropic_substrate` into a uv workspace in which the training machinery
is a liftable platform and each experiment series is a plugin.

- **One of each.** One training engine, one checkpoint custody, one pod machinery, one capture
  path, one observability plane and one evidence protocol, each owned once by the platform. A
  series supplies scientific adapters and nothing else: no step loop, no checkpoint I/O, no pod
  code (R4).
- **A library for training machinery, not for this repo's series** (R6). The platform owns what
  sits around the optimizer step: admission, launch, custody, telemetry, capture and evidence.
  Its ports are named by what a training harness needs, never by E, D or H.
- **Two liftable roots.** `entropic_kernel` imports the standard library only.
  `entropic_platform` depends on no other workspace member than the kernel. Neither ever imports
  `entropic_substrate`; that ban is the lift boundary (R14). Core is the series-neutral science
  kit, and the platform never imports it (R13).
- **Series are plugins.** E, D and H implement platform ports and own none. They bind through
  one explicit registry in the composition root, the only place a string import is legal (R2).
- **Evidence does not migrate.** Wire families reset to new names at `-v1` with no read-old
  adapter. Evidence sealed before the refactor replays at the tag `epoch-pre-platform-refactor`
  by the recipe in `docs/identity/replay-recipe.md` (R18).

### Horizon

Done enough when every horizon M0 to M12 in the plan's "Horizons" table has exited and the final
step MF is appended. Each horizon's own exit and oracle are that table's rows; no horizon borrows
an exit from another. The initiative as a whole is sufficient when all of these hold at the
closing tip:

- all three series run through the platform ports, each with its tiny fixture equal through the
  admissible reader (R15);
- one foreign fixture, a LoRA fine-tune of `chronos-bolt-tiny`, runs through the one engine under
  the R21 rubric and the R20 hardware gates;
- the residue and forwarder counts are zero, every import contract goes red under a one-line
  mutation, each member's gate is green from a bare directory, and the lift recipe passes the
  copy test;
- a series prefix (`e`, `d`, `d1`, `h` and their numbered forms) appears in a file name only
  inside that series' own member; every other file carries a series-neutral name; no dead code
  remains, because it is isolated first and then removed by an explicit delete commit before
  the close. Counted at every horizon exit, zero at M12 (R27, plan register row D33);
- the closing identity pin is made and the thread-intact pod comparison of R25 has run, under a
  fresh operator GO with the balance said aloud;
- the plan-versus-actual audit is filed and the freeze is lifted by a filed operator ruling.

The horizon binds: reaching it and continuing because the work is interesting is a violation.
The reach items of R16 are inside it; the X-LoRA spike ends on the kill rule of R22 and never
extends a horizon. Extracting the platform into its own repository, and its real library name,
belong to a later initiative. Findings that do not block drain to the second-pass bucket and are
worked after M12 (R23).

Working state for the horizon in flight lives in `.claude/state/M<N>-LEDGER.md`, untracked by
design: snapshots are appended there while the horizon runs, and the final snapshot is folded
into that horizon's exit record under `docs/plans/measurements/`, which is the tracked copy.

### Freeze

While the refactor's sprint manifest is open, the freeze of R12 and R25 is in force:

- no H1 registration is sealed;
- no H capture is admitted;
- no image is re-pinned;
- no H pod of any kind is created, the DH-34 quote pods included (D14).

Why: the reader identity hashes its member files by name and bytes, and every horizon that
touches a member re-pins it. Evidence sealed under an intermediate identity could not be read at
the next horizon's tip.

`tests/repo/test_freeze_predicate.py` enforces the two rows it can observe in the tree. It goes
red when an `h1-*.dvc` pointer appears under `results/`, when an identity row of
`docs/h1/preregistration-skeleton.md` is filled, or when that skeleton loses its "NOT SEALED"
banner. An image re-pin and a pod are not visible to a test, so they bind through this paragraph:
stop and ask. The one planned exception is the R25 comparison pod at M12, which needs its own GO.

The freeze lifts only by a filed operator ruling at M12, after the closing identity pin. H1 then
resumes from the closing tip in the order given in `docs/h1/shelved-state-2026-11-27.md`.

## Commands

```bash
mise trust && mise install   # pinned toolchain (python 3.12, uv, just, prek, ...)
just setup                   # tools + uv sync --all-groups + prek hooks
just check                   # quality gate: fmt-check + lint + typecheck + unit tests + lint-imports (= CI)
just test                    # every hermetic test, slow included (= what CI runs)
just test-fast               # the same minus `slow`
just test-stage pre-commit   # one hook stage by name; table in scripts/suite_stages.py
just test-all                # unit + integration
PYTHONPATH=src uv run pytest tests/unit/core/geometry/test_kappa_geometry.py::test_name   # single test
just train exp=e1-fisher     # exp ∈ EXPERIMENTS in kernel/runtime/config.py; --tiny for a smoke run
just eval ckpt=models/e3-latest.pt
just download-data           # enwik8 → data/, then: dvc add data/enwik8 && dvc push
just container-build         # podman build (CUDA 12.6 image; deploy: docs/deploy-h100.md)
just pc-ci                   # prek commit + pre-push stages (CI parity)
just ship-it                 # static checks, submit, post step; refuses infra changes
just ship-it-full            # check + live container gate, submit, post step
just give-it-to-God          # R26: scope guard picks the static or the full live gate, submits READY
```

mise loads `.env` into the environment; `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` there
are the R2 S3-protocol credentials the DVC remote needs (remote itself is committed in
`.dvc/config`, bucket `entropic-substrate-lm`). `MLFLOW_S3_ENDPOINT_URL` must be in
`.env` too — `just container-test` preflight-aborts without it rather than failing later
as an opaque boto3 retry-exhaustion error, so a checkout missing it cannot run the live
gate at all. Commit messages are gitlint-checked:
Conventional Commits, title ≤ 72 chars.

## House rules

These live here, inline, rather than in a `HOUSE-RULES.md` imported with `@` —
**measured 2026-08-14: `@`-imports do not expand.** A sentinel placed in an imported
file came back ABSENT from a fresh `claude --print`, while a control question answered
correctly from this file. Whatever an agent must see belongs in `CLAUDE.md` itself.
(`CLAUDE.local.md`: measured 2026-08-14 as NOT loaded by `claude --print`; RETRACTED
2026-10-14, its contents appeared verbatim in a Claude Code desktop session's system
prompt. It is gitignored, so only this checkout sees it; anything every clone must see
still belongs here.)

1. **Publish with `just ship-it` or `just ship-it-full`, never a bare `gt submit`.** The
   live gate is the only thing in this repo that runs the MLflow stack: the tests under
   `tests/live` `skipif` on `MLFLOW_TRACKING_URI`, so with no stack up they **skip rather
   than fail** — reporting success by testing nothing. CI runs no containers either. That
   gap is how the gate went red at `main` and stayed red under a green CI.
   RETRACTED 2026-11-21 (operator ruling): "`ship-it` always runs the live gate". Slim
   `ship-it` runs no containers; `scripts/ship_scope.py` makes it refuse, naming
   `just ship-it-full`, when the stack touches compose, the image definition, dependency
   files, the MLflow adapter or sinks, the container gate, `tests/live`, or the logging
   substrate and the series emission paths (`ship-it-full` also runs the logger smoke inside the
   pinned image). A bot's
   dependency PR passes through neither recipe.
   RETRACTED 2026-11-27 (operator ruling R26, `docs/plans/series-plugin-topology.plan.md`):
   "publish with `just ship-it` or `just ship-it-full`" as the pair the platform refactor
   uses. The sprint publishes with `just give-it-to-God`, which marks the pull requests
   READY. It is one recipe and still two gates: `scripts/ship_scope.py` exit 0 runs the
   static gate, its needs-full exit runs `just check`, `just container-test` and
   `just logger-smoke-image`, any other exit publishes nothing, and only then does it
   submit. The two older recipes stay as the draft-publishing pair; a bare `gt submit`
   stays forbidden. `tests/repo/test_give_it_to_god.py` runs the script with stub tools.

2. **Probe sequentially. Never draw a conclusion from concurrent containers.** The
   podman VM is 4 vCPU / 4 GB. Several MLflow containers booting at once each import
   the full FastAPI/SQLAlchemy stack and all appear to hang — *including a control*.
   This has produced two wrong conclusions already, one of which became a load-bearing
   comment justifying ~110 lines of machinery. One container at a time, always.

3. **Never fix flakiness by raising a timeout or a retry budget.** `sinks.py` and
   `compose.yaml` both carry the measurement showing bigger numbers did not work. Find
   the cause; the symptom taxonomy will keep growing otherwise.

4. **Comments record measurements, with the measurement.** This is why a comment here
   can be *wrong* rather than merely stale — and a wrong measured claim is a defect to
   retract explicitly, in the commit that fixes it, not to quietly overwrite.

5. **TDD is non-negotiable, and guard-teeth prove both arms.** Failing test first. Then
   break the guarded thing and show the test goes RED — a test that cannot fail is not
   evidence. For a guard, prove it is *load-bearing*: the happy path passing does not
   distinguish "the guard worked" from "the hazard never reached it".

6. **Secrets never enter git.** gitleaks runs at pre-commit and pre-push. `gt auth`
   needs a per-user token; it lives in your own gt config or `.env`, never in
   `mise.toml`. `CC_COMMIT_API_KEY` (used by the personal `commit-msg` recipe) likewise.

7. **Upgrading an existing venv across the mlflow → mlflow-skinny swap breaks it.** Both
   distributions own the same `mlflow/` directory, so removing the former deletes files
   the latter still claims — metadata present, package gone, `import mlflow` fails. CI
   never sees it (fresh venv). Fix:
   `uv sync --all-groups --reinstall-package mlflow-skinny`.

`just ship-it` is tracked, so everyone has it. `just stack` / `just commit-msg` are
personal (`justfile.local`, gitignored) because they need an API key.

## Historical E-series architecture

The components below describe retained E-series implementations. The current forward
architecture is the codec-separated predictor above. Status (2026-10-26): the local
generative path is implemented and unit-tested; H0 is filed `tracer_partial` on wave HEpP7g
(`docs/h0/verdict-hepp7g-2026-10-22.md`); the 2026-10-26 final probe on A100 completed both
carriers at 1K steps with completion receipts, paused one arm at global 500 by a declared
pause and resumed it to 1000, and passes the K1-K7 check suite inside the image regime; it is
filed `tracer_complete` after two arm-blind review rounds (`docs/h0/verdict-final-probe-2026-10-26.md`). The
2026-10-26 reviews under `docs/reviews/` bind the thesis and the per-stage readiness.

Three swappable components under a standard decoder-only transformer, selected per
experiment by `configs/*.yaml` (init × block × norm) — `docs/architecture.md` is the
authoritative version:

1. **Substrate init** (`core/substrate/fisher.py`) — √p of Laplace-smoothed next-byte transition
   rows → points on S²⁵⁵ ∩ ℝ₊, lifted 256→`d_model` by a fixed semi-orthogonal QR map.
   Control arm: uniform-random unit vectors. This is the only thing E1 varies.
2. **Backbone** (`core/substrate/blocks.py`) — nGPT-style: all embedding-dim vectors unit-norm,
   affine-free `Norm()` as the retraction step, residual `h ← Norm(h + α(h_block − h))`
   with learnable eigen-learning-rates. Optimizer stays plain AdamW; geometry lives
   entirely in the forward pass. This is the E2 swap.
3. **κ-attention** (`core/substrate/blocks.py`) — the novel artifact (redesigned 2026-08-11, design
   record in `docs/e-3-instruction.md`): per-head attention logits `−d_κ(q,k)²` with one
   learnable clamped curvature per head (init spread −1/0/+1); E2 is the exact κ=0 member
   (softmax shift-invariance), heads are the mixture-over-geometries. The earlier
   `GatedKappaNorm` (now beside `build_norm` in `core/substrate/blocks.py`; the
   `core/geometry/kappa_norm.py` module was retired in p14-t-core, FOR-1597, landed as 3648a00)
   is retained but measured radially-annihilated (`≡ UnitNorm`,
   pinned by regression test — curvature is relational and cannot act on a single point at
   a chart origin under a unit-norm contract). The anchored arms `e3-anchor` (per-head κ +
   global asymmetric anchors) and `e3-vantage` (global κ + per-head anchors; attribution
   ablation) are code-ready but execution-gated on the E3 readout: per-head κ divergence.
   Symmetric anchors are exactly null (isometry) — pinned by test. `core/geometry/kappa.py` implements the
   κ-stereographic primitives directly; the geoopt submodule is a **test-time oracle
   only**, never a runtime dependency.

**Non-negotiable numerics:** all geometric math runs in FP32 inside
`torch.amp.autocast(enabled=False)` blocks regardless of surrounding bf16 autocast; κ is
clamped and inputs are projected into the component domain with a boundary epsilon before
any map; the load-balance loss must stay finite and gradients must reach κ (unit-tested).
`references/holobyte/holobyte.py` demonstrates the failure mode this prevents.

**Data flow:** enwik8 is DVC-tracked in `data/` (pointer `.dvc` files are git's half of the
contract — `data|models|results/*` are gitignored *except* `*.dvc`); FineWeb-Edu is
streamed, never local. `historical/e_series/train.py` writes `results/*.jsonl` (nats/byte, κ
trajectories, gate histograms) and `models/*.pt` checkpoints; both sync to the R2 remote via
`dvc push`. Both are read back through validated readers, because both feed gates:
`ladder/capture/reader/telemetry.py` is the only admissibility predicate for `results/*.jsonl`
(shared by the CLI preflight and `scripts/run_ladder.sh` — inadmissible telemetry raises, it
never returns an empty value), and `kernel/runtime/checkpoint.py` stamps/checks
`format_version` on `models/*.pt`. See `docs/architecture.md` for why an unversioned `tau` is
refused rather than guessed.

**Tests** (`tests/`, tier folders `unit` / `repo` / `integration` / `architecture` / `e2e` / `fault` /
`live` / `identity`; the folder says the kind. RETRACTED 2026-11-28: "pytest markers `unit` / `integration`"
as the selectors. The `unit` marker is gone; `slow` marks cost, `integration` marks a need for a
DVC payload or the live stack, and gates select through `scripts/suite_stages.py`) check the vendored κ-math
against geoopt and pin the numerics invariants above.
