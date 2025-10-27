# abastecimiento/templatetags/dict_extras.py
from django import template
register = template.Library()

@register.filter
def get_item(d, key):
    try:
        return d.get(key, "")
    except AttributeError:
        return ""

@register.simple_tag
def dict_keys(d):
    try:
        return list(d.keys())
    except AttributeError:
        return []
