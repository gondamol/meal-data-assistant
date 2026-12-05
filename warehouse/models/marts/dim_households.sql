select * exclude (sub_county_corrected) from {{ ref('stg_households') }}
