from django.urls import path

from project_apps.reviews import views

urlpatterns = [
    path('dish/<int:dish_pk>/add/', views.ReviewCreateView.as_view(), name='review_create'),
    path('<int:pk>/edit/', views.ReviewUpdateView.as_view(), name='review_update'),
    path('<int:pk>/delete/', views.ReviewDeleteView.as_view(), name='review_delete'),
]
