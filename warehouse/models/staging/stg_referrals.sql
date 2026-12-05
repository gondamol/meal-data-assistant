select
    referral_id,
    visit_key,
    hh_id,
    cast(referred_on as date) as referred_on,
    facility,
    cast(nullif(service_received_on, '') as date) as service_received_on_raw,
    -- A service date before the referral is a data-entry error: treat it as unknown.
    case
        when cast(nullif(service_received_on, '') as date) < cast(referred_on as date) then null
        else cast(nullif(service_received_on, '') as date)
    end as service_received_on,
    cast(nullif(service_received_on, '') as date) < cast(referred_on as date) as service_date_invalid
from {{ source('raw', 'referrals') }}
