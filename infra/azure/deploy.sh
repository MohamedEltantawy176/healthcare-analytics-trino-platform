#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
# Fresh, disposable cloud VM only. No local execution or automatic deployment.
[[ $# == 2 && "$2" == --confirm-fresh-azure-lab ]] || { echo 'Usage: bash infra/azure/deploy.sh VAULT_NAME --confirm-fresh-azure-lab'; exit 1; }
[[ ! -e security/runtime/users.json && ! -e .env ]] || { echo 'Existing runtime detected; refusing to overwrite.'; exit 1; }
python3 infra/azure/bootstrap_auth.py "$1"
BASE=(docker compose -f compose.yaml -f compose.warehouse.yaml)
docker compose up -d --build --scale trino-worker=1 clinical-db billing-db trino trino-worker api
bash scripts/smoke.sh
"${BASE[@]}" up -d --wait warehouse-db
"${BASE[@]}" build warehouse-tools
"${BASE[@]}" run --rm warehouse-tools python load_raw.py
bash warehouse/incremental/migrate.sh
"${BASE[@]}" run --rm warehouse-tools python load_incremental.py
"${BASE[@]}" run --rm warehouse-tools dbt build --project-dir dbt
bash security/start.sh
curl --fail --silent --show-error --retry 20 --retry-delay 3 --retry-all-errors --cacert security/runtime/ca.crt https://localhost:8443/health
printf '\nPASS: HTTPS health check. Run security/test_access.py and ci/check_monitoring.py for verification.\n'
