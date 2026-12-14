SELECT e.clinic_id,
    COUNT(*) AS total_encounters,
    COUNT(i.invoice_id) AS total_invoices,
    COALESCE(SUM(i.amount_eur), 0) AS total_billed
FROM clinical.clinic.encounters_benchmark e
LEFT JOIN billing.finance.invoices_benchmark i
    ON e.encounter_id = i.encounter_id
GROUP BY e.clinic_id
ORDER BY e.clinic_id;
