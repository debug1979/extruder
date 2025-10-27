# acceso/views.py
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.db.models import Count, Q
from datetime import date, timedelta
from django.utils.dateparse import parse_date
import json

from .models import CamionRegistro, PAISES_ISO, TIPO_MOVIMIENTO, TIPO_DOC
from .constants import (
    DOCS_POR_PAIS,
    TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO,
    TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA,
)


@login_required
def acceso_panel(request):
    """
    - GET: muestra formulario de ENTRADA y lista de registros abiertos.
    - POST: crea ENTRADA (CamionRegistro).
    """
    now = timezone.localtime()

    if request.method == "POST":
        # --- Crear ENTRADA ---
        fecha_ingreso = request.POST.get("fecha_ingreso")  # YYYY-MM-DD
        hora_ingreso  = request.POST.get("hora_ingreso")   # HH:MM
        tipo_mov      = request.POST.get("tipo_movimiento", "").strip().upper()

        doc_ingreso   = (request.POST.get("doc_ingreso") or "").strip()
        empresa       = (request.POST.get("empresa") or "").strip()
        nombre_chofer = (request.POST.get("nombre_chofer") or "").strip()
        ppu           = (request.POST.get("ppu") or "").strip().upper()

        pais_doc      = (request.POST.get("pais_doc") or "CL").strip().upper()
        tipo_doc      = (request.POST.get("tipo_doc") or "RUT").strip().upper()
        num_doc       = (request.POST.get("num_doc") or "").strip()
        observaciones = (request.POST.get("observaciones") or "").strip()

        # Regla: si el tipo requiere doc_ingreso
        if tipo_mov in TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO and not doc_ingreso:
            messages.error(request, "Debes indicar 'Doc. Ingreso' para ese tipo de movimiento.")
            return redirect("acceso:panel")

        # Impedir dos abiertos para misma PPU (la UniqueConstraint ya lo hace, pero avisamos más claro)
        existente = CamionRegistro.get_ultimo_abierto_por_ppu(ppu)
        if existente:
            messages.error(
                request,
                f"Ya existe un registro ABIERTO para la PPU {ppu} (ID {existente.id}). "
                f"Primero debes registrar su salida."
            )
            return redirect("acceso:panel")

        # Crear
        registro = CamionRegistro(
            fecha_ingreso=fecha_ingreso,
            hora_ingreso=hora_ingreso,
            tipo_movimiento=tipo_mov,
            doc_ingreso=doc_ingreso or None,
            empresa=empresa,
            nombre_chofer=nombre_chofer,
            ppu=ppu,
            pais_doc=pais_doc,
            tipo_doc=tipo_doc,
            num_doc=num_doc,
            observaciones=observaciones or None,
        )
        try:
            registro.full_clean()
            registro.save()
            messages.success(request, f"Entrada registrada (ID {registro.id}) para {registro.ppu}.")
        except Exception as e:
            messages.error(request, f"No se pudo registrar la entrada: {e}")

        return redirect("acceso:panel")

    # --- GET: render ---
    abiertos = CamionRegistro.objects.filter(fecha_salida__isnull=True, hora_salida__isnull=True).order_by("-id")

    context = {
        "now_date_iso": now.date().isoformat(),          # para input hidden
        "now_time_iso": now.strftime("%H:%M"),           # para input hidden
        "now_pretty":   now.strftime("%-d de %B de %Y"), # texto visible; no usa filtro date
        "tipos_mov":    TIPO_MOVIMIENTO,
        "paises":       PAISES_ISO,
        "tipos_doc":    TIPO_DOC,
        "abiertos":     abiertos,

        # JSON para JS (cadena segura con JSON válido)
        "docs_por_pais_json": json.dumps(DOCS_POR_PAIS),
        "requiere_doc_ingreso_json": json.dumps(sorted(list(TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO))),
        "requiere_doc_salida_json": json.dumps(sorted(list(TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA))),
    }
    return render(request, "acceso/panel.html", context)


@login_required
@require_POST
def registrar_salida(request):
    """
    POST con:
    - registro_id (int)
    - fecha_salida (YYYY-MM-DD)
    - hora_salida (HH:MM)
    - doc_salida (si corresponde por tipo de movimiento)
    """
    reg_id = request.POST.get("registro_id")
    registro = get_object_or_404(CamionRegistro, id=reg_id)

    fecha_salida = request.POST.get("fecha_salida")
    hora_salida  = request.POST.get("hora_salida")
    doc_salida   = (request.POST.get("doc_salida") or "").strip()

    # Regla: si tipo requiere doc_salida
    if registro.tipo_movimiento in TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA and not doc_salida:
        messages.error(request, "Debes indicar 'Doc. Salida' para ese tipo de movimiento.")
        return redirect("acceso:panel")

    registro.fecha_salida = fecha_salida
    registro.hora_salida  = hora_salida
    registro.doc_salida   = doc_salida or None

    try:
        registro.full_clean()
        registro.save()
        messages.success(request, f"Salida registrada para {registro.ppu} (ID {registro.id}).")
    except Exception as e:
        messages.error(request, f"No se pudo registrar la salida: {e}")

    return redirect("acceso:panel")



    
@login_required
def reporte_acceso(request):
    """
    Reporte con filtros y gráficos:
    - Filtros: fecha_desde, fecha_hasta, tipo_movimiento, empresa (contiene), ppu (contiene)
    - Gráficos: series diarias Entradas vs Salidas, distribución por tipo
    - Tabla: registros filtrados (últimos 200 por defecto)
    """

    # --- Defaults: últimos 30 días (local time) ---
    hoy_local = timezone.localdate()
    default_desde = hoy_local - timedelta(days=29)
    default_hasta = hoy_local

    # --- Lee filtros GET ---
    f_desde = parse_date(request.GET.get("fecha_desde") or "") or default_desde
    f_hasta = parse_date(request.GET.get("fecha_hasta") or "") or default_hasta
    tipo = (request.GET.get("tipo_movimiento") or "").strip().upper()
    empresa_q = (request.GET.get("empresa") or "").strip()
    ppu_q = (request.GET.get("ppu") or "").strip()

    # Sanitiza rango (asegura desde <= hasta)
    if f_desde > f_hasta:
        f_desde, f_hasta = f_hasta, f_desde

    # --- Query base por rango (entra si fecha_ingreso dentro del rango
    # y/o cuenta salidas por fecha_salida para el gráfico de salidas) ---
    qs_base = CamionRegistro.objects.all()

    # Para LISTA y Entradas: filtra por fecha_ingreso
    qs = qs_base.filter(fecha_ingreso__range=(f_desde, f_hasta))

    if tipo:
        qs = qs.filter(tipo_movimiento=tipo)
    if empresa_q:
        qs = qs.filter(empresa__icontains=empresa_q)
    if ppu_q:
        qs = qs.filter(ppu__icontains=ppu_q)

    # --- Métricas rápidas ---
    total_entradas = qs.count()
    total_salidas = qs.filter(fecha_salida__isnull=False).count()
    total_abiertos = qs.filter(fecha_salida__isnull=True).count()

    # --- Serie diaria Entradas (por fecha_ingreso) ---
    entradas_por_dia = (
        qs_base.filter(fecha_ingreso__range=(f_desde, f_hasta))
               .filter(Q(tipo_movimiento=tipo) if tipo else Q())
               .filter(Q(empresa__icontains=empresa_q) if empresa_q else Q())
               .filter(Q(ppu__icontains=ppu_q) if ppu_q else Q())
               .values("fecha_ingreso")
               .annotate(c=Count("id"))
               .order_by("fecha_ingreso")
    )

    # --- Serie diaria Salidas (por fecha_salida); aplica mismos filtros “no temporales” ---
    salidas_por_dia = (
        qs_base.filter(fecha_salida__range=(f_desde, f_hasta))
               .filter(Q(tipo_movimiento=tipo) if tipo else Q())
               .filter(Q(empresa__icontains=empresa_q) if empresa_q else Q())
               .filter(Q(ppu__icontains=ppu_q) if ppu_q else Q())
               .values("fecha_salida")
               .annotate(c=Count("id"))
               .order_by("fecha_salida")
    )

    # --- Normaliza a todos los días del rango (incluye ceros) ---
    def daterange(d1: date, d2: date):
        for n in range((d2 - d1).days + 1):
            yield d1 + timedelta(days=n)

    mapa_e = {r["fecha_ingreso"]: r["c"] for r in entradas_por_dia}
    mapa_s = {r["fecha_salida"]: r["c"] for r in salidas_por_dia}

    labels = []
    serie_entradas = []
    serie_salidas = []
    for d in daterange(f_desde, f_hasta):
        labels.append(d.isoformat())
        serie_entradas.append(mapa_e.get(d, 0))
        serie_salidas.append(mapa_s.get(d, 0))

    # --- Distribución por tipo (sobre entradas del rango/criterio) ---
    dist_tipo = (
        qs.values("tipo_movimiento")
          .annotate(c=Count("id"))
          .order_by("tipo_movimiento")
    )
    tipos_labels = []
    tipos_values = []
    mapa_tipo_verbose = dict(TIPO_MOVIMIENTO)  # {'MP':'Ingreso con materia prima',...}
    for r in dist_tipo:
        key = r["tipo_movimiento"]
        tipos_labels.append(mapa_tipo_verbose.get(key, key))
        tipos_values.append(r["c"])

    # --- Top empresas (opcional, por si quieres mostrar ranking) ---
    top_empresas = (
        qs.values("empresa")
          .annotate(c=Count("id"))
          .order_by("-c", "empresa")[:10]
    )

    # --- Registros en tabla (limit para no reventar) ---
    registros = (
        qs.select_related()
          .order_by("-fecha_ingreso", "-hora_ingreso", "-id")[:200]
    )

    # JSON seguro para el template (sin usar json_script para evitar dependencias)
    chart_data = {
        "labels": labels,
        "entradas": serie_entradas,
        "salidas": serie_salidas,
        "tipos_labels": tipos_labels,
        "tipos_values": tipos_values,
    }
    chart_data_json = json.dumps(chart_data)

    context = {
        "fecha_desde": f_desde.isoformat(),
        "fecha_hasta": f_hasta.isoformat(),
        "tipo_seleccionado": tipo,
        "empresa_q": empresa_q,
        "ppu_q": ppu_q,

        "tipos_mov": TIPO_MOVIMIENTO,

        "total_entradas": total_entradas,
        "total_salidas": total_salidas,
        "total_abiertos": total_abiertos,

        "top_empresas": top_empresas,
        "registros": registros,

        "chart_data_json": chart_data_json,
    }
    return render(request, "acceso/reporte.html", context)
