#!/usr/bin/env python3
"""Controlled ON/OFF dynamic-filtering benchmark for the local healthcare Trino project.
Run from the project root after trino_benchmark.py. Standard library only.
No database writes; worker count restored in finally (unless forcibly killed).
"""
import argparse
import csv
import json
import re
import statistics
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

BASE = 'http://127.0.0.1:8080'
MODES = ('on', 'off')
METRICS = ('wallTimeMillis', 'elapsedTimeMillis', 'cpuTimeMillis', 'queuedTimeMillis',
           'processedRows', 'processedBytes', 'physicalInputBytes',
           'internalNetworkInputBytes', 'peakMemoryBytes', 'nodes', 'totalSplits')
SQL = '''SELECT e.clinic_id,
    COUNT(*) AS total_encounters,
    COUNT(i.invoice_id) AS total_invoices,
    COALESCE(SUM(i.amount_eur), 0) AS total_billed
FROM clinical.clinic.encounters_benchmark e
LEFT JOIN billing.finance.invoices_benchmark i
    ON e.encounter_id = i.encounter_id
GROUP BY e.clinic_id
ORDER BY e.clinic_id'''
NODES_SQL = 'SELECT node_id, coordinator, state FROM system.runtime.nodes ORDER BY node_id'


def query(sql, mode=None):
    headers = {'X-Trino-User': 'benchmark', 'X-Trino-Source': 'dynamic-filter-benchmark',
               'Content-Type': 'text/plain; charset=utf-8'}
    if mode is not None:
        flag = 'true' if mode == 'on' else 'false'
        headers['X-Trino-Session'] = f'join_distribution_type=AUTOMATIC,enable_dynamic_filtering={flag}'
    uri, body = BASE + '/v1/statement', sql.encode('utf-8')
    rows = []
    start = time.perf_counter()
    while True:
        if time.perf_counter() - start > 300:
            raise TimeoutError('Query exceeded 300s; inspect Trino Web UI for running queries.')
        with urlopen(Request(uri, data=body, headers=headers), timeout=30) as resp:
            page = json.load(resp)
        if page.get('error'):
            raise RuntimeError(page['error'].get('message', str(page['error'])))
        rows.extend(page.get('data') or [])
        nxt = page.get('nextUri')
        if not nxt:
            return rows, page.get('stats', {}), page['id'], round((time.perf_counter()-start)*1000, 2)
        u = urlsplit(nxt)
        uri = BASE + u.path + ('?' + u.query if u.query else '')
        body = None


def nodes():
    return query(NODES_SQL)[0]


def active_workers(rows):
    return sum(not r[1] and str(r[2]).lower() == 'active' for r in rows)


def scale(n):
    subprocess.run(['docker', 'compose', 'up', '-d', '--no-deps', '--scale',
                    f'trino-worker={n}', 'trino-worker'], check=True)
    for _ in range(90):
        try:
            if active_workers(nodes()) == n:
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(2)
    raise RuntimeError(f'{n} active workers not found; inspect docker compose logs trino-worker.')


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2) + '\n', encoding='utf-8')


def save_plan(out, mode, kind):
    prefix = 'EXPLAIN (TYPE DISTRIBUTED) ' if kind == 'plan' else 'EXPLAIN ANALYZE '
    rows, stats, qid, _ = query(prefix + SQL, mode)
    plan = '\n'.join(str(r[0]) for r in rows) + '\n'
    (out / f'df-{mode}-{kind}.txt').write_text(plan, encoding='utf-8')
    write_json(out / f'df-{mode}-{kind}-stats.json', {'query_id': qid, 'stats': stats})
    return plan


def plan_details(plan):
    # Keep full plans as the source of truth. This is a lightweight text extraction.
    lines = plan.splitlines()
    return {'joins': [line.strip() for line in lines if re.search(r'\b(?:Left|Right|Inner|Full)Join\[', line)],
            'sources': [line.strip().split(' columns=')[0] for line in lines
                        if re.search(r'\b(?:TableScan|ScanFilter|ScanProject|ScanFilterProject)\[', line)],
            'dynamic_filter_assignments': [line.strip() for line in lines if 'dynamicFilterAssignments' in line],
            'dynamic_filter_details': [line.strip() for line in lines if 'collection time=' in line],
            'scan_details': [line.strip() for line in lines if 'Splits generation wait time:' in line]}


def median(group, k):
    vals = [r[k] for r in group if isinstance(r.get(k), (int, float))]
    return statistics.median(vals) if vals else ''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repeats', type=int, default=10, help='paired measured runs per mode (default 10)')
    p.add_argument('--workers', type=int, choices=(1, 2), default=2)
    args = p.parse_args()
    if not 5 <= args.repeats <= 50:
        p.error('--repeats must be between 5 and 50')
    if not Path('compose.yaml').is_file():
        p.error('Run from the healthcare project root containing compose.yaml.')
    initial = nodes()
    original = active_workers(initial)
    if original not in (1, 2):
        raise RuntimeError('Expected an existing healthy cluster with 1 or 2 workers.')
    counts = {}
    for name, table in [('encounters', 'clinical.clinic.encounters_benchmark'),
                        ('invoices', 'billing.finance.invoices_benchmark')]:
        try:
            counts[name] = int(query('SELECT count(*) FROM ' + table)[0][0][0])
        except RuntimeError as exc:
            raise RuntimeError('Benchmark tables must already exist. Run trino_benchmark.py first if missing.') from exc
    if not counts['encounters'] or not counts['invoices']:
        raise RuntimeError('Benchmark tables are empty.')
    out = Path('dynamic-filter-results') / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'workload.sql').write_text(SQL + ';\n', encoding='utf-8')
    write_json(out / 'environment.json', {'counts': counts, 'workers': args.workers,
               'original_workers': original, 'repeats': args.repeats, 'initial_nodes': initial,
               'version': query('SELECT version()')[0][0][0], 'join_distribution_type': 'AUTOMATIC'})
    print(f'Dataset: {counts}; output: {out}', flush=True)
    measurements, plans = [], {}
    reference = None
    changed = False
    try:
        if original != args.workers:
            changed = True
            scale(args.workers)
        write_json(out / 'nodes.json', nodes())
        for mode in MODES:
            flag = 'true' if mode == 'on' else 'false'
            settings = query("SHOW SESSION LIKE 'enable_dynamic_filtering'", mode)[0]
            distribution = query("SHOW SESSION LIKE 'join_distribution_type'", mode)[0]
            if not settings or str(settings[0][1]).lower() != flag or not distribution or str(distribution[0][1]).upper() != 'AUTOMATIC':
                raise RuntimeError(f'Session settings did not take effect: {mode}: {settings}, {distribution}')
            write_json(out / f'df-{mode}-session.json', {'dynamic_filtering': settings, 'distribution': distribution})
            print(f'{mode.upper()}: session verified; collecting plans', flush=True)
            save_plan(out, mode, 'plan')
            plans[mode] = plan_details(save_plan(out, mode, 'analyze'))
        write_json(out / 'plan-comparison.json', plans)
        # Equal warm-ups, followed by alternating measurement order.
        for order in [MODES, MODES[::-1]]:
            for mode in order:
                result = query(SQL, mode)[0]
                if reference is None:
                    reference = result
                    if sum(int(r[1]) for r in result) != counts['encounters'] or sum(int(r[2]) for r in result) != counts['invoices']:
                        raise RuntimeError('KPI totals do not reconcile with benchmark table counts.')
                    write_json(out / 'kpis.json', result)
                elif result != reference:
                    raise RuntimeError('KPI mismatch during warm-up.')
        fields = ['pair', 'position', 'dynamic_filtering', 'query_id', 'client_ms', *METRICS]
        with (out / 'measurements.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for i in range(args.repeats):
                if active_workers(nodes()) != args.workers:
                    raise RuntimeError('Worker count changed during experiment.')
                order = MODES if i % 2 == 0 else MODES[::-1]
                for position, mode in enumerate(order, 1):
                    result, stats, qid, client_ms = query(SQL, mode)
                    if result != reference:
                        raise RuntimeError(f'KPI mismatch: {qid}')
                    row = dict(pair=i+1, position=position, dynamic_filtering=mode,
                               query_id=qid, client_ms=client_ms)
                    row.update({k: stats.get(k) for k in METRICS})
                    writer.writerow(row)
                    f.flush()
                    measurements.append(row)
                    write_json(out / f'{qid}-stats.json', stats)
                    print(f'Pair {i+1:02d}/{args.repeats} {mode.upper():3s}: client={client_ms:.2f} ms; server wall={stats.get("wallTimeMillis")} ms', flush=True)
        if active_workers(nodes()) != args.workers:
            raise RuntimeError('Worker count changed during experiment.')
        fields = ['dynamic_filtering', 'runs', *['median_'+k for k in ('client_ms', *METRICS)]]
        summaries = {}
        with (out / 'summary.csv').open('w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            for mode in MODES:
                group = [r for r in measurements if r['dynamic_filtering'] == mode]
                row = dict(dynamic_filtering=mode, runs=len(group))
                row.update({'median_'+k: median(group, k) for k in ('client_ms', *METRICS)})
                writer.writerow(row)
                summaries[mode] = row
        on, off = (summaries[m]['median_client_ms'] for m in MODES)
        diffs = []
        for i in range(1, args.repeats+1):
            pair = {r['dynamic_filtering']: r['client_ms'] for r in measurements if r['pair'] == i}
            diffs.append(pair['on'] - pair['off'])
        comparison = {'median_client_on_ms': on, 'median_client_off_ms': off,
                      'off_latency_reduction_percent': round(100*(on-off)/on, 2) if on else None,
                      'median_paired_on_minus_off_ms': statistics.median(diffs),
                      'off_faster_pairs': sum(d > 0 for d in diffs), 'pairs': len(diffs),
                      'join_lines_match': plans['on']['joins'] == plans['off']['joins'],
                      'kpis_identical': True,
                      'note': 'Matching join lines do not prove identical plans; inspect full plans. EXPLAIN ANALYZE runs are separate from measured queries.'}
        write_json(out / 'comparison.json', comparison)
        print(json.dumps(comparison, indent=2), flush=True)
    finally:
        if changed:
            print(f'Restoring original worker count: {original}', flush=True)
            scale(original)
    print(f'Finished. Results: {out}', flush=True)


if __name__ == '__main__':
    main()
