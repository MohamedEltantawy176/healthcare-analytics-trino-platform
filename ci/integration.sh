#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# This script changes synthetic source records and transitions the stack to HTTPS.
# Only use it on a fresh hosted CI runner, never on a developer's existing stack.
[[ "${GITHUB_ACTIONS:-}" == true && "${COMPOSE_PROJECT_NAME:-}" == healthcare-ci-* ]] || {
  echo 'Refusing to run outside an isolated GitHub Actions CI project.' >&2; exit 1;
}
[[ ! -e security/runtime/users.json ]] || { echo 'Unexpected existing runtime credentials' >&2; exit 1; }
BASE=(docker compose -f compose.yaml -f compose.warehouse.yaml)
echo '::group::Phase 1-3: Trino smoke tests'
docker compose up -d --build clinical-db billing-db trino trino-worker api
bash scripts/smoke.sh
echo '::endgroup::'
echo '::group::Phase 4-5: Warehouse and incremental recovery'
"${BASE[@]}" up -d --wait warehouse-db
"${BASE[@]}" build warehouse-tools
"${BASE[@]}" run --rm warehouse-tools python load_raw.py
bash warehouse/incremental/migrate.sh
"${BASE[@]}" run --rm warehouse-tools python load_incremental.py
bash warehouse/incremental/demo.sh
# Second run exercises UPDATE of the reserved synthetic invoice as well as replay.
bash warehouse/incremental/demo.sh
"${BASE[@]}" run --rm warehouse-tools dbt build --project-dir dbt
bash warehouse/serving/grant.sh
echo '::endgroup::'
echo '::group::Phase 6-8: Secure serving and monitoring'
python3 ci/secure_test.py
python3 ci/check_monitoring.py
echo '::endgroup::'
echo 'PASS end-to-end integration'
