-- Grain: one row per encounter. No invoice amounts here.
select encounter_id, patient_id, clinic_id, visit_date as date_key, status
from {{ ref('stg_encounters') }}
