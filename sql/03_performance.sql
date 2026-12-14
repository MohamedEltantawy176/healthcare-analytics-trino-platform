-- Inspect whether filtering and aggregation are delegated to PostgreSQL.
EXPLAIN SELECT count(*) FROM clinical.clinic.encounters
WHERE visit_date >= DATE '2026-04-01';
-- Inspect actual stage timings and data exchange for a cross-catalog join.
EXPLAIN ANALYZE SELECT e.clinic_id, sum(i.amount_eur)
FROM clinical.clinic.encounters e JOIN billing.finance.invoices i
ON e.encounter_id=i.encounter_id
WHERE e.visit_date >= DATE '2026-04-01' GROUP BY e.clinic_id;
