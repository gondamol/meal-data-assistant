-- Referrals from valid visits, with the 30-day completion rule applied.
select
    r.referral_id,
    r.visit_key,
    r.hh_id,
    v.chv_id,
    v.county,
    v.sub_county,
    r.referred_on,
    {{ quarter('r.referred_on') }} as period,
    r.facility,
    r.service_received_on,
    r.service_received_on is not null
        and r.service_received_on <= {{ add_days('r.referred_on', 30) }} as completed_within_30d,
    r.referred_on <= {{ add_days("cast('" ~ var('extracted_on') ~ "' as date)", -30) }} as full_followup_window
from {{ ref('stg_referrals') }} as r
join {{ ref('fct_visits') }} as v using (visit_key)
