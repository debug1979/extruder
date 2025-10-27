from django import template
register = template.Library()

@register.filter
def add_class(field, css):
    attrs = field.field.widget.attrs.copy()
    # conserva clases previas
    attrs["class"] = (attrs.get("class", "") + " " + css).strip()
    return field.as_widget(attrs=attrs)
