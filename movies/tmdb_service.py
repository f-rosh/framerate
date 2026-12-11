import requests
import time
from django.conf import settings
from django.core.cache import cache
from .models import Movie

TMDB_BASE_URL = 'https://api.themoviedb.org/3'
TMDB_IMAGE_BASE = 'https://image.tmdb.org/t/p/w500'
TMDB_IMAGE_SMALL = 'https://image.tmdb.org/t/p/w92'
TMDB_IMAGE_TRENDING = 'https://image.tmdb.org/t/p/w300'
TMDB_BACKDROP = 'https://image.tmdb.org/t/p/w1280'


def _tmdb_get(url, params, retries=2, timeout=10):
    """Internal helper: calls TMDb with retry logic."""
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            if attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))  # brief backoff
            else:
                raise
    return None


def search_movies(query):
    """Search TMDb for movies matching the query."""
    if not query or len(query.strip()) < 2:
        return []
    try:
        data = _tmdb_get(
            f'{TMDB_BASE_URL}/search/movie',
            params={
                'api_key': settings.TMDB_API_KEY,
                'query': query,
                'include_adult': False,
                'language': 'en-US',
                'page': 1,
            }
        )
        return data.get('results', [])[:10] if data else []
    except (requests.RequestException, TypeError):
        return []


def get_trending_movies(limit=12):
    """Fetch this week's trending movies for the home page."""
    try:
        data = _tmdb_get(
            f'{TMDB_BASE_URL}/trending/movie/week',
            params={'api_key': settings.TMDB_API_KEY, 'language': 'en-US'},
        )
        return data.get('results', [])[:limit] if data else []
    except (requests.RequestException, TypeError):
        return []


def get_trending_banner(limit=5):
    """Trending movies with backdrop, poster, overview, runtime and rating,
    for the home page carousel. Cached 30 min (and a failed lookup is cached
    for 1 min so a TMDb outage doesn't slow every page load)."""
    key = 'home_trending_banner_v1'
    cached = cache.get(key)
    if cached is not None:
        return cached

    items = []
    for m in get_trending_movies(limit=limit + 3):
        if not (m.get('backdrop_path') or m.get('poster_path')):
            continue
        runtime = None
        try:
            detail = _tmdb_get(
                f'{TMDB_BASE_URL}/movie/{m["id"]}',
                params={'api_key': settings.TMDB_API_KEY, 'language': 'en-US'},
                retries=1, timeout=5,
            )
            runtime = (detail or {}).get('runtime') or None
        except (requests.RequestException, TypeError):
            pass
        items.append({
            'id': m['id'],
            'title': m.get('title', ''),
            'overview': m.get('overview', ''),
            'year': (m.get('release_date') or '')[:4],
            'release_date': m.get('release_date') or '',
            'runtime': runtime,
            'rating': round(m.get('vote_average') or 0, 1),
            'poster': TMDB_IMAGE_BASE + m['poster_path'] if m.get('poster_path') else '',
            'backdrop': TMDB_BACKDROP + m['backdrop_path'] if m.get('backdrop_path') else '',
        })
        if len(items) >= limit:
            break

    cache.set(key, items, 60 * 30 if items else 60)
    return items


def get_movie_detail(tmdb_id):
    """Fetch full movie details + credits. Falls back to DB cache if TMDb fails.

    Returns a dict with movie info plus:
      - backdrop_url: landscape backdrop for the hero banner
      - cast: [{id, name, role, profile_url}] — top ~12 actors
      - directors: [{id, name, profile_url}]
      - writers: [{id, name, profile_url}]  (Writer / Screenplay / Story / Novel)
    """
    # Check DB cache first
    try:
        movie = Movie.objects.get(tmdb_id=tmdb_id)
    except Movie.DoesNotExist:
        movie = None

    # Try fetching from TMDb
    tmdb_data = None
    try:
        tmdb_data = _tmdb_get(
            f'{TMDB_BASE_URL}/movie/{tmdb_id}',
            params={'api_key': settings.TMDB_API_KEY, 'language': 'en-US'},
        )
    except (requests.RequestException, TypeError):
        pass  # TMDb failed, try DB fallback

    # If TMDb succeeded, cache/update the movie
    if tmdb_data:
        poster_path = tmdb_data.get('poster_path', '')
        poster_url = TMDB_IMAGE_BASE + poster_path if poster_path else ''
        backdrop_path = tmdb_data.get('backdrop_path', '')
        backdrop_url = TMDB_BACKDROP + backdrop_path if backdrop_path else ''
        title = tmdb_data.get('title', 'Unknown')

        if movie:
            movie.title = title
            movie.poster_url = poster_url
            movie.save()
        else:
            movie = Movie.objects.create(
                tmdb_id=tmdb_id, title=title, poster_url=poster_url,
            )

        # Fetch credits (cast + crew) — separate endpoint, fail soft.
        # Merge by person: someone who both directed and wrote shows up once
        # with "Director · Writer" as their role.
        people = []
        try:
            credits = _tmdb_get(
                f'{TMDB_BASE_URL}/movie/{tmdb_id}/credits',
                params={'api_key': settings.TMDB_API_KEY, 'language': 'en-US'},
                retries=1, timeout=6,
            ) or {}
            PROFILE = 'https://image.tmdb.org/t/p/w185'
            by_id = {}  # person id -> {name, profile_url, roles: set}

            # Directors and writers first so they lead the scroller
            WRITER_JOBS = {'Writer', 'Screenplay', 'Story', 'Novel'}
            for c in (credits.get('crew') or []):
                job = c.get('job', '')
                if job not in {'Director'} | WRITER_JOBS:
                    continue
                pid = c.get('id')
                if pid not in by_id:
                    pp = c.get('profile_path')
                    by_id[pid] = {
                        'id': pid,
                        'name': c.get('name', ''),
                        'profile_url': PROFILE + pp if pp else '',
                        'roles': [],
                        'character': '',
                    }
                # dedupe role labels (e.g. "Screenplay" + "Story" → just "Writer")
                label = 'Director' if job == 'Director' else 'Writer'
                if label not in by_id[pid]['roles']:
                    by_id[pid]['roles'].append(label)

            # Then top-billed cast
            for c in (credits.get('cast') or [])[:12]:
                pid = c.get('id')
                char = (c.get('character') or '').strip()
                if pid not in by_id:
                    pp = c.get('profile_path')
                    by_id[pid] = {
                        'id': pid,
                        'name': c.get('name', ''),
                        'profile_url': PROFILE + pp if pp else '',
                        'roles': [],
                        'character': char,
                    }
                else:
                    # Cast entry for someone already added (e.g. director cameo)
                    if char and not by_id[pid]['character']:
                        by_id[pid]['character'] = char
                if char and 'Cast' not in by_id[pid]['roles']:
                    by_id[pid]['roles'].append('Cast')

            # Order: directors → writers → cast (by cast order), then build display role
            # We tag each person with a sort priority so the scroller shows
            # directors first, then writers, then actors in billing order.
            def _priority(roles):
                if 'Director' in roles: return 0
                if 'Writer' in roles: return 1
                return 2
            people = list(by_id.values())
            people.sort(key=lambda p: (_priority(p['roles']), p['id']))

            # Compose the display role: combined labels, plus character in parens.
            for p in people:
                role_bits = list(p['roles'])
                if p['character'] and 'Cast' in p['roles']:
                    # replace generic "Cast" with the actual character name
                    role_bits = [r if r != 'Cast' else f'as {p["character"]}' for r in role_bits]
                p['role'] = ' · '.join(role_bits)
        except (requests.RequestException, TypeError):
            pass

        return {
            'movie': movie,
            'poster_url': poster_url,
            'backdrop_url': backdrop_url,
            'title': title,
            'plot': tmdb_data.get('overview', ''),
            'release_year': tmdb_data.get('release_date', '')[:4] if tmdb_data.get('release_date') else '',
            'runtime': tmdb_data.get('runtime', 0),
            'genres': [g['name'] for g in tmdb_data.get('genres', [])],
            'tmdb_rating': tmdb_data.get('vote_average', 0),
            'people': people,
        }

    # TMDb failed - fall back to DB cache if we have it
    if movie:
        return {
            'movie': movie,
            'poster_url': movie.poster_url,
            'backdrop_url': '',
            'title': movie.title,
            'plot': '',
            'release_year': '',
            'runtime': 0,
            'genres': [],
            'tmdb_rating': 0,
            'people': [],
        }

    # Neither TMDb nor DB has it
    return None
