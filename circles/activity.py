from django.utils import timezone

from reviews.ranking import ranked_reviews


def _is_fresh(when):
    return (timezone.now() - when).total_seconds() < 60


def circle_activity(circle):
    """Most recent thing worth showing for a circle: the latest chat message
    or its most popular review, whichever happened last."""
    msg = circle.messages.select_related('user').order_by('-id').first()
    rev = ranked_reviews(
        circle.review_set.select_related('user', 'movie'), 'top', 'all'
    ).first()
    if msg and (not rev or msg.created_at >= rev.created_at):
        return {'kind': 'message', 'user': msg.user.username,
                'text': msg.body, 'when': msg.created_at,
                'fresh': _is_fresh(msg.created_at)}
    if rev:
        return {'kind': 'review', 'user': rev.user.username,
                'text': f"reviewed {rev.movie.title}", 'rating': rev.rating,
                'when': rev.created_at, 'fresh': _is_fresh(rev.created_at)}
    return None
