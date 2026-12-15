"""Run on operator Mac after optional apply. Do not send secrets to logs or Terraform."""
import argparse
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

NAMES = ('healthcare-viewer-password', 'healthcare-analyst-password', 'healthcare-grafana-password')

def main():
    p = argparse.ArgumentParser()
    p.add_argument('vault')
    p.add_argument('--confirm-fresh-vault', action='store_true', required=True)
    a = p.parse_args()
    # Refuse to overwrite any existing secret. Listing failure aborts before mutation.
    found = subprocess.check_output(['az', 'keyvault', 'secret', 'list', '--vault-name', a.vault,
                                    '--query', '[].name', '-o', 'tsv'], text=True).splitlines()
    if set(found) & set(NAMES):
        raise SystemExit('Existing secrets detected. Do not overwrite running application credentials.')
    for name in NAMES:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'secret'
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(secrets.token_urlsafe(32))
            subprocess.run(['az', 'keyvault', 'secret', 'set', '--vault-name', a.vault,
                            '--name', name, '--file', str(path), '--output', 'none',
                            '--only-show-errors'], check=True)
        print(f'Stored {name}; value not logged.')
    print('Retrieve passwords when needed with az keyvault secret show --query value -o tsv (local terminal only).')

if __name__ == '__main__':
    main()
