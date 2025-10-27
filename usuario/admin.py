# usuario/admin.py
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html

from .models import Usuario, Perfil, TipoPerfil


@admin.register(TipoPerfil)
class TipoPerfilAdmin(admin.ModelAdmin):
    list_display = ("nombre", "descripcion")
    search_fields = ("nombre",)


class PerfilInline(admin.StackedInline):
    model = Perfil
    can_delete = False
    fk_name = "user"
    extra = 0
    fields = ("foto", "tipo", "auto_approve", "can_approve", "estado")


@admin.register(Usuario)
class UsuarioAdmin(BaseUserAdmin):
    inlines = (PerfilInline,)

    list_display = (
        "username", "email", "first_name", "last_name",
        "is_staff", "is_active",
        "perfil_tipo", "perfil_auto", "perfil_can",
    )
    list_filter = (
        "is_staff", "is_active", "is_superuser", "groups",
        "perfil__auto_approve", "perfil__can_approve", "perfil__tipo",
    )
    search_fields = (
        "username", "email", "first_name", "last_name",
        "perfil__tipo__nombre",
    )
    ordering = ("username",)

    fieldsets = (
        (None, {"fields": ("username", "email", "password")}),
        ("Información personal", {"fields": ("first_name", "last_name")}),
        ("Permisos", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Fechas importantes", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "email", "password1", "password2")}),
    )

    # columnas derivadas
    def perfil_tipo(self, obj):
        p = getattr(obj, "perfil", None)
        return getattr(getattr(p, "tipo", None), "nombre", "")
    perfil_tipo.short_description = "Tipo de perfil"

    def perfil_auto(self, obj):
        return getattr(getattr(obj, "perfil", None), "auto_approve", False)
    perfil_auto.boolean = True
    perfil_auto.short_description = "Auto-aprueba"

    def perfil_can(self, obj):
        return getattr(getattr(obj, "perfil", None), "can_approve", False)
    perfil_can.boolean = True
    perfil_can.short_description = "Puede aprobar"


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ("user", "tipo", "auto_approve", "can_approve", "estado", "thumbnail")
    list_filter = ("tipo", "auto_approve", "can_approve", "estado")
    search_fields = ("user__username", "user__first_name", "user__last_name", "tipo__nombre")
    readonly_fields = ("thumbnail",)

    def thumbnail(self, obj):
        if obj.foto:
            return format_html(
                '<img src="{}" style="height:48px;width:48px;object-fit:cover;border-radius:6px;">',
                obj.foto.url,
            )
        return "—"
    thumbnail.short_description = "Foto"
