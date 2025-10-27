# romana/views.py
from django.apps import apps
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods

from .models import Balanza, PesajeCabecera, PesajeDetalle, IOEstado
from .forms import CrearPesajeDesdeRegistroForm, CapturaEjeForm, BuscarPorPPUForm


def CamionRegistro():
    return apps.get_model("acceso", "CamionRegistro")


# -------- Helpers --------
def _peso_en_vivo(balanza: Balanza) -> int:
    return balanza.last_weight


def _ejes_requeridos_por_modo(modo: str) -> int:
    return 1 if modo == "completo" else 2


# -------- PWA endpoints (evita duplicar namespace en urls) --------
def manifest(request):
    manifest_json = """
{
  "name": "Intranet Extruder",
  "short_name": "Extruder",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#ffffff",
  "theme_color": "#ff6600",
  "icons": []
}
""".strip()
    resp = HttpResponse(manifest_json, content_type="application/manifest+json")
    resp["Cache-Control"] = "no-cache"
    return resp


def service_worker(request):
    js = """
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => self.clients.claim());
""".lstrip()
    resp = HttpResponse(js, content_type="application/javascript")
    resp["Cache-Control"] = "no-cache"
    return resp


# -------- APIs de Autocompletar --------
def api_registros_abiertos(request):
    """
    Devuelve registros de acceso abiertos. Filtro opcional ?q=PPU/empresa/chofer
    """
    q = (request.GET.get("q") or "").strip()
    CR = CamionRegistro()
    qs = CR.objects.filter(fecha_salida__isnull=True, hora_salida__isnull=True)

    if q:
        qs = qs.filter(
            Q(ppu__icontains=q) |
            Q(empresa__icontains=q) |
            Q(nombre_chofer__icontains=q)
        )

    qs = qs.order_by("-fecha_ingreso", "-hora_ingreso")[:30]
    data = [
        {
            "id": reg.id,
            "text": f"{reg.ppu} — {reg.empresa} — {reg.nombre_chofer}",
            "ppu": reg.ppu,
            "empresa": reg.empresa,
            "chofer": reg.nombre_chofer,
        }
        for reg in qs
    ]
    return JsonResponse({"results": data})


# -------- Tickets / Listados --------
def tickets(request):
    qs = PesajeCabecera.objects.filter(estado="completo").order_by("-closed_at", "-folio")

    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(ppu__icontains=q) |
            Q(empresa__icontains=q) |
            Q(nombre_chofer__icontains=q)
        )

    page_obj = Paginator(qs, 30).get_page(request.GET.get("page") or 1)
    return render(request, "romana/tickets.html", {"page_obj": page_obj, "q": q})


# -------- Panel / Dashboard --------
def panel(request):
    balanza = Balanza.objects.first() or Balanza.objects.create(
        nombre="Balanza Principal", codigo="BAL-1"
    )
    IOEstado.objects.get_or_create(balanza=balanza)
    en_transito = PesajeCabecera.objects.filter(estado="en_transito").order_by("-created_at")
    return render(
        request,
        "romana/dashboard.html",
        {"balanza": balanza, "en_transito": en_transito, "peso_vivo": _peso_en_vivo(balanza)},
    )


def dashboard(request):
    return panel(request)


# -------- Crear Pesaje desde CamionRegistro --------
@require_http_methods(["POST"])
@transaction.atomic
def crear_desde_registro(request):
    form = CrearPesajeDesdeRegistroForm(request.POST)
    if not form.is_valid():
        messages.error(request, "; ".join([str(e) for e in form.errors.values()]))
        return redirect("romana:panel")

    reg = form.cleaned_data["registro"]
    balanza = form.cleaned_data["balanza"]
    modo = form.cleaned_data["modo"]
    ejes_req = _ejes_requeridos_por_modo(modo)

    if hasattr(reg, "pesaje"):
        messages.warning(request, f"El registro {reg.id} ya tiene Pesaje (Folio {reg.pesaje.folio}).")
        return redirect("romana:detalle", folio=reg.pesaje.folio)

    cab = PesajeCabecera.objects.create(
        registro_acceso=reg,
        balanza=balanza,
        modo=modo,
        ejes_requeridos=ejes_req,
        ppu=reg.ppu,
        empresa=reg.empresa,
        nombre_chofer=reg.nombre_chofer,
    )
    PesajeDetalle.objects.create(
        cabecera=cab,
        momento="entrada",
        eje_n=1,
        peso_kg=_peso_en_vivo(balanza),
        origen="api",
        usuario=request.user if request.user.is_authenticated else None,
    )
    messages.success(request, f"Pesaje creado (Folio {cab.folio}) para {reg.ppu} – modo {modo}.")
    return redirect("romana:detalle", folio=cab.folio)


# -------- Detalle y Capturas --------
def detalle(request, folio: int):
    cab = get_object_or_404(PesajeCabecera, pk=folio)
    form = CapturaEjeForm(
        initial={
            "momento": "entrada",
            "eje_n": 1 if cab.modo == "completo" else cab.detalles.filter(momento="entrada").count() + 1,
        }
    )
    return render(request, "romana/detalle.html", {"cab": cab, "form": form})


@require_http_methods(["POST"])
@transaction.atomic
def agregar_captura(request, folio: int):
    cab = get_object_or_404(PesajeCabecera, pk=folio)
    form = CapturaEjeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Formulario inválido.")
        return redirect("romana:detalle", folio=folio)

    momento = form.cleaned_data["momento"]
    eje_n = form.cleaned_data["eje_n"]
    peso = form.cleaned_data.get("peso") or _peso_en_vivo(cab.balanza)

    cnt = cab.detalles.filter(momento=momento).count()
    if cnt >= cab.ejes_requeridos and not cab.detalles.filter(momento=momento, eje_n=eje_n).exists():
        messages.warning(request, f"Ya tienes {cab.ejes_requeridos} ejes en {momento}. Actualiza un eje existente.")
        return redirect("romana:detalle", folio=folio)

    PesajeDetalle.objects.update_or_create(
        cabecera=cab,
        momento=momento,
        eje_n=eje_n,
        defaults={"peso_kg": int(peso), "usuario": request.user if request.user.is_authenticated else None},
    )
    messages.success(request, f"{momento} eje {eje_n} = {peso} kg.")
    return redirect("romana:detalle", folio=folio)


# -------- API Balanza --------
@require_http_methods(["POST"])
def api_balanza_update(request, codigo: str):
    peso = request.POST.get("peso") or request.GET.get("peso")
    try:
        peso = int(peso)
    except (TypeError, ValueError):
        return HttpResponseBadRequest("peso inválido")
    balanza, _ = Balanza.objects.get_or_create(codigo=codigo, defaults={"nombre": f"Balanza {codigo}"})
    balanza.set_weight(peso)
    return JsonResponse({"ok": True, "peso": balanza.last_weight, "at": balanza.last_update})


def api_balanza_last(request, codigo: str):
    balanza = get_object_or_404(Balanza, codigo=codigo)
    return JsonResponse({"peso": balanza.last_weight, "at": balanza.last_update})


# -------- API IO --------
def api_io_status(request, codigo: str):
    balanza = get_object_or_404(Balanza, codigo=codigo)
    io, _ = IOEstado.objects.get_or_create(balanza=balanza)
    return JsonResponse(
        {
            "sem_rojo": io.sem_rojo,
            "sem_amarillo": io.sem_amarillo,
            "sem_verde": io.sem_verde,
            "barrera_abierta": io.barrera_abierta,
            "impresora_online": io.impresora_online,
            "updated_at": io.updated_at,
        }
    )


@require_http_methods(["POST"])
def api_io_set(request, codigo: str):
    balanza = get_object_or_404(Balanza, codigo=codigo)
    io, _ = IOEstado.objects.get_or_create(balanza=balanza)

    def _b(v):
        return str(v).lower() in ("1", "true", "t", "on", "si", "sí", "yes")

    rojo = request.POST.get("rojo", request.GET.get("rojo"))
    ama = request.POST.get("amarillo", request.GET.get("amarillo"))
    ver = request.POST.get("verde", request.GET.get("verde"))
    bar = request.POST.get("barrera", request.GET.get("barrera"))
    changed = False
    if rojo is not None or ama is not None or ver is not None:
        if rojo is not None:
            io.sem_rojo = _b(rojo)
        if ama is not None:
            io.sem_amarillo = _b(ama)
        if ver is not None:
            io.sem_verde = _b(ver)
        changed = True
    if bar is not None:
        io.barrera_abierta = _b(bar)
        changed = True
    if changed:
        io.save(update_fields=["sem_rojo", "sem_amarillo", "sem_verde", "barrera_abierta", "updated_at"])
    return JsonResponse({"ok": True})
