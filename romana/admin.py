# romana/admin.py
from django.contrib import admin
from .models import Balanza, PesajeCabecera, PesajeDetalle


class PesajeDetalleInline(admin.TabularInline):
    model = PesajeDetalle
    extra = 0
    fields = ("momento", "eje_n", "peso_kg", "origen", "ts", "usuario")
    ordering = ("momento", "eje_n", "ts")
    # Si no quieres que se editen la fecha/usuario desde inline, puedes ponerlos como solo lectura:
    # readonly_fields = ("ts", "usuario")


@admin.register(PesajeCabecera)
class PesajeCabeceraAdmin(admin.ModelAdmin):
    list_display = (
        "folio", "ppu", "empresa", "nombre_chofer",
        "modo", "ejes_requeridos",
        "entrada_total_kg", "salida_total_kg", "neto_kg",
        "estado", "created_at", "closed_at",
    )
    list_display_links = ("folio", "ppu")
    list_filter = ("estado", "modo", ("created_at", admin.DateFieldListFilter))
    search_fields = ("folio", "ppu", "empresa", "nombre_chofer")
    date_hierarchy = "created_at"
    inlines = [PesajeDetalleInline]
    # Si quieres proteger ciertos campos en admin:
    # readonly_fields = ("entrada_total_kg", "salida_total_kg", "neto_kg", "created_at", "closed_at")

    # Autocomplete (requiere que acceso.CamionRegistro tenga admin registrado con search_fields)
    autocomplete_fields = ("registro_acceso", "balanza")

    # Optimiza queries en changelist
    list_select_related = ("registro_acceso", "balanza")
    save_on_top = True

    actions = ["recalcular_totales"]

    @admin.action(description="Recalcular totales (entrada/salida/neto)")
    def recalcular_totales(self, request, queryset):
        for cab in queryset:
            cab.recomputar_totales()
            cab.cerrar_si_corresponde()


@admin.register(Balanza)
class BalanzaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "last_weight", "last_update")
    search_fields = ("codigo", "nombre")
    ordering = ("codigo",)
    # Habilita edición rápida si te sirve:
    # list_editable = ("nombre",)


@admin.register(PesajeDetalle)
class PesajeDetalleAdmin(admin.ModelAdmin):
    list_display = ("cabecera", "momento", "eje_n", "peso_kg", "origen", "ts", "usuario")
    list_filter = ("momento", "origen", ("ts", admin.DateFieldListFilter))
    search_fields = ("cabecera__folio", "cabecera__ppu")
    autocomplete_fields = ("cabecera",)
    ordering = ("-ts",)
    list_select_related = ("cabecera", "usuario")
