# Phase 8 — Local API security lab

Requires the original project and phases 4–7, Docker Compose with `!reset` support (use current Docker Desktop), Python 3, OpenSSL, and successful dbt build. Synthetic data only.

1. `python3 security/setup.py` (once; save generated passwords privately).
2. `bash security/start.sh` (may recreate the coordinator, interrupting active queries; original volumes remain).
3. `python3 security/test_access.py` (prompts for passwords; validates TLS against local CA, 401/403/400/200, KPI parity and closed host ports).
4. Open https://localhost:8443. The browser does not trust the development CA by default. Use curl with `--cacert security/runtime/ca.crt`, or trust only that CA locally after inspecting it; remove trust after lab. Do not ignore certificate warnings for real services.
5. Prometheus and Grafana remain available on localhost:9090 and localhost:3000. Trino CLI: `bash security/compose.sh exec trino trino`. Trino UI and legacy HTTP API are no longer published. Use this overlay for subsequent compose commands to avoid reopening ports. Earlier HTTP benchmark scripts will no longer work unchanged.

Viewer: materialized KPIs/monthly. Analyst: both sources. `/health` is public liveness, `/metrics` is internal on the Docker network and denied at gateway. Basic authentication is protected by gateway TLS only; internal traffic is HTTP. Passwords are random, stored salted and PBKDF2-hashed, never committed. Audit logs contain identity, route category, role and response status, no credentials or patient payloads. Metrics may omit requests rejected before observability middleware. Dashboard still shows the live option to viewers; server enforces 403.

This is not a production security boundary for Docker administrators or other internal containers. Trino itself still has no authenticated identity, DB demo credentials remain in existing project files, Grafana/Prometheus remain local admin interfaces. No end-to-end TLS, OIDC, rate limiting, secret manager, row-level authorization, tamper-proof audit storage, or GDPR certification. No real patient data. Read-only warehouse role from phase 6 is reused; rerun grants after dbt rebuild.

To rotate credentials/certificates, stop gateway and analytics API, remove only generated runtime files after removing any local CA trust, run setup again, and restart secure mode. Never commit private keys. To return to earlier trusted-local developer mode deliberately, stop security-gateway and use the prior compose files; this reopens unauthenticated loopback ports. Do not do so on shared or remote hosts.
