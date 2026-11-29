"""Contracts for ``scripts/pin_compose_provider.sh``: the live gate's compose regime.

MEASURED 2026-11-28 (platform refactor, horizon M1, tip 676ee2fd): the live
gate failed with the MLflow server answering its own health check with 200.
``podman compose`` is a dispatcher: it runs whichever external provider it
finds, and since Docker Desktop put ``docker-compose`` on ``PATH`` on
2026-11-24 it found that one first (podman 6.1.4, Docker Compose v5.7.1).
Docker Compose names a container ``<project>-<service>-1``. Everything in
``scripts/run_container_test.sh`` and the live tests was measured under
podman-compose 1.6.0, which names it ``<project>_<service>_1``, so the health
wait inspected a container that did not exist, hid the error behind
``2>/dev/null`` and timed out after 120 s. With
``PODMAN_COMPOSE_PROVIDER`` pointing at podman-compose, the same tree passed
all three phases (43, 3 and 3 tests).

The pin is BEHAVIOURAL here: the script is sourced for real, with a private
``PATH`` that holds or lacks a stub provider, and the test reads what it
exported. Reading the gate's text for the variable name would pass a pin that
resolves the wrong binary.
"""

from __future__ import annotations

import shutil
import subprocess  # nosec B404 -- bash by absolute path, the repo's own script
from pathlib import Path

import pytest
import ship_scope

import repo_paths

REPO_ROOT = repo_paths.REPO_ROOT
SCRIPT = REPO_ROOT / "scripts" / "pin_compose_provider.sh"
GATE = REPO_ROOT / "scripts" / "run_container_test.sh"
# Read from a CHILD of the sourcing shell: only an exported value gets there, and
# the live tests that run compose themselves are children of the gate.
PROBE = """source "$1" && "$BASH" -c 'printf "%s" "$PODMAN_COMPOSE_PROVIDER"'"""
BASH = shutil.which("bash")


def _stub(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    stub = folder / name
    stub.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
    stub.chmod(0o755)
    return stub


def _source(
    path_dirs: list[Path], *, preset: str | None = None
) -> subprocess.CompletedProcess[str]:
    # The PATH holds the stub folders and NOTHING else: a real podman-compose in
    # /usr/bin or /bin would otherwise be found by the "there is none" case
    # (review of pull request 468). The pin script uses shell builtins only, and
    # bash itself is run by absolute path.
    assert BASH is not None, "bash is not installed"
    env = {"PATH": ":".join(str(folder) for folder in path_dirs)}
    if preset is not None:
        env["PODMAN_COMPOSE_PROVIDER"] = preset
    return subprocess.run(  # nosec B603 -- bash by absolute path, fixed argv
        [BASH, "-c", PROBE, "probe", str(SCRIPT)],
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def test_the_pin_exports_the_podman_compose_it_finds_on_the_path(tmp_path: Path) -> None:
    provider = _stub(tmp_path / "bin", "podman-compose")
    done = _source([tmp_path / "bin"])
    assert done.returncode == 0, done.stderr
    assert done.stdout == str(provider)


def test_the_pin_wins_over_a_docker_compose_earlier_on_the_path(tmp_path: Path) -> None:
    """The regime that failed: another provider is found first by the dispatcher."""
    _stub(tmp_path / "docker", "docker-compose")
    provider = _stub(tmp_path / "brew", "podman-compose")
    done = _source([tmp_path / "docker", tmp_path / "brew"])
    assert done.returncode == 0, done.stderr
    assert done.stdout == str(provider)


def test_the_pin_replaces_a_different_provider_already_in_the_environment_and_says_so(
    tmp_path: Path,
) -> None:
    provider = _stub(tmp_path / "bin", "podman-compose")
    other = _stub(tmp_path / "docker", "docker-compose")
    done = _source([tmp_path / "bin"], preset=str(other))
    assert done.returncode == 0, done.stderr
    assert done.stdout == str(provider)
    assert f"replacing PODMAN_COMPOSE_PROVIDER={other}" in done.stderr


def test_without_podman_compose_the_gate_refuses_by_name_instead_of_using_what_is_there(
    tmp_path: Path,
) -> None:
    _stub(tmp_path / "docker", "docker-compose")
    done = _source([tmp_path / "docker"])
    assert done.returncode != 0
    assert done.stdout == ""
    assert "podman-compose is not on PATH" in done.stderr
    assert "brew install podman-compose" in done.stderr


def test_a_provider_in_a_system_directory_is_only_found_when_that_directory_is_on_the_path(
    tmp_path: Path,
) -> None:
    """The private PATH really is private: nothing outside the folders given is searched."""
    system = _stub(tmp_path / "usr-bin", "podman-compose")
    assert _source([tmp_path / "empty"]).returncode != 0
    found = _source([tmp_path / "empty", tmp_path / "usr-bin"])
    assert found.returncode == 0, found.stderr
    assert found.stdout == str(system)


def test_the_script_is_executable_and_guarded_by_the_full_gate() -> None:
    assert SCRIPT.stat().st_mode & 0o111, "scripts/pin_compose_provider.sh must be executable"
    assert ship_scope.requires_full(["scripts/pin_compose_provider.sh"]) == [
        "scripts/pin_compose_provider.sh"
    ]


def test_the_gate_pins_the_provider_before_its_first_compose_call() -> None:
    gate = GATE.read_text(encoding="utf-8")
    pin = 'source "${SCRIPT_DIR}/pin_compose_provider.sh"'
    assert gate.count(pin) == 1
    assert gate.index(pin) < gate.index("COMPOSE=(podman compose")
    assert gate.index(pin) < gate.index('"${COMPOSE[@]}" up -d --build')


def test_the_gate_names_a_missing_container_before_it_waits_for_health() -> None:
    """A wrong container name must fail at once, by name, not as a 120 s health timeout."""
    gate = GATE.read_text(encoding="utf-8")
    up = gate.index('"${COMPOSE[@]}" up -d --build')
    exists = gate.index('podman container exists "$MLFLOW_CONTAINER"')
    wait = gate.index('say "waiting for mlflow to report healthy..."')
    assert up < exists < wait
    refusal = gate[exists:wait]
    assert "exit 1" in refusal
    assert "podman ps -a" in refusal, "the refusal must show what compose really created"


@pytest.mark.parametrize("live_test", ["test_caddy_auth.py", "test_mlflow_allowed_hosts.py"])
def test_the_live_tests_that_boot_their_own_stack_run_under_the_gates_pin(live_test: str) -> None:
    """They call ``podman compose`` themselves and inspect ``<project>_mlflow_1``;
    the pin reaches them only because the gate EXPORTS it and they are its children."""
    text = (REPO_ROOT / "tests" / "live" / live_test).read_text(encoding="utf-8")
    assert '_mlflow_1"' in text, "control: this file still assumes the podman-compose name"
    assert "export PODMAN_COMPOSE_PROVIDER" in SCRIPT.read_text(encoding="utf-8")
