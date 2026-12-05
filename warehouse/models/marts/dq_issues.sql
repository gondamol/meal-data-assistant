-- What the cleaning rules found, for the data quality section of reports.
select rule, table_name, rows_affected, action from (
    select exclusion_reason as rule, 'visits' as table_name, count(*) as rows_affected,
           'row excluded' as action
    from {{ ref('stg_visits_flagged') }}
    where exclusion_reason is not null
    group by exclusion_reason
    union all
    select 'sub_county_misspelled', 'households and visits',
           (select count(*) from {{ ref('stg_households') }} where sub_county_corrected)
           + (select count(*) from {{ ref('stg_visits_flagged') }}
              where sub_county_corrected and exclusion_reason is null),
           'mapped to the official name'
    union all
    select 'danger_sign_missing', 'visits',
           (select count(*) from {{ ref('fct_visits') }} where danger_sign is null),
           'excluded from IND05 only'
    union all
    select 'service_date_before_referral', 'referrals',
           (select count(*) from {{ ref('stg_referrals') }} where service_date_invalid),
           'service date treated as unknown'
)
order by rows_affected desc
