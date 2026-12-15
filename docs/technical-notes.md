# Technical notes and verification checklist

## Query execution

Trino catalogs map to PostgreSQL connectors. The coordinator parses SQL, optimizes logical and distributed plans, schedules tasks and returns results. Workers read splits, execute operators and exchange intermediate data. Projection, predicate and aggregation pushdown can reduce work in the engine when connector semantics permit. Cross-source joins must be analyzed rather than assuming pushdown. Broadcast replicates the build side; partitioned joins redistribute data by join keys. Inspect the stored plans and stats before drawing causal conclusions.

## Verification

| Claim | Evidence | Scope |
|---|---|---|
| Join and dynamic-filter measurements | `benchmark-results/`, `dynamic-filter-results/` | Local synthetic benchmark; no production guarantee |
| Incremental rollback/replay | Local `warehouse/incremental/demo.sh` output; automated CI | Target-side atomicity, not distributed transactions |
| Dimensional data quality | 38 dbt tests + 10 models | Current data and constraints |
| Serving latency and parity | `serving-results/` | Original HTTP API; precomputed vs live work |
| Monitoring | Grafana screenshot, Prometheus targets | Scrape and application telemetry, not full uptime |
| Access control | `security/test_access.py`, CI | Fixed API routes; gateway TLS only |
| Terraform | local validate and GitHub workflow | Static configuration validation only |
| AI | two local live requests and offline tests | Small English knowledge base, not general model accuracy |
| Worker failure | `resilience/worker_failure.py` | Implemented; final report not verified |

## Reproduction order

Use the root README for a fresh local stack. Run `bash warehouse/incremental/demo.sh`, rebuild dbt and re-grant the reader privileges to test incremental loading before secure startup. Run benchmark scripts in the original loopback HTTP configuration specified by each component README (not the secure overlay). Avoid simultaneous workloads when comparing latency. The resilience lab intentionally kills a local worker: follow its own README, pause other queries and never use it on a shared cluster. Use `terraform init -backend=false` and `terraform validate` in `infra/azure` to validate without creating resources. See the Azure README for optional paid deployment; do not apply without reviewing costs. AI unit tests: `(cd ai-assistant && python3 -m unittest -v)`; live examples are in its README.

## Production gaps

Production would need source CDC or a stronger change protocol, deletion propagation, freshness monitoring and orchestration, atomic publication of curated outputs, independent service identities and secrets, internal TLS, backup/restore, coordinator/host/database redundancy, a tested recovery objective and alert delivery. Trino task retries require compatible connectors and an exchange manager. The single-VM Azure definition is deliberately not a HA design. Privacy controls are demonstrative, not a compliance determination. Do not deploy the synthetic lab with real health data.
