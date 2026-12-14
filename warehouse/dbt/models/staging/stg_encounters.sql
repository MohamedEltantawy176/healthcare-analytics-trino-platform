select encounter_id, patient_id, clinic_id, visit_date,
       lower(trim(status)) as status
from {{ source('raw', 'encounters') }}
