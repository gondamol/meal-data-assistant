-- Valid visits only. See dq_issues for what was removed and why.
select
    v.visit_key,
    v.visit_date,
    {{ quarter('v.visit_date') }} as period,
    v.chv_id,
    c.county,
    c.sub_county,
    v.hh_id,
    v.visit_type,
    v.danger_sign,
    v.referred
from {{ ref('stg_visits_flagged') }} as v
join {{ ref('stg_chvs') }} as c using (chv_id)
where v.exclusion_reason is null
