from django.db import models

# Create your models here.
class Movie(models.Model):
    tmdb_id = models.IntegerField(unique=True)
    title = models.CharField(max_length=500)
    poster_url = models.URLField(max_length=500, blank=True, default='')
    last_fetched_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class WatchlistItem(models.Model):
    """A movie a user wants to watch later."""
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, related_name='watchlist')
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='watchlisted_by')
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'movie')
        ordering = ['-added_at']

    def __str__(self):
        return f"{self.user.username} -> {self.movie.title}"

