from django.contrib.auth.models import User
from django.db import models
from django.db.models import F, Q
from django.urls import reverse


class Follow(models.Model):
    """`follower` follows `following`. Two people who follow each other are friends."""
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name='following_set')
    following = models.ForeignKey(User, on_delete=models.CASCADE, related_name='follower_set')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('follower', 'following')
        constraints = [
            models.CheckConstraint(condition=~Q(follower=F('following')), name='no_self_follow'),
        ]

    def __str__(self):
        return f"{self.follower.username} -> {self.following.username}"


def friend_ids(user):
    """IDs of users who follow `user` AND are followed by `user`."""
    following = set(Follow.objects.filter(follower=user).values_list('following_id', flat=True))
    followers = set(Follow.objects.filter(following=user).values_list('follower_id', flat=True))
    return following & followers


def are_friends(a, b):
    return (Follow.objects.filter(follower=a, following=b).exists()
            and Follow.objects.filter(follower=b, following=a).exists())


class Notification(models.Model):
    LIKE, COMMENT, REPLY, FOLLOW, FRIEND, CIRCLE_JOIN = (
        'like', 'comment', 'reply', 'follow', 'friend', 'circle_join')
    KINDS = [(LIKE, 'Like'), (COMMENT, 'Comment'), (REPLY, 'Reply'),
             (FOLLOW, 'New follower'), (FRIEND, 'New friend'), (CIRCLE_JOIN, 'Circle join')]
    ICONS = {LIKE: 'thumb_up', COMMENT: 'chat_bubble', REPLY: 'reply',
             FOLLOW: 'person_add', FRIEND: 'group', CIRCLE_JOIN: 'groups'}

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    kind = models.CharField(max_length=12, choices=KINDS)
    review = models.ForeignKey('reviews.Review', null=True, blank=True, on_delete=models.CASCADE)
    comment = models.ForeignKey('reviews.Comment', null=True, blank=True, on_delete=models.CASCADE)
    circle = models.ForeignKey('circles.Circle', null=True, blank=True, on_delete=models.CASCADE)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['recipient', 'is_read', '-created_at'])]

    def __str__(self):
        return f"{self.kind} -> {self.recipient.username}"

    @property
    def icon(self):
        return self.ICONS.get(self.kind, 'notifications')

    @property
    def text(self):
        who = f"@{self.actor.username}"
        movie = self.review.movie.title if self.review_id else ''
        if self.kind == self.LIKE:
            return f"{who} liked your review of {movie}"
        if self.kind == self.COMMENT:
            return f"{who} commented on your review of {movie}"
        if self.kind == self.REPLY:
            return f"{who} replied to your comment on {movie}"
        if self.kind == self.FOLLOW:
            return f"{who} started following you"
        if self.kind == self.FRIEND:
            return f"You and {who} are now friends"
        if self.kind == self.CIRCLE_JOIN:
            return f"{who} joined {self.circle.name}"
        return who

    @property
    def url(self):
        if self.review_id:
            return reverse('review_detail', args=[self.review_id])
        if self.kind == self.CIRCLE_JOIN and self.circle_id:
            return reverse('circle_detail', args=[self.circle.slug])
        return reverse('profile', args=[self.actor.username])
