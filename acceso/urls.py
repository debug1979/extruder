# acceso/urls.py
from django.urls import path
from .views import acceso_panel, registrar_salida, reporte_acceso

app_name = "acceso"

urlpatterns = [
    path("", acceso_panel, name="panel"),
    path("registrar-salida/", registrar_salida, name="registrar_salida"),
    path("reporte/", reporte_acceso, name="reporte"), 

]
