with bounds as (
    select min(visit_date) as first_date, max(visit_date) as last_date
    from {{ ref('stg_encounters') }}
)
select d::date as date_key,
       extract(year from d)::integer as calendar_year,
       extract(month from d)::integer as calendar_month,
       extract(isodow from d)::integer as day_of_week
from bounds
cross join lateral generate_series(first_date::timestamp, last_date::timestamp, interval '1 day') as series(d)
