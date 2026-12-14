"""Phase 5: bounded timestamp extraction through Trino + transactional upserts.
Local synthetic-data lab. Inserts/updates only; not a log-based CDC implementation.
"""
import argparse
import json
import os
from contextlib import closing
from datetime import datetime, timedelta

import psycopg2
from psycopg2.extras import execute_values
from trino.dbapi import connect
from load_raw import DDL, TABLES

KEYS = {"patients": "patient_id", "encounters": "encounter_id", "invoices": "invoice_id"}
BATCH_SIZE = 1000


def timestamp_literal(value):
    if not isinstance(value, datetime) or value.tzinfo is not None:
        raise ValueError('Expected a timezone-naive UTC datetime')
    return "TIMESTAMP '" + value.isoformat(sep=' ', timespec='microseconds') + "'"


def select_sql(columns, relation, lower, upper):
    sql = f'SELECT {columns}, updated_at FROM {relation} WHERE updated_at <= {timestamp_literal(upper)}'
    if lower is not None:
        sql += f' AND updated_at >= {timestamp_literal(lower)}'
    return sql


def upsert_sql(table, columns):
    cols = [c.strip() for c in columns.split(',')] + ['updated_at']
    key = KEYS[table]
    updates = ', '.join(f'{c} = EXCLUDED.{c}' for c in cols if c != key)
    different = ' OR '.join(f'dst.{c} IS DISTINCT FROM EXCLUDED.{c}' for c in cols if c != key)
    return (f'INSERT INTO raw.{table} AS dst ({", ".join(cols)}) VALUES %s '
            f'ON CONFLICT ({key}) DO UPDATE SET {updates} '
            f'WHERE (dst.updated_at IS NULL OR EXCLUDED.updated_at >= dst.updated_at) '
            f'AND ({different}) RETURNING 1')


def validate(target):
    target.execute('''
        SELECT
          (SELECT count(*) FROM raw.patients WHERE updated_at IS NULL)
          + (SELECT count(*) FROM raw.encounters WHERE updated_at IS NULL)
          + (SELECT count(*) FROM raw.invoices WHERE updated_at IS NULL),
          (SELECT count(*) FROM raw.encounters e LEFT JOIN raw.patients p USING(patient_id) WHERE p.patient_id IS NULL),
          (SELECT count(*) FROM raw.invoices i LEFT JOIN raw.encounters e USING(encounter_id) WHERE e.encounter_id IS NULL)
    ''')
    missing_ts, orphan_encounters, orphan_invoices = target.fetchone()
    if any((missing_ts, orphan_encounters, orphan_invoices)):
        raise RuntimeError(f'Raw validation failed: {missing_ts=}, {orphan_encounters=}, {orphan_invoices=}. Retry after source systems settle.')


def load(lookback_seconds=300, full_scan=False, fail_after=None):
    result = {}
    with closing(connect(host=os.getenv('TRINO_HOST', 'trino'), port=8080,
                         user='warehouse_loader', http_scheme='http')) as source, \
         closing(psycopg2.connect(host=os.environ['WAREHOUSE_HOST'],
                                  dbname=os.environ['WAREHOUSE_DB'],
                                  user=os.environ['WAREHOUSE_USER'],
                                  password=os.environ['WAREHOUSE_PASSWORD'])) as dest:
        with dest, dest.cursor() as target, closing(source.cursor()) as reader:
            # Serialize incremental loaders; do not run the old full refresh concurrently.
            target.execute('SELECT pg_advisory_xact_lock(527401)')
            target.execute(DDL)
            target.execute('''CREATE SCHEMA IF NOT EXISTS etl;
                CREATE TABLE IF NOT EXISTS etl.watermarks (
                    source_table text PRIMARY KEY,
                    last_successful_upper_bound timestamp(6) NOT NULL,
                    committed_at timestamptz NOT NULL DEFAULT clock_timestamp()
                )''')
            for table in TABLES:
                target.execute(f'ALTER TABLE raw.{table} ADD COLUMN IF NOT EXISTS updated_at timestamp(6)')
            # Docker nodes share a host clock; use a fixed UTC bound for all three extracts.
            reader.execute("SELECT CAST(current_timestamp(6) AT TIME ZONE 'UTC' AS timestamp(6))")
            upper = reader.fetchone()[0]
            for table, (columns, relation) in TABLES.items():
                target.execute('SELECT last_successful_upper_bound FROM etl.watermarks WHERE source_table = %s', (table,))
                row = target.fetchone()
                previous = row[0] if row else None
                if previous is not None and upper < previous:
                    raise RuntimeError('Clock moved backwards; refusing to regress watermark.')
                target.execute(f'SELECT EXISTS (SELECT 1 FROM raw.{table} WHERE updated_at IS NULL)')
                legacy = target.fetchone()[0]
                lower = None if full_scan or previous is None or legacy else previous - timedelta(seconds=lookback_seconds)
                reader.execute(select_sql(columns, relation, lower, upper))
                scanned = applied = 0
                while batch := reader.fetchmany(BATCH_SIZE):
                    scanned += len(batch)
                    applied += len(execute_values(target, upsert_sql(table, columns), batch,
                                                  page_size=len(batch), fetch=True))
                if previous is None and scanned == 0:
                    raise RuntimeError(f'Unexpected empty bootstrap source: {relation}')
                target.execute('''INSERT INTO etl.watermarks (source_table, last_successful_upper_bound)
                    VALUES (%s, %s) ON CONFLICT (source_table) DO UPDATE
                    SET last_successful_upper_bound = EXCLUDED.last_successful_upper_bound,
                        committed_at = clock_timestamp()''', (table, upper))
                result[table] = {'mode': 'full_scan' if lower is None else 'incremental',
                                 'scanned': scanned, 'applied': applied,
                                 'unchanged': scanned-applied, 'lower_utc': str(lower) if lower else None,
                                 'upper_utc': str(upper)}
                if table == fail_after:
                    raise RuntimeError(f'Injected failure after {table}; all target changes rolled back.')
            validate(target)
        # Only report success after PostgreSQL commits both data and checkpoints.
        print(json.dumps(result, indent=2))
        print('Incremental load committed successfully.')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lookback-seconds', type=int, default=300)
    parser.add_argument('--full-scan', action='store_true', help='Re-read all source rows; does not delete missing target rows.')
    parser.add_argument('--fail-after', choices=KEYS, help='Inject a failure for the rollback lab.')
    args = parser.parse_args()
    if args.lookback_seconds < 0:
        parser.error('lookback must be non-negative')
    load(args.lookback_seconds, args.full_scan, args.fail_after)


if __name__ == '__main__':
    main()
