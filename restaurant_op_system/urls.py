from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from restaurant_op_system.views import HomeView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', HomeView.as_view(), name='home'),
    path('accounts/', include('project_apps.accounts.urls')),
    path('reservations/', include('project_apps.reservations.urls')),
    path('menu/', include('project_apps.menu.urls')),
    path('orders/', include('project_apps.orders.urls')),
    path('reviews/', include('project_apps.reviews.urls')),
    # Login/logout links of the browsable API; they need the top-level "rest_framework" namespace.
    path('api/auth/', include('rest_framework.urls')),
    path('api/', include('project_apps.api.urls')),
]

if settings.DEBUG:
    # Django serves uploaded media only while developing.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
