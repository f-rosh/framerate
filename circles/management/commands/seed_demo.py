"""Add demo users, circles, members, reviews, likes and chat messages.

    python manage.py seed_demo                 # everything in circles/seed_data.txt
    python manage.py seed_demo --no-reviews    # skip reviews (no TMDb lookups)
    python manage.py seed_demo --password abc  # password for the demo users (default demo12345)

The data lives in circles/seed_data.txt (plain text, edit it freely).
Safe to run more than once: anything that already exists is left alone.
"""
import random
from pathlib import Path

import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from circles.models import Circle, CircleMembership, CircleMessage
from movies.models import Movie
from movies.tmdb_service import TMDB_BASE_URL, TMDB_IMAGE_BASE, _tmdb_get
from reviews.models import Review, Vote

DEFAULT_FILE = Path(__file__).resolve().parents[2] / 'seed_data.txt'
TOPIC_TYPES = {t for t, _ in Circle.TOPIC_TYPES}
FIELDS = {'users': 3, 'circles': 5, 'members': 2, 'reviews': 6, 'chat': 3}   # fields per line


def parse(path):
    """seed_data.txt -> {section: [[field, field, ...], ...]}"""
    sections, current = {}, None
    for n, raw in enumerate(Path(path).read_text(encoding='utf-8').splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1].strip().lower()
            sections.setdefault(current, [])
        elif current is None:
            raise CommandError(f'Line {n}: data before any [section] header')
        else:
            # split on "|" (spaces around it don't matter); the last field may itself contain "|"
            limit = FIELDS.get(current, 0) - 1
            parts = line.split('|', limit) if limit > 0 else line.split('|')
            sections[current].append([f.strip() for f in parts])
    return sections


def find_movie(title, year):
    """Look a movie up on TMDb (by title + year) and return a saved Movie, or None."""
    existing = Movie.objects.filter(title__iexact=title).first()
    if existing:
        return existing
    try:
        data = _tmdb_get(f'{TMDB_BASE_URL}/search/movie', params={
            'api_key': settings.TMDB_API_KEY, 'query': title, 'year': year,
            'include_adult': False, 'language': 'en-US'}) or {}
    except (requests.RequestException, TypeError):
        return None
    results = data.get('results') or []
    if not results:   # year can be off by one on TMDb; retry without it
        try:
            data = _tmdb_get(f'{TMDB_BASE_URL}/search/movie', params={
                'api_key': settings.TMDB_API_KEY, 'query': title,
                'include_adult': False, 'language': 'en-US'}) or {}
        except (requests.RequestException, TypeError):
            return None
        results = data.get('results') or []
    if not results:
        return None
    m = results[0]
    movie, _ = Movie.objects.get_or_create(tmdb_id=m['id'], defaults={
        'title': m.get('title') or title,
        'poster_url': TMDB_IMAGE_BASE + m['poster_path'] if m.get('poster_path') else ''})
    return movie


class Command(BaseCommand):
    help = 'Add demo users, circles, members, reviews, likes and chat messages.'

    def add_arguments(self, parser):
        parser.add_argument('--file', default=str(DEFAULT_FILE), help='data file (default: circles/seed_data.txt)')
        parser.add_argument('--password', default='demo12345', help='password for new demo users')
        parser.add_argument('--no-reviews', action='store_true', help='skip reviews/likes (no TMDb lookups)')

    @transaction.atomic
    def handle(self, *args, **opts):
        data = parse(opts['file'])
        rng = random.Random(42)    # same likes every run

        # ---- users ----
        users = {}
        for row in data.get('users', []):
            username, genres, bio = (row + ['', ''])[:3]
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(opts['password'])
                user.save()
            prof = user.profile
            if created or not prof.bio:
                prof.bio, prof.favorite_genres = bio, genres
                prof.save()
            users[username] = user
            self.stdout.write(f"  user    {username}{'' if created else ' (exists)'}")

        def get_user(name):
            if name not in users:
                u = User.objects.filter(username=name).first()
                if not u:
                    raise CommandError(f'Unknown user "{name}" in data file')
                users[name] = u
            return users[name]

        # ---- circles ----
        circles = {}
        for row in data.get('circles', []):
            name, ttype, tvalue, founder, desc = (row + [''] * 5)[:5]
            if ttype not in TOPIC_TYPES:
                raise CommandError(f'Circle "{name}": topic type must be one of {sorted(TOPIC_TYPES)}')
            circle = Circle.objects.filter(name__iexact=name).first()
            created = circle is None
            if created:
                circle = Circle.objects.create(name=name, slug=self._slug(name), topic_type=ttype,
                                               topic_value=tvalue, description=desc)
            CircleMembership.objects.get_or_create(
                circle=circle, user=get_user(founder), defaults={'role': CircleMembership.FOUNDER})
            circles[name] = circle
            self.stdout.write(f"  circle  {name}{'' if created else ' (exists)'}")

        for row in data.get('members', []):
            cname, names = row[0], row[1]
            for uname in [n.strip() for n in names.split(',') if n.strip()]:
                CircleMembership.objects.get_or_create(circle=circles[cname], user=get_user(uname))

        # ---- chat ----
        for cname, uname, body in data.get('chat', []):
            CircleMessage.objects.get_or_create(circle=circles[cname], user=get_user(uname), body=body)

        # ---- reviews + likes ----
        if opts['no_reviews']:
            self.stdout.write('  reviews skipped (--no-reviews)')
        else:
            made = skipped = 0
            for row in data.get('reviews', []):
                uname, title, year, rating, cname, text = (row + [''] * 6)[:6]
                movie = find_movie(title, year)
                if not movie:
                    skipped += 1
                    self.stdout.write(self.style.WARNING(f'  review  skipped "{title}" (not found on TMDb / offline)'))
                    continue
                # "circle" can be "-", one circle, or several separated by commas
                tagged = [circles[n.strip()] for n in cname.split(',') if n.strip() in circles]
                review, created = Review.objects.get_or_create(
                    user=get_user(uname), movie=movie,
                    defaults={'rating': int(rating), 'body': text})
                made += created
                if created and tagged:
                    review.circles.set(tagged)
                    # members of the tagged circles react to it: mostly likes, the odd dislike
                    seen_members = set()
                    for m in CircleMembership.objects.filter(circle__in=tagged).exclude(user=review.user):
                        if m.user_id in seen_members:
                            continue
                        seen_members.add(m.user_id)
                        roll = rng.random()
                        if roll < 0.7:
                            Vote.objects.get_or_create(user=m.user, review=review, defaults={'vote_type': Vote.LIKE})
                        elif roll < 0.85:
                            Vote.objects.get_or_create(user=m.user, review=review, defaults={'vote_type': Vote.DISLIKE})
            self.stdout.write(f'  reviews added: {made}, skipped: {skipped}')

        self.stdout.write(self.style.SUCCESS(
            f"Done. Demo users log in with password '{opts['password']}'."))

    @staticmethod
    def _slug(name):
        base, slug, n = slugify(name) or 'circle', None, 1
        slug = base
        while Circle.objects.filter(slug=slug).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug
