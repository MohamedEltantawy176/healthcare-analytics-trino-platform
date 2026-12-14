select * from {{ ref('fact_invoices') }} where amount_eur < 0
