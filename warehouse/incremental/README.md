# Phase 5 — Incremental loading lab

From the existing project root (after extracting these new files):

```sh
bash warehouse/incremental/migrate.sh
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools python load_incremental.py
bash warehouse/incremental/demo.sh
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools dbt build --project-dir dbt
```

The first run bootstraps existing records (including those loaded by Phase 4); later runs use an inclusive 300-second lookback and a fixed UTC upper bound. Source timestamps for existing synthetic rows use a sentinel (2000-01-01), not actual historical modification times. New/updated rows are timestamped by triggers. Raw upserts and per-table checkpoints commit in one target transaction. Replays may read the same rows but do not rewrite unchanged values. All models retain their Phase 4 materializations: **raw ingestion is incremental; dbt rebuilds the marts**. Do not run `load_raw.py` concurrently with this loader; use the new loader going forward.

The demo changes reserved synthetic IDs 900001 only and intentionally fails once to test rollback. It leaves demo data in the source and warehouse; on the first run after the original seed, counts should become 1001 patients, 10001 encounters and 8001 invoices. Repeated demos update the demo invoice amount by EUR 1. Run in an isolated lab with no other writers. The replay check assumes no other source changes.

Inspect checkpoints in the warehouse:

```sql
SELECT * FROM etl.watermarks ORDER BY source_table;
```

Recovery: `python load_incremental.py --full-scan` inside warehouse-tools re-reads all source rows and upserts them. It does not delete missing target rows or force older source versions over newer target versions. The old full-refresh loader is not required. Never use these scripts against real clinical data.

## Limitations

Timestamp polling is not log-based CDC. Physical deletes and primary key changes are not tracked; cross-database reads are not a globally consistent snapshot. The lookback mitigates late commits and small clock differences but cannot guarantee capture of transactions delayed beyond the overlap. For production consider PostgreSQL logical decoding / Debezium, tombstones, reconciliation, and orchestration. Raw and dbt run in separate transactions; a failed dbt build may leave marts stale until retried. The raw loader serializes concurrent instances via a warehouse advisory lock. Local credentials and unencrypted HTTP are inherited from the earlier lab.
