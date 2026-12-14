with expected as (
    select
        (select count(*) from {{ source('raw','encounters') }}) as encounters,
        (select count(*) from {{ source('raw','invoices') }}) as invoices,
        (select coalesce(sum(amount_eur),0) from {{ source('raw','invoices') }}) as billed,
        (select coalesce(sum(amount_eur) filter (where paid),0) from {{ source('raw','invoices') }}) as paid
), actual as (
    select coalesce(sum(total_encounters),0) as encounters,
           coalesce(sum(total_invoices),0) as invoices,
           coalesce(sum(total_billed),0) as billed,
           coalesce(sum(paid_amount),0) as paid
    from {{ ref('mart_clinic_performance') }}
)
select expected.*, actual.encounters as actual_encounters,
       actual.invoices as actual_invoices, actual.billed as actual_billed,
       actual.paid as actual_paid
from expected cross join actual
where expected.encounters <> actual.encounters or expected.invoices <> actual.invoices
   or expected.billed <> actual.billed or expected.paid <> actual.paid
