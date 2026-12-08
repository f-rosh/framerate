from django.db import models
from django.contrib.auth.models import User


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    avatar = models.URLField(max_length=500, blank=True, default='')
    bio = models.TextField(max_length=500, blank=True, default='')
    favorite_genres = models.CharField(max_length=200, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    # ----- Settings: appearance -----
    THEME_CHOICES = [('dark', 'Dark'), ('light', 'Light'), ('auto', 'Match my device')]
    theme = models.CharField(max_length=10, choices=THEME_CHOICES, default='dark')

    # ----- Settings: spacing & controls -----
    DENSITY_CHOICES = [('compact', 'Compact'), ('comfortable', 'Comfortable'), ('spacious', 'Spacious')]
    TEXT_CHOICES = [('small', 'Small'), ('medium', 'Default'), ('large', 'Large')]
    density = models.CharField(max_length=12, choices=DENSITY_CHOICES, default='comfortable')
    text_size = models.CharField(max_length=10, choices=TEXT_CHOICES, default='medium')
    reduce_motion = models.BooleanField(default=False)

    # ----- Settings: notifications -----
    notify_likes = models.BooleanField(default=True)
    notify_comments = models.BooleanField(default=True)
    notify_follows = models.BooleanField(default=True)
    notify_circles = models.BooleanField(default=True)

    # ----- Settings: account privacy -----
    VISIBILITY_CHOICES = [
        ('public', 'Public: anyone can see my reviews and circles on my profile'),
        ('friends', 'Friends only: only mutual friends can see them'),
    ]
    FOLLOW_CHOICES = [('everyone', 'Anyone can follow me'), ('nobody', 'No one can follow me')]
    profile_visibility = models.CharField(max_length=10, choices=VISIBILITY_CHOICES, default='public')
    allow_follows = models.CharField(max_length=10, choices=FOLLOW_CHOICES, default='everyone')
    show_circles = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username}'s Profile"

    @property
    def avatar_or_default(self):
        return self.avatar or 'https://ui-avatars.com/?name=' + self.user.username.replace(' ', '+')


# Signal: auto-create Profile when User is created
from django.db.models.signals import post_save
from django.dispatch import receiver


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    instance.profile.save()