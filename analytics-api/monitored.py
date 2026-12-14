"""Instrument the existing FastAPI application without changing business logic."""
import logging
from time import perf_counter
from fastapi import Request, Response
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from main import app

REQUESTS = Counter('healthcare_http_requests_total', 'Completed HTTP requests', ['route', 'source', 'status'])
LATENCY = Histogram('healthcare_http_request_duration_seconds', 'Application HTTP duration in seconds', ['route', 'source'], buckets=(.005,.01,.025,.05,.1,.2,.3,.5,1,2.5,5,10,30))
INFLIGHT = Gauge('healthcare_http_inflight_requests', 'Requests currently being handled')
log = logging.getLogger('uvicorn.error')

@app.middleware('http')
async def observe(request: Request, call_next):
    if request.url.path == '/metrics':
        return await call_next(request)
    route = request.url.path if request.url.path in ('/api/kpis','/api/monthly','/health','/','/docs','/openapi.json','/redoc') else 'other'
    source = request.query_params.get('source','warehouse') if route == '/api/kpis' else 'warehouse' if route == '/api/monthly' else 'none'
    if source not in ('warehouse','trino','none'):
        source = 'invalid'
    start = perf_counter()
    status = 500
    INFLIGHT.inc()
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        seconds = perf_counter() - start
        INFLIGHT.dec()
        REQUESTS.labels(route, source, str(status)).inc()
        LATENCY.labels(route, source).observe(seconds)
        log.info('route=%s source=%s status=%s duration_ms=%.2f', route, source, status, seconds*1000)

@app.get('/metrics', include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={'Content-Type': CONTENT_TYPE_LATEST})
