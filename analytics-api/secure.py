"""Local demo: Basic authentication over the TLS gateway and application RBAC."""
import base64
import binascii
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from monitored import app

ITERATIONS = 600_000
USERS = json.loads(Path(os.environ['AUTH_USERS_FILE']).read_text())
if not USERS or any(u['role'] not in {'viewer', 'analyst'} for u in USERS.values()):
    raise RuntimeError('Invalid authentication configuration')
log = logging.getLogger('uvicorn.error')


def authenticate(header):
    try:
        scheme, token = header.split(' ', 1)
        if scheme.lower() != 'basic' or len(token) > 1024:
            return None
        username, password = base64.b64decode(token, validate=True).decode('utf-8').split(':', 1)
    except (ValueError, UnicodeError, binascii.Error):
        return None
    account = USERS.get(username)
    salt = bytes.fromhex(account['salt']) if account else bytes(16)
    expected = account['hash'] if account else '0' * 64
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ITERATIONS).hex()
    valid = hmac.compare_digest(actual, expected)
    return (username, account['role']) if valid and account else None


@app.middleware('http')
async def access_control(request: Request, call_next):
    path = request.url.path
    # Internal-only metrics; nginx denies external access. Health is liveness only.
    if path in {'/health', '/metrics'}:
        return await call_next(request)
    identity = await run_in_threadpool(authenticate, request.headers.get('authorization', ''))
    route = path if path in {'/', '/api/kpis', '/api/monthly', '/docs', '/openapi.json', '/redoc'} else 'other'
    if identity is None:
        log.info('audit role=anonymous route=%s status=401', route)
        return JSONResponse({'detail': 'Authentication required'}, status_code=401,
                            headers={'WWW-Authenticate': 'Basic realm="Healthcare", charset="UTF-8"', 'Cache-Control': 'no-store'})
    username, role = identity
    # Reject ambiguous parameters instead of trusting first/last-value parsing.
    sources = request.query_params.getlist('source')
    if path == '/api/kpis' and len(sources) > 1:
        return JSONResponse({'detail': 'Duplicate source parameter'}, status_code=400)
    if path == '/api/kpis' and role == 'viewer' and sources == ['trino']:
        log.info('audit user=%s role=%s route=%s status=403', username, role, route)
        return JSONResponse({'detail': 'Analyst role required for live federation'}, status_code=403)
    response = await call_next(request)
    log.info('audit user=%s role=%s route=%s status=%s', username, role, route, response.status_code)
    response.headers['Cache-Control'] = 'no-store'
    return response
