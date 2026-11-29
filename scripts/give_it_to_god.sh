#!/usr/bin/env bash
# Publish the Graphite stack READY, behind the gate its diff calls for.
#
#   just give-it-to-God        # the recipe wraps this in the host suite lock
#
# Operator ruling R26 (2026-11-27, docs/plans/series-plugin-topology.plan.md):
# the platform refactor publishes with this recipe instead of `just ship-it`
# and `just ship-it-full`, so pull requests arrive READY for review.
#
# One recipe must not mean one gate. scripts/ship_scope.py reads the stack's
# diff: exit 0 takes the static gate that `ship-it` runs, its needs-full exit
# takes `just check`, the live `container-test` gate and the logger smoke in
# the pinned image, and any other exit publishes nothing. The live gate is the
# only thing in this repository that runs the MLflow stack (house rule 1).
#
# Each gate step is its own statement on purpose. Under `set -e` bash does NOT
# exit when a command fails inside an `&&` list, so `check && container-test
# && logger-smoke-image` would let a red live gate fall through to the submit.
# Pinned by tests/repo/test_give_it_to_god.py, which runs this file with stub
# tools and reads the order they were called in.
#
# The submit line is `ship-it`'s with `--publish` in place of `--stack`, the
# operator's own shape for this recipe (2026-11-27, relayed by the sprint
# conductor: "its basically the `just ship-it` but `--publish` instead of
# `--stack`"). Without `--stack` gt submits the current branch and the branches
# below it, never one above: run it from the top of what you mean to publish.
#
# Deliberately no `--ai` on the submit: it regenerates the PR title blind to
# gitlint and commitizen (tests/repo/test_pr_authoring.py).
set -euo pipefail

scope=0
uv run python scripts/ship_scope.py || scope=$?

case "${scope}" in
  0)
    echo "give-it-to-God: static gate (the stack does not touch the live stack)" >&2
    just fmt-check lint typecheck lint-imports
    ;;
  3)
    echo "give-it-to-God: full gate (the stack touches the live stack)" >&2
    just check
    just container-test
    just logger-smoke-image
    ;;
  *)
    echo "give-it-to-God: ship_scope exited ${scope}; nothing was published" >&2
    exit "${scope}"
    ;;
esac

gt submit --publish --no-edit --no-interactive --always
just post-ship
