# usuario/views.py
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.views import LoginView as BaseLoginView
from django.core.paginator import Paginator
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.shortcuts import render, get_object_or_404
from django.contrib.auth import get_user_model

User = get_user_model()

from .models import Usuario
from .forms import CrearUsuarioForm, EditarUsuarioPerfilForm


@login_required
def lista_usuarios(request):
    q = (request.GET.get("q") or "").strip()
    f_auto = request.GET.get("auto")
    f_can = request.GET.get("can")

    qs = Usuario.objects.select_related("perfil").order_by("username")

    if q:
        from django.db.models import Q
        qs = qs.filter(
            Q(username__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q)
        )

    if f_auto in {"0", "1"}:
        qs = qs.filter(perfil__auto_approve=(f_auto == "1"))
    if f_can in {"0", "1"}:
        qs = qs.filter(perfil__can_approve=(f_can == "1"))

    paginator = Paginator(qs, 20)
    page = request.GET.get("page")
    usuarios = paginator.get_page(page)

    return render(
        request,
        "usuario/lista.html",
        {"usuarios": usuarios, "q": q, "f_auto": f_auto, "f_can": f_can},
    )


class LoginView(BaseLoginView):
    template_name = "usuario/login.html"

    def get_success_url(self):
        candidate = self.get_redirect_url() or reverse("usuario_lista")
        if not url_has_allowed_host_and_scheme(candidate, allowed_hosts={self.request.get_host()}):
            candidate = reverse("usuario_lista")
        return reverse("usuario_bienvenida") + f"?next={quote(candidate)}"


@login_required
def usuario_bienvenida(request):
    next_url = request.GET.get("next") or reverse("usuario_lista")
    return render(request, "usuario/bienvenida.html", {"next_url": next_url, "delay_ms": 1200})


@login_required
@permission_required("usuario.add_usuario", raise_exception=True)
def crear_usuario(request):
    if request.method == "POST":
        form = CrearUsuarioForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()  # crea Usuario
            # ajustar auditoría del Perfil recién creado por signal: dejamos constancia de quién lo creó
            perf = getattr(user, "perfil", None)
            if perf and not perf.usuario_crea_id:
                perf.usuario_crea = request.user
                perf.usuario_modifica = request.user.id
                perf.save(update_fields=["usuario_crea", "usuario_modifica"])
            messages.success(request, "Usuario creado correctamente.")
            return redirect("usuario_lista")
        messages.error(request, "Revisa los errores del formulario.")
    else:
        form = CrearUsuarioForm()
    return render(request, "usuario/crear.html", {"form": form})


@login_required
@permission_required("usuario.change_usuario", raise_exception=True)
def editar_usuario(request, user_id):
    user = get_object_or_404(Usuario.objects.select_related("perfil"), pk=user_id)
    if request.method == "POST":
        form = EditarUsuarioPerfilForm(request.POST, request.FILES, instance=user)
        if form.is_valid():
            user = form.save()
            # marca de modificación en Perfil
            perf = getattr(user, "perfil", None)
            if perf:
                if not perf.usuario_crea_id:
                    perf.usuario_crea = request.user  # fallback si faltaba
                perf.usuario_modifica = request.user.id
                perf.save(update_fields=["usuario_crea", "usuario_modifica"])
            messages.success(request, "Usuario actualizado.")
            return redirect("usuario_lista")
        messages.error(request, "Revisa los errores del formulario.")
    else:
        form = EditarUsuarioPerfilForm(instance=user)
    return render(request, "usuario/editar.html", {"form": form, "obj": user})


def usuario_detalle(request, pk):
    u = get_object_or_404(User, pk=pk)
    grupos = u.groups.all()
    perfil = getattr(u, "perfil", None)
    perms = u.get_all_permissions()
    return render(request, "usuario/detalle.html", {
        "u": u, "grupos": grupos, "perfil": perfil, "perms": perms,
    })
