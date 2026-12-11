"""Ranking helpers shared by every page that lists reviews.

Reddit-style: sort by Top (net likes, optionally inside a time window),
New, or Controversial (lots of votes on *both* sides).
"""
from datetime import timedelta

from django.db.models import Count, F, Q
from django.db.models.functions import Least
from django.utils import timezone

from .models import Vote

# window key -> number of days (None = all time)
WINDOWS = {'week': 7, 'month': 30, 'year': 365, 'all': None}
WINDOW_LABELS = [('week', 'This week'), ('month', 'This month'),
                 ('year', 'This year'), ('all', 'All time')]
SORTS = ['top', 'new', 'controversial']


def annotate_votes(qs, window='all'):
    """Add likes_n / dislikes_n (all time, for display) and
    w_score / w_controversy (inside `window`, for ranking)."""
    like = Q(votes__vote_type=Vote.LIKE)
    dislike = Q(votes__vote_type=Vote.DISLIKE)
    days = WINDOWS.get(window)
    if days:
        since = timezone.now() - timedelta(days=days)
        w_like = like & Q(votes__created_at__gte=since)
        w_dislike = dislike & Q(votes__created_at__gte=since)
    else:
        w_like, w_dislike = like, dislike
    return qs.annotate(
        likes_n=Count('votes', filter=like),
        dislikes_n=Count('votes', filter=dislike),
        w_likes=Count('votes', filter=w_like),
        w_dislikes=Count('votes', filter=w_dislike),
    ).annotate(
        w_score=F('w_likes') - F('w_dislikes'),
        w_controversy=Least(F('w_likes'), F('w_dislikes')),
    )


def order_reviews(qs, sort='top'):
    if sort == 'new':
        return qs.order_by('-created_at')
    if sort == 'controversial':
        return qs.order_by('-w_controversy', '-w_likes', '-created_at')
    return qs.order_by('-w_score', '-w_likes', '-created_at')


def ranked_reviews(qs, sort='top', window='all'):
    sort = sort if sort in SORTS else 'top'
    window = window if window in WINDOWS else 'all'
    return order_reviews(annotate_votes(qs, window), sort).prefetch_related('circles')


def attach_user_votes(reviews, user):
    """Set review.my_vote ('like' / 'dislike' / None) and
    review.in_watchlist (bool) on each review, for the logged-in user."""
    from movies.models import WatchlistItem
    reviews = list(reviews)
    mine, saved = {}, set()
    if user.is_authenticated and reviews:
        mine = dict(
            Vote.objects.filter(user=user, review__in=reviews)
            .values_list('review_id', 'vote_type')
        )
        saved = set(
            WatchlistItem.objects.filter(
                user=user, movie_id__in={r.movie_id for r in reviews})
            .values_list('movie_id', flat=True)
        )
    for r in reviews:
        r.my_vote = mine.get(r.id)
        r.in_watchlist = r.movie_id in saved
    return reviews
