from .models import Notification


def notifications(request):
    """Unread count + latest few notifications for the bell in the top bar."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    qs = Notification.objects.filter(recipient=user)
    recent = list(qs.select_related('actor', 'actor__profile', 'review__movie', 'circle')[:6])
    return {
        'nav_notifications': recent,
        'nav_unread': qs.filter(is_read=False).count(),
    }
