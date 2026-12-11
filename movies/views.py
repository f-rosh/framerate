from django.shortcuts import render
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from datetime import timedelta

from django.db.models import Avg, Count, Q
from django.utils import timezone
from .models import Movie, WatchlistItem
from .tmdb_service import (
    search_movies,
    get_movie_detail,
    get_trending_banner,
    TMDB_IMAGE_SMALL,
)
from circles.models import Circle, CircleMembership
from reviews.models import Review
from reviews.ranking import ranked_reviews, attach_user_votes


def _fallback_banner(limit=5):
    """When TMDb is unreachable: feature the most-reviewed movies we already
    have cached locally (poster only)."""
    movies = (
        Movie.objects.exclude(poster_url='')
        .annotate(n=Count('review'), avg=Avg('review__rating'))
        .order_by('-n', '-avg')[:limit]
    )
    return [{
        'id': m.tmdb_id, 'title': m.title, 'overview': '', 'year': '',
        'release_date': '', 'runtime': None,
        'rating': round(m.avg, 1) if m.avg else 0,
        'poster': m.poster_url, 'backdrop': '',
    } for m in movies]


def home_view(request):
    """Landing page: banner carousel, latest reviews, recommended movies,
    popular circle posts, and a feed from circles + active chatrooms."""
    now = timezone.now()
    week_ago = now - timedelta(days=7)
    review_qs = Review.objects.select_related(
        'user', 'user__profile', 'movie')

    # 1. Trending banner carousel
    banner = get_trending_banner(limit=5) or _fallback_banner()

    # 2. Latest reviews (2 x 6)
    latest = attach_user_votes(
        ranked_reviews(review_qs, 'new', 'all')[:12], request.user)

    # 3. Recommended movies: best community rating this week (fallback: ever)
    def rated(since=None):
        f = Q(review__created_at__gte=since) if since else Q()
        return (
            Movie.objects.exclude(poster_url='')
            .annotate(avg=Avg('review__rating', filter=f),
                      n=Count('review', filter=f))
            .filter(n__gt=0).order_by('-avg', '-n')[:6]
        )
    recommended = list(rated(week_ago))
    recommended_label = 'Recommended this week'
    if len(recommended) < 4:
        recommended = list(rated())
        recommended_label = 'Top rated by the community'

    # 4. Popular circles carousel: biggest circles, each with its most
    #    popular recent review (this month's votes first, ties -> newest)
    circle_slides = list(
        Circle.objects.annotate(
            members_n=Count('memberships', distinct=True),
            reviews_n=Count('review', distinct=True))
        .order_by('-members_n', '-created_at')[:5]
    )
    for c in circle_slides:
        top = ranked_reviews(
            review_qs.filter(circles=c), 'top', 'month').first()
        c.top_review = top

    # 5a. From your circles (or circles to join, if you're not in any)
    my_circle_ids = set()
    if request.user.is_authenticated:
        my_circle_ids = set(CircleMembership.objects.filter(user=request.user)
                            .values_list('circle_id', flat=True))
    my_feed = []
    suggested = []
    if my_circle_ids:
        my_feed = attach_user_votes(
            ranked_reviews(review_qs.filter(pk__in=Review.circles.through.objects.filter(circle_id__in=my_circle_ids).values('review_id')), 'new', 'all')[:4],
            request.user)
    else:
        suggested = list(
            Circle.objects.exclude(id__in=my_circle_ids)
            .annotate(members_n=Count('memberships', distinct=True),
                      reviews_n=Count('review', distinct=True))
            .order_by('-members_n', '-created_at')[:4]
        )

    # 5b. Active chatrooms (most messages this week)
    chat_circles = list(
        Circle.objects.annotate(
            msgs=Count('messages', filter=Q(messages__created_at__gte=week_ago), distinct=True),
            members_n=Count('memberships', distinct=True))
        .filter(msgs__gt=0).order_by('-msgs', '-members_n')[:5]
    )
    for c in chat_circles:
        c.last_message = c.messages.select_related('user').order_by('-id').first()

    return render(request, 'movies/home.html', {
        'banner': banner,
        'latest': latest,
        'recommended': recommended,
        'recommended_label': recommended_label,
        'circle_slides': circle_slides,
        'my_feed': my_feed,
        'my_circle_ids': my_circle_ids,
        'suggested': suggested,
        'chat_circles': chat_circles,
    })


def search_results_view(request):
    """Full search results page."""
    query = request.GET.get('q', '').strip()
    results = []
    if query:
        results = search_movies(query)
    return render(request, 'movies/search_results.html', {
        'query': query,
        'results': results,
    })


def movie_detail_view(request, tmdb_id):
    """Movie detail page with TMDb data + community reviews.

    Reviews are shown behind tabs (Popular / Latest / Controversial), same
    pattern as the main review list page. Default tab is Popular.
    """
    movie_data = get_movie_detail(tmdb_id)
    if not movie_data:
        return render(request, 'movies/movie_not_found.html', status=404)

    movie = movie_data['movie']
    base_qs = Review.objects.select_related(
        'user', 'user__profile', 'movie'
    ).filter(movie=movie)

    agg = base_qs.aggregate(avg=Avg('rating'), count=Count('pk'))
    community_avg = round(agg['avg'], 1) if agg['avg'] is not None else None
    community_count = agg['count']

    # Tabs: (key, label, sort) — capped at 5 per tab so the page stays readable.
    REVIEW_TABS = [
        ('popular', 'Popular', 'Top Reviews of all-time'),
        ('latest', 'Latest', 'Recently Made Reviews'),
        ('controversial', 'Controversial', 'Reviews with Contrasting Values'),
    ]
    tab = request.GET.get('tab', 'popular')
    if tab not in [t[0] for t in REVIEW_TABS]:
        tab = 'popular'

    if tab == 'latest':
        reviews = attach_user_votes(
            ranked_reviews(base_qs, 'new', 'all')[:5], request.user)
    elif tab == 'controversial':
        reviews = attach_user_votes(
            ranked_reviews(base_qs, 'controversial', 'all').filter(
                w_controversy__gt=0)[:5], request.user)
    else:  # popular
        reviews = attach_user_votes(
            ranked_reviews(base_qs, 'top', 'all')[:5], request.user)

    in_watchlist = (
        request.user.is_authenticated
        and WatchlistItem.objects.filter(user=request.user, movie=movie).exists()
    )

    return render(request, 'movies/movie_detail.html', {
        'in_watchlist': in_watchlist,
        'movie_data': movie_data,
        'movie': movie,
        'reviews': reviews,
        'review_tabs': REVIEW_TABS,
        'tab': tab,
        'tab_help': next(t[2] for t in REVIEW_TABS if t[0] == tab),
        'community_avg': community_avg,
        'community_count': community_count,
    })


def ajax_search_view(request):
    """AJAX endpoint for live search dropdown."""
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'results': []})

    results = search_movies(query)
    return JsonResponse({
        'results': [
            {
                'id': m['id'],
                'title': m['title'],
                'year': m.get('release_date', '')[:4] if m.get('release_date') else '',
                'poster': TMDB_IMAGE_SMALL + m['poster_path'] if m.get('poster_path') else '',
            }
            for m in results
        ]
    })


@login_required
def watchlist_view(request):
    items = (WatchlistItem.objects.filter(user=request.user)
             .select_related('movie').order_by('-added_at'))
    return render(request, 'movies/watchlist.html', {'items': items})


@require_POST
def watchlist_toggle_view(request, tmdb_id):
    """Add/remove a movie from the logged-in user's watchlist (JSON)."""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Log in to use your watchlist.'}, status=401)
    movie = Movie.objects.filter(tmdb_id=tmdb_id).first()
    if movie is None:
        data = get_movie_detail(tmdb_id)       # fetches + caches the movie row
        if not data:
            return JsonResponse({'error': 'Movie not found.'}, status=404)
        movie = data['movie']
    item = WatchlistItem.objects.filter(user=request.user, movie=movie).first()
    if item:
        item.delete()
        on = False
    else:
        WatchlistItem.objects.create(user=request.user, movie=movie)
        on = True
    return JsonResponse({
        'on': on,
        'count': WatchlistItem.objects.filter(user=request.user).count(),
    })
