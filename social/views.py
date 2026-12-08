from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from circles.models import CircleMembership
from reviews.models import Vote

from .models import Follow, Notification, friend_ids


# ---------------- Follow / friends ----------------

@require_POST
def follow_toggle_view(request, username):
    """Follow or unfollow `username` (JSON). Mutual follows = friends."""
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Log in to follow people.'}, status=401)
    target = get_object_or_404(User, username=username)
    if target == request.user:
        return JsonResponse({'error': "You can't follow yourself."}, status=400)

    existing = Follow.objects.filter(follower=request.user, following=target).first()
    if existing:
        existing.delete()
        following = False
    else:
        if target.profile.allow_follows == 'nobody':
            return JsonResponse({'error': f'@{target.username} is not accepting followers.'}, status=403)
        Follow.objects.create(follower=request.user, following=target)
        following = True
    follows_me = Follow.objects.filter(follower=target, following=request.user).exists()
    return JsonResponse({
        'following': following,
        'friend': following and follows_me,
        'followers': Follow.objects.filter(following=target).count(),
    })


def _user_rows(users, viewer):
    """Attach follow state to a list of users for rendering."""
    users = list(users)
    i_follow, follow_me = set(), set()
    if viewer.is_authenticated and users:
        ids = [u.id for u in users]
        i_follow = set(Follow.objects.filter(follower=viewer, following_id__in=ids)
                       .values_list('following_id', flat=True))
        follow_me = set(Follow.objects.filter(following=viewer, follower_id__in=ids)
                        .values_list('follower_id', flat=True))
    for u in users:
        u.i_follow = u.id in i_follow
        u.follows_me = u.id in follow_me
        u.is_friend = u.i_follow and u.follows_me
        u.can_follow = u.profile.allow_follows == 'everyone' or u.i_follow
    return users


@login_required
def friends_view(request):
    tab = request.GET.get('tab', 'friends')
    if tab not in ('friends', 'following', 'followers', 'find'):
        tab = 'friends'
    q = request.GET.get('q', '').strip()
    me = request.user

    following_ids = set(Follow.objects.filter(follower=me).values_list('following_id', flat=True))
    follower_ids = set(Follow.objects.filter(following=me).values_list('follower_id', flat=True))
    counts = {'friends': len(following_ids & follower_ids),
              'following': len(following_ids), 'followers': len(follower_ids)}

    base = User.objects.select_related('profile')
    suggestions_label = ''
    if tab == 'friends':
        users = base.filter(id__in=following_ids & follower_ids).order_by('username')
    elif tab == 'following':
        users = base.filter(id__in=following_ids).order_by('username')
    elif tab == 'followers':
        users = base.filter(id__in=follower_ids).order_by('username')
    else:  # find people
        users = base.exclude(id=me.id)
        if q:
            users = users.filter(username__icontains=q).order_by('username')
        else:
            # people from your circles first, then the most-liked reviewers
            my_circles = CircleMembership.objects.filter(user=me).values('circle_id')
            users = (users.exclude(id__in=following_ids)
                     .annotate(shared=Count('circle_memberships',
                                            filter=Q(circle_memberships__circle_id__in=my_circles),
                                            distinct=True),
                               likes=Count('review__votes',
                                           filter=Q(review__votes__vote_type=Vote.LIKE),
                                           distinct=True))
                     .order_by('-shared', '-likes', 'username'))
            suggestions_label = 'People you may know'

    people = _user_rows(users[:60], me)
    return render(request, 'social/friends.html', {
        'tab': tab, 'q': q, 'people': people, 'counts': counts,
        'suggestions_label': suggestions_label,
    })


# ---------------- Notifications ----------------

@login_required
def notifications_view(request):
    only_unread = request.GET.get('filter') == 'unread'
    qs = (Notification.objects.filter(recipient=request.user)
          .select_related('actor', 'actor__profile', 'review__movie', 'circle'))
    if only_unread:
        qs = qs.filter(is_read=False)
    page = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'social/notifications.html', {
        'page': page, 'only_unread': only_unread,
    })


@login_required
def notification_go_view(request, pk):
    """Mark one notification read, then go to what it's about."""
    n = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not n.is_read:
        n.is_read = True
        n.save(update_fields=['is_read'])
    return redirect(n.url)


@login_required
@require_POST
def notifications_read_all_view(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    if request.headers.get('X-Requested-With') == 'fetch':
        return JsonResponse({'ok': True})
    messages.success(request, "All notifications marked as read.")
    return redirect('notifications')
