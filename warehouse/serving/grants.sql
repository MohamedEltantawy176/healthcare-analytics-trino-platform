-- Local synthetic-data environment only. Run as warehouse_owner after dbt build.
BEGIN;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='warehouse_reader') THEN
        CREATE ROLE warehouse_reader LOGIN PASSWORD 'local_warehouse_reader';
    END IF;
END $$;
GRANT CONNECT ON DATABASE healthcare_warehouse TO warehouse_reader;
GRANT USAGE ON SCHEMA marts TO warehouse_reader;
GRANT SELECT ON marts.mart_clinic_performance, marts.mart_revenue_analysis TO warehouse_reader;
COMMIT;
-- Rerun after dbt rebuilds the marts (new relations may not retain grants).
