from django import template

register = template.Library()

MAX_BUBBLES = 3


@register.inclusion_tag('circles/_circle_stack.html', takes_context=True)
def circle_stack(context, review):
    """Layered circle icons for a review: up to 3 bubbles; if there are more circles,
    the last bubble becomes "N+" (N = circles not shown). Inside a circle's own feed
    that circle is left out, since you're already there."""
    circles = list(review.circles.all())
    if context.get('in_circle') and context.get('circle'):
        circles = [c for c in circles if c.pk != context['circle'].pk]
    if len(circles) > MAX_BUBBLES:
        shown, hidden = circles[:MAX_BUBBLES - 1], circles[MAX_BUBBLES - 1:]
    else:
        shown, hidden = circles, []
    return {
        'review': review,
        'shown': shown,
        'hidden': hidden,
        'hidden_names': ', '.join(c.name for c in hidden),
    }
