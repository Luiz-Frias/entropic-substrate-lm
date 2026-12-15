"""Teeth for ``scripts/logger_smoke.py``: the series registry and its probe.

The probe asks one question per registered emission path: did the tape record
what the code emitted, and did the human stderr line (the one a pod's system
log shows) say the same thing. These tests pin the registry's coverage and
show the probe going RED when an emitter drops or garbles the event.
"""

from __future__ import annotations

import os
import subprocess  # nosec B404 -- this interpreter, fixed argv
import sys
from pathlib import Path

import logger_smoke as smoke
import member_table
import pytest

import repo_paths
from entropic_substrate.kernel.runtime.logging import logger

ACTIVE = smoke.SERIES_PATHS[0]


def test_every_log_vocabulary_module_has_a_registry_entry() -> None:
    # Every member's source root (scripts/member_table.py), not a literal `src`:
    # a vocabulary module that lands in a new member must still be found here.
    sources = [repo_paths.REPO_ROOT / member.source_root for member in member_table.MEMBERS]
    found = {
        ".".join(path.relative_to(source).with_suffix("").parts)
        for source in sources
        for path in source.rglob("*_log_events.py")
    }
    assert found, "the glob matched no vocabulary module, so this test examined nothing"
    registered = {entry.vocabulary for entry in smoke.SERIES_PATHS}
    assert found <= registered, f"unregistered log vocabularies: {sorted(found - registered)}"


def test_registry_names_are_unique_and_at_least_one_path_is_active() -> None:
    names = [entry.name for entry in smoke.SERIES_PATHS]
    assert len(names) == len(set(names))
    assert smoke.select("active")


def test_registry_entries_resolve_to_real_events_and_emitters() -> None:
    for entry in smoke.SERIES_PATHS:
        assert isinstance(smoke.event_of(entry), str)
        assert callable(smoke.emitter_of(entry))


def test_probe_fails_when_the_emitter_drops_the_event(tmp_path: Path) -> None:
    def silent(_level: str, _event: str, **_fields: object) -> None:
        return None

    result = smoke.probe(ACTIVE, tmp_path / "tape.jsonl", emit=silent)

    assert not result.ok
    assert "tape" in result.detail


def test_probe_fails_when_the_human_line_is_not_the_rendered_sentence(tmp_path: Path) -> None:
    def garbled(level: str, event: str, **fields: object) -> None:
        getattr(logger.bind(event=event, **fields), level)("something else entirely")

    result = smoke.probe(ACTIVE, tmp_path / "tape.jsonl", emit=garbled)

    assert not result.ok
    assert "message" in result.detail or "stderr" in result.detail


def test_probe_fails_when_a_bound_field_never_reaches_the_tape(tmp_path: Path) -> None:
    def lossy(level: str, event: str, **fields: object) -> None:
        sentence = smoke.render_of(ACTIVE)(event, **fields)
        getattr(logger.bind(event=event), level)(sentence)

    result = smoke.probe(ACTIVE, tmp_path / "tape.jsonl", emit=lossy)

    assert not result.ok
    assert "field" in result.detail


def test_probe_fails_when_the_emitter_adds_a_second_unrelated_row(tmp_path: Path) -> None:
    # Review round 1 (PR 440): a row filter by event name let a second,
    # unrelated emission through, so two emissions read as one.
    real = smoke.emitter_of(ACTIVE)

    def chatty(level: str, event: str, **fields: object) -> None:
        real(level, event, **fields)
        logger.bind(event="unrelated.event").info("an extra line nobody asked for")

    result = smoke.probe(ACTIVE, tmp_path / "tape.jsonl", emit=chatty)

    assert not result.ok
    assert "2 rows" in result.detail


def test_probe_fails_when_stderr_quotes_the_sentence_without_printing_the_line(
    tmp_path: Path,
) -> None:
    # Review round 2 (PR 440). A handler-error dump from loguru quotes the
    # record's message, so counting the sentence anywhere on stderr passed
    # with no human line printed. Simulated here: the record goes out as a
    # report (the human sink filters those out, the tape still records it)
    # and a dump-shaped block naming the sentence is written to stderr.
    import sys

    def dumping(level: str, event: str, **fields: object) -> None:
        sentence = smoke.render_of(ACTIVE)(event, **fields)
        getattr(logger.bind(event=event, report=True, **fields), level)(sentence)
        sys.stderr.write(
            "--- Logging error in Loguru Handler #1 ---\n"
            f"Record was: {{'message': {sentence!r}}}\n"
            "--- End of logging error ---\n"
        )

    result = smoke.probe(ACTIVE, tmp_path / "tape.jsonl", emit=dumping)

    assert not result.ok
    assert "stderr" in result.detail


def test_run_with_nothing_active_is_refused_not_green(capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke.run("active", paths=()) == smoke.EXIT_NOTHING_EXAMINED
    assert "nothing" in capsys.readouterr().err


def test_run_with_no_retired_paths_passes_and_says_so(capsys: pytest.CaptureFixture[str]) -> None:
    assert smoke.run("retired", paths=()) == 0
    assert "no retired" in capsys.readouterr().out


def test_image_ref_reads_the_digest_pin_from_the_deploy_doc(tmp_path: Path) -> None:
    digest = "sha256:" + "a" * 64
    doc = tmp_path / "deploy.md"
    doc.write_text(f"prose\n\n```text\nghcr.io/owner/name@{digest}\n```\n")

    assert smoke.image_ref(doc) == f"ghcr.io/owner/name@{digest}"


def test_image_ref_refuses_a_doc_without_a_digest_pin(tmp_path: Path) -> None:
    doc = tmp_path / "deploy.md"
    doc.write_text("ghcr.io/owner/name:latest\n")

    with pytest.raises(ValueError, match="digest"):
        smoke.image_ref(doc)


@pytest.mark.slow
def test_retired_paths_still_record_what_they_emit(tmp_path: Path) -> None:
    for entry in smoke.select("retired"):
        result = smoke.probe(entry, tmp_path / f"{entry.name}.jsonl")
        assert result.ok, f"{entry.name}: {result.detail}"


# --- the smoke refuses a module loaded from outside the mounted source roots --------
#
# Carried finding 2 of slice 1a. Without the mask the image's own regular copy of the
# namespace root wins whole, and the smoke printed PASS for code the pod would not run.
# The refusal is in the smoke itself, so removing the mask turns the container run RED.
# The container runs once, only through the recipe; here a foreign REGULAR package is
# planted ahead of everything in a child interpreter (never in this session, whose own
# origin probe would refuse it), which is exactly what the unmasked image does.

FOREIGN_VOCABULARY = """\
EVENT = "foreign.event"


def render(event, /, **fields):
    return " ".join([event, *(f"{key}={value}" for key, value in fields.items())])
"""

CHILD = """\
import sys
from pathlib import Path

foreign, scripts, widen = sys.argv[1:4]
sys.path.insert(0, foreign)
sys.path.append(scripts)
import logger_smoke as smoke

entry = smoke.SeriesPath(
    series="x", name="foreign-copy", status="active", vocabulary="foreign_vocabulary", event="EVENT"
)
roots = (*smoke.source_roots(), Path(foreign)) if widen == "widen" else None
raise SystemExit(smoke.run("active", paths=[entry], roots=roots))
"""


def _plant_foreign_copy(tmp_path: Path) -> Path:
    """A regular ``entropic_substrate`` holding a working copy of the logging substrate."""
    foreign = tmp_path / "foreign"
    runtime = foreign / "entropic_substrate" / "kernel" / "runtime"
    runtime.mkdir(parents=True)
    for directory in (foreign / "entropic_substrate", runtime.parent, runtime):
        (directory / "__init__.py").write_text("", encoding="utf-8")
    source = (
        repo_paths.REPO_ROOT / "src" / "entropic_substrate" / "kernel" / "runtime" / "logging.py"
    )
    (runtime / "logging.py").write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    (foreign / "foreign_vocabulary.py").write_text(FOREIGN_VOCABULARY, encoding="utf-8")
    return foreign


def _run_child(foreign: Path, mode: str) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    return subprocess.run(  # nosec B603 -- this interpreter, fixed argv, no shell
        [sys.executable, "-c", CHILD, str(foreign), str(repo_paths.REPO_ROOT / "scripts"), mode],
        cwd=foreign,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_a_foreign_copy_that_would_have_passed_is_the_control(tmp_path: Path) -> None:
    """With the foreign root allowed, the same planted copy PASSES: the refusal is the only gate."""
    done = _run_child(_plant_foreign_copy(tmp_path), "widen")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "PASS foreign-copy" in done.stdout


def test_the_smoke_refuses_a_module_loaded_from_outside_the_mounted_roots(tmp_path: Path) -> None:
    foreign = _plant_foreign_copy(tmp_path)
    done = _run_child(foreign, "refuse")
    assert done.returncode == smoke.EXIT_FAILED, done.stdout + done.stderr
    assert "PASS" not in done.stdout
    assert "FAIL foreign-copy" in done.stdout
    assert "entropic_substrate.kernel.runtime.logging" in done.stdout
    assert "foreign_vocabulary" in done.stdout
    assert str(foreign) in done.stdout, "the refusal names where the module was loaded from"


def test_the_allowed_roots_come_from_the_scripts_own_location_and_every_member() -> None:
    roots = smoke.source_roots()
    assert roots == tuple(
        Path(smoke.__file__).resolve().parents[1] / member.source_root
        for member in member_table.MEMBERS
    )
    assert len(roots) == len(member_table.MEMBERS) >= 8


def test_a_module_inside_a_member_root_is_not_foreign() -> None:
    inside = smoke.foreign_modules(
        ["entropic_substrate.kernel.runtime.logging"], roots=smoke.source_roots()
    )
    assert inside == []


def test_a_module_outside_every_root_is_named_with_its_location(tmp_path: Path) -> None:
    named = smoke.foreign_modules(["json"], roots=(tmp_path,))
    assert len(named) == 1
    assert named[0].startswith("json (") and "json" in named[0]


def test_a_module_that_is_not_loaded_is_not_judged() -> None:
    assert smoke.foreign_modules(["no_such_module_was_loaded"], roots=()) == []
