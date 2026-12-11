from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.core.paginator import Paginator
from .forms import SignupForm, ProfileEditForm, SettingsForm

# Create your views here.
def signup_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome to FrameRate, {user.username}!")
            return redirect('home')
    else:
        form = SignupForm()

    return render(request, 'accounts/signup.html', {'form': form})


@login_required
def profile_edit_view(request):
    profile = request.user.profile

    if request.method == 'POST':
        form = ProfileEditForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect('profile', username=request.user.username)
    else:
        form = ProfileEditForm(instance=profile)

    return render(request, 'accounts/profile_edit.html', {'form': form})


def profile_view(request, username):
    from social.models import Follow, friend_ids   # local import: social depends on accounts
    from circles.models import Circle
    from reviews.models import Vote
    from reviews.ranking import (
        ranked_reviews, attach_user_votes, WINDOW_LABELS, WINDOWS, SORTS,
    )
    from movies.models import WatchlistItem

    user = get_object_or_404(User, username=username)
    profile = user.profile
    viewer = request.user
    is_owner = viewer.is_authenticated and viewer == user

    viewer_follows = follows_viewer = False
    if viewer.is_authenticated and not is_owner:
        viewer_follows = Follow.objects.filter(follower=viewer, following=user).exists()
        follows_viewer = Follow.objects.filter(follower=user, following=viewer).exists()
    is_friend = viewer_follows and follows_viewer

    # Privacy: "friends only" hides reviews and circles from everyone but friends
    can_view = is_owner or profile.profile_visibility == 'public' or is_friend

    # Popularity = total likes received on this user's reviews (their own, not the viewer's).
    popularity = Vote.objects.filter(
        review__user=user, vote_type=Vote.LIKE).count()

    top_reviews, reviews, page, sort, window = [], None, None, 'top', 'all'
    if can_view:
        base_qs = user.review_set.select_related('user', 'user__profile', 'movie')
        sort = request.GET.get('sort', 'top')
        if sort not in SORTS:
            sort = 'top'
        window = request.GET.get('t', 'all')
        if window not in WINDOWS:
            window = 'all'

        # Full paginated list, ranked by the chosen sort/window.
        ranked = ranked_reviews(base_qs, sort, window)
        page = Paginator(ranked, 6).get_page(request.GET.get('page'))
        reviews = attach_user_votes(page.object_list, viewer)

        # Top-4 showcase: always all-time top, independent of the list sort.
        top_reviews = attach_user_votes(
            list(ranked_reviews(base_qs, 'top', 'all')[:4]), viewer)

        # Tag watchlist state so the bookmark button reflects reality.
        if viewer.is_authenticated and (reviews or top_reviews):
            all_revs = list(reviews) + list(top_reviews)
            wl_ids = set(WatchlistItem.objects.filter(
                user=viewer, movie__in=[r.movie_id for r in all_revs]
            ).values_list('movie_id', flat=True))
            for r in all_revs:
                r.in_watchlist = r.movie_id in wl_ids

    circles = []
    if can_view and (is_owner or profile.show_circles):
        circles = list(Circle.objects.filter(memberships__user=user).order_by('name'))

    context = {
        'profile_user': user,
        'profile': profile,
        'popularity': popularity,
        'top_reviews': top_reviews,
        'reviews': reviews,
        'page': page,
        'sort': sort,
        'window': window,
        'window_labels': WINDOW_LABELS,
        'show_ratio': True,
        'circles': circles,
        'is_owner': is_owner,
        'can_view': can_view,
        'viewer_follows': viewer_follows,
        'follows_viewer': follows_viewer,
        'is_friend': is_friend,
        'can_follow': (not is_owner) and (profile.allow_follows == 'everyone' or viewer_follows),
        'followers_count': Follow.objects.filter(following=user).count(),
        'following_count': Follow.objects.filter(follower=user).count(),
        'friends_count': len(friend_ids(user)),
    }
    return render(request, 'accounts/profile.html', context)


@login_required
def profile_redirect_view(request):
    return redirect('profile', username=request.user.username)

@login_required
def settings_view(request):
    profile = request.user.profile
    if request.method == 'POST':
        form = SettingsForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Settings saved.")
            return redirect('settings')
    else:
        form = SettingsForm(instance=profile)
    return render(request, 'accounts/settings.html', {'form': form})
