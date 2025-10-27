# abastecimiento/admin.py
from django.contrib import admin
from .models import OrdenCompraCabecera, OrdenCompraLinea, OrdenCompraSeguimiento

@admin.register(OrdenCompraCabecera)
class OrdenCompraCabeceraAdmin(admin.ModelAdmin):
    list_display = (
        "id", "estado", "solicitante", "responsable",
        "proveedor_nombre", "fecha_compromiso",
        "approved_by", "approved_at", "fecha_creacion",
    )
    list_filter = ("estado", "responsable", "approved_by", "fecha_compromiso", "fecha_creacion")
    search_fields = (
        "id", "proveedor_rut", "proveedor_nombre",
        "solicitante__username", "solicitante__first_name", "solicitante__last_name",
        "responsable__username", "responsable__first_name", "responsable__last_name",
    )
    autocomplete_fields = ("solicitante", "responsable", "approved_by")
    date_hierarchy = "fecha_creacion"
    readonly_fields = ("fecha_creacion", "fecha_modificacion", "usuario_crea", "usuario_modifica")


@admin.register(OrdenCompraLinea)
class OrdenCompraLineaAdmin(admin.ModelAdmin):
    list_display = (
        "id", "cabecera", "prefijo", "kopr", "nokopr", "ud",
        "cantidad", "cantidad_recibida", "estado", "fecha_creacion",
    )
    list_filter = ("estado", "prefijo", "cabecera")
    search_fields = ("kopr", "nokopr", "cabecera__id")
    autocomplete_fields = ("cabecera",)
    readonly_fields = ("fecha_creacion", "fecha_modificacion", "usuario_crea", "usuario_modifica")


@admin.register(OrdenCompraSeguimiento)
class OrdenCompraSeguimientoAdmin(admin.ModelAdmin):
    list_display = (
        "id", "cabecera", "linea", "tipo",
        "fecha_evento", "fecha_entrega", "cantidad",
    )
    list_filter = ("tipo", "fecha_evento")
    search_fields = ("cabecera__id", "linea__kopr", "observacion")
    autocomplete_fields = ("cabecera", "linea")
    readonly_fields = ("fecha_creacion", "fecha_modificacion", "usuario_crea", "usuario_modifica")
