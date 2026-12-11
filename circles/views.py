from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.views.decorators.http import require_POST
from reviews.ranking import (
    ranked_reviews, attach_user_votes, WINDOW_LABELS, WINDOWS, SORTS,
)
from .models import Circle, CircleMembership, CircleMessage
from .forms import CircleCreateForm, CircleEditForm
from .activity import circle_activity
from .featured import featured_for, GENRE_NAMES

REVIEWS_PER_PAGE = 6
CHAT_HISTORY = 60
MAX_MESSAGE_LEN = 500


def _membership(user, circle):
    if not user.is_authenticated:
        return None
    return CircleMembership.objects.filter(user=user, circle=circle).first()


def circle_list_view(request):
    q = request.GET.get('q', '').strip()
    topic = request.GET.get('type', '').strip()
    valid_types = [t for t, _ in Circle.TOPIC_TYPES]

    base = Circle.objects.annotate(
        members_n=Count('memberships', distinct=True),
        reviews_n=Count('review', distinct=True),
    )

    # --- Your circles (most recently joined first), with recent activity ---
    my_circles = []
    joined_ids = set()
    if request.user.is_authenticated:
        order = list(
            CircleMembership.objects.filter(user=request.user)
            .order_by('-joined_at').values_list('circle_id', flat=True)
        )
        joined_ids = set(order)
        by_id = {c.id: c for c in base.filter(id__in=joined_ids)}
        for cid in order:
            c = by_id.get(cid)
            if c:
                c.activity = circle_activity(c)
                my_circles.append(c)

    # --- Other circles you could join ---
    others = base.exclude(id__in=joined_ids)
    if topic in valid_types:
        others = others.filter(topic_type=topic)
    if q:
        others = others.filter(
            Q(name__icontains=q) | Q(topic_value__icontains=q) | Q(description__icontains=q)
        )
    others = others.order_by('-members_n', '-created_at')

    return render(request, 'circles/circle_list.html', {
        'my_circles': my_circles,
        'others': others,
        'q': q,
        'topic': topic if topic in valid_types else '',
        'topic_types': Circle.TOPIC_TYPES,
    })


def circle_detail_view(request, slug):
    circle = get_object_or_404(Circle, slug=slug)
    membership = _membership(request.user, circle)
    is_member = membership is not None
    is_founder = is_member and membership.role == CircleMembership.FOUNDER

    sort = request.GET.get('sort', 'top')
    if sort not in SORTS:
        sort = 'top'
    window = request.GET.get('t', 'all')
    if window not in WINDOWS:
        window = 'all'

    qs = ranked_reviews(
        circle.review_set.select_related('user', 'user__profile', 'movie'),
        sort, window,
    )
    page = Paginator(qs, REVIEWS_PER_PAGE).get_page(request.GET.get('page'))
    page_reviews = attach_user_votes(page.object_list, request.user)

    ctx = {
        'circle': circle,
        'reviews': page_reviews,
        'page': page,
        'sort': sort,
        'window': window,
        'window_labels': WINDOW_LABELS,
        'is_member': is_member,
        'is_founder': is_founder,
        'member_count': circle.member_count,
        'review_count': circle.review_set.count(),
        'founder': circle.founder,
        'in_circle': True,
    }

    # "Show more" asks for just the next batch of cards
    if request.GET.get('partial'):
        return JsonResponse({
            'html': render_to_string('circles/_review_cards.html', ctx, request=request),
            'has_next': page.has_next(),
            'next_page': page.next_page_number() if page.has_next() else None,
        })
    return render(request, 'circles/circle_detail.html', ctx)


@login_required
def circle_create_view(request):
    if request.method == 'POST':
        form = CircleCreateForm(request.POST)
        if form.is_valid():
            circle = form.save()
            CircleMembership.objects.create(
                user=request.user, circle=circle, role=CircleMembership.FOUNDER
            )
            messages.success(request, f"Created '{circle.name}'. You're the founder.")
            return redirect('circle_detail', slug=circle.slug)
    else:
        form = CircleCreateForm()
    return render(request, 'circles/circle_form.html', {'form': form, 'genre_names': GENRE_NAMES})


@login_required
def join_circle_view(request, slug):
    circle = get_object_or_404(Circle, slug=slug)
    membership, created = CircleMembership.objects.get_or_create(
        user=request.user, circle=circle,
        defaults={'role': CircleMembership.MEMBER},
    )
    if created:
        messages.success(request, f"You joined '{circle.name}'.")
    else:
        messages.info(request, "You're already a member.")
    return redirect('circle_detail', slug=slug)


@login_required
def leave_circle_view(request, slug):
    circle = get_object_or_404(Circle, slug=slug)
    membership = CircleMembership.objects.filter(
        user=request.user, circle=circle
    ).first()
    if membership:
        if membership.role == CircleMembership.FOUNDER:
            messages.error(
                request,
                "Founders can't leave their own circle. Delete it via admin if needed.",
            )
        else:
            membership.delete()
            messages.success(request, f"You left '{circle.name}'.")
    return redirect('circle_detail', slug=slug)


@login_required
def circle_edit_view(request, slug):
    circle = get_object_or_404(Circle, slug=slug)
    membership = _membership(request.user, circle)
    if not (membership and membership.role == CircleMembership.FOUNDER):
        messages.error(request, "Only the founder can edit this circle.")
        return redirect('circle_detail', slug=slug)
    if request.method == 'POST':
        form = CircleEditForm(request.POST, instance=circle)
        if form.is_valid():
            form.save()
            messages.success(request, "Circle updated.")
            return redirect('circle_detail', slug=slug)
    else:
        form = CircleEditForm(instance=circle)
    return render(request, 'circles/circle_form.html', {
        'form': form, 'circle': circle, 'editing': True, 'genre_names': GENRE_NAMES,
    })


@login_required
@require_POST
def untag_review_view(request, slug, review_id):
    """Founder (moderator) removes a review from the circle's feed.
    The review itself stays on the movie page and the author's profile."""
    circle = get_object_or_404(Circle, slug=slug)
    membership = _membership(request.user, circle)
    if not (membership and membership.role == CircleMembership.FOUNDER):
        messages.error(request, "Only the founder can do that.")
        return redirect('circle_detail', slug=slug)
    review = get_object_or_404(circle.review_set, id=review_id)
    review.circles.remove(circle)
    messages.success(request, "Review removed from this circle.")
    return redirect('circle_detail', slug=slug)


# ---------- Chatroom ----------

def _message_json(msg, viewer, is_founder):
    avatar = ''
    profile = getattr(msg.user, 'profile', None)
    if profile and profile.avatar:
        avatar = profile.avatar
    return {
        'id': msg.id,
        'user': msg.user.username,
        'avatar': avatar,
        'body': msg.body,
        'ts': msg.created_at.isoformat(),
        'mine': viewer.is_authenticated and msg.user_id == viewer.id,
        'can_delete': viewer.is_authenticated and (
            msg.user_id == viewer.id or is_founder
        ),
    }


def messages_list_view(request, slug):
    """Anyone can read the chat; members can also post. Poll with ?after=<id>."""
    circle = get_object_or_404(Circle, slug=slug)
    membership = _membership(request.user, circle)
    is_founder = bool(membership and membership.role == CircleMembership.FOUNDER)

    qs = circle.messages.select_related('user', 'user__profile')
    try:
        after = int(request.GET.get('after', 0))
    except ValueError:
        after = 0
    if after:
        msgs = list(qs.filter(id__gt=after)[:100])
    else:
        msgs = list(qs.order_by('-id')[:CHAT_HISTORY])[::-1]
    return JsonResponse({
        'messages': [_message_json(m, request.user, is_founder) for m in msgs],
        'is_member': membership is not None,
    })


@require_POST
def message_send_view(request, slug):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Log in to chat.'}, status=401)
    circle = get_object_or_404(Circle, slug=slug)
    membership = _membership(request.user, circle)
    if not membership:
        return JsonResponse({'error': 'Join this circle to chat.'}, status=403)
    body = (request.POST.get('body') or '').strip()
    if not body:
        return JsonResponse({'error': 'Message is empty.'}, status=400)
    if len(body) > MAX_MESSAGE_LEN:
        return JsonResponse({'error': f'Max {MAX_MESSAGE_LEN} characters.'}, status=400)
    msg = CircleMessage.objects.create(circle=circle, user=request.user, body=body)
    is_founder = membership.role == CircleMembership.FOUNDER
    return JsonResponse({'message': _message_json(msg, request.user, is_founder)})


@require_POST
def message_delete_view(request, slug, message_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Log in first.'}, status=401)
    circle = get_object_or_404(Circle, slug=slug)
    msg = get_object_or_404(circle.messages, id=message_id)
    membership = _membership(request.user, circle)
    is_founder = bool(membership and membership.role == CircleMembership.FOUNDER)
    if msg.user_id != request.user.id and not is_founder:
        return JsonResponse({'error': 'Not allowed.'}, status=403)
    msg.delete()
    return JsonResponse({'ok': True})


def circle_featured_view(request, slug):
    """JSON: TMDb-powered featured movies for this circle's topic (cached).
    Loaded by the page after it renders so a slow TMDb never blocks it."""
    circle = get_object_or_404(Circle, slug=slug)
    return JsonResponse({'groups': featured_for(circle)})
