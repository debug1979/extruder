# acceso/admin.py
from django.contrib import admin
from .models import CamionRegistro

@admin.register(CamionRegistro)
class CamionRegistroAdmin(admin.ModelAdmin):
    list_display = ("id", "ppu", "empresa", "nombre_chofer", "fecha_ingreso", "hora_ingreso", "fecha_salida", "hora_salida")
    search_fields = ("ppu", "empresa", "nombre_chofer", "num_doc")
    list_filter = ("tipo_movimiento", "pais_doc", "tipo_doc", "fecha_ingreso")
    date_hierarchy = "fecha_ingreso"
