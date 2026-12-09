"""Logger smoke: did the tape record what the code emitted?

One registry (``SERIES_PATHS``) names every emission path a series owns. The
probe pushes one representative event through the real logging substrate and
checks both faces of it:

* the JSON tape holds exactly one row carrying the event, every bound field
  and the rendered sentence as its message;
* the human stderr sink printed that same sentence once. On a pod that stderr
  line is what the provider's system log shows.

A new series joins by adding entries here and flipping the previous series'
entries to ``retired``. Active entries run at pre-push
(``tests/e2e/test_logger_smoke.py``); retired ones run in the ship-it post step
(the ``slow`` test in ``tests/repo/test_logger_smoke.py``). ``just
logger-smoke-image`` runs the active set inside the pinned image.

MEASURED 2026-11-22, one ``host.monitor.tick`` event, current source: host
in-process (arm64, Python 3.12.15) 1 row; pinned amd64 image under qemu
(x86_64, Python 3.12.3) 1 row, identical apart from the timestamp.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import io
import json
import re
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Literal, Protocol, cast

import member_table

Status = Literal["active", "retired"]
Selection = Literal["active", "retired", "all"]

EXIT_FAILED = 1
EXIT_NOTHING_EXAMINED = 2

# The tree this script was run from, taken from where THIS FILE is: never from a
# first-party module's location, which is the very thing the origin check judges.
REPO_ROOT = Path(__file__).resolve().parents[1]
DEPLOY_DOC = REPO_ROOT / "docs" / "deploy-h100.md"
LOGGING_MODULE = "entropic_substrate.kernel.runtime.logging"
_PIN = re.compile(r"^(ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64})\s*$", re.MULTILINE)

# Fixed probe payload. The float exercises the vocabulary's millisecond
# rendering; ``pod_name`` leads because ``render`` lists fields in keyword order.
PROBE_FIELDS: dict[str, object] = {"pod_name": "smoke-pod", "step": 7, "elapsed": 1.5}


class Emit(Protocol):
    def __call__(self, level: str, event: str, /, **fields: object) -> None: ...


class Render(Protocol):
    def __call__(self, event: str, /, **fields: object) -> str: ...


@dataclass(frozen=True, slots=True)
class SeriesPath:
    """One emission path: where its vocabulary lives and how it emits.

    ``emitter`` is ``module:function`` for a path with its own helper, or
    ``None`` for a path whose call sites write
    ``logger.bind(event=..., **fields).info(render(...))`` inline.
    """

    series: str
    name: str
    status: Status
    vocabulary: str
    event: str
    emitter: str | None = None


SERIES_PATHS: tuple[SeriesPath, ...] = (
    # Host side: the controller, the stop command and the wave monitor narrate
    # what they do TO a pod, from the operator's machine.
    SeriesPath(
        series="h",
        name="h-host",
        status="active",
        vocabulary="entropic_substrate.ladder.run.worker.h_probe_log_events",
        event="HOST_MONITOR_TICK",
        emitter="entropic_substrate.ladder.run.worker.h_probe_host_log:emit",
    ),
    # In-pod side: ``ladder/run/worker_command.py`` inside the container. Its
    # stderr is the pod's system log; its tape is ``worker-log.jsonl``.
    SeriesPath(
        series="h",
        name="h-pod",
        status="active",
        vocabulary="entropic_substrate.ladder.run.worker_log_events",
        event="WORKER_START",
    ),
)


@dataclass(frozen=True, slots=True)
class ProbeResult:
    name: str
    event: str
    ok: bool
    detail: str


def select(selection: Selection, *, paths: Sequence[SeriesPath] = SERIES_PATHS) -> list[SeriesPath]:
    return [entry for entry in paths if selection in ("all", entry.status)]


def event_of(entry: SeriesPath) -> str:
    value: object = getattr(importlib.import_module(entry.vocabulary), entry.event)
    if not isinstance(value, str):
        raise TypeError(f"{entry.vocabulary}.{entry.event} is not an event name")
    return value


def render_of(entry: SeriesPath) -> Render:
    # cast: a module attribute is untyped at this boundary; the probe's message
    # comparison is the runtime guard on what it returns.
    return cast("Render", importlib.import_module(entry.vocabulary).render)


def emitter_of(entry: SeriesPath) -> Emit:
    if entry.emitter is not None:
        module, _, function = entry.emitter.partition(":")
        # cast: same untyped module boundary; the tape comparison is the guard.
        return cast("Emit", getattr(importlib.import_module(module), function))
    render = render_of(entry)

    def inline(level: str, event: str, /, **fields: object) -> None:
        from entropic_substrate.kernel.runtime.logging import logger

        getattr(logger.bind(event=event, **fields), level)(render(event, **fields))

    return inline


def _mismatch(rows: list[dict[str, object]], stderr: str, event: str, sentence: str) -> str:
    # Count the whole tape, not only rows naming the event: a filter by event
    # hid a second, unrelated emission (review round 1, PR 440).
    if len(rows) != 1:
        return f"tape holds {len(rows)} rows, expected 1 for {event}"
    row = rows[0]
    if row.get("event") != event:
        return f"tape row carries event {row.get('event')!r}, expected {event!r}"
    lost = sorted(key for key, value in PROBE_FIELDS.items() if row.get(key) != value)
    if lost:
        return f"field(s) missing or changed on the tape: {lost}"
    if row.get("message") != sentence:
        return f"tape message is {row.get('message')!r}, expected {sentence!r}"
    # The human sink prints one line that ENDS with the sentence. Counting the
    # sentence anywhere passed on a loguru handler-error dump, which quotes the
    # record's message with no line printed (review round 2, PR 440).
    lines = stderr.splitlines()
    if len(lines) != 1:
        return f"stderr holds {len(lines)} lines, expected the 1 human line"
    if not lines[0].endswith(f" | {sentence}"):
        return f"stderr line is {lines[0]!r}, expected it to end with {sentence!r}"
    return ""


def source_roots(
    *, base: Path = REPO_ROOT, members: Sequence[member_table.Member] = member_table.MEMBERS
) -> tuple[Path, ...]:
    """Every member's source root under ``base``: where first-party code may be loaded from.

    In the pinned image ``base`` is ``/app`` and these are the recipe's mounts.
    """
    return tuple(base / member.source_root for member in members)


def modules_probed(entry: SeriesPath) -> tuple[str, ...]:
    """The first-party modules a probe of ``entry`` loads: the substrate, the vocabulary, the emitter."""
    names = [LOGGING_MODULE, entry.vocabulary]
    if entry.emitter is not None:
        names.append(entry.emitter.partition(":")[0])
    return tuple(dict.fromkeys(names))


def foreign_modules(
    names: Sequence[str],
    *,
    roots: Sequence[Path],
    loaded: Mapping[str, ModuleType | None] | None = None,
) -> list[str]:
    """``name (location)`` for each loaded module whose file lies under none of ``roots``.

    A module that is not loaded is not judged: there is no location to compare. One that
    is loaded without a file (a namespace package, a built-in) is named with that fact,
    because a first-party SOURCE module has a file and anything else vouches for nothing.
    """
    modules = sys.modules if loaded is None else loaded
    homes = [root.resolve() for root in roots]
    found: list[str] = []
    for name in names:
        module = modules.get(name)
        if module is None:
            continue
        file = getattr(module, "__file__", None)
        if not isinstance(file, str):
            found.append(f"{name} (no file origin)")
        elif not any(Path(file).resolve().is_relative_to(home) for home in homes):
            found.append(f"{name} ({file})")
    return found


def probe(
    entry: SeriesPath,
    tape: Path,
    *,
    emit: Emit | None = None,
    roots: Sequence[Path] | None = None,
) -> ProbeResult:
    """Emit one event through the real sinks and compare both faces of it.

    A probe also refuses, by module name, a first-party module it used that was loaded
    from outside the source roots (``source_roots``, or ``roots`` when given): the tape
    and the stderr line of foreign code say nothing about the code the pod runs.
    """
    from entropic_substrate.kernel.runtime.logging import configure_logging

    event = event_of(entry)
    sentence = render_of(entry)(event, **PROBE_FIELDS)
    captured = io.StringIO()
    try:
        with contextlib.redirect_stderr(captured):
            configure_logging(json_path=tape)
            (emit or emitter_of(entry))("info", event, **PROBE_FIELDS)
    finally:
        # The sinks above hold ``captured`` and ``tape``; leave none behind.
        configure_logging(json_path=None)
    foreign = foreign_modules(
        modules_probed(entry), roots=source_roots() if roots is None else roots
    )
    if foreign:
        listed = ", ".join(foreign)
        return ProbeResult(
            entry.name,
            event,
            False,
            f"loaded from outside the mounted source roots, so it proves nothing about the "
            f"code the image runs: {listed}",
        )
    lines = tape.read_text(encoding="utf-8").splitlines() if tape.exists() else []
    rows = [cast("dict[str, object]", json.loads(line)) for line in lines]
    detail = _mismatch(rows, captured.getvalue(), event, sentence)
    return ProbeResult(entry.name, event, not detail, detail)


def run(
    selection: Selection,
    *,
    paths: Sequence[SeriesPath] = SERIES_PATHS,
    roots: Sequence[Path] | None = None,
) -> int:
    chosen = select(selection, paths=paths)
    if not chosen:
        if selection == "retired":
            print("logger smoke: no retired paths")
            return 0
        print(f"logger smoke: nothing examined for {selection!r}", file=sys.stderr)
        return EXIT_NOTHING_EXAMINED
    failed = False
    with tempfile.TemporaryDirectory(prefix="logger-smoke-") as scratch:
        for entry in chosen:
            result = probe(entry, Path(scratch) / f"{entry.name}.jsonl", roots=roots)
            verdict = "PASS" if result.ok else "FAIL"
            print(f"logger smoke: {verdict} {result.name} {result.event} {result.detail}".rstrip())
            failed = failed or not result.ok
    return EXIT_FAILED if failed else 0


def image_ref(doc: Path = DEPLOY_DOC) -> str:
    """The digest-pinned image the deploy doc names; a tag is refused."""
    found = _PIN.findall(doc.read_text(encoding="utf-8"))
    if len(set(found)) != 1:
        raise ValueError(f"{doc} names {len(set(found))} digest-pinned images, expected 1")
    return found[0]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Logger smoke over the series registry.")
    commands = parser.add_subparsers(dest="command", required=True)
    runner = commands.add_parser("run", help="probe the selected series paths")
    runner.add_argument("--status", choices=("active", "retired", "all"), default="active")
    commands.add_parser("image-ref", help="print the digest-pinned image from the deploy doc")
    args = parser.parse_args(argv)
    if args.command == "image-ref":
        print(image_ref())
        return 0
    return run(cast("Selection", args.status))


if __name__ == "__main__":
    raise SystemExit(main())
