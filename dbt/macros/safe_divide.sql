{% macro safe_divide(numerator, denominator, precision=2) %}
    round(
        ({{ numerator }})::float / nullif(({{ denominator }})::float, 0),
        {{ precision }}
    )
{% endmacro %}
