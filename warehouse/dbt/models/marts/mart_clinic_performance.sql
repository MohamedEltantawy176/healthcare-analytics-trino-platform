-- Aggregate each fact independently before joining, to avoid fan-out.
with visits as (
    select clinic_id, count(*) as total_encounters,
           count(*) filter (where status = 'completed') as completed_encounters,
           count(*) filter (where status = 'no_show') as no_shows,
           count(*) filter (where status = 'cancelled') as cancellations
    from {{ ref('fact_encounters') }} group by clinic_id
), billing as (
    select clinic_id, count(*) as total_invoices,
           count(distinct encounter_id) as billed_encounters,
           sum(amount_eur) as total_billed,
           sum(amount_eur) filter (where paid) as paid_amount
    from {{ ref('fact_invoices') }} group by clinic_id
)
select v.*, coalesce(b.total_invoices, 0) as total_invoices,
       v.total_encounters - coalesce(b.billed_encounters, 0) as unbilled_encounters,
       coalesce(b.total_billed, 0) as total_billed,
       coalesce(b.paid_amount, 0) as paid_amount,
       round(100.0 * v.no_shows / nullif(v.total_encounters, 0), 2) as no_show_rate_pct
from visits v left join billing b using (clinic_id)
