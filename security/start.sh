#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for f in users.json server.crt server.key ca.crt; do
  test -s "security/runtime/$f" || { echo 'Run python3 security/setup.py first'; exit 1; }
done
bash security/compose.sh config --quiet
# Stop the old unauthenticated API if it was started in earlier phases.
bash security/compose.sh stop api
bash warehouse/serving/grant.sh
# The overlay removes the Trino/analytics published ports; this can recreate containers.
bash security/compose.sh up -d --build --scale trino-worker=2 trino trino-worker analytics-api prometheus grafana security-gateway
