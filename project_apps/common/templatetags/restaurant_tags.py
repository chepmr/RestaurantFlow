from django import template
from django.template.defaultfilters import floatformat

register = template.Library()

MAX_RATING = 5

# Order and reservation status values do not overlap, so one map serves both.
# Finished statuses (served, completed) use the default grey badge.
STATUS_BADGE_CLASSES = {
    'pending': 'bg-warning text-dark',
    'preparing': 'bg-info text-dark',
    'ready': 'bg-success',
    'confirmed': 'bg-success',
    'cancelled': 'bg-danger',
}


@register.inclusion_tag('partials/status_badge.html')
def status_badge(obj):
    """Coloured badge for the status of an order or a reservation."""
    return {
        'label': obj.get_status_display(),
        'css_class': STATUS_BADGE_CLASSES.get(obj.status, 'bg-secondary'),
    }


@register.filter
def euro(amount):
    """Formats an amount as a price: 7.5 -> '7.50 €'."""
    return f'{floatformat(amount, 2)} €'


@register.filter
def stars(rating):
    """Shows a 1-5 rating as filled and empty stars: 4 -> '★★★★☆'."""
    return '★' * rating + '☆' * (MAX_RATING - rating)
