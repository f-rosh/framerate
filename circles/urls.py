from django.urls import path
from . import views

urlpatterns = [
    path('', views.circle_list_view, name='circle_list'),
    path('new/', views.circle_create_view, name='circle_create'),
    path('<slug:slug>/join/', views.join_circle_view, name='join_circle'),
    path('<slug:slug>/leave/', views.leave_circle_view, name='leave_circle'),
    path('<slug:slug>/edit/', views.circle_edit_view, name='circle_edit'),
    path('<slug:slug>/reviews/<int:review_id>/untag/', views.untag_review_view, name='circle_untag'),
    path('<slug:slug>/featured/', views.circle_featured_view, name='circle_featured'),
    path('<slug:slug>/messages/', views.messages_list_view, name='circle_messages'),
    path('<slug:slug>/messages/send/', views.message_send_view, name='circle_message_send'),
    path('<slug:slug>/messages/<int:message_id>/delete/', views.message_delete_view, name='circle_message_delete'),
    path('<slug:slug>/', views.circle_detail_view, name='circle_detail'),
]
