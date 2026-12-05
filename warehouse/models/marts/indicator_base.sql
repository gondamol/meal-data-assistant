-- Numerator and denominator per indicator, sub-county and quarter (zero when nothing happened).
with periods as (
    select distinct {{ quarter('d') }} as period,
           max(d) over (partition by {{ quarter('d') }}) as period_end
    from (select unnest(generate_series(date '2025-01-01', date '2026-09-30', interval 1 day))::date as d)
),
places as (select distinct county, sub_county from {{ ref('stg_chvs') }}),
grid as (select * from places cross join (select distinct period, period_end from periods)),
counts as (
    select 'IND01' as indicator_id, c.county, h.sub_county, {{ quarter('h.registered_on') }} as period,
           count(*) as numerator, null::bigint as denominator
    from {{ ref('stg_households') }} h join {{ ref('stg_chvs') }} c using (chv_id) group by all
    union all
    select 'IND02', county, sub_county, period, count(*), null from {{ ref('fct_visits') }} group by all
    union all
    select 'IND03', county, sub_county, period, count(*), null from {{ ref('fct_referrals') }} group by all
    union all
    select 'IND04', county, sub_county, period,
           count(*) filter (where completed_within_30d and full_followup_window),
           count(*) filter (where full_followup_window)
    from {{ ref('fct_referrals') }} group by all
    union all
    select 'IND05', county, sub_county, period,
           count(*) filter (where danger_sign = 'yes' and referred),
           count(*) filter (where danger_sign = 'yes')
    from {{ ref('fct_visits') }} group by all
),
active as (
    select g.county, g.sub_county, g.period,
           count(distinct v.chv_id) as numerator,
           (select count(*) from {{ ref('stg_chvs') }} c
            where c.sub_county = g.sub_county and c.joined_on <= g.period_end) as denominator
    from grid g
    left join {{ ref('fct_visits') }} v on v.sub_county = g.sub_county and v.period = g.period
    group by all
)
select i.indicator_id, g.county, g.sub_county, g.period,
       coalesce(c.numerator, 0) as numerator,
       case when i.unit = 'percent' then coalesce(c.denominator, 0) end as denominator
from grid g
cross join {{ ref('indicators') }} i
left join counts c on c.indicator_id = i.indicator_id and c.sub_county = g.sub_county and c.period = g.period
where i.indicator_id <> 'IND06'
union all
select 'IND06', county, sub_county, period, numerator, denominator from active
