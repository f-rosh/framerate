"""Create notifications from activity elsewhere in the app (Django signals)."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from circles.models import CircleMembership
from reviews.models import Comment, Vote

from .models import Follow, Notification

N = Notification
PREF = {  # notification kind -> Profile field that switches it on/off
    N.LIKE: 'notify_likes',
    N.COMMENT: 'notify_comments', N.REPLY: 'notify_comments',
    N.FOLLOW: 'notify_follows', N.FRIEND: 'notify_follows',
    N.CIRCLE_JOIN: 'notify_circles',
}


def _wanted(recipient, kind):
    profile = getattr(recipient, 'profile', None)
    return profile is None or getattr(profile, PREF[kind], True)


def notify(recipient, actor, kind, **refs):
    """Create a notification unless it's to yourself, switched off in the
    recipient's settings, or an identical one already exists."""
    if recipient.pk == actor.pk or not _wanted(recipient, kind):
        return None
    obj, _ = Notification.objects.get_or_create(
        recipient=recipient, actor=actor, kind=kind, **refs)
    return obj


@receiver(post_save, sender=Vote)
def vote_saved(sender, instance, **kwargs):
    review = instance.review
    if instance.vote_type == Vote.LIKE:
        notify(review.user, instance.user, N.LIKE, review=review)
    else:  # switched from like to dislike: take the like notification back
        Notification.objects.filter(
            recipient=review.user, actor=instance.user, kind=N.LIKE, review=review).delete()


@receiver(post_delete, sender=Vote)
def vote_deleted(sender, instance, **kwargs):
    # The review may be mid-delete (cascade), so don't touch instance.review.
    Notification.objects.filter(
        actor_id=instance.user_id, kind=N.LIKE, review_id=instance.review_id).delete()


@receiver(post_save, sender=Comment)
def comment_created(sender, instance, created, **kwargs):
    if not created:
        return
    review = instance.review
    parent_author = instance.parent.user if instance.parent_id else None
    if parent_author:
        notify(parent_author, instance.user, N.REPLY, review=review, comment=instance)
    if review.user != parent_author:
        notify(review.user, instance.user, N.COMMENT, review=review, comment=instance)


@receiver(post_save, sender=Follow)
def follow_created(sender, instance, created, **kwargs):
    if not created:
        return
    mutual = Follow.objects.filter(
        follower=instance.following, following=instance.follower).exists()
    notify(instance.following, instance.follower, N.FRIEND if mutual else N.FOLLOW)


@receiver(post_save, sender=CircleMembership)
def member_joined(sender, instance, created, **kwargs):
    if not created or instance.role != CircleMembership.MEMBER:
        return
    founder = instance.circle.founder
    if founder:
        notify(founder, instance.user, N.CIRCLE_JOIN, circle=instance.circle)
