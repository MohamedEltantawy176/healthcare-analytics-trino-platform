BEGIN;
-- Existing synthetic rows have no historical modification timestamps.
ALTER TABLE clinic.patients ADD COLUMN IF NOT EXISTS updated_at timestamp(6) NOT NULL DEFAULT TIMESTAMP '2000-01-01 00:00:00';
ALTER TABLE clinic.encounters ADD COLUMN IF NOT EXISTS updated_at timestamp(6) NOT NULL DEFAULT TIMESTAMP '2000-01-01 00:00:00';
ALTER TABLE clinic.patients ALTER COLUMN updated_at SET DEFAULT (clock_timestamp() AT TIME ZONE 'UTC');
ALTER TABLE clinic.encounters ALTER COLUMN updated_at SET DEFAULT (clock_timestamp() AT TIME ZONE 'UTC');
CREATE OR REPLACE FUNCTION clinic.set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := clock_timestamp() AT TIME ZONE 'UTC';
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS patients_updated_at ON clinic.patients;
CREATE TRIGGER patients_updated_at BEFORE INSERT OR UPDATE ON clinic.patients FOR EACH ROW EXECUTE FUNCTION clinic.set_updated_at();
DROP TRIGGER IF EXISTS encounters_updated_at ON clinic.encounters;
CREATE TRIGGER encounters_updated_at BEFORE INSERT OR UPDATE ON clinic.encounters FOR EACH ROW EXECUTE FUNCTION clinic.set_updated_at();
CREATE INDEX IF NOT EXISTS patients_updated_at_idx ON clinic.patients(updated_at);
CREATE INDEX IF NOT EXISTS encounters_updated_at_idx ON clinic.encounters(updated_at);
COMMIT;
