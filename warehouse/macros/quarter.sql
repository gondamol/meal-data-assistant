{% macro quarter(col) -%}
  (cast(year({{ col }}) as varchar) || '-Q' || cast(quarter({{ col }}) as varchar))
{%- endmacro %}

{% macro raw(name) -%}
  read_csv('{{ var("raw_dir") }}/{{ name }}.csv', header = true, all_varchar = true)
{%- endmacro %}
