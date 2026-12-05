select indicator_id, period, level, place, count(*)
from {{ ref('indicator_values') }} group by indicator_id, period, level, place having count(*) > 1
