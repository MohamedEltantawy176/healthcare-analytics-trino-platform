#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
docker compose exec -T clinical-db psql -X -v ON_ERROR_STOP=1 -U owner -d clinical < warehouse/incremental/clinical.sql
docker compose exec -T billing-db psql -X -v ON_ERROR_STOP=1 -U owner -d billing < warehouse/incremental/billing.sql
echo 'Source timestamp migration completed.'
