select indicator_id, period, level, place, count(*)
from {{ ref('indicator_values') }} group by all having count(*) > 1
