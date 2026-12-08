from django.core.cache import cache
from reviews.models import Vote


def popularity(request):
    """Expose the logged-in user's popularity (total likes received on their
    reviews) to every template, for the top bar.

    Cached for 60s per user so the navbar COUNT query doesn't run on every
    single page render (including JSON AJAX endpoints that don't even use
    the value)."""
    user = getattr(request, 'user', None)
    if user is None or not user.is_authenticated:
        return {}
    key = f'nav_popularity_{user.id}'
    likes = cache.get(key)
    if likes is None:
        likes = Vote.objects.filter(
            review__user=user, vote_type=Vote.LIKE
        ).count()
        cache.set(key, likes, 60)
    return {'nav_popularity': likes}


DEFAULT_UI = {'theme': 'dark', 'density': 'comfortable',
              'text_size': 'medium', 'reduce_motion': False}


def ui_prefs(request):
    """Theme / spacing / text size / motion for the <html> element."""
    user = getattr(request, 'user', None)
    ui = dict(DEFAULT_UI)
    if user is not None and user.is_authenticated:
        profile = getattr(user, 'profile', None)
        if profile is not None:
            ui = {'theme': profile.theme, 'density': profile.density,
                  'text_size': profile.text_size, 'reduce_motion': profile.reduce_motion}
    return {'ui': ui}

