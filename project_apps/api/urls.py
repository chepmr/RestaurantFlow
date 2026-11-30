from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from project_apps.api import views

app_name = 'api'

router = DefaultRouter()
router.register('dishes', views.DishViewSet, basename='dish')
router.register('orders', views.OrderViewSet, basename='order')

urlpatterns = [
    path('token/', obtain_auth_token, name='token'),
    path('', include(router.urls)),
]
