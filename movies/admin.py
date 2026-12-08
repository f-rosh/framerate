from django.contrib import admin
from .models import Movie, WatchlistItem

# Register your models here.
@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ('title', 'tmdb_id', 'last_fetched_at')
    search_fields = ('title', 'tmdb_id')

@admin.register(WatchlistItem)
class WatchlistItemAdmin(admin.ModelAdmin):
    list_display = ('user', 'movie', 'added_at')
