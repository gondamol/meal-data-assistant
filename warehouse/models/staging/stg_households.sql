-- Sub-county spellings typed in the field are mapped to the official names.
select
    h.hh_id,
    h.chv_id,
    coalesce(a.sub_county, h.sub_county) as sub_county,
    a.alias is not null as sub_county_corrected,
    cast(h.registered_on as date) as registered_on,
    cast(h.members as integer) as members,
    cast(h.pregnant_women as integer) as pregnant_women,
    cast(h.children_under5 as integer) as children_under5
from {{ source('raw', 'households') }} as h
left join {{ ref('sub_county_aliases') }} as a on h.sub_county = a.alias
