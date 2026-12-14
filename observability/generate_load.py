"""Low-rate, local API traffic to populate monitoring graphs."""
import argparse
import time
from urllib.request import urlopen
from urllib.error import URLError

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--pairs', type=int, default=30)
p.add_argument('--pause', type=float, default=1)
a=p.parse_args()
if a.pairs < 1 or a.pause < 0: p.error('invalid load parameters')
for i in range(a.pairs):
    for source in ('warehouse','trino'):
        try:
            with urlopen(f'http://127.0.0.1:8001/api/kpis?source={source}',timeout=30) as r:
                r.read(); print(i+1,source,r.status,flush=True)
        except URLError as e:
            print(i+1,source,'ERROR',e,flush=True)
        time.sleep(a.pause)
