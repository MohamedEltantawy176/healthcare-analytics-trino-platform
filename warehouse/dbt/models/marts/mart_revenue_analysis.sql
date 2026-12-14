-- Monthly billed/paid invoice amounts by encounter month, not cash-flow accounting.
select clinic_id, date_trunc('month', date_key)::date as encounter_month,
       count(*) as total_invoices, sum(amount_eur) as total_billed,
       coalesce(sum(amount_eur) filter (where paid), 0) as paid_amount,
       coalesce(sum(amount_eur) filter (where not paid), 0) as outstanding_amount
from {{ ref('fact_invoices') }}
group by clinic_id, date_trunc('month', date_key)::date
