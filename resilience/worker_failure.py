#!/usr/bin/env python3
"""Local synthetic-only worker crash experiment. Run in project root with --confirm-local."""
import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess as sp
import tempfile
import time
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSE = ['bash', 'security/compose.sh']
# Run HTTP client inside the existing API container. No new host ports or credentials.
CLIENT = r'''
import json, sys, time
from urllib.request import Request, urlopen
sql, user = sys.argv[1:3]
headers = {'X-Trino-User':user,'X-Trino-Session':'query_max_run_time=120s'}
start = time.monotonic()
next_uri = None
rows = []
try:
    with urlopen(Request('http://trino:8080/v1/statement', data=sql.encode(), headers=headers), timeout=30) as r:
        page = json.load(r)
    print(json.dumps({'query_id':page['id']}), flush=True)
    while True:
        rows.extend(page.get('data', []))
        next_uri = page.get('nextUri')
        if not next_uri:
            break
        with urlopen(Request(next_uri, headers=headers), timeout=30) as r:
            page = json.load(r)
    print(json.dumps({'query_id':page['id'],'state':page.get('stats',{}).get('state'),
        'rows':rows,'error':page.get('error'), 'elapsed_s':round(time.monotonic()-start,3)}),flush=True)
except BaseException:
    if next_uri:
        try: urlopen(Request(next_uri,headers=headers,method='DELETE'),timeout=5).close()
        except Exception: pass
    raise
'''
NODES = "SELECT node_id, http_uri, coordinator, state FROM system.runtime.nodes ORDER BY node_id"
KPI = """SELECT e.clinic_id, count(*) AS encounters, count(i.invoice_id) AS invoices,
coalesce(sum(i.amount_eur),0) AS billed FROM clinical.clinic.encounters e
LEFT JOIN billing.finance.invoices i ON e.encounter_id=i.encounter_id GROUP BY e.clinic_id ORDER BY e.clinic_id"""


def run(cmd, timeout=40):
    return sp.check_output(cmd, cwd=ROOT, text=True, timeout=timeout).strip()


def client_cmd(sql, user='resilience_probe'):
    return COMPOSE + ['exec','-T','analytics-api','python','-u','-c',CLIENT,sql,user]


def query(sql, timeout=155):
    return json.loads(run(client_cmd(sql), timeout).splitlines()[-1])


def successful(result):
    if result.get('error') or result.get('state') != 'FINISHED':
        raise RuntimeError(f"Trino query did not finish: {result.get('error') or result.get('state')}")
    return result['rows']


def active_workers():
    return [r for r in successful(query(NODES, 25)) if not r[2] and str(r[3]).lower()=='active']


def wait_for(fn, timeout, interval=2):
    end = time.monotonic()+timeout
    while time.monotonic()<end:
        val=fn()
        if val: return val
        time.sleep(interval)
    return None


def alert_state():
    with urlopen('http://127.0.0.1:9090/api/v1/alerts', timeout=5) as r:
        obj=json.load(r)
    return [a['state'] for a in obj['data']['alerts'] if a['labels'].get('alertname')=='TrinoWorkersBelowTwo']


def warehouse_probe():
    # The warehouse is independent of Trino. Read only; no passwords in command arguments.
    return run(COMPOSE+['exec','-T','warehouse-db','psql','-U','warehouse_owner','-d','healthcare_warehouse','-At','-v','ON_ERROR_STOP=1','-c','SELECT count(*),sum(total_encounters) FROM marts.mart_clinic_performance;'])


def ips(cid):
    info=json.loads(run(['docker','inspect',cid]))[0]
    return {n['IPAddress'] for n in info['NetworkSettings']['Networks'].values() if n['IPAddress']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--confirm-local',action='store_true',help='Confirm idle local synthetic stack; kills exactly one worker container')
    p.add_argument('--fanout',type=int,default=2000,help='CPU workload multiplier (100–5000)')
    a=p.parse_args()
    if not a.confirm_local or not 100<=a.fanout<=5000: p.error('Use --confirm-local and fanout between 100 and 5000')
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    out=ROOT/'resilience-results'/stamp;out.mkdir(parents=True)
    report={'started_utc':stamp,'fanout':a.fanout,'events':[],'result':'INCOMPLETE'}
    def save(): (out/'report.json').write_text(json.dumps(report,indent=2,default=str)+'\n')
    def event(name,**kw):
        report['events'].append(dict(event=name,utc=dt.datetime.now(dt.timezone.utc).isoformat(),**kw));save();print(name,kw,flush=True)
    target=None; proc=None; qid=None; attempted_kill=False
    try:
        containers=run(COMPOSE+['ps','-q','--status','running','trino-worker']).splitlines()
        nodes=active_workers()
        if len(containers)!=2 or len(nodes)!=2: raise RuntimeError('Expected exactly two running and registered workers; start secure stack first.')
        mapping={}
        for cid in containers:
            matches=[r[0] for r in nodes if urlparse(r[1]).hostname in ips(cid)]
            if len(matches)!=1: raise RuntimeError('Could not map container IP to exactly one Trino worker. No failure injected.')
            mapping[matches[0]]=cid
        if len(mapping)!=2: raise RuntimeError('Ambiguous worker mapping')
        report['initial_workers']=nodes
        policy=successful(query('SHOW SESSION LIKE \'retry_policy\''))
        report['retry_policy']=policy
        if not policy or str(policy[0][1]).upper()!='NONE': raise RuntimeError('Expected retry_policy NONE for baseline crash experiment.')
        # Preflight schema and alert endpoint before disruption.
        successful(query('SELECT node_id,task_id,state,query_id FROM system.runtime.tasks LIMIT 0'))
        report['initial_alert']=alert_state()
        if report['initial_alert']: raise RuntimeError('Worker alert already active; resolve it first.')
        baseline=successful(query(KPI)); report['baseline_kpis']=baseline
        warehouse=warehouse_probe(); report['warehouse_before']=warehouse
        # Deterministic bounded synthetic CPU workload; returns one aggregate row.
        count=successful(query('SELECT count(*) FROM clinical.clinic.encounters'))[0][0]
        if not 0<int(count)<=20000: raise RuntimeError('Safety cap: expected 1–20k synthetic encounters.')
        sql=f"""SELECT count(*), sum(from_base(substr(to_hex(sha256(to_utf8(cast(e.encounter_id AS varchar)||':'||cast(n AS varchar)))),1,4),16))
FROM clinical.clinic.encounters e CROSS JOIN UNNEST(sequence(1,{a.fanout})) AS u(n)"""
        (out/'workload.sql').write_text(sql+';\n')
        event('baseline_ready',workers=len(nodes),synthetic_rows=count)
        with tempfile.TemporaryFile(mode='w+b') as log:
            proc=sp.Popen(client_cmd(sql,'resilience_workload'),cwd=ROOT,stdout=log,stderr=sp.STDOUT)
            def read_lines():
                # pread does not move the shared file offset used by the child.
                import os
                return os.pread(log.fileno(),1000000,0).decode(errors='replace').splitlines()
            def first_id():
                for line in read_lines():
                    try:
                        val=json.loads(line).get('query_id')
                        if val and re.fullmatch(r'[A-Za-z0-9_]+',val): return val
                    except (ValueError,AttributeError): pass
                if proc.poll() is not None: raise RuntimeError('Workload exited before returning query ID')
            qid=wait_for(first_id,20,.15)
            if not qid: raise RuntimeError('No query ID; no failure injected')
            report['inflight_query_id']=qid
            def running_task():
                if proc.poll() is not None: return 'finished_before_injection'
                rows=successful(query(f"SELECT node_id,task_id,state FROM system.runtime.tasks WHERE query_id='{qid}' AND state='RUNNING'",25))
                return next((r for r in rows if r[0] in mapping),None)
            task=wait_for(running_task,35,.25)
            if not task or isinstance(task,str) or proc.poll() is not None:
                raise RuntimeError('INCONCLUSIVE: no running worker task observed. Increase --fanout (max 5000). No worker killed.')
            target=mapping[task[0]];report['target_task']=task;report['target_container']=target
            event('running_task_observed',task=task)
            crash=time.monotonic();attempted_kill=True
            run(['docker','kill','--signal','KILL',target],20)
            event('worker_killed')
            proc.wait(timeout=155)
            lines=read_lines(); (out/'inflight-client.log').write_text('\n'.join(lines)+'\n')
            result=None
            for line in reversed(lines):
                try:
                    obj=json.loads(line)
                    if 'state' in obj: result=obj;break
                except (ValueError,TypeError): pass
            report['inflight_result']=result
            event('inflight_query_ended',state=result.get('state') if result else 'CLIENT_ERROR',error_name=(result.get('error') or {}).get('errorName') if result else None,seconds_after_kill=round(time.monotonic()-crash,3))
        def one_worker():
            try:
                n=active_workers();return n if len(n)==1 else None
            except (RuntimeError,sp.SubprocessError): return None
        remaining=wait_for(one_worker,120)
        if not remaining: raise RuntimeError('Coordinator did not report exactly one active worker within observation window.')
        report['workers_during_outage']=remaining;event('one_worker_visible')
        after=successful(query(KPI));report['outage_kpis']=after;report['outage_kpi_match']=after==baseline
        report['warehouse_during_outage']=warehouse_probe();report['warehouse_match']=report['warehouse_during_outage']==warehouse
        event('outage_checks',trino_kpi_match=report['outage_kpi_match'],warehouse_match=report['warehouse_match'])
        firing=wait_for(lambda: 'firing' in alert_state(),75)
        report['alert_firing_observed']=bool(firing);event('alert_checked',firing=bool(firing))
        if not (report['outage_kpi_match'] and report['warehouse_match']): raise RuntimeError('KPI mismatch; ensure no source writes during experiment.')
        report['result']='OBSERVED' if result and result.get('state')=='FAILED' else 'INFLIGHT_FAILURE_NOT_CONFIRMED'
    except BaseException as e:
        report['error']=str(e);event('experiment_interrupted',reason=str(e));raise
    finally:
        try:
            if attempted_kill and target:
                t=time.monotonic();run(['docker','start',target],45);event('worker_restart_requested')
                def two_workers():
                    try:
                        n=active_workers();return n if len(n)==2 else None
                    except (RuntimeError,sp.SubprocessError):return None
                restored=wait_for(two_workers,150)
                report['workers_restored']=bool(restored);report['restart_to_registration_seconds']=round(time.monotonic()-t,3)
                if restored:
                    report['recovery_kpis_match']=successful(query(KPI))==report.get('baseline_kpis')
                    report['alert_resolved_observed']=bool(wait_for(lambda:not alert_state(),75))
                event('recovery_checked',restored=bool(restored),kpis_match=report.get('recovery_kpis_match'))
                if not restored: print('WARNING: restore workers manually with bash security/start.sh',flush=True)
        finally:
            if proc and proc.poll() is None:
                if qid:
                    try: query(f"CALL system.runtime.kill_query(query_id => '{qid}', message => 'local resilience cleanup')",20)
                    except Exception: pass
                proc.terminate()
            save();print('Evidence:',out,flush=True)

if __name__=='__main__': main()
