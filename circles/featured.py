"""Featured movies for a circle, built from TMDb according to its topic.

  director  -> their films; films starring their regular actors; more like these
  actor     -> films they star in; more like these
  genre     -> popular films of the genre; critically acclaimed ones
  franchise -> the collection's films; related films (keyword); more like these
  theme     -> films tagged with the theme on TMDb (e.g. "Greek mythology"); title matches; more like these

Returns a list of groups: [{'label': str, 'movies': [{id,title,year,poster}]}].
Results are cached for 24h (a failed lookup for 5 min).
"""
import hashlib

import requests
from django.conf import settings
from django.core.cache import cache

from movies.tmdb_service import _tmdb_get, TMDB_BASE_URL

POSTER = 'https://image.tmdb.org/t/p/w185'
CACHE_TTL = 60 * 60 * 24
FAIL_TTL = 60 * 5
PER_GROUP = 14

GENRES = {
    'action': 28, 'adventure': 12, 'animation': 16, 'comedy': 35, 'crime': 80,
    'documentary': 99, 'drama': 18, 'family': 10751, 'fantasy': 14,
    'history': 36, 'horror': 27, 'music': 10402, 'mystery': 9648,
    'romance': 10749, 'science fiction': 878, 'sci-fi': 878, 'scifi': 878,
    'sci fi': 878, 'thriller': 53, 'war': 10752, 'western': 37,
}


# Names shown to people creating a genre circle (value is matched against GENRES below)
GENRE_NAMES = ['Action', 'Adventure', 'Animation', 'Comedy', 'Crime', 'Documentary', 'Drama',
               'Family', 'Fantasy', 'History', 'Horror', 'Music', 'Mystery', 'Romance',
               'Science Fiction', 'Thriller', 'War', 'Western']


def _get(path, **params):
    """TMDb GET; returns parsed JSON or None. Never raises."""
    params.update({'api_key': settings.TMDB_API_KEY, 'language': 'en-US'})
    try:
        return _tmdb_get(f'{TMDB_BASE_URL}{path}', params=params, retries=1, timeout=6)
    except (requests.RequestException, TypeError, ValueError):
        return None


def _card(m):
    if not m.get('id') or not m.get('poster_path'):
        return None
    return {
        'id': m['id'],
        'title': m.get('title') or m.get('name') or '',
        'year': (m.get('release_date') or '')[:4],
        'poster': POSTER + m['poster_path'],
    }


def _group(label, raw_movies, seen, limit=PER_GROUP):
    """Build a group from raw TMDb movies, skipping ones already shown."""
    movies = []
    for m in raw_movies or []:
        c = _card(m)
        if c and c['id'] not in seen:
            seen.add(c['id'])
            movies.append(c)
        if len(movies) >= limit:
            break
    return {'label': label, 'movies': movies} if movies else None


def _find_person(name):
    data = _get('/search/person', query=name)
    results = (data or {}).get('results') or []
    return results[0] if results else None


def _recommendations(movie_ids):
    out = []
    for mid in movie_ids:
        data = _get(f'/movie/{mid}/recommendations')
        out.extend((data or {}).get('results') or [])
    return out


def _director(name, seen):
    person = _find_person(name)
    if not person:
        return []
    pid, pname = person['id'], person.get('name', name)
    credits = _get(f'/person/{pid}/movie_credits') or {}
    directed = sorted(
        (c for c in credits.get('crew', []) if c.get('job') == 'Director'),
        key=lambda c: c.get('vote_count', 0), reverse=True)
    groups = [_group(f'Directed by {pname}', directed, seen)]

    # Actors who keep appearing in his top films
    top = directed[:3]
    counts, names = {}, {}
    for film in top:
        cast = (_get(f'/movie/{film["id"]}/credits') or {}).get('cast', [])
        for a in cast[:10]:
            if a.get('id') == pid:
                continue
            counts[a['id']] = counts.get(a['id'], 0) + 1
            names.setdefault(a['id'], a.get('name', ''))
    regulars = [i for i, n in sorted(counts.items(), key=lambda kv: -kv[1]) if n >= 2][:3]
    if regulars:
        data = _get('/discover/movie', with_cast='|'.join(map(str, regulars)),
                    sort_by='popularity.desc', **{'vote_count.gte': 300})
        who = ', '.join(names[i] for i in regulars)
        groups.append(_group(f'Starring {who}', (data or {}).get('results'), seen))

    groups.append(_group('More like these', _recommendations([f['id'] for f in top[:2]]), seen))
    return groups


def _actor(name, seen):
    person = _find_person(name)
    if not person:
        return []
    pid, pname = person['id'], person.get('name', name)
    credits = _get(f'/person/{pid}/movie_credits') or {}
    cast = sorted(credits.get('cast', []), key=lambda c: c.get('vote_count', 0), reverse=True)
    groups = [_group(f'Starring {pname}', cast, seen)]
    groups.append(_group('More like these', _recommendations([c['id'] for c in cast[:2]]), seen))
    return groups


def _genre_id(value):
    v = value.lower()
    best = None
    for key, gid in GENRES.items():
        if key in v and (best is None or len(key) > len(best[0])):
            best = (key, gid)
    return best[1] if best else None


def _genre(value, seen):
    gid = _genre_id(value)
    if not gid:
        return None
    pop = _get('/discover/movie', with_genres=gid, sort_by='popularity.desc',
               **{'vote_count.gte': 500})
    top = _get('/discover/movie', with_genres=gid, sort_by='vote_average.desc',
               **{'vote_count.gte': 2000})
    return [
        _group(f'Popular: {value}', (pop or {}).get('results'), seen),
        _group('Critically acclaimed', (top or {}).get('results'), seen),
    ]


def _franchise(name, seen):
    groups = []
    seed_ids = []
    coll = ((_get('/search/collection', query=name) or {}).get('results') or [None])[0]
    if coll:
        parts = (_get(f'/collection/{coll["id"]}') or {}).get('parts') or []
        parts = sorted(parts, key=lambda p: p.get('release_date') or '9999')
        groups.append(_group(coll.get('name') or f'The {name} movies', parts, seen))
        seed_ids = [p['id'] for p in parts[:2]]
    else:
        found = (_get('/search/movie', query=name) or {}).get('results') or []
        groups.append(_group(f'Movies matching “{name}”', found, seen, limit=10))
        seed_ids = [m['id'] for m in found[:2]]

    keywords = (_get('/search/keyword', query=name) or {}).get('results') or []
    if keywords:
        ids = '|'.join(str(k['id']) for k in keywords[:2])
        data = _get('/discover/movie', with_keywords=ids, sort_by='popularity.desc')
        groups.append(_group(f'Related to {name}', (data or {}).get('results'), seen))

    groups.append(_group('More like these', _recommendations(seed_ids), seen))
    return groups


def _theme(value, seen):
    groups = []
    keywords = (_get('/search/keyword', query=value) or {}).get('results') or []
    if keywords:
        ids = '|'.join(str(k['id']) for k in keywords[:3])
        data = _get('/discover/movie', with_keywords=ids, sort_by='popularity.desc')
        groups.append(_group(f'About {value}', (data or {}).get('results'), seen))
        top = _get('/discover/movie', with_keywords=ids, sort_by='vote_average.desc',
                   **{'vote_count.gte': 300})
        groups.append(_group('Best rated', (top or {}).get('results'), seen))
    found = (_get('/search/movie', query=value) or {}).get('results') or []
    groups.append(_group(f'Movies matching “{value}”', found, seen, limit=10))
    seed = [m['id'] for g in groups if g for m in g['movies'][:1]]
    groups.append(_group('More like these', _recommendations(seed[:2]), seen))
    return groups


def build_featured(topic_type, topic_value):
    value = (topic_value or '').strip()
    if not value:
        return []
    seen = set()
    if topic_type == 'director':
        groups = _director(value, seen)
    elif topic_type == 'actor':
        groups = _actor(value, seen)
    elif topic_type == 'theme':
        groups = _theme(value, seen)
    elif topic_type == 'genre':
        groups = _genre(value, seen) or _franchise(value, seen)
    else:
        groups = _franchise(value, seen)
    return [g for g in groups if g]


def featured_for(circle):
    topic = f'{circle.topic_type}:{circle.topic_value.strip().lower()}'
    key = f'circle_featured_v1_{circle.pk}_{hashlib.md5(topic.encode()).hexdigest()}'
    cached = cache.get(key)
    if cached is not None:
        return cached
    groups = build_featured(circle.topic_type, circle.topic_value)
    cache.set(key, groups, CACHE_TTL if groups else FAIL_TTL)
    return groups
