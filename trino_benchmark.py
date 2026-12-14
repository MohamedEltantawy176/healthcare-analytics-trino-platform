#!/usr/bin/env python3
"""Run from the existing healthcare-analytics-trino-platform directory.
Only local synthetic benchmark tables are created; existing seed data is untouched.
"""
import argparse
import csv
import json
import statistics
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import urlsplit

BASE = 'http://127.0.0.1:8080'
STRATEGIES = ('AUTOMATIC', 'BROADCAST', 'PARTITIONED')
METRICS = ('wallTimeMillis', 'elapsedTimeMillis', 'cpuTimeMillis', 'queuedTimeMillis',
           'processedRows', 'processedBytes', 'physicalInputBytes', 'internalNetworkInputBytes',
           'peakMemoryBytes', 'nodes', 'totalSplits')

def compose(*args, sql=None):
    return subprocess.run(['docker', 'compose', *args], input=sql, text=True, check=True)

def query(sql, strategy=None):
    headers = {'X-Trino-User': 'benchmark', 'X-Trino-Source': 'healthcare-benchmark',
               'Content-Type': 'text/plain; charset=utf-8'}
    if strategy:
        headers['X-Trino-Session'] = 'join_distribution_type=' + strategy
    uri, body = BASE + '/v1/statement', sql.encode()
    rows = []
    start = time.perf_counter()
    deadline = start + 300
    while True:
        if time.perf_counter() > deadline:
            raise TimeoutError('Query exceeded 300s; inspect Trino UI and cancel if still running')
        try:
            with urlopen(Request(uri, data=body, headers=headers), timeout=30) as resp:
                page = json.load(resp)
        except HTTPError as exc:
            if exc.code in (429, 502, 503, 504) and body is None:
                time.sleep(1)
                continue
            raise
        if page.get('error'):
            raise RuntimeError(page['error'].get('message', str(page['error'])))
        rows.extend(page.get('data') or [])
        nxt = page.get('nextUri')
        if not nxt:
            return rows, page.get('stats', {}), page['id'], round((time.perf_counter()-start)*1000, 2)
        # The coordinator is exposed only through localhost in this project.
        u = urlsplit(nxt)
        uri = BASE + u.path + ('?' + u.query if u.query else '')
        body = None

def wait_workers(expected):
    for _ in range(90):
        try:
            rows, *_ = query("SELECT count(*) FROM system.runtime.nodes WHERE NOT coordinator AND state = 'active'")
            if int(rows[0][0]) == expected:
                return
        except (OSError, RuntimeError, IndexError):
            pass
        time.sleep(2)
    raise RuntimeError(f'{expected} active workers not found. Check docker compose logs trino-worker.')

def scale(n):
    print(f'\nScaling to {n} worker(s)...', flush=True)
    compose('up', '-d', '--no-deps', '--scale', f'trino-worker={n}', 'trino-worker')
    wait_workers(n)

def seed(n):
    print(f'Creating synthetic benchmark tables ({n:,} encounters)...', flush=True)
    # Separate tables protect the original dataset and its smoke tests. Re-running
    # replaces only the two explicitly named benchmark tables.
    compose('exec','-T','clinical-db','psql','-X','-v','ON_ERROR_STOP=1','-U','owner','-d','clinical', sql=f'''
BEGIN;
DROP TABLE IF EXISTS clinic.encounters_benchmark;
CREATE TABLE clinic.encounters_benchmark (LIKE clinic.encounters INCLUDING ALL);
INSERT INTO clinic.encounters_benchmark
SELECT i, 1 + (i*17)%1000, 1 + (i/7)%5,
 DATE '2026-01-01' + (i%180),
 CASE WHEN i%10=0 THEN 'no_show' WHEN i%10=1 THEN 'cancelled' ELSE 'completed' END
FROM generate_series(1,{n}) AS g(i);
ALTER TABLE clinic.encounters_benchmark ADD FOREIGN KEY (patient_id) REFERENCES clinic.patients(patient_id);
GRANT SELECT ON clinic.encounters_benchmark TO analytics_reader;
ANALYZE clinic.encounters_benchmark;
COMMIT;
''')
    compose('exec','-T','billing-db','psql','-X','-v','ON_ERROR_STOP=1','-U','owner','-d','billing', sql=f'''
BEGIN;
DROP TABLE IF EXISTS finance.invoices_benchmark;
CREATE TABLE finance.invoices_benchmark (LIKE finance.invoices INCLUDING ALL);
INSERT INTO finance.invoices_benchmark
SELECT i, i, (30 + (i*13)%170)::numeric(10,2), i%7<>0
FROM generate_series(1,{n}) AS g(i) WHERE i%10 NOT IN (0,1);
GRANT SELECT ON finance.invoices_benchmark TO analytics_reader;
ANALYZE finance.invoices_benchmark;
COMMIT;
''')

def workload(suffix):
    return f'''SELECT e.clinic_id, count(*) AS total_encounters,
 count(i.invoice_id) AS total_invoices, coalesce(sum(i.amount_eur),0) AS total_billed
FROM clinical.clinic.encounters{suffix} e
LEFT JOIN billing.finance.invoices{suffix} i ON e.encounter_id=i.encounter_id
GROUP BY e.clinic_id ORDER BY e.clinic_id'''

def save_plan(path, sql, strategy):
    rows, stats, qid, _ = query(sql, strategy)
    path.write_text('\n'.join(str(r[0]) for r in rows) + '\n', encoding='utf-8')
    return qid

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rows', type=int, default=200000, help='synthetic encounter count (multiple of 10)')
    p.add_argument('--repeats', type=int, default=3)
    p.add_argument('--max-workers', type=int, choices=(1,2), default=2)
    args = p.parse_args()
    if not 10000 <= args.rows <= 10000000 or args.rows % 10 or not 1 <= args.repeats <= 20:
        p.error('rows must be 10,000–10,000,000 and divisible by 10; repeats must be 1–20')
    if not Path('compose.yaml').is_file() or not Path('db/clinical/01_seed.sql').is_file():
        p.error('Run this script from the existing project root (compose.yaml).')
    out = Path('benchmark-results') / time.strftime('%Y%m%d-%H%M%S')
    out.mkdir(parents=True, exist_ok=False)
    compose('ps')
    original, *_ = query("SELECT count(*) FROM system.runtime.nodes WHERE NOT coordinator AND state='active'")
    original = int(original[0][0])
    if original not in (1,2):
        raise RuntimeError('Expected existing healthy cluster with 1 or 2 workers.')
    seed(args.rows)
    fields = ['dataset','encounters','invoices','workers','strategy','run','query_id','client_ms', *METRICS]
    measurements = []
    try:
        with (out/'measurements.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for nworkers in range(1, args.max_workers+1):
                scale(nworkers)
                nodes, *_ = query('SELECT node_id, coordinator, state FROM system.runtime.nodes ORDER BY node_id')
                (out/f'nodes-{nworkers}.json').write_text(json.dumps(nodes, indent=2))
                for label,suffix,expected in [('baseline','',10000),('large','_benchmark',args.rows)]:
                    ec, *_ = query(f'SELECT count(*) FROM clinical.clinic.encounters{suffix}')
                    ic, *_ = query(f'SELECT count(*) FROM billing.finance.invoices{suffix}')
                    encounters, invoices = int(ec[0][0]), int(ic[0][0])
                    if (encounters,invoices) != (expected,expected*8//10):
                        raise RuntimeError(f'Unexpected counts for {label}: {encounters}, {invoices}')
                    sql = workload(suffix)
                    reference = None
                    for strategy in STRATEGIES:
                        stem = f'{label}-{nworkers}w-{strategy.lower()}'
                        print(f'{stem}: warm-up and capture plans', flush=True)
                        warm, *_ = query(sql, strategy)
                        if len(warm)!=5 or sum(int(r[1]) for r in warm)!=encounters or sum(int(r[2]) for r in warm)!=invoices:
                            raise RuntimeError(f'KPI totals failed: {stem}')
                        if reference is None: reference = warm
                        if warm != reference: raise RuntimeError(f'Join strategy changed results: {stem}')
                        (out/f'{stem}-kpis.json').write_text(json.dumps(warm,indent=2))
                        save_plan(out/f'{stem}-plan.txt','EXPLAIN (TYPE DISTRIBUTED) '+sql,strategy)
                        save_plan(out/f'{stem}-analyze.txt','EXPLAIN ANALYZE '+sql,strategy)
                    # Rotate strategy order between repetitions to reduce ordering bias.
                    for rep in range(args.repeats):
                        order = STRATEGIES[rep%3:] + STRATEGIES[:rep%3]
                        for strategy in order:
                            result, stats, qid, client_ms = query(sql,strategy)
                            if result!=reference: raise RuntimeError(f'KPI mismatch: {qid}')
                            record = dict(dataset=label, encounters=encounters, invoices=invoices, workers=nworkers,
                                          strategy=strategy, run=rep+1, query_id=qid,client_ms=client_ms)
                            record.update({k:stats.get(k) for k in METRICS})
                            writer.writerow(record); stream.flush(); measurements.append(record)
                            (out/f'{qid}-stats.json').write_text(json.dumps(stats,indent=2))
                            print(f'  {label} {nworkers}w {strategy} run {rep+1}: wall={stats.get("wallTimeMillis")} ms, client={client_ms} ms',flush=True)
        with (out/'summary.csv').open('w',newline='') as stream:
            cols=['dataset','workers','strategy','runs',*['median_'+k for k in ('client_ms',*METRICS)]]
            writer=csv.DictWriter(stream,fieldnames=cols); writer.writeheader()
            groups=sorted({(r['dataset'],r['workers'],r['strategy']) for r in measurements})
            for label,n,strategy in groups:
                group=[r for r in measurements if (r['dataset'],r['workers'],r['strategy'])==(label,n,strategy)]
                row=dict(dataset=label,workers=n,strategy=strategy,runs=len(group))
                for k in ('client_ms',*METRICS):
                    vals=[r[k] for r in group if isinstance(r[k],(int,float))]
                    row['median_'+k]=statistics.median(vals) if vals else ''
                writer.writerow(row)
    finally:
        print(f'Restoring original worker count ({original})...',flush=True)
        scale(original)
    print(f'\nResults: {out}\nSend summary.csv and the *-analyze.txt plans. Blank metrics mean the API did not expose them.')

if __name__=='__main__':
    main()
