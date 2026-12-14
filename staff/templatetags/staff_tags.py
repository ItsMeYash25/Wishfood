from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def inr(value):
    """Whole rupees with Indian digit grouping: 1234567 -> 12,34,567."""
    if value in (None, ''):
        return '0'
    number = int(Decimal(value).quantize(Decimal('1')))
    sign, digits = ('-' if number < 0 else ''), str(abs(number))
    if len(digits) <= 3:
        return sign + digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ','.join(groups + [tail])


@register.simple_tag(takes_context=True)
def query_with(context, **changes):
    """The current query string with some parameters replaced, for pagination and filter links."""
    params = context['request'].GET.copy()
    for key, value in changes.items():
        if value in (None, ''):
            params.pop(key, None)
        else:
            params[key] = value
    return '?' + params.urlencode() if params else '?'
