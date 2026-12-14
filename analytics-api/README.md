# Phase 6 — Analytics serving

Run after successful Phase 5 ingestion and dbt build, from repository root.

```bash
bash warehouse/serving/grant.sh
docker compose -f compose.yaml -f compose.warehouse.yaml -f compose.analytics.yaml up -d --build analytics-api
```

Open http://localhost:8001 and http://localhost:8001/docs. The old API on port 8000 is untouched. Check that a Trino worker is active before benchmarking. Pause source writes; refresh raw data using the incremental loader and run dbt build, then reapply grants whenever the marts are rebuilt.

```bash
python3 analytics-api/benchmark_serving.py
```

The script compares the same clinic KPIs across both backends, alternates query order and saves medians and raw measurements in `serving-results/`. The timing includes database connection setup; HTTP latency includes API overhead. It is not a pure engine benchmark. The live path computes metrics on demand; the warehouse path reads precomputed marts. Monthly amounts use encounter month, not payment dates. Decimal amounts are serialized as strings to preserve precision.

This is a local synthetic-data demo. It grants only SELECT on two marts to the warehouse API role, but the HTTP API itself has no authentication or TLS yet. Do not expose publicly. No pooling, caching, or multi-user load tests yet. The Trino connector is the existing local read-only database user. The two sources do not share a transaction snapshot; equality is only expected when source data and marts are synchronized.
