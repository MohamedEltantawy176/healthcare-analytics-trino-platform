# Healthcare Analytics & Federated Data Platform

Local portfolio prototype: query synthetic clinical and billing datasets stored in separate PostgreSQL instances through a Trino coordinator and worker. FastAPI exposes aggregated metrics only.

## Start

Requires Docker with Compose v2 and adequate memory (8 GB available to Docker recommended). Ports 8080 and 8000 must be free.

```bash
docker compose up -d --build
docker compose ps
docker compose exec trino trino
```

In the Trino CLI:

```sql
SHOW CATALOGS;
SHOW SCHEMAS FROM clinical;
SHOW TABLES FROM clinical.clinic;
SELECT * FROM system.runtime.nodes;
SELECT count(*) FROM clinical.clinic.encounters;
```

Exit with `quit;`. From the host terminal:

```bash
docker compose exec -T trino trino --file /queries/01_kpis.sql
docker compose exec -T trino trino --file /queries/02_quality.sql
docker compose exec -T trino trino --file /queries/03_performance.sql
bash scripts/smoke.sh
```

Web UI: http://localhost:8080. API docs: http://localhost:8000/docs. Endpoint: http://localhost:8000/kpis.

## Model and expected checks

1,000 synthetic patients, 10,000 encounters, 8,000 invoices; five clinics. No names or real medical records. Encounter grain is one row per encounter; billing has at most one invoice per encounter. Cross-source integrity is verified by SQL, not foreign keys. A left join keeps cancelled and missed encounters in the denominator. Paid amounts are a subset of billed amounts; they are not recognized revenue.

## Study tasks

- Capture the node list, KPI query, quality checks, and EXPLAIN / EXPLAIN ANALYZE outputs.
- Explain catalogs, schemas, connector pushdown, stages, tasks, splits, and coordinator/worker responsibilities.
- Compare plans with and without a selective date predicate. Repeat measurements and record observed data rather than inventing performance improvements.
- Investigate worker loss; this prototype does not implement HA or fault-tolerant execution.
- Optional: add a dashboard or a RAG assistant over synthetic operational documentation; do not expose clinical records to the model.

## Limitations

Local demonstration only: hardcoded demo database passwords, no TLS/authentication on Trino or API, no HA, no real data, no production deployment. Published ports are bound to loopback; database ports are not published. Do not deploy publicly. SQL users have read-only table access. Docker runtime and GitHub Actions must be verified by running the smoke checks. API dependency ranges should be locked after a successful local run.

## Clean up

`docker compose down -v` removes containers and project volumes; use this to regenerate demo data.

## Performance Engineering & Benchmarking

The platform was benchmarked using Trino 484 with
independent clinical and billing PostgreSQL databases.

### Benchmark Environment

- 200,000 clinical encounters
- 160,000 billing records
- One coordinator and up to two workers
- 36 measured query executions
- Automated KPI consistency validation
- Automatic, broadcast and partitioned joins

### Results

| Strategy    | Workers | Median Client Latency |
| ----------- | ------: | --------------------: |
| Automatic   |       1 |             186.76 ms |
| Broadcast   |       1 |             187.04 ms |
| Partitioned |       1 |             160.44 ms |
| Automatic   |       2 |             447.08 ms |
| Broadcast   |       2 |             175.39 ms |
| Partitioned |       2 |             159.19 ms |

### Key Findings

- Partitioned joins reduced median client latency
  by 64.4% compared with automatic optimization
  in the two-worker experiment.

- Execution plan analysis revealed differences in
  join orientation, build-side selection and
  dynamic filtering.

- Dynamic filtering collected 200,000 ranges
  without eliminating any billing records.

- Broadcast joins showed lower CPU consumption,
  peak memory and internal exchange volume in
  this workload.

- All join strategies returned identical KPIs.

### Limitations

The benchmark was executed locally using synthetic
data and shared physical hardware.

Three measured runs per configuration provide
initial performance observations rather than
production-grade scalability conclusions.

### Controlled Dynamic Filtering Experiment

A controlled experiment was conducted to isolate
the impact of dynamic filtering on federated
query performance in Trino 484.

#### Experimental Setup

- 200,000 clinical encounters
- 160,000 billing records
- One coordinator and two active workers
- 20 measured query executions
- 10 repetitions per configuration
- Alternating execution order
- Identical SQL workload
- Automatic join distribution

Both configurations selected the same partitioned
right join with the same build-side orientation.

#### Results

| Metric                |   Enabled |  Disabled |
| --------------------- | --------: | --------: |
| Median client latency | 420.33 ms | 155.60 ms |
| Median elapsed time   |    411 ms |    146 ms |
| Median CPU time       |    170 ms |    111 ms |
| Median peak memory    |  10.19 MB |   1.17 MB |
| Processed rows        |   360,000 |   360,000 |

#### Key Findings

- 62.98% reduction in median client latency.
- 88.53% reduction in median peak memory.
- 34.71% reduction in median CPU time.
- Disabling dynamic filtering was faster in
  all 10 paired experiments.
- All configurations returned identical KPIs.

Execution plan analysis revealed that dynamic
filtering collected 200,000 ranges without
eliminating any billing records.

The findings demonstrate the importance of
workload-specific query optimization,
filter selectivity and execution plan analysis.

#### Limitations

The experiment uses synthetic data and a local
Docker-based cluster on shared physical hardware.

The results are workload-specific and do not
justify globally disabling dynamic filtering
in production environments.
