#!/usr/bin/env bash
set -euo pipefail
run_sql() { docker compose exec -T trino trino --output-format CSV --execute "$1"; }
for attempt in $(seq 1 60); do
  if run_sql "SELECT count(*) FROM clinical.clinic.encounters" 2>/dev/null | grep -Fxq '"10000"'; then break; fi
  sleep 5
done
[[ "$(run_sql 'SELECT count(*) FROM clinical.clinic.encounters')" == '"10000"' ]]
[[ "$(run_sql 'SELECT count(*) FROM billing.finance.invoices')" == '"8000"' ]]
[[ "$(run_sql 'SELECT count(*) FROM system.runtime.nodes WHERE coordinator = false AND state = '\''active'\''')" == '"1"' ]]
quality=$(docker compose exec -T trino trino --output-format CSV --file /queries/02_quality.sql)
for check in orphan_invoice missing_invoice unexpected_invoice; do
  grep -Fxq "\"$check\",\"0\"" <<< "$quality"
done
curl --retry 10 --retry-all-errors --retry-delay 3 -fsS http://localhost:8000/kpis | python3 -c 'import json,sys; rows=json.load(sys.stdin); assert len(rows)==5; assert sum(r["visits"] for r in rows)==10000; assert sum(r["completed_visits"] for r in rows)==8000'
echo 'All smoke checks passed.'
