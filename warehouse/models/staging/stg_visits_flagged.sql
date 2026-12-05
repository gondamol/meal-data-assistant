-- Every raw visit row, with the first cleaning rule it fails (null = valid).
-- Order matters: a re-submitted form is a duplicate before anything else.
with typed as (
    select
        {{ adapter.quote("KEY") }} as visit_key,
        cast(SubmissionDate as timestamp) as submitted_at,
        chv_id,
        hh_id,
        sub_county as sub_county_raw,
        cast(visit_date as date) as visit_date,
        visit_type,
        nullif(trim(danger_sign), '') as danger_sign,
        referred = '1' as referred,
        row_number() over (partition by {{ adapter.quote("KEY") }} order by cast(SubmissionDate as timestamp) desc) as submission_rank
    from {{ source('raw', 'visits') }}
)
select
    t.*,
    coalesce(a.sub_county, t.sub_county_raw) as sub_county,
    a.alias is not null as sub_county_corrected,
    case
        when t.submission_rank > 1 then 'duplicate_submission'
        when t.chv_id not in (select chv_id from {{ ref('stg_chvs') }}) then 'test_or_unknown_chv'
        when t.visit_date > cast(t.submitted_at as date) then 'visit_date_after_submission'
        when t.hh_id not in (select hh_id from {{ ref('stg_households') }}) then 'unknown_household'
    end as exclusion_reason
from typed as t
left join {{ ref('sub_county_aliases') }} as a on t.sub_county_raw = a.alias
