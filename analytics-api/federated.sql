WITH visits AS (
    SELECT clinic_id, count(*) AS total_encounters,
           count_if(status = 'completed') AS completed_encounters,
           count_if(status = 'no_show') AS no_shows,
           count_if(status = 'cancelled') AS cancellations
    FROM clinical.clinic.encounters GROUP BY clinic_id
), billing AS (
    SELECT e.clinic_id, count(*) AS total_invoices,
           count(DISTINCT i.encounter_id) AS billed_encounters,
           sum(i.amount_eur) AS total_billed,
           sum(i.amount_eur) FILTER (WHERE i.paid) AS paid_amount
    FROM billing.finance.invoices i
    JOIN clinical.clinic.encounters e ON e.encounter_id=i.encounter_id
    GROUP BY e.clinic_id
)
SELECT v.clinic_id, v.total_encounters, v.completed_encounters, v.no_shows, v.cancellations,
       coalesce(b.total_invoices, 0) AS total_invoices,
       v.total_encounters-coalesce(b.billed_encounters, 0) AS unbilled_encounters,
       coalesce(b.total_billed, DECIMAL '0.00') AS total_billed,
       coalesce(b.paid_amount, DECIMAL '0.00') AS paid_amount
FROM visits v LEFT JOIN billing b ON v.clinic_id=b.clinic_id ORDER BY v.clinic_id
