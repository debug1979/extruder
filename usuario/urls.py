from django.urls import path
from .views import (
    crear_usuario, lista_usuarios, editar_usuario,
    usuario_bienvenida,usuario_detalle, LoginView
)
from django.contrib.auth import views as auth_views
from django.views.generic import TemplateView

urlpatterns = [
    path("login/",  LoginView.as_view(), name="login"),   # <-- tu LoginView
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("lock/", TemplateView.as_view(template_name="usuario/lockscreen.html"), name="lock"),

    path("bienvenida/", usuario_bienvenida, name="usuario_bienvenida"),  # <-- nueva

    path("crear/", crear_usuario, name="usuario_crear"),
    path("lista/", lista_usuarios, name="usuario_lista"),
    path("editar/<int:user_id>/", editar_usuario, name="usuario_editar"),
    path("detalle/<int:pk>/", usuario_detalle, name="usuario_detalle"),
]
