CREATE ROLE analytics_reader LOGIN PASSWORD 'local_reader';
CREATE SCHEMA finance;
CREATE TABLE finance.invoices (
 invoice_id integer PRIMARY KEY,
 encounter_id integer NOT NULL UNIQUE,
 amount_eur numeric(10,2) NOT NULL CHECK (amount_eur >= 0),
 paid boolean NOT NULL
);
INSERT INTO finance.invoices
SELECT i, i, (30 + (i*13)%170)::numeric(10,2), i%7<>0
FROM generate_series(1,10000) AS g(i)
WHERE i%10 NOT IN (0,1);
GRANT USAGE ON SCHEMA finance TO analytics_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA finance TO analytics_reader;
ANALYZE;
