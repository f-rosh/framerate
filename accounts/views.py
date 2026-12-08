from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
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

    reviews = user.review_set.select_related('movie').order_by('-created_at')[:5] if can_view else []
    circles = []
    if can_view and (is_owner or profile.show_circles):
        circles = list(Circle.objects.filter(memberships__user=user).order_by('name'))

    context = {
        'profile_user': user,
        'profile': profile,
        'reviews': reviews,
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

