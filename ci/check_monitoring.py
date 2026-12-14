"""Verify expected scrape targets and Grafana readiness without exposing credentials."""
import collections
import json
import time
from urllib.request import urlopen

EXPECTED = {'analytics-api': 1, 'trino-coordinator': 1, 'trino-workers': 2}

def read_json(url):
    with urlopen(url, timeout=5) as response:
        return json.load(response)

def main():
    observed = {}
    for _ in range(60):
        try:
            targets = read_json('http://localhost:9090/api/v1/targets')['data']['activeTargets']
            observed = dict(collections.Counter(t['labels']['job'] for t in targets if t['health'] == 'up'))
            if all(observed.get(job, 0) == count for job, count in EXPECTED.items()):
                health = read_json('http://localhost:3000/api/health')
                if health.get('database') == 'ok':
                    print('PASS Prometheus scrape targets:', observed)
                    print('PASS Grafana database health')
                    return
        except (OSError, KeyError, ValueError):
            pass
        time.sleep(3)
    raise RuntimeError(f'Monitoring not ready; healthy targets: {observed}')

if __name__ == '__main__':
    main()
