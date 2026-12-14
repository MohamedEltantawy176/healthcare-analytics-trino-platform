# Phase 4: Healthcare Data Warehouse

Additive Compose overlay for the existing project. Run from the project root.

```sh
docker compose -f compose.yaml -f compose.warehouse.yaml up -d warehouse-db
docker compose -f compose.yaml -f compose.warehouse.yaml build warehouse-tools
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools python load_raw.py
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools dbt debug --project-dir dbt
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools dbt build --project-dir dbt
docker compose -f compose.yaml -f compose.warehouse.yaml exec warehouse-db psql -U warehouse_owner -d healthcare_warehouse -c 'SELECT * FROM marts.mart_clinic_performance ORDER BY clinic_id;'
```

The original (non-benchmark) source tables are extracted through the Trino Python client, loaded in batches into PostgreSQL raw tables, and transformed by dbt-postgres. The raw refresh is transactional at the destination and rerunnable without duplicates. It is not a distributed snapshot across source databases and is not incremental. Run against stable synthetic sources only. dbt models build separately and are not an atomic publication of all marts. Source tables and benchmark tables are never modified. The new named volume persists the warehouse. No port is published for the warehouse. Credentials are local demo values only; production security and separate service roles are future phases. No warehouse catalog is added to Trino yet.

Expected original seed counts: 1000 patients, 10000 encounters, 8000 invoices, 5 clinics, 2000 encounters without invoices. The latter does not mean missed revenue. `paid_amount` is the sum of invoices marked paid, not a payment-event fact. Month is encounter month, not payment month. Clinic identifiers are derived from encounters because no clinic master exists. Patient dimension deliberately excludes birth year. The invoice uniqueness constraint is specific to the source contract.

Rerun the loader and dbt build to refresh. Incremental watermark and deletion handling are a separate phase because source tables do not currently have reliable update timestamps or CDC. Do not run compose down -v: it may remove data volumes. Add the overlay flags whenever managing the warehouse services.
