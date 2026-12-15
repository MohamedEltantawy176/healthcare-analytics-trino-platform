"""Run only on the Azure VM; read Key Vault via its system-assigned identity."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[2]
# Ignore proxy environment variables: IMDS is link-local.
OPENER = build_opener(ProxyHandler({}))

def get_json(url, headers):
    with OPENER.open(Request(url, headers=headers), timeout=20) as r:
        return json.load(r)

def retrieve(vault):
    if not re.fullmatch(r'[a-z][a-z0-9-]{1,22}[a-z0-9]', vault):
        raise ValueError('Invalid vault name')
    q = urlencode({'api-version': '2018-02-01', 'resource': 'https://vault.azure.net'})
    token = get_json('http://169.254.169.254/metadata/identity/oauth2/token?' + q,
                     {'Metadata': 'true'})['access_token']
    passwords = {}
    for role in ('viewer', 'analyst', 'grafana'):
        url = f'https://{vault}.vault.azure.net/secrets/healthcare-{role}-password?api-version=7.4'
        value = get_json(url, {'Authorization': f'Bearer {token}'})['value']
        if not re.fullmatch(r'[A-Za-z0-9_-]{24,128}', value):
            raise ValueError('Secret must be a URL-safe generated password')
        passwords[role] = value
    return passwords

def user_hashes(passwords):
    result = {}
    for role in ('viewer', 'analyst'):
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac('sha256', passwords[role].encode(), salt, 600_000).hex()
        result[role] = {'role': role, 'salt': salt.hex(), 'hash': digest}
    return result

def main():
    p = argparse.ArgumentParser()
    p.add_argument('vault')
    a = p.parse_args()
    runtime = ROOT / 'security/runtime'
    users = runtime / 'users.json'
    env = ROOT / '.env'
    if users.exists() or env.exists():
        raise SystemExit('Existing runtime users or .env found; fresh VM only.')
    passwords = retrieve(a.vault)
    os.umask(0o077)
    # Reuse existing certificate generator, suppress its disposable passwords.
    subprocess.run([sys.executable, str(ROOT / 'security/setup.py')], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    temp = runtime / 'users.json.new'
    temp.write_text(json.dumps(user_hashes(passwords), indent=2))
    temp.chmod(0o600)
    temp.replace(users)
    fd = os.open(env, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write('GRAFANA_ADMIN_PASSWORD=' + passwords['grafana'] + '\n')
    print('PASS: Managed Identity retrieved secrets; API hashes and Grafana environment initialized.')

if __name__ == '__main__':
    main()
