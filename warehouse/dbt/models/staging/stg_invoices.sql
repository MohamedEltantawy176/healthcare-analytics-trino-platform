select invoice_id, encounter_id, amount_eur, paid
from {{ source('raw', 'invoices') }}
