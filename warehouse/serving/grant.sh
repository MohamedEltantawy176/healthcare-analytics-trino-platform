#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
docker compose -f compose.yaml -f compose.warehouse.yaml exec -T warehouse-db \
  psql -v ON_ERROR_STOP=1 -U warehouse_owner -d healthcare_warehouse < warehouse/serving/grants.sql
