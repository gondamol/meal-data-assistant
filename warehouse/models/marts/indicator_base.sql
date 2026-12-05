-- Numerator and denominator per indicator, sub-county and quarter (zero when nothing happened).
-- Portable SQL: builds the same table on DuckDB and BigQuery (see macros/portable.sql).
with periods as (
    {{ quarter_calendar() }}
),
places as (select distinct county, sub_county from {{ ref('stg_chvs') }}),
grid as (select * from places cross join periods),
counts as (
    select 'IND01' as indicator_id, c.county, h.sub_county, {{ quarter('h.registered_on') }} as period,
           count(*) as numerator, cast(null as {{ dbt.type_bigint() }}) as denominator
    from {{ ref('stg_households') }} as h
    join {{ ref('stg_chvs') }} as c using (chv_id)
    group by 2, 3, 4
    union all
    select 'IND02', county, sub_county, period, count(*), null
    from {{ ref('fct_visits') }} group by 2, 3, 4
    union all
    select 'IND03', county, sub_county, period, count(*), null
    from {{ ref('fct_referrals') }} group by 2, 3, 4
    union all
    select 'IND04', county, sub_county, period,
           {{ count_where('completed_within_30d and full_followup_window') }},
           {{ count_where('full_followup_window') }}
    from {{ ref('fct_referrals') }} group by 2, 3, 4
    union all
    select 'IND05', county, sub_county, period,
           {{ count_where("danger_sign = 'yes' and referred") }},
           {{ count_where("danger_sign = 'yes'") }}
    from {{ ref('fct_visits') }} group by 2, 3, 4
),
-- IND06: CHVs with at least one valid visit, over CHVs who had joined by the end of the quarter.
visiting as (
    select sub_county, period, count(distinct chv_id) as chvs
    from {{ ref('fct_visits') }} group by 1, 2
),
on_roster as (
    select g.sub_county, g.period, count(c.chv_id) as chvs
    from grid as g
    left join {{ ref('stg_chvs') }} as c
        on c.sub_county = g.sub_county and c.joined_on <= g.period_end
    group by 1, 2
),
active as (
    select g.county, g.sub_county, g.period,
           coalesce(v.chvs, 0) as numerator,
           r.chvs as denominator
    from grid as g
    left join visiting as v on v.sub_county = g.sub_county and v.period = g.period
    join on_roster as r on r.sub_county = g.sub_county and r.period = g.period
)
select i.indicator_id, g.county, g.sub_county, g.period,
       coalesce(c.numerator, 0) as numerator,
       case when i.unit = 'percent' then coalesce(c.denominator, 0) end as denominator
from grid as g
cross join {{ ref('indicators') }} as i
left join counts as c
    on c.indicator_id = i.indicator_id and c.sub_county = g.sub_county and c.period = g.period
where i.indicator_id <> 'IND06'
union all
select 'IND06', county, sub_county, period, numerator, denominator from active
