# m2-s2-identity-door (FOR-1818): the reader identity door

Slice 2 of horizon M2 (umbrella FOR-1731). Arch mode. It owns the door `reader-identity-door-v1`
and the contracts `string-import-ban` and `non-member-import-review`. Every anchor below was
measured by the conductor on 2026-12-02 by AST or by the grep named beside it, at trunk tip
`bc948588f383abeea61216b7860553dbf7f9eb03`. The trunk has since moved to
`ea7de7d42ba288329f475208e8b651fa96d6aa32` (pull request 477: the import rewriter, its tests
and the plan's R26 row only), and this stack is rebased onto it; no anchor below sits in a file
that merge changed. Slice 1 (FOR-1817) sits below this slice in the stack and touches none of
the files named here except the attestation table noted in contract row 8, whose anchors were
re-measured at the rebased slice 1 tip. Anything not measured is written as a question for
recon.

## Why

The two H readers build their own identity by string-importing every member and hashing
`name:digest` (`ladder/run/checkpoint.py:136-147`, `ladder/capture/capture.py:40-52`). Four of
the checkpoint reader's members are composition modules, so the run layer reaches up through a
string import that the layers contract (`.importlinter:42-50`) cannot see. Every later horizon
moves reader members; while the identity is built this way each move breaks it by name and by
bytes with no single place that states what is bound. This slice makes membership a typed value
each layer declares, composes it once at the composition root, hands the result to the readers,
and bans string imports everywhere else. The plan's exit for M2 and its oracle are the
acceptance list of this slice.

## Rulings (operator, 2026-12-02; settled contract, do not re-raise)

Recorded with the operator's words in `docs/plans/series-plugin-topology.plan.md`, register
rows D29 to D33.

- **D29, what each artifact binds.** Each artifact keeps what it binds today. One frozen
  `ReaderIdentity`, composed once at the composition root, carries two families with their
  memberships unchanged: 54 files for the checkpoint reader, 7 for the source reader. The id
  written into an artifact still hashes the regime strings: Python and torch for a checkpoint,
  Python and pysbd for a source capture. The test pins ONE regime-free manifest digest; the
  per-regime tables leave the test. A union identity and an id without the regime were both
  offered and not chosen.
- **D30, names.** `reader-manifest-v1` is the family of the pinned regime-free digest.
  `reader-identity-checkpoint-v1` and `reader-identity-source-v1` are the families of the ids
  written into artifacts. The artifact schemas `h-training-checkpoint-v2` and
  `h-source-capture-v2` keep their names in this slice.
- **D31, pod worker entry.** A thin entry module
  `entropic_substrate.composition.entrypoints.pod_worker` composes the identity and calls the
  existing worker main with it. The launch string and the `scripts/entrypoints.env` value
  change to that name once, here.
- **D32, the rule for direct non-member imports.** A module that a member imports directly is
  itself a member when its bytes can change an artifact this reader writes or admits, or the
  numbers a resumed run computes. It is a recorded exclusion, with its reason in code beside
  the manifest, when it is only a port or a names-only vocabulary, logging or a tracking
  mirror, transport of bytes already addressed by digest, or host-side values off the read
  path. A standing test recomputes the set and fails on a module that is neither. The conductor
  applies the rule and shows the operator the table BEFORE the door commit.
- **D33 (R27), neutral names.** Every file, identifier, test name and message this slice
  creates is series-neutral: no `h_`, `d1`, `probe` or series letter. No existing file is
  renamed or moved in this slice; an existing branded platform file takes its neutral name in
  the horizon that owns its move. `scripts/rewrite_path_refs.py` stays dry run only.

## Measured state

- Checkpoint reader: `_READER_MODULES` at `ladder/run/checkpoint.py:78-133`, 54 dotted names,
  sorted: composition 4, core 22, kernel 2, ladder 26. Label `_READER_IDENTITY_LABEL =
  "h-checkpoint-reader-v2"` at `:53`. `_reader_identity()` at `:136-147` hashes
  `(label, python_version(), str(torch.__version__), *"name:digest")` through
  `core.sentence.records.content_identity` (`records.py:8-10`: SHA-256 of
  `json.dumps(parts, ensure_ascii=True)`).
- Source reader: `_READER_MODULES` at `ladder/capture/capture.py:29-37`, 7 names, NOT sorted,
  all among the 54. `_reader_identity()` at `:40-52` hashes
  `("h-source-reader-v3", python_version(), metadata.version("pysbd"), *"name:digest")`.
- File bytes are read through `kernel.artifacts.read_d1_artifact_bytes`
  (`kernel/artifacts.py:183`).
- The identity is written and checked in four places only: `checkpoint.py:276` (written into
  the checkpoint row as `reader`) and `:320` (refused on mismatch); `capture.py:104` (written
  as `reader_id`) and `:189` (refused on mismatch).
- String-import call nodes in the tree (AST, `import_module` and `__import__`):
  `checkpoint.py:139`, `capture.py:44`, `tools/regime_rows.py:51`, and
  `scripts/logger_smoke.py:113`, `:122`, `:129`. `importlib.metadata` is not a string import.
- Importers under `src` (`grep -rlw`): `save_checkpoint` 4 files, `load_checkpoint` 5,
  `read_prepared_corpus` 10, `write_prepared_corpus` 3, `checkpoint_metadata` 3, each count
  including the defining file. Under `tests`: 11, 5, 5, 7 and 1 files.
- Direct first-party imports from checkpoint members to non-members: 22 distinct modules, 64
  edges (AST; the script is the conductor's `m2/measure.py`). From the source reader's seven:
  none. The 22: `core.probe.predictive_probe`, `core.probe.predictive_score_gain`,
  `kernel.runtime.logging`, `kernel.runtime.paths`, `ladder.capture.adapters.composite`,
  `ladder.capture.custody.fineweb`, `ladder.capture.ports.metric_sink`,
  `ladder.capture.ports.run_descriptor`, `ladder.capture.reader.sinks`,
  `ladder.capture.resource.resource_meter_models`,
  `ladder.capture.resource.resource_meter_runtime`, `ladder.register.h_preservation`,
  `ladder.run.campaign.d1_operator_values`, `ladder.run.h_metric_extractor`,
  `ladder.run.pair_run_tags`, `ladder.run.transport.d1_dvc_remote_config`,
  `ladder.run.transport.d1_trainer_mailbox_contracts`,
  `ladder.run.transport.d1_trainer_object_transport`,
  `ladder.run.transport.d1_trainer_s3_object_adapter`,
  `ladder.run.worker.d1_predecessor_loader`, `ladder.run.worker.hardware`,
  `ladder.run.worker_log_events`.
- Test paths inside member files: `ladder/run/admission.py:6`, `checkpoint.py:51`, `:71`,
  `ladder/run/codec_handoff.py:24` (grep for `tests/` over the 54 files).
- The pod worker's process main is `entropic_substrate.ladder.run.worker_command`:
  `scripts/entrypoints.env:3`, the launch argv at `ladder/run/h_probe_launch.py:522`, `main` at
  `worker_command.py:484`, a `__main__` block at `:490`. `worker_command` is a member;
  `h_probe_launch` is not. The string is pinned in
  `tests/unit/composition/entrypoints/test_cli_surface.py:73`, `:89`, `:103`,
  `tests/unit/ladder/run/test_h_probe_launch.py:198`, `:301`,
  `tests/repo/test_observability_conformance.py:182`,
  `tests/support/observability_conformance_config.py:93`, and named in a docstring at
  `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py:303`.
- The layers contract `.importlinter:42-50`: composition above historical above ladder above
  core above kernel. The kernel imports torch in one file only,
  `kernel/runtime/checkpoint.py`.
- `kernel/identity/` holds `d1_primitives.py` (`canonical_json` at `:65`, `canonical_digest` at
  `:76`) and `factory_attestation.py`. `composition/__init__.py` is empty.
- The door test is `tests/unit/core/observation/test_identity_epoch.py`: frozen tuples at
  `:878` and `:896`, the label at `:894`, `_CHECKPOINT_REGIME_TABLE` at `:974`,
  `_SOURCE_REGIME_TABLE` at `:1003`, the digest tests at `:1064` and `:1076`, the
  unmeasured-regime class at `:1089`. The tool's control is
  `tests/unit/ladder/capture/test_regime_rows.py`.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **A kernel value.** A new series-neutral module under `kernel/identity/` holds the frozen
   value types: a per-layer reader manifest and the composed `ReaderIdentity`. It imports the
   standard library and kernel modules only; it never imports torch, pysbd, core, ladder or
   composition. It states its canonical encoding explicitly and a golden vector pins it.
2. **Each layer declares its own manifest in code.** `composition`, `core`, `kernel` and
   `ladder` each own one manifest module that names that layer's reader members and, per
   member, the families it belongs to. A layer names only its own files. Membership is exactly
   today's: the union is the 54 names, the source family is the 7. Order is stated, not
   incidental. The manifest modules and the kernel value module are NOT members: D29 keeps
   membership unchanged, and their content already enters the digest as data.
3. **The root composes once.** One function in the composition layer composes the four
   manifests in one fixed order into one frozen `ReaderIdentity`. The regime strings are
   measured at the root and passed in. The value exposes the regime-free `reader-manifest-v1`
   digest and the two written ids. `reader-identity-checkpoint-v1` hashes its family label,
   the Python and torch strings and the name and digest of each of ITS members;
   `reader-identity-source-v1` hashes its label, the Python and pysbd strings and the name and
   digest of each of ITS seven. A source id does not move when a checkpoint-only member
   changes, and a checkpoint id does not move when the pysbd string changes.
4. **The readers are handed the identity.** `save_checkpoint`, `load_checkpoint`,
   `write_prepared_corpus`, `read_prepared_corpus`, and `checkpoint_metadata` if it reads the
   id, take the identity as an explicit required parameter. Both `_reader_identity()`
   functions, both `_READER_MODULES` tuples, `_READER_IDENTITY_LABEL` and both `import_module`
   imports are deleted. Every caller between a composition entry and those functions passes
   the value explicitly. No module-level holder, no default that composes, no import of
   composition from a lower layer, no environment variable.
5. **Zero string imports outside the composition root.** An architecture test finds no
   `import_module` or `__import__` call node in any file under `src/` outside
   `src/entropic_substrate/composition/`, and none under `tools/`. `scripts/logger_smoke.py`
   keeps its three, as a named exclusion in the test with its reason (a registry-driven smoke
   harness outside `src`, outside this horizon's touch set); a new string import anywhere
   under `scripts/` fails the test.
6. **Non-member import review (D32).** The table of recorded exclusions lives in code beside
   the manifests. A standing test recomputes, by AST, every direct first-party import a member
   makes; it fails when a target is neither a member nor an exclusion, and when an exclusion is
   no longer imported by any member. Each of the 22 modules above is classified under D32 from
   how members USE it, not from its docstring.
7. **One regime-free pin.** The door test pins the manifest shape (families, layers, members,
   order) and ONE `reader-manifest-v1` digest. The regime tables, the per-regime digest tests
   and the unmeasured-regime class go. Golden vectors pin the two written-id functions on fixed
   inputs. The pin literal is conductor work: the lane leaves the named placeholder
   `PIN-PENDING-CONDUCTOR` and never writes a digest.
8. **Pod worker entry (D31).** `composition/entrypoints/pod_worker.py` composes the identity
   and calls the worker main with it. `h_probe_launch.py:522` and `scripts/entrypoints.env:3`
   name the new entry. Slice 1's table follows, as this slice's one value change in it, and
   three places move together (measured at the rebased slice 1 tip): row 0's required tuple
   of `SOURCE_ATTESTATION` (`scripts/h_probe_bootstrap.py:24-31`); the required-set literal in
   the value pin `test_the_attested_values_are_the_ones_the_pod_was_built_against`
   (`tests/unit/historical/d_ladder/test_h_probe_bootstrap.py:410`); and the two
   `endswith("worker_command.py")` filters in that file (`:62` in the fixture, `:337` in
   `test_required_h_worker_path_matches_entrypoints_env_h_worker_module`), which otherwise
   compare an empty list and go red. Run directly, the old module no longer starts a worker
   without an identity: its `__main__` block is removed or refuses by name. No launch schema
   changes.
9. **Test paths leave member files.** The four lines above go, and a standing test fails when
   any member file contains a path under `tests/`.
10. **The tool follows the door.** `tools/regime_rows.py` loses its string import and its
    pre-reset labels; it prints the manifest digest and, for regime strings passed in, the two
    written ids, by calling the same composition function the root uses.
    `tests/unit/ladder/capture/test_regime_rows.py` keeps its control: fed the local regime,
    the tool reproduces the live identity exactly.

## Questions the design gate must answer in ONE pass

Enumerate every unruled corner you can see; a one-row DECISION with other corners visible is a
gate defect. A corner that moves no frozen contract and writes no false status is ruled by you
as a constraint. A corner that would change what an artifact binds, a family name, the entry's
module name, or a file outside this slice's reach is a DECISION.

- How a manifest references its members with no string import: real imports of the member
  modules, or package-relative file names resolved from the declaring package's own
  `__file__`. Weigh import cycles, cold import time, type checking and what a typo does.
- The exact bytes hashed for `reader-manifest-v1` and for each written id, as a canonical
  structure, so the conductor can pin it and M3 to M12 can reproduce it.
- How the torch regime string is measured without making a source-only entry import torch,
  and whether `metadata.version("torch")` equals `str(torch.__version__)` on this host's build
  and on the `+cpu` build CI runs. Measure; do not assume.
- The full call chain from each composition entry and each process main to the four reader
  functions, as a table: which signatures gain the parameter. Recon lists the importers above;
  you rule which carry the value and which construct it.
- Whether the host-side mains `ladder/run/worker/h_probe_command.py` and `h_probe_stop.py`, and
  `composition/wiring/h_tiny_tracer.py`, reach a reader function, and what each needs.
- **The D32 table, all 22 rows:** for each module, the members that import it, what they use
  it for (names imported, call sites), the verdict under D32 and the reason category. Return
  the table in full in your constraints whatever the verdicts are. Any row whose verdict is
  MEMBER changes what the checkpoint reader binds: mark it, because the operator sees the
  table before the door commit.
- Where the exclusion table and the import-review test live, and what a stale row does.
- Which docstrings and comments in members name `_READER_MODULES` or the old labels and so
  become false (`admission.py:21`, `pair_run_tags.py:4`, `host_pair_verifier.py:23`,
  `worker_log_events.py:7`, `worker/h_probe_log_events.py:8`,
  `capture/reader/mlflow_aggregate.py:13` by the conductor's grep), and which of those files
  are members.

## Touch-set

- `src/entropic_substrate/kernel/identity/**` (new value module)
- one new manifest module in each of `composition/`, `core/`, `kernel/`, `ladder/`
- `src/entropic_substrate/composition/**` (the compose function, `entrypoints/pod_worker.py`,
  the four member CLIs as callers)
- `src/entropic_substrate/ladder/run/checkpoint.py`, `ladder/capture/capture.py` (hub files)
- every member and non-member under `src/` on the call chain to the four reader functions
- `src/entropic_substrate/ladder/run/h_probe_launch.py` (the argv string only)
- `scripts/entrypoints.env` (one value), `scripts/h_probe_bootstrap.py` (one table value)
- `tools/regime_rows.py`
- `tests/unit/core/observation/test_identity_epoch.py`,
  `tests/unit/ladder/capture/test_regime_rows.py`, the test and support files that pin the
  worker string, the tests of every changed signature, new tests under `tests/architecture/`
  and beside the new modules
- `docs/identity/read-old-table.md` and `docs/h1/preregistration-skeleton.md`: conductor edits
  in the door commit, never the lane's

Not touched: the save and load bodies of `checkpoint.py` beyond the id field and the new
parameter (M7's part); artifact schema names; any file move or rename; `.importlinter`,
`.pre-commit-config.yaml`, `Containerfile`, `compose.yaml`; `scripts/suite_stages.py`,
`scripts/member_table.py` and `tests/repo/test_collected_floor.py` (slice 3 and the conductor);
`.claude/workflows/` and `docs/plans/` (conductor-owned).

## Guard teeth (mutation, each RED for its own reason, each restored byte-identical)

The first three are the plan's oracle and are the minimum.

- change one byte of a member in both families (`core/sentence/records.py`): the pin goes RED
  and both written ids move;
- change one byte of a checkpoint-only member (`ladder/run/runner.py`): the pin goes RED, the
  checkpoint id moves, the source id does NOT;
- edit the manifest shape: drop one member row, then change one member's family: the shape
  test names the difference and the pin goes RED;
- reorder the composition: swap two layers at the root, then two rows in one manifest: RED;
- change the torch string: the checkpoint id moves, the source id and the manifest digest do
  not; change the pysbd string: the source id moves, the other two do not;
- add an `import_module` call to a ladder module: the ban goes RED; the same call inside
  `composition/` stays GREEN; a new one under `scripts/` goes RED;
- import a new first-party non-member from a member: the review test goes RED; delete an
  exclusion that is still imported: RED; leave an exclusion nothing imports: RED;
- hand a reader a different identity: the existing mismatch refusal fires; call a reader with
  no identity: a type error under basedpyright and a `TypeError` at run time;
- add a path under `tests/` to a member comment: RED;
- make a layer's manifest name a file of another layer: RED;
- the happy path is GREEN with every guard in place.

## Handoff: REPIN-HANDOFF, the lane does not commit

Every commit in this slice changes reader members, and the commit hook runs the identity test,
so the lane cannot commit. The lane implements everything, proves RED then GREEN and every
mutation arm by direct test runs, stages the whole change set with `git add`, saves
`git diff --cached --binary` under the session scratchpad, runs `just check` and quotes the
one expected RED (the pin test on its placeholder), quotes the manifest digest and both written
ids the tool prints for the local regime, and returns status DECISION beginning with the
literal marker `REPIN-HANDOFF`, with the D32 table and a proposed commit message. The conductor
shows the operator the table, lands ONE commit (change set, pin, read-old row) and resumes the
run.

## Out of scope

The identity tier and the move of the door test (FOR-1819); the wire-family catalog and lint
(FOR-1820); renaming or moving any existing file; the artifact schema names; M3's table
values; M7's checkpoint custody; M8's launch door; M12's `entrypoints.env` retirement.
