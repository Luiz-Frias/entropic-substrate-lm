# m3-s1a-namespace-switch (FOR-1897): `entropic_substrate` becomes a PEP 420 namespace

Slice 1a of horizon M3 (umbrella FOR-1732), first half of contract `shared-namespace-proof`.
Arch mode. It runs first because every later slice puts a second directory under the same
import root, and that cannot work while the root is a regular package. Every anchor below was
measured by the conductor at trunk tip `2e7fb3415a54a69f6a4f36b277e37fd17716fa34` on
2026-12-05; the command or the line is beside each claim. Anything not measured is written as a
question for recon.

## Why

Ruling R14 keeps core, the three series and the cli under `entropic_substrate`, so that import
root will be shared by five workspace members and the residue. Python merges directories into
one package only when none of them holds an `__init__.py` at that level. Today the residue
holds one, so a member's directory under the same root is invisible. This slice removes it and
repairs the three things that leaned on it: the path resolver, the release version line, and
the logger smoke inside the frozen image. No member directory is created here; that is slice 1b
(FOR-1893).

## Rulings at the design gate (operator, 2026-12-05; settled contract, do not re-raise)

Heard first-hand by the conductor and recorded in the plan register.

- **D36.** Asked "The frozen image ignores a mounted namespace tree (measured). How should the
  shared namespace be built so the image logger smoke stays truthful?", the operator answered:
  "PEP 420 plus a mask mount (Recommended)". PEP 420 means implicit namespace: no `__init__.py`
  at `entropic_substrate/` in any directory that contributes to it. Not chosen and not to be
  proposed: a pkgutil-style `__init__.py` in every contributor; deferring the image smoke.
- **D26.** The namespace stays shared. deptry's blind spot inside it is an accepted, named
  limit; cross-member imports are bound by import-linter contracts in a later slice.
- **Freeze (R12, R25).** The image is not rebuilt and not re-pinned. `Containerfile` is not
  edited in this slice.

## Rulings at the design gate (conductor, 2026-12-05; settled contract, do not re-raise)

The first design-gate pass (run `wf_8091a154-ae4`) returned DECISION on one item and ruled every
other corner in fourteen constraints. The conductor rules the item and adopts the constraints.
None of this moves a frozen contract or writes a false status: the origin probe of horizon M1
stays byte-identical, and the repair makes a test session more isolated, never less.

- **R-ORIGIN (the blocking item).** A post-commit or pre-push stage runs a throwaway export
  with this checkout's interpreter (`scripts/suite_stages.py:705-708`, `:780-791`,
  `:854-857`), and that interpreter's environment holds a static editable entry naming
  `<checkout>/src` (`.venv/lib/python3.12/site-packages/__editable__.entropic_substrate_lm-0.12.3.pth`).
  Under a namespace the export's directory and the checkout's merge, `_locations` in
  `tests/suite_plugin.py:79-84` reports every portion, and `_refuse_foreign` fails the
  session. Reproduced by the conductor on scratch copies: a namespace environment plus a
  namespace export lists the export first and then every checkout directory; a
  regular-package environment plus a namespace export is shadowed entirely by the checkout.
  **Ruled: the repair lands in the same hand-off commit as the deletion**, because a FAILED
  post-commit record refuses its tree for good. It lives in the tree's own path bootstrap:
  before anything imports an owned import root, the bootstrap removes every `sys.path` entry
  that is outside the tree under test (pytest's rootdir) and holds a directory or module for
  an owned import root, with the owned roots read from `scripts/member_table.py` so that the
  workspace members of slice 1b are covered by the same code. `tests/conftest.py` calls it;
  the logic sits in one standard-library-only module beside it that a member's own conftest
  can call by name later. If such an entry cannot be dropped because it is a `site-packages`
  directory that also holds third-party code (a non-editable install of this project), the
  bootstrap fails the session loudly and names the entry; it never skips and never prunes
  third-party code. Rejected: teaching the probe to tolerate an extra portion (moves a guard
  in the unsafe direction); landing the deletion first and the repair after; isolating in
  `scripts/suite_stages.py` in this slice (two edits, and that file is slice 2's).
- **R-CHILDREN (accepted residual, filed).** A child process that a test spawns re-reads the
  editable entry and runs no probe, so a module absent from the tree under test can load
  from the checkout. Before the switch the export's regular package shadowed the checkout by
  accident, not by a guard. It is Linear FOR-1898, owed a decision at the member test rails
  lane (FOR-1894); CI, which builds one environment from one tree, is the instrument until
  then. This lane does not widen to close it. Tests this lane writes that spawn a child
  build the child's path explicitly and pass `-S` or an explicit `PYTHONPATH`, as constraint
  C3 says, so they do not lean on the residual either way. RETRACTED 2026-12-15: "or an
  explicit `PYTHONPATH`" for a child that depends on a module being ABSENT. That variable
  alone still loads the checkout's editable entry; such a child needs `-S`. FOR-1898, slice
  2c, has since closed the residual for export stages.
- **Measured for constraint C12.** A fresh `uv sync` of a tree with no root `__init__.py`
  (scratch copy, uv 0.13.5, setuptools 83.0.0, Python 3.12.15) installs the project through
  a static path file whose one line is the tree's `src` directory, with no finder module.
  The lane records the same check for CI's own line, `uv pip install -e . --group dev`, in a
  throwaway environment, or reports it as unmeasured.
- **RETRACTED 2026-12-05, the caller list under "Measured state".** `scripts/wire_family_catalog.py`
  and `tests/repo/test_scope_patterns.py` do not call the resolver; the first grep matched
  functions of the same names. Measured by
  `grep -rn "paths\.\(repo_root\|source_root\)\|from entropic_substrate.kernel.runtime.paths\|from entropic_substrate.kernel.runtime import paths"`:
  four source files (`historical/d_ladder/d_ladder_worker_runtime.py`,
  `kernel/runtime/config.py`, `ladder/capture/reader/sinks.py`,
  `ladder/run/worker_execution.py`) and three test files
  (`tests/unit/historical/d_ladder/test_worker_source_anchor.py`,
  `tests/unit/kernel/runtime/test_config.py`, `tests/unit/ladder/capture/reader/test_sinks.py`).
- **Baselines (C13).** Every diff, count and pin comparison is taken against the parent tip
  named in the launch arguments, not against the trunk SHA in this brief's header.

The fourteen constraints, the gate's rules in short; where the wording here and the gate's
differ, the meaning below binds:

- **C1 RESOLVER ANCHOR.** `source_root()` is the directory that holds the residue code
  actually executing in this interpreter, derived from the file origin of a loaded residue
  module whose loading the resolver's own import chain guarantees, in the kernel layer.
  Never a positional pick from `entropic_substrate.__path__` or a spec's search locations,
  never a scan of `sys.path`, never arithmetic on `paths.py`'s own depth. The docstring keeps
  "never this module's own depth", retracts only "anchored on the package `__init__`" with a
  date and the measurement, names the anchor module, and says that moving the anchor out of
  the residue needs a re-anchor.
- **C2 BOTH REFUSALS, THROUGH THE NEW ANCHOR.** "Cannot locate" and "not a real directory"
  both stay. The rewritten tests monkeypatch what the resolver now reads.
  `test_source_root_contains_the_real_package_init` becomes an assertion that needs no root
  `__init__.py`.
- **C3 PLANTED TREES RUN IN A CHILD.** The namespace test, its planted-root arm and the
  planted-contributor resolver test run in a child interpreter with an explicit path built
  in `tmp_path`, or leave nothing on `sys.path` or in `sys.modules` at session end. No
  timeout, bound or retry count is added or raised.
- **C4 MASK TOPOLOGY, HERMETIC.** A test pins the resolver with the real tree as one portion
  and an empty directory named `entropic_substrate` as a second, placed before and after it.
- **C5 KERNEL ONLY.** `paths.py` imports the standard library and its own kernel ancestry
  only, with at least one static import a graph tool can see; no string import, no `global`.
  Every `reader_members.py` and every reader member stays byte-identical.
- **C6 PACKAGING PIN STAYS AN EQUALITY.** It measures the discovery the build backend applies
  to `where = ["src"]` against an independent walk that admits the namespace root.
  `find_cfg == {"where": ["src"]}` stays unedited; if the wheel shows the config must change,
  stop with DECISION.
- **C7 WHEEL FROM A CLEAN EXPORT OF THE STAGED TREE.** Never from the working checkout: a
  stale `egg-info` there still lists the root file. The listing shows `__main__.py`,
  `kernel/runtime/paths.py`, all five layers, and no root `__init__.py`.
- **C8 RELEASE CONFIG.** Delete only the generic entry naming the deleted file; the `uv.lock`
  entry stays byte-identical; the manifest, the `pyproject.toml` version and `uv.lock` are
  unchanged. The old version test becomes a pin that the version has no Python-source home,
  with its mutation.
- **C9 THE MASK.** One empty read-only mount at the container path re-measured by this lane
  alone in one container, recorded with its measurement in the recipe comment. Empty in a
  fresh clone, no host-specific directory, no placeholder file, never an `__init__.py`. One
  `podman run`, failing and never skipping. The pin asserts the exact mount string, that it
  precedes the image reference, and why.
- **C10 THE LINT-IMPORTS ECHO.** It prints every portion of the namespace and no longer names
  the root `__file__`. The `justfile` diff is that line and the smoke recipe with its comment.
- **C11 TEST ANCHORS SAY WHAT THEY MEAN.** "The tree this process imported" uses the file
  origin of a loaded residue module; "this checkout's source" may use `repo_paths`. Neither
  uses `__path__[0]`.
- **C12 FRESH ENVIRONMENT.** See the measured bullet above.
- **C13 BASELINES.** See the bullet above. The implement stage creates no commit.
- **C14 THE PROBE IS NEVER RELAXED.** `tests/suite_plugin.py` stays byte-identical. The repair
  carries a mutation proof in both arms: a foreign portion planted after the bootstrap still
  turns the probe RED, and removing the repair turns
  `test_the_same_session_passes_when_the_tree_carries_its_own_source` RED.

## Measured state

- The file to delete: `src/entropic_substrate/__init__.py`, 12 lines. It holds a docstring,
  `__all__ = ["__version__"]` (line 10) and `__version__ = "0.12.3"  # x-release-please-version`
  (line 12). It is not a reader member (`kernel/reader_members.py:22-25` lists `artifacts.py`
  and `lifecycle.py` only; the other three layer manifests list no `__init__.py` of the root).
- Readers of `entropic_substrate.__file__`, by
  `grep -rn "entropic_substrate\.__file__" src tests scripts tools justfile notebooks`:
  - `src/entropic_substrate/kernel/runtime/paths.py:39` and `:41`, the only source reader;
  - `justfile:144`, the `lint-imports` recipe's echo line;
  - `tests/unit/ladder/run/test_h_pair_request.py:2266`;
  - `tests/unit/ladder/run/test_h_pair_request_pins.py:208`;
  - `tests/unit/ladder/run/worker/test_h_probe_host_log.py:30`;
  - `tests/unit/ladder/run/worker/test_h_probe_log_events.py:69`;
  - `tests/unit/composition/entrypoints/test_h_wave_monitor.py:46`;
  - `tests/unit/kernel/runtime/test_h_worker_process_logs.py:41`;
  - `tests/unit/historical/d_ladder/test_worker_source_anchor.py:133` and `:143`, which
    monkeypatch the attribute to drive the resolver's two refusals.
- No reader of `entropic_substrate.__version__` exists outside the release test
  (`grep -rn "__version__" src scripts tools tests justfile .github`, every other hit is
  `torch.__version__` or a test double).
- The path resolver, `src/entropic_substrate/kernel/runtime/paths.py`, 68 lines:
  `_package_dir()` (`:38-47`) takes the directory of `entropic_substrate.__file__` and raises
  `RepoLayoutError` when the attribute is unset or the directory is a symlink or missing;
  `source_root()` (`:50-57`) is its parent, the directory that directly contains the package;
  `repo_root()` (`:60-68`) is one more level up. Its docstring (`:10-17`) says the anchor is
  the package `__init__` and never this module's own depth, because this module moves to
  another package at a later horizon. It is an exclusion row, not a member:
  `kernel/reader_members.py:44-50`, kind "host-side value off the read path",
  `names=("source_root",)`, no review digest.
- Callers of `repo_root()` or `source_root()`, by `grep -rln` over `src scripts tools tests`:
  `ladder/capture/reader/sinks.py`, `ladder/run/worker_execution.py` (a checkpoint reader
  MEMBER; it is not edited), `historical/d_ladder/d_ladder_worker_runtime.py`,
  `kernel/runtime/config.py`, `scripts/wire_family_catalog.py`,
  `tests/unit/historical/d_ladder/test_worker_source_anchor.py`,
  `tests/repo/test_scope_patterns.py`. (`kernel/reader_members.py` matches the grep only in
  the exclusion row's reason text.)
- Release pins, `tests/repo/test_release_please_config.py`: `INIT_PY =
  "src/entropic_substrate/__init__.py"` (`:41`); `test_package_dunder_version_is_owned_and_
  matches_manifest` (`:87-99`) parses that file, requires the inline mark and requires
  `{"type": "generic", "path": INIT_PY}` among the extra files. `release-please-config.json`
  names the file at its `extra-files` first entry. The manifest is `{ ".": "0.12.3" }` and the
  test pins one package row (`:51`, `:62`). `pyproject.toml:3` holds `version = "0.12.3"`, which
  release type `python` updates by itself.
- Packaging pins, `tests/repo/test_packaging_identity.py`: `find_cfg == {"where": ["src"]}`
  (`:74`); `find_packages(where=...)` must equal a walk of every `__init__.py` under
  `src/entropic_substrate` (`:38`, `:80-90`). With the root file gone, `find_packages` returns
  nothing for the tree and the walk no longer names the root.
- The image smoke: `justfile:316`, recipe `logger-smoke-image`, mounts
  `{{ justfile_directory() }}/src:/app/src:ro` and `.../scripts:/app/scripts:ro`.
  `tests/repo/test_scope_patterns.py:147-154` requires the mount string
  `/{source_root}:/app/{source_root}:ro` for every member-table row.
- The image, measured 2026-12-05, pinned reference of `docs/deploy-h100.md:12`, one container
  at a time with `podman run --rm --platform linux/amd64`:

  | arm       | mounted                                                                                                             | `entropic_substrate` resolves to                                         | result                                                                                                                      |
  | --------- | ------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
  | control   | the trunk `src`                                                                                                     | `/app/src/entropic_substrate/__init__.py`                                | the tree is imported                                                                                                        |
  | treatment | a `src` with no root `__init__.py`                                                                                  | `/usr/local/lib/python3.12/dist-packages/entropic_substrate/__init__.py` | the mount is ignored; `kernel.identity.reader_manifest` is not found; `ladder.run.worker_command` loads from the stale copy |
  | mask      | the same, plus an empty directory mounted read-only at `/usr/local/lib/python3.12/dist-packages/entropic_substrate` | `/app/src/entropic_substrate` first, `__file__` is `None`                | the tree is imported; `python scripts/logger_smoke.py run --status active` prints PASS twice, exit 0                        |

- On a scratch export of the trunk with only the root `__init__.py` deleted, the trunk's own
  venv: `lint-imports` 3 kept, 0 broken; `basedpyright src scripts` 0 errors; `deptry src
  notebooks` success; `uv sync` builds the root project. `paths.py` was NOT exercised there.
- `tests/architecture/test_no_old_prefix.py:6` notes that `entropic_substrate.__file__` is an
  attribute and never an address; a string constant `entropic_substrate.<seg>` in a new test is
  an old address unless `<seg>` is one of `kernel`, `core`, `ladder`, `historical`,
  `composition`.

## Contract (settled; the design gate adjudicates the shape inside it)

1. **The root is a namespace.** `src/entropic_substrate/__init__.py` does not exist at the
   slice tip, and no file re-creates an `__init__.py` at that level anywhere in the tree. Every
   module under the five landed layers imports exactly as before.
2. **One version, one home.** The version is stated in `pyproject.toml` and the release
   manifest, and nowhere in Python source. The release configuration keeps one package row
   and stops naming the deleted file. Nothing reads `entropic_substrate.__version__`.
3. **The resolver stays strict and keeps its meaning.** `source_root()` still returns the
   directory that directly contains the residue's `entropic_substrate` directory, `repo_root()`
   its parent, and `RepoLayoutError` is still raised, never a fallback to the working directory
   or the environment, when the layout cannot be established. The names `source_root`,
   `repo_root` and `RepoLayoutError` and their signatures do not change. The anchor must still
   be right after a second directory contributes to the namespace (slice 1b) and must not
   depend on which contributor Python lists first. The module's docstring records the change as
   a dated retraction of "anchored on the package `__init__`" (house rule 4).
4. **The image smoke runs the mounted tree.** `logger-smoke-image` masks the image's installed
   copy with an empty read-only mount, stays one container, and still fails, never skips, when
   the image or podman is missing. A standing test pins the mask in the recipe text and says
   why.
5. **A standing proof of the property.** A test in the workspace tier fails if an
   `__init__.py` reappears at the namespace level under `src/`, and a test shows the live
   package has no `__file__` and that a second directory on the path contributes a module to
   it (built in `tmp_path`, both arms: with the namespace it resolves, with a planted root
   `__init__.py` it does not).
6. **No reader member changes.** `worker_execution.py` is not edited. If any member seems to
   need an edit, stop with DECISION beginning with the literal marker `REPIN-HANDOFF`.

## Touch-set

- `src/entropic_substrate/__init__.py` (deleted)
- `src/entropic_substrate/kernel/runtime/paths.py`
- `justfile` (the `logger-smoke-image` recipe and the `lint-imports` echo line only)
- `release-please-config.json`
- `tests/repo/test_release_please_config.py`
- `tests/repo/test_packaging_identity.py`
- `tests/repo/test_scope_patterns.py` (only if the mask needs a pin there)
- `tests/unit/historical/d_ladder/test_worker_source_anchor.py`
- the six test files listed under "Readers" above
- new tests for contract rows 4 and 5, under `tests/architecture/` or `tests/repo/`
- `tests/conftest.py` and one new standard-library-only module beside it for the path
  bootstrap (ruling R-ORIGIN), with its tests in `tests/repo/test_suite_plugin.py` or a new
  file under `tests/repo/`
- `pyproject.toml` only if `packages.find` must change for the build to find the namespace;
  that is a recon question, and if it must change, the pin at
  `test_packaging_identity.py:74` moves with it and the reason is stated

Not touched: any reader member; `tests/suite_plugin.py` (the origin probe, byte-identical);
`Containerfile`; `.pre-commit-config.yaml`; `uv.lock` unless
`uv lock` itself rewrites it (then it is regenerated, never hand-edited); `.importlinter`;
`scripts/suite_stages.py`, `scripts/member_table.py`; `tests/repo/test_collected_floor.py`
floors (a hub number the conductor raises; report the new counts); anything under
`.claude/workflows/` and `docs/plans/` (conductor-owned).

## Tracer bullet (pytest, CPU)

RED first, shown by a direct test run and never by a commit attempt: the contract row 5 test
that asserts no `__init__.py` at the namespace level fails on the unchanged tree. Then delete
the file, run `tests/unit/kernel/runtime` and the resolver's own tests, and show the resolver
RED with `RepoLayoutError` before `paths.py` is changed and GREEN after. Then the release and
packaging pins.

## Guard teeth (mutation, each RED, each restored byte-identical; both arms)

- re-create an empty `src/entropic_substrate/__init__.py`: the namespace test goes RED;
- remove the mask mount from the recipe: its pin goes RED;
- make the resolver fall back to the working directory when its anchor is missing: a test goes
  RED (the refusal arms of `test_worker_source_anchor.py`, rewritten for the new anchor, keep
  both a "cannot locate" arm and a "not a real directory" arm);
- point the resolver at a second, planted contributor directory placed first on the path: the
  resolver still returns the residue's source root, or refuses; it never returns the planted
  one;
- put the deleted file back into `release-please-config.json`'s extra files: the release test
  goes RED;
- remove the path bootstrap's pruning: `test_the_same_session_passes_when_the_tree_carries_its_own_source`
  goes RED on a tree with no root `__init__.py`;
- plant a foreign portion after the bootstrap has run: the origin probe still goes RED;
- make the bootstrap skip, instead of fail, on a `site-packages` entry that holds an owned
  root beside third-party code: a test goes RED;
- the happy path stays GREEN with every guard in place.

## Recon questions

- Does `uv build` or `uv pip install .` of the root project still ship every module once the
  root `__init__.py` is gone, with `[tool.setuptools.packages.find] where = ["src"]` unchanged?
  Measure by building a wheel into `tmp` and listing it. The pyproject form of `find` defaults
  to namespace discovery; confirm on setuptools as locked, do not assume.
- Which tests under `tests/` construct a fake package tree with a root `__init__.py` and rely
  on regular-package behaviour (for example `tests/repo/test_suite_plugin.py:197-222`, which
  copies `src`)? List them and say whether each still passes.
- Does anything read the wheel's or the installed distribution's version through
  `importlib.metadata` today? (`grep` found none under `src`; confirm for `scripts`, `tools`.)
- Does `tests/architecture/test_cold_import.py` or `test_module_identity.py` assume the root
  is importable as a module with a file?
- What does the `lint-imports` recipe's echo line print for a namespace, and is the line still
  worth keeping in another form (it exists so that an editable install pointing at the wrong
  tree is visible)?

## Handoff

`justfile`, `pyproject.toml`, `src/entropic_substrate/__init__.py` and `uv.lock` are hub
files: they are staged by the lane and committed by the conductor. Because the deletion and
its repairs must land in one cut to keep every commit green, this slice uses the hand-off
protocol for the whole change set: implement everything, prove RED and GREEN and every
mutation arm locally, STAGE the whole change set, save `git diff --cached --binary` to the
scratch path the conductor names in the ruling, run `just check` and quote its result, and
return status DECISION beginning with the literal marker `HUB-HANDOFF`. CORRECTED 2026-12-15:
run `just check` first, then stage and save the patch, because its lint step runs
`ruff check . --fix` and can change the files the patch was cut from. The conductor lands
one commit and resumes. Fixer rounds that touch a hub file repeat the hand-off; fixer rounds
that touch only tests commit on the lane branch with conventional messages, title 72
characters or fewer, body wrapped at 72, no attribution lines. Publishing is deferred: the
cascade certifies the tip and the exit gate locally and the conductor publishes the stack.

Every suite, `just check` included, runs under the host suite lock:
`uv run python tests/suite_lock.py <label> -- <command>`. Exit 75 means queued behind another
suite; wait and rerun, never bypass. One suite at a time; never two probes in parallel. A
wall-clock failure outside the diff in `tests/architecture/test_cold_import.py`, the CLI help
tests or the probe watchdog tests is the known class of FOR-1852 and FOR-1890: cite it, rerun
once, never touch a bound.

## Out of scope

Workspace members, `[tool.uv.workspace]`, the member table and every path-anchored config a
member row needs (slice 1b, FOR-1893); the import ban (FOR-1896); the spec loader (FOR-1895);
any change to `Containerfile`, the image or the attestation table; renaming any file.
