-- Rolling up must not lose or double-count anything.
with sub as (
    select indicator_id, period, sum(numerator) n, sum(denominator) d
    from {{ ref('indicator_values') }} where level = 'sub_county' group by indicator_id, period
)
select * from {{ ref('indicator_values') }} p join sub s using (indicator_id, period)
where p.level = 'programme' and (p.numerator <> s.n or coalesce(p.denominator, 0) <> coalesce(s.d, 0))
