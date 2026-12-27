#!/bin/bash
set -euo pipefail
# -----------------------------------------------------------------------------
# run.sh - Entry point to start Omank components.
#
# Forwards to the omank CLI. With no argument it starts the backend
# via `serve`, supporting local and remote training at the same time.

# The remote trainer service is a separate entry point in this same project:
# `uv run omank-trainer` (see docs/remote-trainer.md). Local training does
# not need it; it calls the training code in-process.
#
# Usage:
#   ./run.sh [omank arguments]
#   ./run.sh [serve]
# -----------------------------------------------------------------------------
export PYTHONUNBUFFERED=1
exec uv run --no-sync omank "${1:-serve}" "${@:2}"
