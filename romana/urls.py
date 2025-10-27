# romana/urls.py
from django.urls import path
from . import views

app_name = "romana"

urlpatterns = [
    path("", views.panel, name="dashboard"),
    path("panel/", views.panel, name="panel"),

    # 👉 ESTA RUTA ES LA QUE FALTABA
    path("crear/", views.crear_desde_registro, name="crear_desde_registro"),

    path("tickets/", views.tickets, name="tickets"),
    path("<int:folio>/", views.detalle, name="detalle"),
    path("<int:folio>/capturar/", views.agregar_captura, name="agregar_captura"),

    # APIs
    path("api/scale/<str:codigo>/update", views.api_balanza_update, name="api_update"),
    path("api/scale/<str:codigo>/last", views.api_balanza_last, name="api_last"),
    path("api/io/<str:codigo>/status", views.api_io_status, name="api_io_status"),
    path("api/io/<str:codigo>/set", views.api_io_set, name="api_io_set"),
    path("api/acceso/abiertos", views.api_registros_abiertos, name="api_registros_abiertos"),
]
