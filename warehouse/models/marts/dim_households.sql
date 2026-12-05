select hh_id, chv_id, sub_county, registered_on, members, pregnant_women, children_under5
from {{ ref('stg_households') }}
