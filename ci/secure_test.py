"""Generate throwaway credentials, start HTTPS, and reuse Phase 8 tests in CI."""
import re
import runpy
import ssl
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]

def main():
    result = subprocess.run([sys.executable, 'security/setup.py'], cwd=ROOT,
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('Local CI credential/certificate generation failed')
    passwords = dict(re.findall(r'^(viewer|analyst): (\S+)$', result.stdout, re.M))
    if set(passwords) != {'viewer', 'analyst'}:
        raise RuntimeError('Unexpected credential generator output')
    # Never print generated secrets or include them in workflow artifacts.
    del result
    subprocess.run(['bash','security/start.sh'], cwd=ROOT, check=True)
    ctx = ssl.create_default_context(cafile=str(ROOT / 'security/runtime/ca.crt'))
    for _ in range(60):
        try:
            with urlopen('https://localhost:8443/health', context=ctx, timeout=3) as r:
                if r.status == 200:
                    break
        except OSError:
            pass
        time.sleep(2)
    else:
        raise RuntimeError('Secure gateway not ready')
    with patch('getpass.getpass', side_effect=[passwords['viewer'], passwords['analyst']]):
        runpy.run_path(str(ROOT / 'security/test_access.py'), run_name='__main__')

if __name__ == '__main__':
    main()
