{% docs __overview__ %}
# MEAL data assistant: indicator warehouse

The dbt project behind the [MEAL data assistant](https://github.com/gondamol/meal-data-assistant).
It turns raw exports from a community maternal and child health programme (**synthetic data**,
with known problems planted on purpose) into six tested indicators by quarter, sub-county,
county and programme, plus a log of every data problem it fixed.

**Layers**

- `raw` sources: the exports, every column as text.
- `staging`: typed data. Misspelled sub-counties are mapped through a seed, and each bad
  visit gets one `exclusion_reason`.
- `marts`: facts, dimensions, `dq_issues` and `indicator_values`, which reports and the AI
  assistant read.

**Runs on DuckDB and BigQuery.** Dialect differences sit in `macros/portable.sql`. A script
compares the outputs of the two warehouses row by row.

Open the lineage graph (bottom right) to follow a number from the raw export to the indicator.
{% enddocs %}
