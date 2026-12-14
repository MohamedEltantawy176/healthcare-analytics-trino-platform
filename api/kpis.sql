-- One query across independently stored clinical and billing data.
SELECT e.clinic_id,
       count(*) AS visits,
       count_if(e.status = 'completed') AS completed_visits,
       round(100.0 * count_if(e.status = 'no_show') / count(*), 2) AS no_show_pct,
       coalesce(sum(i.amount_eur), DECIMAL '0.00') AS billed_eur,
       coalesce(sum(i.amount_eur) FILTER (WHERE i.paid), DECIMAL '0.00') AS paid_eur
FROM clinical.clinic.encounters e
LEFT JOIN billing.finance.invoices i ON e.encounter_id = i.encounter_id
GROUP BY e.clinic_id
ORDER BY e.clinic_id;
