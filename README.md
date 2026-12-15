# Healthcare Analytics & Federated Data Platform

[![Healthcare platform CI](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/workflows/integration.yml/badge.svg)](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/workflows/integration.yml)
[![Azure Terraform validation](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/workflows/terraform.yml/badge.svg)](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/workflows/terraform.yml)

An end-to-end **portfolio prototype** for analytical data integration in healthcare. It combines distributed SQL federation, a dimensional warehouse, incremental ELT, secure REST serving, observability and a local AI assistant. All records are synthetic; this is not clinical software or a production deployment.

## At a glance

| Area | Demonstrated result |
|---|---|
| Distributed SQL | Trino 484, independent PostgreSQL sources, coordinator and two local workers |
| Performance | Controlled dynamic-filter experiment: **63.0% lower median client latency** and **88.5% lower median peak memory** for one non-selective workload |
| Warehouse | 3 staging views, 7 dimensional/mart tables; **38 passing dbt data tests** |
| Incremental ELT | Watermarks, overlapping extraction windows, batch upserts, rollback and replay tests |
| Serving | **9.13 ms vs 209.29 ms** median HTTP latency for materialized vs federated KPIs (10 requests per source) |
| Operations | Prometheus scraping four targets; Grafana latency, throughput and error panels |
| Security | Local HTTPS, viewer/analyst RBAC, read-only warehouse account, audit logging |
| CI & cloud | GitHub Actions integration and Terraform validation passed; Azure deployment optional and unexecuted |
| AI | Local Qwen 2.5 3B via Ollama; lexical RAG, hybrid routing, bounded read-only tools |
| Resilience | Worker-failure experiment implemented; final experiment result not yet documented |

## Architecture

```mermaid
flowchart TD
  C[(Clinical PostgreSQL)] --> T[Trino coordinator + workers]
  B[(Billing PostgreSQL)] --> T
  T --> L[Python incremental loader]
  L --> R[(Warehouse raw + ETL state)]
  R --> D[dbt staging / facts / dimensions / marts]
  D --> W[(Materialized marts)]
  T --> A[FastAPI analytics]
  W --> A
  G[NGINX HTTPS gateway] --> A
  U[BI dashboard / viewer / analyst] --> G
  I[Local Python AI assistant] --> G
  K[Markdown knowledge base] --> I
  I --> O[Ollama local LLM]
  T -. metrics .-> P[Prometheus]
  A -. metrics .-> P
  P --> F[Grafana]
```

The local system uses Docker Compose. Optional Azure infrastructure is defined separately in [infra/azure](infra/azure): a single Linux VM, VNet/subnet, restricted SSH, Key Vault and managed identity. This is a validated IaC design, not an Azure deployment or HA cluster.

## Design decisions

- **Federation vs materialization:** Trino queries independent operational sources without first replicating them. Python loads selected records into PostgreSQL; dbt materializes recurring KPIs to avoid repeatedly executing cross-source joins. Warehouse freshness depends on successful ingestion and transformation.
- **Dimensional modeling:** `fact_encounters` has one row per encounter and `fact_invoices` one per invoice. The current source enforces at most one invoice per encounter. Shared patient, clinic and date dimensions and separate aggregations keep fact grains explicit.
- **Incremental reliability:** Source triggers maintain `updated_at`. The loader uses timestamp watermarks, a five-minute default overlap and primary-key upserts. Raw changes and checkpoints commit atomically in the target database. Replaying a window does not duplicate records. Physical deletes and arbitrarily late commits are not guaranteed to be captured. dbt rebuild is a separate step, not an atomic publication with raw ingestion.
- **Security boundary:** The secure overlay removes direct host access to Trino and the analytics API; the local gateway terminates TLS. Viewer accesses materialized KPIs; analyst can also request fixed live Trino KPIs. Neither can submit arbitrary SQL via the API. Internal traffic is not fully encrypted; Trino itself has no independent authentication in this prototype.
- **AI boundary:** The local assistant retrieves up to three Markdown documents using lexical overlap. Clear English requests use deterministic routing; ambiguous requests use schema-constrained model classification. Python validates the allowlist, executes at most one fixed read-only tool and calculates aggregates using Decimal. Actual API evidence is shown separately from generated text. No raw patient records, arbitrary SQL or credentials are provided to the model.

## Reproducible performance experiments

All measurements use synthetic data and a local Docker cluster on shared hardware. They are workload-specific, not claims about production scalability or engine superiority.

### Distributed join strategies

200,000 encounters + 160,000 invoices in the larger benchmark dataset. There were 36 measured runs across both dataset sizes, three strategies and two worker counts (three repetitions per configuration). Larger dataset median client latency:

| Strategy | 1 worker | 2 workers |
|---|---:|---:|
| Automatic | 186.76 ms | 447.08 ms |
| Broadcast | 187.04 ms | 175.39 ms |
| Partitioned | 160.44 ms | 159.19 ms |

The two-worker partitioned strategy reduced median latency by about 64.4% compared with automatic optimization in this experiment. Different join orientation, build-side selection and dynamic filtering complicate direct attribution. Adding workers did not automatically improve this small workload.

### Controlled dynamic filtering

Same SQL, same larger dataset, two workers, automatic join distribution; ten paired measurements with alternating execution order. Both plans had the same partitioned right-join orientation. All measured KPIs matched.

| Median metric | Enabled | Disabled |
|---|---:|---:|
| Client latency | 420.33 ms | 155.60 ms |
| Server elapsed | 411 ms | 146 ms |
| CPU time | 170 ms | 111 ms |
| Peak memory (decimal MB) | 10.19 MB | 1.17 MB |
| Processed rows | 360,000 | 360,000 |

Disabled was faster in all ten pairs. The analyzed plan collected 200,000 filter ranges; the observed scan reported no filtered rows. The filter overhead was not offset by a useful reduction in this non-selective workload. This does **not** justify globally disabling dynamic filtering. EXPLAIN ANALYZE runs are separate from latency samples.

### Serving-layer comparison

| Source | Runs | Median DB round-trip | Median HTTP latency |
|---|---:|---:|---:|
| Materialized warehouse | 10 | 4.739 ms | 9.127 ms |
| Live Trino federation | 10 | 205.188 ms | 209.291 ms |

HTTP latency decreased by 95.64% (22.93× speedup) for precomputed KPIs. Round-trip includes connection overhead; the comparison is not equivalent to benchmarking the engines on identical execution work.

Evidence and reproduction scripts:
- [Join benchmark data](benchmark-results/20261214-203536/summary.csv) · [Script](trino_benchmark.py)
- [Dynamic filtering comparison](dynamic-filter-results/20261214-205128-801121/comparison.json) · [Script](trino_dynamic_filter_benchmark.py)
- [Serving benchmark data](serving-results/20261214-213457-134754/summary.csv) · [Script](analytics-api/benchmark_serving.py)

## Data quality and operational evidence

The local incremental demo inserted a synthetic patient, encounter and invoice; an injected failure after loading encounters preserved target rows and watermarks. The next run applied three changes; replay scanned three rows but applied zero changes. The subsequent dbt build returned `PASS=48 WARN=0 ERROR=0 SKIP=0` (10 models + 38 tests, 0.87 s locally).

The refreshed warehouse contained 1,001 patients, 10,001 encounters, 8,001 invoices and five clinics. No-show rate is based on all encounters, including cancellations in the denominator. Paid/billed amounts are not recognized revenue; unbilled encounters are not automatically lost revenue.

### Observability

![Grafana monitoring: reachable workers, throughput, latency, errors](docs/images/grafana-observability.png)

Actual local screenshot: two reachable worker endpoints, zero observed HTTP 5xx rate in the displayed interval, and lower p95 latency for materialized KPI requests. Scrape success is not a full readiness check; percentiles are histogram estimates.

### AI example

A local end-to-end run selected `clinic_kpis`, authenticated as viewer, retrieved aggregate data over HTTPS and returned: **Clinic 3, 14.29% no-show rate** (286 of 2,002 encounters). The Python evidence also reported 10,001 encounters and €922,065 billed across five synthetic clinics. A separate documentation question successfully retrieved the knowledge base and generated an explanation, with some imprecise wording about federation. Generated answers require verification.

## Run locally

Requires Docker Compose v2 with support for `!reset`, Python 3, OpenSSL and sufficient Docker memory (8 GB or more recommended). Start from a fresh clone using synthetic data only. Do not rerun the full raw loader on an active incremental warehouse without planning its state.

```bash
git clone https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform.git
cd healthcare-analytics-trino-platform
docker compose up -d --build clinical-db billing-db trino trino-worker api
bash scripts/smoke.sh

docker compose -f compose.yaml -f compose.warehouse.yaml up -d --wait warehouse-db
docker compose -f compose.yaml -f compose.warehouse.yaml build warehouse-tools
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools python load_raw.py
bash warehouse/incremental/migrate.sh
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools python load_incremental.py
docker compose -f compose.yaml -f compose.warehouse.yaml run --rm warehouse-tools dbt build --project-dir dbt
bash warehouse/serving/grant.sh
python3 security/setup.py
bash security/start.sh
python3 security/test_access.py
```

Save the generated demo passwords privately. `setup.py` is for fresh credentials only. Trust the generated development CA explicitly for HTTPS; do not disable certificate verification.

| Interface | Local address after secure startup |
|---|---|
| BI dashboard | https://localhost:8443 |
| Swagger | https://localhost:8443/docs |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

`curl --cacert security/runtime/ca.crt https://localhost:8443/health` checks the TLS gateway. For incremental demo, serving benchmark, security, cloud and AI commands, see their component guides below. The serving benchmark predates the secure overlay and measures the original local HTTP API, not authenticated TLS latency.

## Repository guide

| Directory | Responsibility |
|---|---|
| [trino](trino), [db](db), [sql](sql) | Coordinator, workers, catalogs, synthetic sources and SQL |
| [warehouse](warehouse) | Raw loader, dbt models/tests, incremental state and migrations |
| [analytics-api](analytics-api) | FastAPI, materialized and live queries, BI UI |
| [observability](observability) | Prometheus, alerts, Grafana provisioning |
| [security](security) | Credentials, TLS, RBAC and access tests |
| [ci](ci), [.github/workflows](.github/workflows) | Isolated end-to-end CI and Terraform workflow |
| [infra/azure](infra/azure) | Optional Azure IaC and deployment guide |
| [resilience](resilience) | Controlled local worker failure/recovery lab |
| [ai-assistant](ai-assistant) | Local RAG, single-tool agent and unit tests |
| [Technical notes](docs/technical-notes.md) | Trade-offs, verification scope, reproduction |

## Verification and limitations

- End-to-end GitHub Actions CI and separate Azure Terraform validation have completed successfully on commit `3131454`. [Application run](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/runs/49472164404) · [Terraform run](https://github.com/MohamedEltantawy176/healthcare-analytics-trino-platform/actions/runs/49472164482). See the live badges for current status. The application workflow predates the AI and resilience additions and does not establish their correctness.
- Terraform configuration validated locally and in CI, without creating Azure resources. Actual Azure plan/apply, quotas, cloud permissions and deployment behavior are not verified.
- The worker failure lab is implemented, but no final failure/recovery measurement is reported. One coordinator, one Docker host and standalone databases remain single points of failure. No transparent query recovery, SLA or production HA claim.
- Synthetic data only. Local demo database credentials, gateway-only TLS, timestamp polling, incomplete deletion handling, no production backup/restore or full GDPR compliance assessment. The LLM can misclassify requests and hallucinate; the fixed tool boundary limits available actions, not all model errors.

**Author:** Mohamed Eltantawy — portfolio / learning project. All benchmarks and test results are specific to the documented environment.
