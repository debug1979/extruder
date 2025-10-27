# intranet/urls.py
from django.contrib import admin
from django.urls import path, include
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static
from romana import views as romana_views  # <-- importa vistas
urlpatterns = [
    path("admin/", admin.site.urls),

    path("", auth_views.LoginView.as_view(template_name="usuario/login.html"), name="login"),
    path("home/", include("core.urls")),
    path("usuario/", include("usuario.urls")),

    path("acceso/", include(("acceso.urls", "acceso"), namespace="acceso")),
    path("romana/", include(("romana.urls", "romana"), namespace="romana")),  # solo una vez
    path("abastecimiento/", include(("abastecimiento.urls", "abastecimiento"), namespace="abastecimiento")),

    # PWA sin include() para no duplicar namespace
    path("manifest.webmanifest", romana_views.manifest, name="pwa_manifest"),
    path("sw.js", romana_views.service_worker, name="service_worker"),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
