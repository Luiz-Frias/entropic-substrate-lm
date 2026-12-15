# m3-s3-spec-door (FOR-1895): the strict spec loader, `platform.toml`, and its identity pin

Horizon M3, slice 3. Parent tip `04ddf78fe71eade68e6206b33306229865a8d4d6` (`refactor/workspace/m3-import-ban`, CERTIFIED
and VALIDATED by run `wf_9872834e-a20`). Vehicle: arch cascade, publish deferred, hub hand-off:
`platform.toml`, `uv.lock`, `Containerfile` and any member `pyproject.toml` are files the
conductor commits.

Markers: `[M]` measured by the conductor at the parent tip, `[R]` relayed.

## Why

The horizon's exit says "the strict spec loader refuses duplicates, unknown keys, non-finite
values and datetimes" and "`platform.toml` carries the tool pins and the image digest". Its
oracle says "a changed pin turns the identity tier red". Plan row C1: infrastructure values
such as hashes and pins are set from spec files, not code literals. Plan row D1 fixes the
format (TOML, `spec_version`, SHA-256 over the canonical JSON of the parsed frozen value, one
named kernel canonical-JSON scheme, the `runpodctl` binary digest beside its version). The
horizon row's last column says there is no one-way door "if the loader lands at its final
kernel path", so it lands there.

This is the first code in a workspace member. Slice 4 put the import ban in force before it.

## Rulings (settled; do not re-raise)

Every ruling for this slice is in this file. If a stage needs one that is not here, it stops
with DECISION; the conductor writes it here before anything resumes.

- **Operator rulings in the plan register** (`docs/plans/series-plugin-topology.plan.md`): C1,
  D1 with its two amendments, R6, R10, R13, R14, R18, D33 and R27, D36 to D39.
- **Operator, `Containerfile`** (ruling 10, 2026-12-10, heard first-hand in answer to "May I
  add the seven member source roots to the Containerfile's PYTHONPATH line?": "Yes, that one
  line"; plan row D40): the line `ENV PYTHONPATH=/app/src` gains the seven member source roots
  under `/app/packages/`, in member-table order (kernel, platform, core, series-e, series-d,
  series-h, cli), each as `/app/packages/<member>/src`, joined by colons after `/app/src`. One
  line, no other byte of the file, no build, no re-pin. The lane stages it; the conductor
  commits it.
- **Worker cap** (operator, 2026-12-05, heard first-hand: "Allow the 4-worker cap
  (Recommended)"): every suite, hook and gate runs with `PYTEST_XDIST_AUTO_NUM_WORKERS=4`. No
  bound, timeout or retry count changes.
- **Conductor, this slice:**
  1. **The key set of `platform.toml` in M3** is `spec_version`, `[image]` with `reference` and
     `digest`, and `[tools]` holding `runpodctl` (version and binary SHA-256) and `pysbd`
     (version). The plan's sketch also shows `[topology]` and `[observability]`; neither has a
     reader in this horizon and neither is in the exit, so neither is written. A table with no
     reader is a claim nothing checks.
  2. **The loader lives in `entropic_kernel`** and imports the standard library only
     (`tomllib`, `json`, `hashlib`, `math`, `dataclasses` and the like). It knows nothing of
     images or tools: it takes a declared schema and returns a frozen value or refuses.
  3. **The schema of `platform.toml` lives in `entropic_platform`**, which gains the kernel as
     its one workspace dependency (R14 allows exactly that edge). That edge changes
     `packages/entropic-platform/pyproject.toml` and `uv.lock`, both conductor-committed.
  4. **One canonical scheme, named `kernel-canonical-json-v1`.** On the domain the two share
     (strings, integers, booleans, lists, string-keyed mappings) its bytes equal those of
     `entropic_substrate.kernel.identity.d1_primitives.canonical_json` at the parent tip. A
     parity test in the root tiers pins that; the kernel member never imports the residue.
  5. **The spec family is `platform-spec-v1`** (R18: new families start at `-v1`, no read-old
     adapter). If the family literal is new to the catalogue, regenerate
     `scripts/wire_family_catalog.json` with `python scripts/wire_family_catalog.py`.
  6. **The identity pin is a new file under `tests/identity/`.** `test_identity_epoch.py` is
     not edited, and `_PINNED_MANIFEST_DIGEST` stays byte-identical. No hashed reader member
     changes in this slice.
  7. **A staged `platform.toml` selects the identity tier at the commit stage.** That is a
     change to `unit_scope` in `scripts/suite_stages.py`, proven by calling `unit_scope`, not
     by reading it. `.pre-commit-config.yaml` is not edited.
  8. **No new dependency for the round trip.** The plan's tooth 1 names a `hypothesis` round
     trip; `hypothesis` is not a development dependency of this repository `[M]`. The property
     is what binds: the digest is stable under key reordering and whitespace and changes on
     any value edit. It is shown with seeded permutations from the standard library. The
     conductor names this divergence from the plan's wording to the operator in the exit
     record.
  9. **Code literals stay where they are in M3 and are pinned for parity.** The image digest
     in `docs/deploy-h100.md`, the two `runpodctl` literals in
     `ladder/run/h_probe_launch.py`, and `engine_version` in `core/sentence/segmentation.py`
     each equal the value in `platform.toml`, by a standing test that reads both sides. Moving
     the readers onto the spec belongs to the horizon that moves those modules. No reader
     member is edited here.
  10. **One known divergence, by name.** `ladder/run/provider/d1_runpod_adapter.py` holds
      `runpodctl 2.11.0-0592468` `[M]`; the plan calls these "two disagreeing code literals".
      The parity test lists that one site in an exact-match allowlist whose reason is
      horizon M8, "one pod machinery" (FOR-1737), which owns making the two one. A second differing site is RED.
  11. **`platform.toml` is not copied into the image in M3**, and nothing that runs inside the
      image reads it. `scripts/logger_smoke.py` keeps reading the deploy document.
  12. **"Copied out alone" for a member with a declared workspace dependency** means the
      member plus exactly the members its own `pyproject.toml` names as dependencies, and
      nothing else. The lone-copy arm in `tests/repo/test_member_roots.py` reads that list
      from the member's project file. A platform test that imports an undeclared member fails
      in the lone arm; that is a tooth to show.
  13. **Refusals are typed and loud.** A refused spec raises one typed error that names the
      file, the key path and the reason class. The loader never returns a partial value,
      never defaults a missing key, and never coerces a type.
  14. The naming rule is a standing test. Every name this lane writes carries no series token.
      The scheme and family names above carry none. The existing module `d1_primitives.py`
      keeps its name; this lane renames nothing.
  15. The live gate is judged at the launch checkout, by the validation stage and the publish
      recipe. A stage in an isolation worktree does not run `just container-test`, copies no
      payload, and cannot judge the integration tier.
  16. Per-tree post-commit records are pruned to branch tips. "No time bound" means no
      assertion on elapsed time.
  17. **No image is built, pulled or run.** The `Containerfile` line is text. Its proof is the
      standing reader in `tests/support/image_context.py`, not a build.
  18. **The line fixes the next image, not the pinned one.** The image pinned in
      `docs/deploy-h100.md` was built on 2026-10-28 and its baked environment reads
      `PYTHONPATH=/app/src` `[M, podman image inspect, no container]`. Under the freeze it is
      not rebuilt. `just logger-smoke-image` runs that image with every member source root
      mounted and none importable, by a recorded choice (the comment above the recipe: no
      regime change through a recipe). So FOR-1899 does NOT close here: it narrows to the
      pinned image's half, owned by horizon M4's design gate, where whether the recipe may
      carry the path under the freeze is the operator's call. The conductor rewrites the
      ticket when this slice certifies.
  19. **Nothing the residue or `scripts/` holds imports a member root in this slice.** No file
      under `src/entropic_substrate` changes, and no script imports `entropic_kernel` or
      `entropic_platform`. That keeps every module the smoke loads inside the pinned image
      importable there. The live gate at validation is the check.
  20. **The comment above the smoke recipe in `justfile` is corrected in this slice**, comment
      only, no recipe byte: it cites `Containerfile:77` for the image's path, and after this
      slice the file says otherwise while the pinned image does not. It is restated against
      the inspect measurement of ruling 18 with a dated RETRACTED line. `justfile` is
      conductor-committed.
  21. **The comment above `COPY packages/` in `Containerfile`** says the members "are NOT
      importable in this image" and that the gap is held open by the placeholder test. Both
      statements become false with the ruled line. The lane does not touch it. RULED
      2026-12-10 after this brief was committed (operator ruling 12, heard first-hand in
      answer to "May I also correct the Containerfile comment above COPY packages/, comment
      text only?": "Yes, comment only"; plan row D40): the conductor retracts those sentences
      in place with a dated line, in its own commit above the hand-off. So at the tip
      `Containerfile` differs from the parent tip by the one path line and that comment block,
      and by nothing else.
      Items 22 to 27 were added 2026-12-10 at the hand-off (commit
      `99e6f18277efbb044064c749040c42d6ad482153`); each answers a divergence the lane
      reported and none changes the contract.
  22. **`uv.lock` is written by the image's pinned `uv`, version 0.11.6.** The host's `uv` is
      0.13.5 (mise pins "latest", Linear FOR-1900) and its `uv lock` rewrote the header
      (`revision = 3` to `5`) and the markers of about fifteen unrelated entries; the lane
      staged none of that. Conductor-measured in a scratch copy of the project files: `uv`
      0.11.6 `lock` on the parent lock plus the platform's new dependency adds exactly six
      lines, and the result is byte-identical to the edge-only file the lane left unstaged.
      That file is what the hand-off commit carries. The reason is a small, reviewable diff
      from one writer version, not a break: also conductor-measured, `uv` 0.11.6 accepts the
      0.13.5-written lock as fresh (`lock --check` exit 0) and exports from it, with the
      image's exact flags, the same requirement list as from the committed lock. Which version
      writes the lock is Linear FOR-1900's to settle.
  23. **`packages/entropic-kernel/src/entropic_kernel/py.typed` is admitted.** An empty marker
      (PEP 561): without it the type checker run from the platform member's own directory
      reports missing stubs for every kernel import. A liftable library ships its types.
  24. **Imports inside `entropic_kernel/spec` are relative.** An absolute self-import is a
      transitive-dependency error for `deptry` run from the kernel's own directory, and the
      kernel's project file may not carry a first-party list. Revisited when horizon M4 grows
      the kernel.
  25. **`entropic_platform.spec.schema` has one entry point**, `python -m
        entropic_platform.spec.schema FILE`, which prints the digest of a spec file. It is the
      instrument a deliberate re-pin uses. It is also the module's only reader outside tests
      in this horizon (ruling 9: the readers of the pins move later), and it is why the
      dead-code report still reads the same with and without the members. The conductor
      names that plainly in the exit record; it is not a finding against this slice.
  26. **The parity test is not a row of `tests/architecture/test_guards_read_every_member.py`.**
      It reads the member table's rows directly and proves its own reach with a planted site
      under every row, under `scripts/` and under `tools/`, each RED. That behavioural proof is
      stronger than the registry's source-reading arm; folding it into the registry belongs to
      Linear FOR-1906.
  27. **`scripts/CLAUDE.md` gains the pinned spec file in its sentence on the commit stage**, in
      the conductor's commit. Documentation of a script the lane changed.

RETRACTED 2026-12-10: acceptance row A9 of this slice's launch arguments says the path line as
it was at the parent tip is "RED naming six members". By the member table it leaves seven
member rows uncovered, and the standing test names seven. Six was the count of tracked package
markers in the conductor's scratch import measurement, not the count of rows. Found by the
design gate; the test was never shaped to six.

## Measured state

- The kernel member `[M]`: `packages/entropic-kernel/src/entropic_kernel/__init__.py` is a
  docstring, a future import and an empty `__all__`; `dependencies = []`; its tests folder
  holds the shared `conftest.py`, `test_file_length_ceiling.py` and `test_member_root.py`.
  The platform member has the same shape and `dependencies = []`.
- The import ban `[M, slice 4]`: `lint-imports` prints 5 kept, 0 broken. The platform may
  import the kernel; neither may import `entropic_substrate`.
- The image digest `[M]`: only at `docs/deploy-h100.md:12`, as
  `ghcr.io/luiz-frias/entropic-substrate-lm@sha256:<64 hex>`. `scripts/logger_smoke.py:282`
  `image_ref(doc=DEPLOY_DOC)` parses that document.
- `runpodctl` `[M]`: `ladder/run/h_probe_launch.py` holds `RUNPODCTL_VERSION =
  "runpodctl 3.0.1-551d6a4"` and `RUNPODCTL_SHA256` (a 64-hex literal carrying an allowlist
  pragma for the secret scanner). `ladder/run/provider/d1_runpod_adapter.py` holds
  `_RUNPODCTL_VERSION = "runpodctl 2.11.0-0592468"`.
- `pysbd` `[M]`: `core/sentence/segmentation.py:21` `engine_version: ClassVar[str] = "0.3.4"`
  (a hashed reader member; not edited); `uv.lock` pins `pysbd` at `0.3.4`.
- The existing canonical encoder `[M]`: `kernel/identity/d1_primitives.py:65`
  `canonical_json` is `json.dumps(thaw_for_digest(value), allow_nan=False, ensure_ascii=True,
  separators=(",", ":"), sort_keys=True)`.
- The identity tier `[M]`: `tests/identity/` holds `test_identity_epoch.py` alone.
  `scripts/suite_stages.py:391` `IDENTITY_GATE_SCRIPTS` and `unit_scope` at line 456 select the
  door folder for reader-identity inputs, the two gate scripts, the door's folder and the
  door's direct imports. A staged root-level TOML file selects nothing there today.
- The image import gap `[M]`: `tests/repo/test_image_member_import_gap.py` goes red, naming
  FOR-1899, the moment a member's source root holds code the image neither installs nor has
  on `PYTHONPATH`. `Containerfile:89` reads `ENV PYTHONPATH=/app/src`.
- The remedy, measured in a scratch build context with uv 0.11.6 at `b9e7375b` `[M]`: with
  `PYTHONPATH` set to `/app/src` plus the seven member source roots, all seven roots resolve;
  the project install writes nothing under `packages/`, so `verify_source_tree` still matches.
  Installing the members instead writes `egg-info` under an attested prefix and is refused.
- The pinned image `[M, 2026-12-10]`, read with `podman image inspect` at the digest in the
  deploy document, nothing run: created 2026-10-28, workdir `/app`, `PYTHONPATH=/app/src`.
  `justfile:350` `logger-smoke-image` mounts `src` and the seven member source roots read-only
  and passes no environment variable; the comment above it calls the member mounts inert and
  cites `Containerfile:77`. `scripts/logger_smoke.py` imports `member_table` and loads its
  probed modules with `importlib.import_module`.
  `tests/repo/test_scope_patterns.py:165` pins one mount per member-table row.
- The lone-copy arm `[M]`: `tests/repo/test_member_roots.py::_lone_env` puts only the lone
  member's own source root on `PYTHONPATH`.
- The scope guard `[M]`: `scripts/ship_scope.py:141` `requires_full` decides the full gate
  from `INFRA_PATTERNS`.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **The strict loader, in the kernel.** Given TOML text and a declared schema it returns a
   frozen, slotted value or raises the typed refusal. It refuses, each by name: a duplicate
   key or table; a key the schema does not declare, at any depth; a missing declared key; a
   non-finite number (`inf`, `nan`, either sign); any date, time or datetime; a value whose
   type is not the declared one, a boolean where an integer is declared and a float where an
   integer or string is declared included; a `spec_version` outside the versions enumerated
   in code. It admits no implicit typing and reads no environment variable.
2. **The digest.** SHA-256 over `kernel-canonical-json-v1` of the frozen value, bound to the
   family name so that two families with equal content do not collide. Stable under key
   reordering, whitespace and comments in the file; different after any value edit, a type
   edit included.
3. **`platform.toml`** at the repository root, with the key set of ruling 1 and the values
   measured above. The image digest equals the deploy document's; this is not a re-pin.
4. **The platform's schema** for that file, in `entropic_platform`, as exact key sets per
   table and typed scalars. Digest-shaped strings are checked for shape (prefix and 64
   lowercase hex), not merely for being strings.
5. **The identity pin.** A new test under `tests/identity/` loads the committed
   `platform.toml` through the platform's schema and pins its digest. Changing any pin in the
   file turns it RED; restoring it turns it green. Reformatting the file leaves it green.
6. **Commit-stage selection.** `unit_scope` returns the identity door's folder when
   `platform.toml` is in the change set, alone or with other paths.
7. **Parity pins** of ruling 9, with the one named divergence of ruling 10.
8. **The scope guard.** A change to `platform.toml` selects the full gate in
   `scripts/ship_scope.py`: it carries the image digest and the pod tool pins.
9. **An image built from this `Containerfile` can import every member.** The line of the
   operator's ruling, and the placeholder in `tests/repo/test_image_member_import_gap.py`
   replaced by a standing test: every member source root in the member table is on the
   `PYTHONPATH` the file declares, as the image lays it out, in any state of the members'
   code. The test's docstring says what it does not prove: the pinned image (ruling 18), and
   names FOR-1899 as the owner of that half.
10. **The lone-copy arm** follows ruling 12.

## Touch-set

New modules under `packages/entropic-kernel/src/entropic_kernel/` and
`packages/entropic-platform/src/entropic_platform/`, with their unit tests in each member's
own tests folder; `platform.toml`; `packages/entropic-platform/pyproject.toml`; `uv.lock`;
`Containerfile` (the one line); the comment above `logger-smoke-image` in `justfile` (comment
only); a new file under `tests/identity/`; `scripts/suite_stages.py`
and `scripts/ship_scope.py` with their tests; `tests/repo/test_image_member_import_gap.py`;
`tests/repo/test_member_roots.py`; root-tier parity tests; `scripts/wire_family_catalog.json`
if the family literal is catalogued.

Not touched: `.pre-commit-config.yaml`, `.github/workflows/ci.yaml`, `.containerignore`,
any recipe line of `justfile`, the release files, the root `pyproject.toml` unless the design gate shows a line
it cannot do without (then DECISION); `tests/suite_plugin.py`; the floors in
`tests/repo/test_collected_floor.py`; `tests/identity/test_identity_epoch.py`; any file under
`src/entropic_substrate`; `docs/` and `.claude/`; `.importlinter`.

## Tracer bullet (pytest, CPU)

Load the committed `platform.toml` through the platform's schema, print its digest, change the
`pysbd` version by one character, and run the new identity test: RED naming the digest.
Restore: green. `git status --porcelain` unchanged.

## Guard teeth (each RED, each restored byte-identical; both arms)

- each refusal class of contract item 1, one planted input per class, with a control input
  that differs only in the refused thing and loads;
- the digest: equal across seeded key permutations and reformatting; different for each
  single-value edit of the committed file, one arm per key;
- the scheme: a one-character change to the separators or to `sort_keys` turns the parity
  test with the existing encoder RED;
- the identity pin: one changed pin RED, reformat green;
- `unit_scope`: the selection removed, the test that calls `unit_scope(["platform.toml"])`
  RED;
- parity: one literal on either side changed, RED; a second differing `runpodctl` site, RED;
- the `Containerfile` line: one member root removed from it, the standing image test RED
  naming that member;
- the lone-copy arm: a platform test importing an undeclared member fails alone;
- the import ban: the kernel importing `tomllib` stays kept; the kernel importing the
  platform is BROKEN (slice 4's test, unchanged, still green).

## Recon questions

1. Which refusal classes does `tomllib` already raise by itself, and with what message, on
   Python 3.12.x as pinned? Quote one run per class.
2. Does the secret scanner accept a 64-hex value in a TOML file with an inline allowlist
   pragma, as it does in `h_probe_launch.py`? Run the pinned hook on a scratch file.
3. How do `basedpyright` and `deptry`, run from `packages/entropic-platform`, resolve the
   kernel once the platform declares it? Quote both.
4. Does `uv lock` change anything besides the platform's dependency edge? Quote the diff
   stat.
5. Where does the wire-family catalogue read from: would a family literal in a member be
   seen?
6. Does any reader-identity input, door import or `Containerfile` pin change when the
   `Containerfile` line changes? Name each test that reads that line.
7. Which modules does `scripts/logger_smoke.py` load inside the image, and does any of them,
   or anything they import, reach `entropic_kernel` or `entropic_platform` at this slice's
   tip? Answer from the import graph, not from a container.

## Handoff

The implement stage NEVER commits. It implements everything test first, proves every arm,
STAGES exactly its touched paths, saves `git diff --cached --binary` to
`/tmp/m3-handoff/m3-s3.patch`, runs the offline gate once and quotes its tail, and returns
status DECISION whose text BEGINS with `HUB-HANDOFF` followed by: the staged paths, the full
text of `platform.toml`, the `Containerfile` line before and after, the `uv.lock` diff stat,
each refusal class with its observed message, each tooth with its observed result, the pinned
digest, and the collected counts per tier before and after with no id lost. No red is expected
at the hand-off. The conductor lands one commit and resumes.

## Out of scope

`series.toml` and any series schema; `[topology]` and `[observability]`; moving any reader
onto the spec; "standard library only" as a standing contract for the kernel (M4); the D1
adapter's `runpodctl` literal; FOR-1898 and FOR-1900 to FOR-1909; member `CLAUDE.md` files;
the nested `CLAUDE.md` sentinel (a conductor measurement).
