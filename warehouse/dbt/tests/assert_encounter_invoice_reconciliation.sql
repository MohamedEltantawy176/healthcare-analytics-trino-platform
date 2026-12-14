-- All clinic metrics must agree with the independent raw-source join.
with expected as (
    select e.clinic_id, count(*) as total_encounters,
           count(i.invoice_id) as total_invoices,
           count(*) - count(i.invoice_id) as unbilled_encounters,
           coalesce(sum(i.amount_eur),0) as total_billed,
           coalesce(sum(i.amount_eur) filter (where i.paid),0) as paid_amount
    from {{ source('raw','encounters') }} e
    left join {{ source('raw','invoices') }} i on e.encounter_id = i.encounter_id
    group by e.clinic_id
), actual as (
    select clinic_id,total_encounters,total_invoices,unbilled_encounters,total_billed,paid_amount
    from {{ ref('mart_clinic_performance') }}
)
select coalesce(e.clinic_id,a.clinic_id) as clinic_id
from expected e full join actual a using (clinic_id)
where e.total_encounters is distinct from a.total_encounters
   or e.total_invoices is distinct from a.total_invoices
   or e.unbilled_encounters is distinct from a.unbilled_encounters
   or e.total_billed is distinct from a.total_billed
   or e.paid_amount is distinct from a.paid_amount
