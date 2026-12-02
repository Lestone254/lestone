from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from clients import views as client_views

urlpatterns = [
    path('admin-panel/', include('admin_panel.urls')),
    path('client/', include('clients.urls')),
    path('start/', client_views.start_project, name='start_project'),
    path('start/thanks/', client_views.start_project_thanks, name='start_project_thanks'),
    path('admin/', admin.site.urls),
    path('', include('core.urls'))
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if settings.DEBUG:
    # Include django_browser_reload URLs only in DEBUG mode
    urlpatterns += [
        path("__reload__/", include("django_browser_reload.urls")),
    ]
