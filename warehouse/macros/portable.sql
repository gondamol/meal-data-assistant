{#- SQL that differs between DuckDB (local, CI) and BigQuery. Models use these macros, so the
    same project builds on both targets and gives the same numbers. -#}

{% macro quarter(col) -%}
  {{ dbt.concat([
      "cast(extract(year from " ~ col ~ ") as " ~ dbt.type_string() ~ ")",
      "'-Q'",
      "cast(extract(quarter from " ~ col ~ ") as " ~ dbt.type_string() ~ ")"
  ]) }}
{%- endmacro %}


{% macro add_days(col, n) -%}
  {{ return(adapter.dispatch('add_days', 'meal')(col, n)) }}
{%- endmacro %}

{% macro default__add_days(col, n) -%}
  cast({{ col }} + to_days({{ n }}) as date)
{%- endmacro %}

{% macro bigquery__add_days(col, n) -%}
  date_add({{ col }}, interval {{ n }} day)
{%- endmacro %}


{#- count(*) filter (where ...) is DuckDB/Postgres only. -#}
{% macro count_where(condition) -%}
  sum(case when {{ condition }} then 1 else 0 end)
{%- endmacro %}


{#- One row per quarter from first_period to last_period, with its last day. -#}
{% macro quarter_calendar() -%}
  {%- set ends = {1: '03-31', 2: '06-30', 3: '09-30', 4: '12-31'} -%}
  {%- set first = var('first_period') -%}
  {%- set last = var('last_period') -%}
  {%- set rows = [] -%}
  {%- for y in range(first[:4] | int, last[:4] | int + 1) -%}
    {%- for q in range(1, 5) -%}
      {%- set p = y ~ '-Q' ~ q -%}
      {%- if p >= first and p <= last -%}
        {%- do rows.append("select '" ~ p ~ "' as period, date '" ~ y ~ "-" ~ ends[q] ~ "' as period_end") -%}
      {%- endif -%}
    {%- endfor -%}
  {%- endfor -%}
  {{ rows | join('\n    union all ') }}
{%- endmacro %}
