-- Minimize exposure: do not carry birth_year into the analytics dimension.
select patient_id from {{ ref('stg_patients') }}
