# Continuous Integration

Replace the original `.github/workflows/integration.yml` with the supplied workflow. Copy `ci/` into the repository root.

Run `bash ci/validate.sh` locally. This only checks syntax and merged Compose configuration; it does not start, stop, or delete services. A modern Compose version supporting `!reset` is required.

The full integration script is deliberately restricted to a fresh GitHub Actions runner. It starts the synthetic databases and Trino, checks the original federation smoke tests, builds the warehouse, tests incremental inserts, updates, rollback and replay, executes dbt build, applies reader grants, generates disposable authentication credentials and TLS certificates, and verifies HTTPS/RBAC, KPI parity, closed direct ports, Prometheus targets, and Grafana health. The workflow cleans up its own containers and volumes, even if a test fails. It never needs the developer's local viewer/analyst passwords.

Before pushing, check `git status --short --untracked-files=all` and ensure generated `security/runtime/` contents, private keys, `.env`, dbt logs, and local data are not tracked. Keep `security/runtime/.gitignore` tracked so generated credentials remain ignored. Existing hardcoded database and Grafana passwords in this demo must not be used in production.

This is CI, not production deployment or a full security audit. It does not assert latency thresholds, alert transitions, worker failover or GDPR compliance. It does not run the heavy performance benchmark; benchmarks are deliberately separated from functional correctness checks.
