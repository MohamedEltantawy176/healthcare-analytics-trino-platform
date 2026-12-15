# Worker failure and recovery lab (Trino 484)

**Local synthetic data only. Do not run on a shared or production cluster.** The experiment deliberately kills one existing Trino worker with SIGKILL. It does not create resources, modify configuration or delete volumes. Pause all other queries and source writes first. Run from the project root after Phase 8 secure serving is running, with Prometheus and exactly two active workers.

```bash
bash security/compose.sh ps
python3 resilience/worker_failure.py --confirm-local
```

The host needs Python 3 and Docker Compose; no extra packages. The probe runs via `docker compose exec` inside the existing analytics-api container, so Trino need not be published to the host. It checks `retry_policy=NONE`, maps the workers to their running Docker containers, and records the existing KPI results. The bounded read-only workload performs a SHA-256 checksum over synthetic encounter IDs crossed with a generated sequence (default fanout 2,000, no data is materialized). It observes a running task on a mapped worker before killing that container, collects the query result/error, waits for one registered worker, compares federated KPIs and warehouse counts with pre-failure values, checks the Prometheus `TrinoWorkersBelowTwo` rule, restarts the same container and measures registration recovery. The alert must be initially inactive. Query runtime is capped at 120 seconds; waiting for node detection/alerts can take several minutes.

If no active task was observed, the script aborts without injecting a failure. Try `--fanout 4000` if the query completes too quickly (maximum 5,000; more CPU work). The query may finish between observation and kill; a successful or missing final result is **not** evidence of transparent fault tolerance. `report.json` distinguishes observations from assumptions. An observed FAILED state alone does not establish a worker-caused error; inspect `inflight_result.error.errorName` and the timings. The monitoring query is separate from the workload.

Results: `resilience-results/<UTC timestamp>/report.json`, `workload.sql`, `inflight-client.log` (if the workload reached the failure stage). `warehouse_match` checks aggregate row count and encounter count only; it is not a full warehouse reconciliation or an authenticated API test. `restart_to_registration_seconds` measures from restart request to two workers visible, not full service RTO. `alert_firing_observed` and `alert_resolved_observed` are separate from query correctness. A missing alert is not a pass. Review `workers_restored` and `recovery_kpis_match` before considering the lab complete.

The `finally` block attempts to restart the worker and cancel any remaining test query. If the script is force-killed or Docker is unavailable, restore manually:

```bash
bash security/compose.sh up -d --no-deps --scale trino-worker=2 trino-worker
bash security/compose.sh ps
```

Never use `down -v` to recover this lab. Do not commit raw client logs without reviewing them. Do not upload secrets.

## What the experiment does and does not prove

- One worker can be unavailable while new queries succeed on a remaining worker, after detection, if capacity is sufficient.
- The default NONE retry policy does not promise transparent recovery of an interrupted query.
- Trino QUERY retry can retry a whole query; TASK retry retries tasks and needs an exchange manager. Both require compatible connectors and configuration. This lab does not enable them.
- One coordinator and one physical Docker host remain single points of failure. No coordinator HA, automatic infrastructure replacement, production SLA, backup/restore or cloud deployment is demonstrated.

Official docs: https://trino.io/docs/current/admin/fault-tolerant-execution.html and https://trino.io/docs/current/connector/system.html
