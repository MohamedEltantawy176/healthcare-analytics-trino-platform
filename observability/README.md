# Phase 7 — Observability
Local lab, synthetic data only. Requires working phases 1–6. Unzip at project root.

```bash
docker compose -f compose.yaml -f compose.warehouse.yaml -f compose.analytics.yaml -f compose.observability.yaml up -d --build analytics-api prometheus grafana
docker compose -f compose.yaml -f compose.warehouse.yaml -f compose.analytics.yaml -f compose.observability.yaml up -d --no-deps --scale trino-worker=2 trino-worker
```

Prometheus: http://localhost:9090/targets. Grafana: http://localhost:3000 (admin / local_grafana_change_me for a fresh volume; override GRAFANA_ADMIN_PASSWORD before first startup). Dashboard: http://localhost:3000/d/healthcare-platform .

```bash
curl -s -H 'X-Trino-User: monitoring' http://localhost:8080/metrics | head
curl -s http://localhost:8001/metrics | head
python3 observability/generate_load.py
```

Check targets UP, then graphs for KPI request throughput and p95 application latency by source. Histograms estimate percentiles from buckets; API duration excludes client networking and differs from benchmark HTTP latency. Worker availability means scrape reachability, not verified cluster membership. Native Trino metrics depend on available JMX objects; if a graph is empty, inspect /metrics and Prometheus metric names. Short queries can finish between scrapes; running-query gauges may stay zero.

Prometheus alerts: http://localhost:9090/alerts . Stop the API only in the local lab to test CriticalTargetDown; restart using same compose files. Alert rules are evaluated locally, no notifications or Alertmanager configured. For scaling, Trino worker DNS discovery avoids Docker socket access. No patient IDs, raw SQL or query strings used as custom metric labels. Existing Uvicorn access logs may contain query parameters. No TLS or production authentication, traces, infrastructure resource exporter or log aggregation in this phase. All published ports bind localhost. Change local credentials before exposure. Existing API source SQL is unchanged. No database or volume deletion required.
