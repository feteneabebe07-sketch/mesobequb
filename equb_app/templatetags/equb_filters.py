from django import template

register = template.Library()

@register.filter
def filter_status(queryset, status):
    """Filter queryset by status"""
    return queryset.filter(status=status)

@register.filter
def sum_amount(queryset):
    """Sum the amount field of a queryset"""
    return sum(payment.amount for payment in queryset)

@register.filter
def percentage(value, total):
    """Calculate percentage"""
    # Defensive: convert inputs to numbers (support str, int, Decimal, None)
    try:
        if value is None:
            return 0
        if total in (None, ""):
            return 0
        # convert to float where possible
        v = float(value)
        t = float(total)
    except (TypeError, ValueError):
        # If conversion fails, return 0 to avoid template crash
        return 0

    # avoid division by zero
    if t == 0:
        return 0

    try:
        pct = (v / t) * 100
    except Exception:
        return 0

    # return a rounded value (2 decimal places) to keep templates tidy
    return round(pct, 2)
@register.filter
def subtract(value, arg):
    """Subtract arg from value."""
    try:
        return int(value) - int(arg)
    except (TypeError, ValueError):
        return ''

@register.filter
def mul(value, arg):
    """Multiply two numbers (supports Decimal and int)."""
    try:
        return value * arg
    except Exception:
        return ''
