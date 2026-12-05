select
    chv_id,
    county,
    sub_county,
    cast(joined_on as date) as joined_on
from {{ source('raw', 'chv_roster') }}
