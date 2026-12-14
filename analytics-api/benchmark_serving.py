"""Compare API latency and database round trips. Run on host, with source writes paused."""
import argparse
import csv
import json
import statistics
from datetime import datetime
from pathlib import Path
from time import perf_counter
from urllib.request import urlopen


def fetch(base, source):
    start = perf_counter()
    with urlopen(f'{base}/api/kpis?source={source}', timeout=60) as response:
        result = json.load(response)
    elapsed = (perf_counter()-start)*1000
    return result['clinics'], result['db_roundtrip_ms'], elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://localhost:8001')
    parser.add_argument('--repeats', type=int, default=10)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('repeats must be positive')
    baseline, *_ = fetch(args.url, 'warehouse')
    live, *_ = fetch(args.url, 'trino')
    if not baseline or live != baseline:
        raise SystemExit('FAIL: KPI mismatch or empty dataset. Refresh ingestion and dbt, rerun grants, pause source writes.')
    records = []
    for i in range(args.repeats):
        order = ['warehouse','trino'] if i%2==0 else ['trino','warehouse']
        for source in order:
            rows, db_ms, http_ms = fetch(args.url, source)
            if rows != baseline:
                raise SystemExit(f'FAIL: KPI mismatch in pair {i+1} ({source}); aborting.')
            records.append(dict(pair=i+1,source=source,db_roundtrip_ms=db_ms,http_ms=round(http_ms,3)))
    path = Path('serving-results') / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    path.mkdir(parents=True)
    with (path/'measurements.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f, fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    summary=[]
    for source in ['warehouse','trino']:
        runs=[r for r in records if r['source']==source]
        summary.append(dict(source=source,runs=len(runs),median_db_roundtrip_ms=round(statistics.median(r['db_roundtrip_ms'] for r in runs),3),median_http_ms=round(statistics.median(r['http_ms'] for r in runs),3)))
    with (path/'summary.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(summary[0]));writer.writeheader();writer.writerows(summary)
    (path/'kpis.json').write_text(json.dumps(baseline,indent=2))
    print('PASS: identical KPIs across all measured runs')
    print(json.dumps(summary,indent=2)); print('Results:',path)

if __name__=='__main__': main()
