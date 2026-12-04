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

## Rulings at the design gate (conductor, 2026-12-02; settled contract, do not re-raise)

The first design-gate pass (run `wf_b7f611a0-6e0`) returned DECISION on one item and ruled every
other corner in fifteen constraints. The conductor rules the item and adopts the constraints.
None of this moves a frozen contract or writes a false status: the table is created by this
slice, and the blocking item was the conductor's own acceptance wording.

- **R-A6 (the blocking item).** Acceptance row A6 said the existing tests in
  `tests/unit/historical/d_ladder/test_d_ladder_worker_runtime.py` pass "unedited or with
  additions only". No faithful implementation of contract row 3 can meet that: the success arm
  at its line 49 runs on a tree where five of the six prefixes are empty on both sides
  (measured by the gate's read-only probe), which row 3 orders refused. Ruled: in that file
  every `verify_source_tree` call line and every `pytest.raises(..., match=...)` line stays
  byte-identical to the parent tip, and the only non-additive edit is widening the success
  fixture, meaning the Git double's returned tuple and the files written under `tmp_path`, so
  that all six prefixes are populated on both sides. Rejected: appended lines that monkeypatch
  the double (hides the fixture); narrowing row 3 so trees empty on both sides pass (reopens
  the hazard).
- **Contract row 3, restated.** "Every refusal that exists today keeps its message text" means
  every existing message string stays byte-identical and reachable. On the bootstrap side an
  input refused today may be refused earlier by the named-prefix check: a tree lacking
  `pyproject.toml`, `uv.lock` or `.dvc/config`, or with no blob under `src/entropic_substrate`,
  is now refused by naming the empty prefix where it was refused as "lacks required H inputs".
  An entirely empty inventory keeps "empty or malformed"; a missing worker path with `src`
  otherwise populated keeps "lacks required H inputs". `main()` prints only `error_type`, and
  the gate's grep over `src`, `scripts`, `tests`, `tools` and `docs` found no consumer of the
  message text. On the hardware side the new refusal is strictly monotone: it fires only on
  trees the parent tip accepts.
- **The table's shape (C1) is ruled by the conductor.** The manifest lists
  `attestation-prefix-table` as a contract this horizon owns and freezes; M3 consumes the
  shape and changes values.

The fifteen constraints, the gate's words:

- **C1 TABLE SHAPE (door).** The bootstrap has exactly one module-level assignment whose value ast.literal_eval accepts. It is a tuple of rows in attestation order, one row per prefix. Each row pairs the prefix string with a tuple of the required files that prefix covers; the tuple is empty when the prefix covers none. Three shapes are not allowed: a dict, constructor or dataclass calls, and one container holding two parallel lists. The constant's name carries no series branding. Protects: Contract rows 1-2, A3, A4, and the frozen_after attestation-prefix-table contract that M3 consumes.
- **C2 NO SECOND STATEMENT.** Walk the whole bootstrap module with ast.walk, not only the top level. Every str Constant equal to an attested prefix or required path must sit inside the table assignment. Everything the code consumes is derived from the table by expression. PREFIXES and REQUIRED may survive as derived names. If REQUIRED goes, test_required_h_worker_path_matches_entrypoints_env_h_worker_module reads the required paths from the table and keeps its list-equality assertion and failure message. Protects: A3; brief guard-teeth mutation 5; the P13 entrypoints.env worker-path pin.
- **C3 VALUE-AGNOSTIC TABLE INVARIANTS.** A test pins all of the following. Prefixes are unique. Required paths are unique across rows. Every required path is covered by its own row's prefix: path == prefix or path.startswith(prefix + '/'). Every prefix is non-empty and relative, satisfies PurePosixPath(p).as_posix() == p, has no '..' component, no trailing '/', no leading ':', and contains none of '*', '?' or '['. Protects: The correctness of per-prefix attribution (A5, A6) after M3 changes values.
- **C4 VALUE PIN (A4).** Compare the table's prefixes as an ordered tuple against six literals written in the test. Compare the required paths as a set against four literals, plus a count check that catches duplicates. Show both arms. This is the only test that names values. Protects: Contract row 2 and A4.
- **C5 BOOTSTRAP INVENTORY.** Keep exactly one `ls-tree -rzl --full-tree <commit> --` call. Its argv stays byte-identical to the parent: the pathspecs are the table's prefixes in table order. Attribute each parsed canonical relative path to its prefix by component-prefix match (== p or startswith(p + '/')). Never use bare startswith(p), and never make one git call per prefix. Protects: Contract row 2, the 1 MiB inventory output bound, the shared extraction deadline, and A5.
- **C6 BOOTSTRAP REFUSAL PLACEMENT AND FORM.** Place the new check after the whole-inventory refusal (lines 188-189) and after the parse loop's canonical-blob and limit refusals (lines 198-211). Place it before the combined duplicate/REQUIRED refusal (lines 213-214) and before source/ is created. It raises ValueError and names the first empty prefix in table order, delimited (for example by repr). The output of main() is unchanged in both schemas: h-bootstrap-source-v1 and bootstrap_source_refused. Protects: Contract row 3, both its naming sentence and its message-text sentence; A5; the CLI contract.
- **C7 HARDWARE REFUSAL PLACEMENT AND FORM.** verify_source_tree evaluates the new check after every existing refusal: the disk-walk symlink check, the set-equality check at lines 76-77, and the byte loop at lines 78-81. The new refusal therefore fires only on trees the parent tip accepts. It raises ValueError, names the first empty prefix in table order (delimited), and its message matches neither the regex 'bytes' nor 'inventory'. Make exactly one call, git.tree_paths(commit, SOURCE_PREFIXES). The signature (root, commit, git) gains no parameter. SOURCE_PREFIXES stays a literal tuple in hardware.py. hardware.py gains no statement of required files and no second prefix collection. measure_hardware is untouched. Protects: A6 (strictly monotone: every input refused today keeps its message), contract rows 3-5, A2, A8.
- **C8 NAMING TESTS.** A pattern that checks a prefix is named must be escaped and delimited, so that 'configs' cannot match '.dvc/config' and the '.' in 'uv.lock' is literal. On the hardware side, parametrize over all six prefixes. On the bootstrap side, cover two cases: the brief's tracer, a prefix no required file covers, and at least one REQUIRED-covered prefix. The second case pins C6's placement ahead of the REQUIRED refusal. Protects: A5, A6, and the C6 ruling.
- **C9 BOOTSTRAP FIXTURE.** The default bundle() populates every table prefix. It keeps src/entropic_substrate populated when missing_worker=True. Emptying a prefix is an explicit opt-in parameter and never the default. Each pre-existing arm of test_invalid_bundle_or_envelope_never_produces_ready_evidence gains a match= on its own pre-existing message; these are additions. Success-path assertions change only by what the added blobs imply. The assertion that private-not-runtime.txt is not exported stays. Protects: A5, A9's happy-path arm, house rule 5 (guard teeth).
- **C10 HARDWARE FIXTURE (conditional on R-A6).** The widened success fixture populates all six prefixes on both sides, with file bytes equal to the double's read_file payload b'verified source\n'. Every verify_source_tree call line and every pytest.raises(match=) line stays byte-identical. The new tests go in the new file under tests/unit/ladder/run/worker/ and import from the defining module: empty prefix refused by name, populated tree passes, one-side-empty keeps 'differs'. Protects: A6 and the C7 monotonicity.
- **C11 PARITY PIN.** Keep one parity test, in a new file under tests/unit/ladder/run/worker/. It reads the bootstrap table at its definition: either ast.literal_eval of the table assignment, or the attribute of the module loaded by file path. It reads SOURCE_PREFIXES from entropic_substrate.ladder.run.worker.hardware, never through historical.d_ladder.d_ladder_worker_runtime. It maps the table rows to prefixes inside the test and asserts tuple equality, content and order. Delete test_bootstrap_inventory_matches_native_worker_verification. Protects: A7, contract row 4, and the brief's delete-a-row and reorder mutations.
- **C12 A8 GUARDS.** In the bootstrap, every Import and ImportFrom, function-local ones included, is absolute and has a top-level name in sys.stdlib_module_names ('**future**' is in that set, measured). Under src/, no Import or ImportFrom has a first segment of 'scripts' or of any scripts/*.py stem. Teeth mutations target non-member files only: the bootstrap for the stdlib arm, hardware.py for the src arm. Protects: A8 and the reader-member invariant.
- **C13 NAMING (operator point 3 in this run).** Every NEW identifier, test file name, test function name and new message text is series-neutral: no h_/H/d1/D1/probe tokens, because source attestation is platform-generic. Frozen existing names and texts keep their current form: the path scripts/h_probe_bootstrap.py, 'lacks required H inputs', SOURCE_PREFIXES, and PREFIXES/REQUIRED if kept. This slice moves and renames no file. Protects: The operator's naming directive, R18, and the dry-run-only rule for the import rewriter.
- **C14 TOUCH-SET AND MEMBERS.** The diff is limited to the brief's touch-set plus one new file under tests/unit/ladder/run/worker/. Not edited: worker_execution.py, d_ladder_worker_runtime.py (its SOURCE_PREFIXES re-export stays), and test_identity_epoch.py. If any of them seems to need an edit, STOP and return DECISION; for a member, the DECISION begins with REPIN-HANDOFF. Protects: A1, A2, and the reader-member invariant.
- **C15 TEETH EVIDENCE.** Apply each of the following by Edit: the brief's six mutations; the C8 ordering mutation (move the new bootstrap check after the REQUIRED refusal, after which the REQUIRED-covered-prefix test must go RED); and the C12 mutations. For each one, show RED from a direct pytest run of the named test, restore it, and show `git diff --quiet -- <file>` exiting 0. Show mutation 5 in a consumed form as well: a second literal that drops the worker path and is used by the required check. That form must turn the matched 'required' arm and the C2 scan RED. Protects: A9 and house rule 5.

Recorded risks, not work for this slice: the pinned image keeps the old bootstrap until an
image re-pin, which the freeze forbids; `scripts/` is a deferred root in the stage table, so a
commit that edits only the bootstrap runs no unit test at commit time and the parity pin binds
at pre-push and CI; `worker_execution.py` is a reader member whose attestation behaviour
changes through `hardware.py`, which is not a member, so the reader identity does not move.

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
- one new test file under `tests/unit/ladder/run/worker/` for `hardware.py` and the parity pin
  (C10, C11; none exists there today, measured by `ls` and by the gate's `find`)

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

## Recon questions, answered by the first pass

- Readers of `PREFIXES` and `REQUIRED` outside the bootstrap are tests only (the gate's grep
  over `src`, `scripts`, `tests` and `tools`).
- No content digest of the bootstrap file was found pinned; the gate did not search the image
  bundles, and no image is re-pinned under the freeze.

## Handoff

This slice touches no member, so the lane commits on its own branch with conventional messages:
title 72 characters or fewer, body wrapped at 72, no attribution lines. Publishing is deferred:
the cascade certifies the tip and the exit gate locally and the conductor publishes the stack.

## Out of scope

The reader identity door and everything that waits on its rulings (FOR-1818); the `COPY` list
test and any change of values (M3); the launch door (M8); `entrypoints.env` (M12).
