#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec docker compose -f compose.yaml -f compose.warehouse.yaml -f compose.analytics.yaml -f compose.observability.yaml -f compose.security.yaml "$@"
