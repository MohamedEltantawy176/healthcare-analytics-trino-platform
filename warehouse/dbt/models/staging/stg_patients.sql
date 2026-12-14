select patient_id, birth_year
from {{ source('raw', 'patients') }}
