-- Source has clinic identifiers but no independent clinic master data.
select distinct clinic_id from {{ ref('stg_encounters') }}
