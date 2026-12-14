BEGIN;
ALTER TABLE finance.invoices ADD COLUMN IF NOT EXISTS updated_at timestamp(6) NOT NULL DEFAULT TIMESTAMP '2000-01-01 00:00:00';
ALTER TABLE finance.invoices ALTER COLUMN updated_at SET DEFAULT (clock_timestamp() AT TIME ZONE 'UTC');
CREATE OR REPLACE FUNCTION finance.set_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := clock_timestamp() AT TIME ZONE 'UTC';
    RETURN NEW;
END;
$$;
DROP TRIGGER IF EXISTS invoices_updated_at ON finance.invoices;
CREATE TRIGGER invoices_updated_at BEFORE INSERT OR UPDATE ON finance.invoices FOR EACH ROW EXECUTE FUNCTION finance.set_updated_at();
CREATE INDEX IF NOT EXISTS invoices_updated_at_idx ON finance.invoices(updated_at);
COMMIT;
