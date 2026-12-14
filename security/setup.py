"""Generate local demo credentials and a development CA/server certificate."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess

ROOT = Path(__file__).resolve().parent / 'runtime'
ROOT.mkdir(exist_ok=True)
os.umask(0o077)

def openssl(*args):
    subprocess.run(['openssl', *args], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main():
    if (ROOT / 'users.json').exists():
        raise SystemExit('Existing credentials found. Keep them; see README for rotation.')
    (ROOT / 'server.ext').write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1\n')
    (ROOT / 'ca.cnf').write_text('[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ca\n[dn]\nCN=Healthcare Local Demo CA\n[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n')
    openssl('req','-x509','-newkey','rsa:3072','-nodes','-days','365','-keyout','ca.key','-out','ca.crt','-config','ca.cnf')
    openssl('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=localhost','-keyout','server.key','-out','server.csr')
    openssl('x509','-req','-in','server.csr','-CA','ca.crt','-CAkey','ca.key','-CAcreateserial','-days','90','-sha256','-extfile','server.ext','-out','server.crt')
    users = {}
    for role in ('viewer','analyst'):
        password = secrets.token_urlsafe(24)
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600_000).hex()
        users[role] = {'role': role, 'salt': salt.hex(), 'hash': digest}
        print(f'{role}: {password}')
    (ROOT / 'users.json').write_text(json.dumps(users,indent=2))
    print('Save both passwords in a password manager. Never commit runtime files.')

if __name__ == '__main__':
    main()
