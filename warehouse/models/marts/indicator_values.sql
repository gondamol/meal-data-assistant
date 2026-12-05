-- Indicators at sub-county, county and programme level. Rates are computed from summed
-- numerators and denominators at each level, never by averaging lower-level rates.
with targets as (
    select indicator_id, sub_county, period, cast(target as {{ dbt.type_float() }}) as target
    from {{ source('raw', 'targets') }}
),
base as (
    select b.*, t.target
    from {{ ref('indicator_base') }} b
    left join targets t using (indicator_id, sub_county, period)
),
rolled as (
    select
        indicator_id, period,
        case when grouping(county) = 1 then 'programme'
             when grouping(sub_county) = 1 then 'county' else 'sub_county' end as level,
        county, sub_county,
        sum(numerator) as numerator,
        sum(denominator) as denominator,
        -- Count targets add up; rate targets are the same at every level.
        case when indicator_id = 'IND02' then sum(target) else max(target) end as target
    from base
    group by grouping sets ((indicator_id, period, county, sub_county), (indicator_id, period, county), (indicator_id, period))
)
select
    r.indicator_id, i.name as indicator, i.unit, r.period, r.level,
    coalesce(r.sub_county, r.county, 'Programme total') as place,
    r.county, r.sub_county, r.numerator, r.denominator,
    case when i.unit = 'percent'
         then case when r.denominator > 0 then round(100.0 * r.numerator / r.denominator, 1) end
         else r.numerator end as value,
    r.target,
    case when r.target is null or (i.unit = 'percent' and r.denominator = 0) then null
         else (case when i.unit = 'percent' then round(100.0 * r.numerator / r.denominator, 1)
                    else r.numerator end) >= r.target end as target_met
from rolled r
join {{ ref('indicators') }} i using (indicator_id)
