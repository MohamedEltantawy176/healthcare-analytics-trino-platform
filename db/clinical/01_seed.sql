CREATE ROLE analytics_reader LOGIN PASSWORD 'local_reader';
CREATE SCHEMA clinic;
CREATE TABLE clinic.patients (
 patient_id integer PRIMARY KEY,
 birth_year integer NOT NULL CHECK (birth_year BETWEEN 1930 AND 2025)
);
CREATE TABLE clinic.encounters (
 encounter_id integer PRIMARY KEY,
 patient_id integer NOT NULL REFERENCES clinic.patients,
 clinic_id integer NOT NULL,
 visit_date date NOT NULL,
 status text NOT NULL CHECK (status IN ('completed','cancelled','no_show'))
);
INSERT INTO clinic.patients SELECT i, 1940 + i % 75 FROM generate_series(1,1000) AS g(i);
INSERT INTO clinic.encounters
SELECT i, 1 + (i*17)%1000, 1 + (i/7)%5,
 DATE '2026-01-01' + (i%180),
 CASE WHEN i%10=0 THEN 'no_show' WHEN i%10=1 THEN 'cancelled' ELSE 'completed' END
FROM generate_series(1,10000) AS g(i);
CREATE INDEX ON clinic.encounters(visit_date);
GRANT USAGE ON SCHEMA clinic TO analytics_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA clinic TO analytics_reader;
ANALYZE;
