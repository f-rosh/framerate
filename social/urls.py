from django.urls import path
from . import views

urlpatterns = [
    path('friends/', views.friends_view, name='friends'),
    path('friends/follow/<str:username>/', views.follow_toggle_view, name='follow_toggle'),
    path('notifications/', views.notifications_view, name='notifications'),
    path('notifications/read-all/', views.notifications_read_all_view, name='notifications_read_all'),
    path('notifications/<int:pk>/go/', views.notification_go_view, name='notification_go'),
]
