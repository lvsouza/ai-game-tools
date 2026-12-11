#!/usr/bin/env bash
# Headless CPU generation into ./output (WAV by default).
#
# IMPORTANT: stop the running stack first (one model copy at a time):
#   docker compose stop
#   ./generate.sh --example example_01
#   docker compose up -d
#
# Examples:
#   ./generate.sh --example example_01
#   ./generate.sh --prompt "epic cinematic orchestral" --duration 90 --instrumental
set -euo pipefail
cd "$(dirname "$0")"
exec docker compose run --rm --no-deps -e ACESTEP_MODE=generate acestep "$@"
