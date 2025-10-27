from django.urls import path
from . import views

app_name = "abastecimiento"

urlpatterns = [
    # Consultas MSSQL
    path("maepr/join/", views.maepr_join, name="maepr_join"),
    path("api/productos/", views.api_buscar_producto, name="api_buscar_producto"),
    path("api/producto/detalle/", views.api_producto_detalle, name="api_producto_detalle"),
    path("api/proveedores_producto/", views.api_proveedores_producto, name="api_proveedores_producto"),

    # Orden de compra: cabecera-detalle
    path("oc/solicitar/", views.solicitar_oc, name="solicitar_oc"),
    path("oc/lista/", views.ocs_lista, name="ocs_lista"),
    path("oc/<int:oc_id>/", views.detalle_oc, name="detalle_oc"),

    # Aprobación
    path("oc/<int:oc_id>/approve/", views.aprobar_oc, name="aprobar_oc"),
    path("api/oc/<int:oc_id>/approve/", views.aprobar_oc_api, name="aprobar_oc_api"),

    # Seguimiento y recepción
    path("oc/<int:oc_id>/coordinar/", views.coordinar_entrega, name="coordinar_entrega"),
    path("linea/<int:linea_id>/recibir/", views.recibir_linea, name="recibir_linea"),
]
