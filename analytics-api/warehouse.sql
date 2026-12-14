SELECT clinic_id, total_encounters, completed_encounters, no_shows, cancellations,
       total_invoices, unbilled_encounters, total_billed, paid_amount
FROM marts.mart_clinic_performance ORDER BY clinic_id
