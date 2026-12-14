"""Verify actual HTTPS, API access and absence of direct published ports."""
import base64
import getpass
import json
import socket
import ssl
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parent
CTX = ssl.create_default_context(cafile=str(ROOT / 'runtime/ca.crt'))
URL = 'https://localhost:8443'

def check(path, expected, username=None, password=None):
    headers = {}
    if username is not None:
        headers['Authorization'] = 'Basic ' + base64.b64encode(f'{username}:{password}'.encode()).decode()
    try:
        with urlopen(Request(URL+path, headers=headers),context=CTX,timeout=30) as r:
            code, body = r.status, r.read()
    except HTTPError as e:
        code, body = e.code, e.read()
    if code != expected:
        raise AssertionError(f'{username or "anonymous"} {path}: expected {expected}, got {code}')
    print(f'PASS {username or "anonymous"} {path}: {code}')
    return json.loads(body) if code == 200 and path.startswith('/api/') else None

def main():
    viewer = getpass.getpass('Viewer password: ')
    analyst = getpass.getpass('Analyst password: ')
    check('/api/kpis',401)
    check('/api/kpis',401,'viewer','incorrect-test-password')
    a = check('/api/kpis?source=warehouse',200,'viewer',viewer)
    check('/api/kpis?source=trino',403,'viewer',viewer)
    check('/api/kpis?source=warehouse&source=trino',400,'viewer',viewer)
    check('/api/monthly',200,'viewer',viewer)
    b = check('/api/kpis?source=trino',200,'analyst',analyst)
    assert a['clinics'] == b['clinics'], 'KPI mismatch: refresh warehouse if sources changed'
    print('PASS KPI parity')
    check('/metrics',404,'analyst',analyst)
    for port in (8000,8001,8080):
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=2): pass
        except OSError:
            print(f'PASS direct host port {port} closed')
        else:
            raise AssertionError(f'Host port {port} still open; inspect docker compose ps (or other local services)')

if __name__ == '__main__':
    main()
