"""Phase 4: atomic full refresh from Trino into the local PostgreSQL warehouse."""
import os
from contextlib import closing
import psycopg2
from psycopg2.extras import execute_values
from trino.dbapi import connect

TABLES = {
    'patients': ('patient_id, birth_year', 'clinical.clinic.patients'),
    'encounters': ('encounter_id, patient_id, clinic_id, visit_date, status', 'clinical.clinic.encounters'),
    'invoices': ('invoice_id, encounter_id, amount_eur, paid', 'billing.finance.invoices'),
}
DDL = '''
CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.patients (
 patient_id integer PRIMARY KEY, birth_year integer NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.encounters (
 encounter_id integer PRIMARY KEY, patient_id integer NOT NULL,
 clinic_id integer NOT NULL, visit_date date NOT NULL, status text NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.invoices (
 invoice_id integer PRIMARY KEY, encounter_id integer NOT NULL UNIQUE,
 amount_eur numeric(10,2) NOT NULL, paid boolean NOT NULL
);
'''


def load():
    with closing(connect(host=os.getenv('TRINO_HOST', 'trino'), port=8080,
                         user='warehouse_loader', http_scheme='http')) as source, \
         closing(psycopg2.connect(host=os.environ['WAREHOUSE_HOST'],
                                  dbname=os.environ['WAREHOUSE_DB'],
                                  user=os.environ['WAREHOUSE_USER'],
                                  password=os.environ['WAREHOUSE_PASSWORD'])) as dest:
        # One destination transaction: failure rolls back the entire raw refresh.
        with dest, dest.cursor() as target, closing(source.cursor()) as reader:
            target.execute(DDL)
            target.execute('TRUNCATE raw.patients, raw.encounters, raw.invoices')
            counts = {}
            for table, (columns, relation) in TABLES.items():
                reader.execute(f'SELECT {columns} FROM {relation}')
                count = 0
                while batch := reader.fetchmany(1000):
                    execute_values(target, f'INSERT INTO raw.{table} ({columns}) VALUES %s', batch)
                    count += len(batch)
                if count == 0:
                    raise RuntimeError(f'Unexpected empty source: {relation}')
                counts[table] = count
            print('Loaded rows (committing together):', counts)
        print('Raw refresh committed successfully.')

if __name__ == '__main__':
    load()
