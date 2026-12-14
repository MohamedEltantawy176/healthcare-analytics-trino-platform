-- Grain: one row per invoice. The date is the encounter date, not payment date.
select i.invoice_id, i.encounter_id, e.clinic_id, e.patient_id,
       e.date_key, i.amount_eur, i.paid
from {{ ref('stg_invoices') }} i
left join {{ ref('fact_encounters') }} e on i.encounter_id = e.encounter_id
