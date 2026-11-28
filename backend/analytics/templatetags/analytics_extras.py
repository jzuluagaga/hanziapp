from django import template

from analytics.charts import pct_text

register = template.Library()


@register.filter
def pct_es(value):
    """Porcentaje con coma decimal, como el resto del panel y de la documentación; «—» si no hay dato."""
    return "—" if value is None else pct_text(value)
