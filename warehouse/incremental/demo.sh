#!/usr/bin/env bash
# Writes ONLY reserved synthetic test IDs. Repeated runs update the demo invoice.
set -euo pipefail
cd "$(dirname "$0")/../.."
DC=(docker compose -f compose.yaml -f compose.warehouse.yaml)
load() { "${DC[@]}" run --rm warehouse-tools python load_incremental.py "$@"; }
warehouse() { "${DC[@]}" exec -T warehouse-db psql -X -qAt -v ON_ERROR_STOP=1 -U warehouse_owner -d healthcare_warehouse "$@"; }
snapshot() { warehouse -c "SELECT json_build_array((SELECT count(*) FROM raw.patients),(SELECT count(*) FROM raw.encounters),(SELECT count(*) FROM raw.invoices),(SELECT row_to_json(p) FROM raw.patients p WHERE patient_id=900001),(SELECT row_to_json(e) FROM raw.encounters e WHERE encounter_id=900001),(SELECT row_to_json(i) FROM raw.invoices i WHERE invoice_id=900001),(SELECT json_agg(w ORDER BY source_table) FROM etl.watermarks w));"; }
# Bootstrap or catch up on previous changes.
load
before=$(snapshot)
"${DC[@]}" exec -T clinical-db psql -X -v ON_ERROR_STOP=1 -U owner -d clinical <<'SQL'
BEGIN;
INSERT INTO clinic.patients(patient_id,birth_year) VALUES (900001,1990) ON CONFLICT (patient_id) DO NOTHING;
INSERT INTO clinic.encounters(encounter_id,patient_id,clinic_id,visit_date,status) VALUES (900001,900001,1,DATE '2026-12-14','completed') ON CONFLICT (encounter_id) DO NOTHING;
COMMIT;
SQL
"${DC[@]}" exec -T billing-db psql -X -v ON_ERROR_STOP=1 -U owner -d billing <<'SQL'
INSERT INTO finance.invoices AS i(invoice_id,encounter_id,amount_eur,paid) VALUES (900001,900001,125.00,true) ON CONFLICT (invoice_id) DO UPDATE SET amount_eur=i.amount_eur+1;
SQL
# Intentionally fail before the target transaction commits.
if failure=$(load --fail-after encounters 2>&1); then
  echo 'ERROR: expected injected failure did not occur' >&2; exit 1
fi
printf '%s\n' "$failure"
if [[ "$failure" != *'Injected failure after encounters'* ]]; then
  echo 'ERROR: failed for an unexpected reason' >&2; exit 1
fi
[[ "$before" == "$(snapshot)" ]] || { echo 'ERROR: rollback snapshot changed' >&2; exit 1; }
echo 'PASS: rollback preserved demo rows, counts and all watermarks'
load
# Verify target equals the demo source record and references are correct.
expected=$("${DC[@]}" exec -T billing-db psql -X -qAt -v ON_ERROR_STOP=1 -U owner -d billing -c 'SELECT amount_eur FROM finance.invoices WHERE invoice_id=900001;')
actual=$(warehouse -c 'SELECT amount_eur FROM raw.invoices WHERE invoice_id=900001;')
[[ "$expected" == "$actual" ]] || { echo 'ERROR: invoice amount mismatch' >&2; exit 1; }
[[ "$(warehouse -c 'SELECT count(*) FROM raw.patients p JOIN raw.encounters e USING(patient_id) JOIN raw.invoices i USING(encounter_id) WHERE p.patient_id=900001 AND e.encounter_id=900001 AND i.invoice_id=900001;')" == 1 ]] || { echo 'ERROR: demo join invalid' >&2; exit 1; }
echo 'PASS: new/updated source records reached the warehouse'
# No new source mutations here: lookback may reread rows but applies zero changes.
replay=$(load)
printf '%s\n' "$replay"
# Parse the JSON success output, ignoring Docker messages written to stderr.
REPLAY="$replay" python3 - <<'PY'
import json, os
s=os.environ['REPLAY']; data=json.JSONDecoder().raw_decode(s[s.index('{'):])[0]
assert all(x['applied']==0 for x in data.values()), data
print('PASS: replay applied zero changes')
PY
warehouse -c 'SELECT source_table,last_successful_upper_bound,committed_at FROM etl.watermarks ORDER BY source_table;'
echo 'Next: run dbt build to refresh and test the marts.'
