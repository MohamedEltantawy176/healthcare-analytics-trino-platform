-- All three checks should yield zero.
SELECT 'orphan_invoice' AS check_name, count(*) AS violations
FROM billing.finance.invoices i LEFT JOIN clinical.clinic.encounters e
ON i.encounter_id=e.encounter_id WHERE e.encounter_id IS NULL
UNION ALL
SELECT 'missing_invoice', count(*) FROM clinical.clinic.encounters e
LEFT JOIN billing.finance.invoices i ON e.encounter_id=i.encounter_id
WHERE e.status='completed' AND i.invoice_id IS NULL
UNION ALL
SELECT 'unexpected_invoice', count(*) FROM clinical.clinic.encounters e
JOIN billing.finance.invoices i ON e.encounter_id=i.encounter_id
WHERE e.status<>'completed';
