#!/usr/bin/env bash
# pin_compose_provider.sh: the compose provider the live gate was measured under.
#
# `podman compose` is a dispatcher. It runs the first external provider it
# finds, and which one that is depends on what else is installed.
#
# MEASURED 2026-11-28 (platform refactor, horizon M1, tip 676ee2fd, podman
# 6.1.4): Docker Desktop had put /usr/local/bin/docker-compose on PATH on
# 2026-11-24, and `podman compose` printed "Executing external compose
# provider /usr/local/bin/docker-compose" (Docker Compose v5.7.1). That
# provider names a container <project>-<service>-1. Everything in
# run_container_test.sh and in tests/live was measured under podman-compose
# 1.6.0, which names it <project>_<service>_1: the .env interpolation rules,
# the `ps -q` behaviour, and the container names the health waits inspect.
# The gate's wait then inspected a container that did not exist, the error
# went to /dev/null, and the gate failed after 120 s with the MLflow server
# answering its own health check with 200. Same tree, same minute, with
# PODMAN_COMPOSE_PROVIDER set to podman-compose: all three phases passed
# (43, 3 and 3 tests).
#
# So the provider is pinned, not discovered: this file exports
# PODMAN_COMPOSE_PROVIDER as the podman-compose on PATH, replaces any other
# value (and says so), and refuses by name when there is none. It never
# falls back to whatever provider happens to be installed: a gate that ran
# under another provider vouches for a regime nobody measured.
#
# EXTRACTED to its own file, like derive_compose_project.sh, so its
# behaviour is testable without .env, AWS credentials or podman:
# tests/repo/test_pin_compose_provider.py sources it with a private PATH.
# EXPORTED, because tests/live/test_mlflow_allowed_hosts.py and
# tests/live/test_caddy_auth.py call `podman compose` themselves, as
# children of the gate.
#
# Sourced, not executed: it must change the caller's environment.

_pinned_provider="$(command -v podman-compose || true)"
if [[ -z "${_pinned_provider}" ]]; then
  printf '\n[container-test] podman-compose is not on PATH. The live gate is measured under podman-compose only and does not fall back to another compose provider. Install it (brew install podman-compose) and run the gate again.\n' >&2
  # `return` when sourced, `exit` when run directly: either way the caller stops.
  # shellcheck disable=SC2317
  return 1 2>/dev/null || exit 1
fi
if [[ -n "${PODMAN_COMPOSE_PROVIDER:-}" && "${PODMAN_COMPOSE_PROVIDER}" != "${_pinned_provider}" ]]; then
  printf '\n[container-test] replacing PODMAN_COMPOSE_PROVIDER=%s with %s: the gate is measured under podman-compose only\n' "${PODMAN_COMPOSE_PROVIDER}" "${_pinned_provider}" >&2
fi
export PODMAN_COMPOSE_PROVIDER="${_pinned_provider}"
unset _pinned_provider
