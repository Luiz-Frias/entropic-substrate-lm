# m2-s1-attestation-prefix-table (FOR-1817): one attestation prefix table that fails on an empty prefix

Slice 1 of horizon M2 (umbrella FOR-1731), contract `attestation-prefix-table`. Arch mode. It
runs first because it depends on none of the four door rulings that gate slice 2 (FOR-1818).
Every anchor below was measured by the conductor at trunk tip
`bc948588f383abeea61216b7860553dbf7f9eb03` on 2026-12-02; the command or the line is beside
each claim. Anything not measured is written as a question for recon.

## Why

The source attestation of an H pod is stated in two hand-kept copies, and neither refuses a
prefix that matches nothing. Horizon M3 changes the values when the tree becomes a workspace.
If the copies drift, or a renamed root silently matches zero files, a pod attests less source
than it runs and every check stays green. The source review, section 4.2, sets the exit: "the
source attestation prefixes derive from one table and fail on any empty prefix". The manifest's
hub rule for `scripts/h_probe_bootstrap.py`: M2 makes one table, M3 changes its values.

## Measured state

- Copy one: `scripts/h_probe_bootstrap.py:20-27`, `PREFIXES`, six entries:
  `src/entropic_substrate`, `configs`, `scripts`, `pyproject.toml`, `uv.lock`, `.dvc/config`.
  Beside it `REQUIRED` at `:28-33`, four files: `pyproject.toml`, `uv.lock`, `.dvc/config`,
  `src/entropic_substrate/ladder/run/worker_command.py`.
- Copy two: `src/entropic_substrate/ladder/run/worker/hardware.py:24-31`, `SOURCE_PREFIXES`,
  the same six entries in the same order.
- The bootstrap is standard library only and imports nothing from the incoming package (its
  module docstring, line 1). It runs before the package exists on the pod, so it cannot import
  the package, and the package cannot import `scripts/`.
- The bootstrap uses `PREFIXES` once, `:187`, in `git ls-tree -rzl --full-tree <commit> --
  *PREFIXES`, and refuses only an inventory that is empty as a whole (`:188-189`, "bootstrap
  runtime inventory is empty or malformed"). `REQUIRED` is checked at `:213`.
- `hardware.verify_source_tree` (`:62-81`) compares the union of all prefixes against the
  commit's tree by set equality (`:76-77`). A prefix that contributes zero paths on both sides
  passes.
- One test ties the copies: `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py:225-228`.
  It reads copy two through the re-export in
  `src/entropic_substrate/historical/d_ladder/d_ladder_worker_runtime.py:42`, not from
  `hardware.py` itself.
- `REQUIRED`'s worker path is tied to `scripts/entrypoints.env` by
  `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py:296-316`.
- Callers of `verify_source_tree`: `src/entropic_substrate/ladder/run/worker_execution.py:100`
  (a reader member) and
  `src/entropic_substrate/historical/d_ladder/d_ladder_worker_runtime.py:105`. Tests:
  `tests/unit/historical/d_ladder/test_d_ladder_worker_runtime.py:40-61`.
- Neither `hardware.py` nor the bootstrap is a reader member
  (`ladder/run/checkpoint.py:78-133`, 54 names, AST-read; `hardware` is absent). This slice
  needs no identity re-pin as long as it edits no member.
- A third statement of the same set is the image's `COPY` list, `Containerfile:56-70`. Tying it
  to the table by a test is horizon M3's piece, not this slice's.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **One table in the bootstrap.** `scripts/h_probe_bootstrap.py` holds one table that states
   everything the bootstrap attests: each prefix and each required file is a row or a field of
   it. Two separately hand-kept literals, one for prefixes and one for required files, no
   longer exist; what the code needs in either form is derived from the table.
2. **Values do not change.** The six prefixes, their order, and the four required files are
   byte for byte what they are today. M3 changes values.
3. **An empty prefix is refused by name, on both sides.** The bootstrap refuses when any one
   prefix of the table matches zero blobs in the commit's tree, and the message names the
   prefix. `verify_source_tree` refuses when any one prefix contributes zero paths, and the
   message names the prefix. Every refusal that exists today keeps its message text.
4. **The package copy is pinned to the table, never hand-kept beside it.** A standing test
   reads the bootstrap's table and `hardware.SOURCE_PREFIXES` at their definitions and fails on
   any difference in content or order. It replaces the indirection through the historical
   re-export. The bootstrap stays standard library only and still imports nothing first-party;
   nothing under `src/` imports `scripts/`.
5. **No reader member changes.** `worker_execution.py` is not edited. The names and signatures
   `SOURCE_PREFIXES`, `verify_source_tree` and `measure_hardware` stay as they are, because a
   member (`worker_execution.py:42`) and the historical runtime
   (`d_ladder_worker_runtime.py:42`, `:47`) import them. If any member seems to need an edit,
   stop with DECISION: member edits are conductor work with a re-pin.

## Touch-set

- `scripts/h_probe_bootstrap.py`
- `src/entropic_substrate/ladder/run/worker/hardware.py`
- `tests/unit/historical/d_ladder/test_h_probe_bootstrap.py`
- `tests/unit/historical/d_ladder/test_d_ladder_worker_runtime.py`
- a new test file beside the code it tests if the gate wants one for `hardware.py` (there is
  none under `tests/unit/ladder/run/worker/` today, measured by `ls`)

Not touched: any file named in `checkpoint._READER_MODULES` or `capture._READER_MODULES`,
`scripts/entrypoints.env`, `Containerfile`, `compose.yaml`, `.pre-commit-config.yaml`,
`tests/repo/test_collected_floor.py` (a hub number the conductor raises), anything under
`.claude/workflows/` and `docs/plans/` (conductor-owned).

## Tracer bullet (pytest, CPU)

RED first, shown by a direct test run and never by a commit attempt: a test builds a small real
git repository in `tmp_path` whose tree has every required file but leaves one table prefix
with no blob, runs the bootstrap's inventory step on it, and asserts a refusal that names the
prefix. Before the change it passes the inventory step. The same shape for
`verify_source_tree` with the test's own `Git` double: one prefix with no path on either side
is refused by name. Then the parity test of contract row 4.

## Guard teeth (mutation, each RED, each restored byte-identical; both arms)

- delete one row of the bootstrap table: the parity test goes RED;
- reorder two rows of `hardware.SOURCE_PREFIXES`: the parity test goes RED;
- remove the empty-prefix refusal from the bootstrap: its test goes RED;
- remove the empty-prefix refusal from `verify_source_tree`: its test goes RED;
- reintroduce a second hand-kept literal for the required files that disagrees with the table:
  a test goes RED;
- the happy path stays GREEN with every guard in place, on a tree where all six prefixes are
  populated, so a RED is the guard and not a broken fixture.

## Questions for recon (not facts)

- Does anything outside `tests/` read `PREFIXES` or `REQUIRED` from the bootstrap by name? The
  conductor's grep over `src`, `scripts`, `tools`, `Containerfile`, `justfile` and `.github`
  found none.
- Is the bootstrap file's digest pinned anywhere, so that editing it moves a frozen value? The
  conductor's grep for `h_probe_bootstrap` under `src` found no reference; `tests/` and the
  image bundles were not searched for a content digest.

## Handoff

This slice touches no member, so the lane commits on its own branch with conventional messages:
title 72 characters or fewer, body wrapped at 72, no attribution lines. Publishing is deferred:
the cascade certifies the tip and the exit gate locally and the conductor publishes the stack.

## Out of scope

The reader identity door and everything that waits on its rulings (FOR-1818); the `COPY` list
test and any change of values (M3); the launch door (M8); `entrypoints.env` (M12).
