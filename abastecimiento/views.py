import re
import json
import logging
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.db import connections, transaction
from django.http import (
    JsonResponse, HttpResponseBadRequest, HttpResponseForbidden
)
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .models import (
    OrdenCompraCabecera, OrdenCompraLinea, OrdenCompraSeguimiento, PREFIJOS
)

logger = logging.getLogger(__name__)

# ------------------------ util SQL ------------------------
_IDENT = re.compile(r"^[A-Za-z0-9_]+$")
def _safe_ident(v, default):
    v = (v or default).strip()
    return v if _IDENT.match(v) else default

def _dictfetchall(cursor):
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]

# ------------------------ APIs productos/proveedores (MSSQL) ------------------------
@login_required
def api_proveedores_producto(request):
    kopr = (request.GET.get("kopr") or "").strip()
    if not kopr:
        return JsonResponse({"error": "kopr requerido"}, status=400)

    db = _safe_ident(request.GET.get("db"), "ALLENDE_HNOS")
    schema = _safe_ident(request.GET.get("schema"), "dbo")

    tbl_dd = f"[{db}].[{schema}].[MAEDDO]"
    tbl_en = f"[{db}].[{schema}].[MAEEN]"
    tbl_pr = f"[{db}].[{schema}].[MAEPR]"
    tbl_do = f"[{db}].[{schema}].[MAEEDO]"

    sql = f"""
    SELECT
      RTRIM(LTRIM(d.ENDO))                AS rut,
      RTRIM(LTRIM(e.NOKOEN))              AS proveedor,
      RTRIM(LTRIM(pr.KOPR))               AS codigo,
      MAX(RTRIM(LTRIM(d.NOKOPR)))         AS descripcion,
      oa.FEEMDO_ULT                       AS fecha_ult,
      oa.PRECIO_ULT                       AS precio_ult,
      COUNT(*)                            AS veces
    FROM {tbl_dd} AS d
    JOIN {tbl_en} AS e
      ON RTRIM(LTRIM(d.ENDO))  = RTRIM(LTRIM(e.KOEN))
    LEFT JOIN {tbl_pr} AS pr
      ON RTRIM(LTRIM(d.KOPRCT)) = RTRIM(LTRIM(pr.KOPR))
    OUTER APPLY (
      SELECT TOP (1)
             edo.FEEMDO       AS FEEMDO_ULT,
             det.PPPRNE       AS PRECIO_ULT
      FROM {tbl_dd} det
      JOIN {tbl_do} edo
        ON edo.IDMAEEDO = det.IDMAEEDO
      WHERE RTRIM(LTRIM(det.KOPRCT)) = RTRIM(LTRIM(d.KOPRCT))
        AND RTRIM(LTRIM(edo.ENDO))   = RTRIM(LTRIM(d.ENDO))
        AND UPPER(RTRIM(LTRIM(edo.TIDO))) = 'FCC'
      ORDER BY edo.FEEMDO DESC, edo.IDMAEEDO DESC
    ) oa
    WHERE UPPER(RTRIM(LTRIM(d.TIDO))) IN ('FCC')
      AND RTRIM(LTRIM(d.KOPRCT)) = %s
    GROUP BY
      RTRIM(LTRIM(d.ENDO)), RTRIM(LTRIM(e.NOKOEN)),
      RTRIM(LTRIM(pr.KOPR)), oa.FEEMDO_ULT, oa.PRECIO_ULT
    ORDER BY proveedor;
    """
    try:
        with connections["mssql"].cursor() as c:
            c.execute(sql, [kopr])
            cols = [c[0] for c in c.description]
            rows = [dict(zip(cols, r)) for r in c.fetchall()]
        return JsonResponse({"items": rows})
    except Exception:
        logger.exception("api_proveedores_producto error kopr=%s", kopr)
        return JsonResponse({"error": "error interno"}, status=500)


@login_required
def api_buscar_producto(request):
    q = (request.GET.get("q") or "").strip()
    pref = (request.GET.get("pref") or "MP").strip().upper()
    provider = (request.GET.get("provider") or "").strip()
    try:
        limit = max(1, min(int(request.GET.get("limit") or 100), 500))
    except (TypeError, ValueError):
        limit = 100

    db = _safe_ident(request.GET.get("db"), "ALLENDE_HNOS")
    schema = _safe_ident(request.GET.get("schema"), "dbo")
    tbl_pr = f"[{db}].[{schema}].[MAEPR]"
    tbl_dd = f"[{db}].[{schema}].[MAEDDO]"

    if pref not in {"PF","MP","IN","EN"}:
        pref = "MP"

    where = ["UPPER(RTRIM(KOPR)) LIKE %s"]
    params = [f"{pref}%"]

    if q:
        where.append("(RTRIM(KOPR) LIKE %s OR RTRIM(NOKOPR) LIKE %s)")
        like = f"%{q}%"
        params += [like, like]

    if provider:
        where.append(f"""
            EXISTS (
              SELECT 1 FROM {tbl_dd} d
              WHERE RTRIM(LTRIM(d.KOPRCT)) = RTRIM(LTRIM({tbl_pr}.KOPR))
                AND RTRIM(LTRIM(d.ENDO)) = %s
                AND UPPER(RTRIM(LTRIM(d.TIDO))) IN ('OCC','FCC')
            )
        """)
        params.append(provider)

    sql = f"""
        SELECT TOP {limit}
               RTRIM(KOPR) AS KOPR,
               RTRIM(NOKOPR) AS NOKOPR,
               UD01PR, UD02PR
        FROM {tbl_pr}
        WHERE {" AND ".join(where)}
        ORDER BY KOPR
    """
    try:
        with connections["mssql"].cursor() as c:
            c.execute(sql, tuple(params))
            return JsonResponse({"items": _dictfetchall(c)})
    except Exception:
        logger.exception("api_buscar_producto")
        return JsonResponse({"error": "error interno"}, status=500)

@login_required
def api_producto_detalle(request):
    kopr = (request.GET.get("kopr") or "").strip()
    if not kopr:
        return HttpResponseBadRequest("kopr requerido")

    db = _safe_ident(request.GET.get("db"), "ALLENDE_HNOS")
    schema = _safe_ident(request.GET.get("schema"), "dbo")
    tbl_pr = f"[{db}].[{schema}].[MAEPR]"
    tbl_st = f"[{db}].[{schema}].[MAEST]"

    sql = f"""
        SELECT RTRIM(p.KOPR) AS KOPR,
               RTRIM(p.NOKOPR) AS NOKOPR,
               p.UD01PR, p.UD02PR, p.PESOUBIC,
               RTRIM(s.KOSU) AS KOSU, RTRIM(s.KOBO) AS KOBO,
               s.STFI1, s.STFI2
        FROM {tbl_pr} p
        LEFT JOIN {tbl_st} s ON RTRIM(s.KOPR)=RTRIM(p.KOPR)
        WHERE RTRIM(p.KOPR)=?
        ORDER BY RTRIM(s.KOBO), RTRIM(s.KOSU)
    """
    try:
        with connections["mssql"].cursor() as c:
            c.execute(sql, [kopr])
            return JsonResponse({"items": _dictfetchall(c)})
    except Exception:
        logger.exception("api_producto_detalle")
        return JsonResponse({"error": "error interno"}, status=500)

# ------------------------ Crear OC con líneas ------------------------
@login_required
@transaction.atomic
def solicitar_oc(request):
    User = get_user_model()
    if request.method != "POST":
        responsables = User.objects.filter(is_active=True).order_by("first_name","username")
        approvers = User.objects.filter(is_active=True, perfil__can_approve=True).order_by("first_name","username")

        # --- exponer en el contexto si el usuario tiene auto-aprobación ---
        perfil = getattr(request.user, "perfil", None)

        # detección robusta del flag de auto-aprobación (intenta varios nombres comunes)
        user_auto_approve = False
        if perfil:
            user_auto_approve = bool(
                getattr(perfil, "auto_approve", False) or
                getattr(perfil, "autoapprove", False) or
                getattr(perfil, "auto_approves", False) or
                getattr(perfil, "autoApprove", False)
            )

        # nombre de rol/etiqueta para mostrar en el aviso (opcional)
        user_role_name = ""
        try:
            user_role_name = getattr(perfil, "tipo").nombre if getattr(perfil, "tipo", None) else ""
        except Exception:
            user_role_name = ""

        return render(request, "abastecimiento/solicitar_oc.html", {
            "responsables": responsables,
            "approvers": approvers,
            "user_auto_approve": user_auto_approve,
            "user_role_name": user_role_name,
        })

    responsable_id = request.POST.get("responsable")
    comentario     = request.POST.get("comentario") or ""
    prov_rut       = (request.POST.get("prov_rut") or "").strip()
    prov_nombre    = (request.POST.get("prov_nombre") or "").strip()
    meta_lines     = request.POST.get("meta_lines")

    # recomputar user_auto_approve para la rama POST
    perfil = getattr(request.user, "perfil", None)
    user_auto_approve = False
    if perfil:
        user_auto_approve = bool(
            getattr(perfil, "auto_approve", False) or
            getattr(perfil, "autoapprove", False) or
            getattr(perfil, "auto_approves", False) or
            getattr(perfil, "autoApprove", False)
        )

    # Si el usuario NO tiene auto-aprobación, validar que se seleccionó un aprobador válido
    if not user_auto_approve:
        approver_id = (request.POST.get("approver") or "").strip()
        if not approver_id:
            messages.error(request, "Seleccione el aprobador.")
            return redirect("abastecimiento:solicitar_oc")
        approver_user = User.objects.filter(pk=approver_id, is_active=True).first()
        if not approver_user or not getattr(getattr(approver_user, "perfil", None), "can_approve", False):
            messages.error(request, "Aprobador inválido.")
            return redirect("abastecimiento:solicitar_oc")
    else:
        approver_user = None

    if not responsable_id or not meta_lines:
        messages.error(request, "Responsable y líneas son obligatorios.")
        return redirect("abastecimiento:solicitar_oc")

    responsable = User.objects.filter(pk=responsable_id).first()
    if not responsable:
        messages.error(request, "Responsable inválido.")
        return redirect("abastecimiento:solicitar_oc")

    try:
        lines = json.loads(meta_lines)
    except Exception:
        messages.error(request, "Formato de líneas inválido.")
        return redirect("abastecimiento:solicitar_oc")

    # Deduplicar líneas por kopr (case-insensitive). Conservamos la primera ocurrencia.
    seen = set()
    deduped_lines = []
    duplicates = 0
    for ln in lines:
        kopr = (ln.get("kopr") or "").strip()
        if not kopr:
            continue
        k = kopr.upper()
        if k in seen:
            duplicates += 1
            continue
        seen.add(k)
        deduped_lines.append(ln)

    if not deduped_lines:
        messages.error(request, "No hay líneas válidas para crear (posiblemente todas eran duplicados).")
        return redirect("abastecimiento:solicitar_oc")

    oc = OrdenCompraCabecera.objects.create(
        usuario_crea=request.user,
        solicitante=request.user,
        responsable=responsable,
        proveedor_rut=prov_rut,
        proveedor_nombre=prov_nombre,
        comentario=comentario,
    )

    creadas = 0
    for ln in deduped_lines:
        kopr = (ln.get("kopr") or "").strip()
        if not kopr:
            continue
        pref = (ln.get("prefijo") or "MP").upper()[:2]
        if pref not in dict(PREFIJOS):
            pref = "MP"
        ud  = (ln.get("ud") or "").strip()
        try:
            cantidad = Decimal(str(ln.get("cantidad") or "0"))
        except Exception:
            cantidad = Decimal("0")
        OrdenCompraLinea.objects.create(
            usuario_crea=request.user,
            cabecera=oc, prefijo=pref, kopr=kopr, nokopr=(ln.get("nokopr") or ""),
            ud=ud, cantidad=cantidad
        )
        creadas += 1

    # Si el solicitante tiene auto-aprobación, try_auto_approve marcará la OC como aprobada
    oc.try_auto_approve(by_user=request.user)

    # Mensajes al usuario: líneas creadas y duplicados omitidos (si los hubo)
    msg = f"OC #{oc.id} creada con {creadas} línea(s)."
    if duplicates:
        msg += f" Se omitieron {duplicates} línea(s) duplicadas."
    messages.success(request, msg)

    return redirect("abastecimiento:detalle_oc", oc_id=oc.id)

# ------------------------ Listar / Detalle OC ------------------------
@login_required
def ocs_lista(request):
    qs = (OrdenCompraCabecera.objects
          .select_related("solicitante","responsable","approved_by")
          .order_by("-fecha_creacion"))
    estado = (request.GET.get("estado") or "").upper()
    if estado in {"PENDIENTE","APROBADA","RECHAZADA","CERRADA"}:
        qs = qs.filter(estado=estado)
    return render(request, "abastecimiento/solicitudes_lista.html", {"items": qs, "estado": estado})

@login_required
def detalle_oc(request, oc_id):
    oc = get_object_or_404(
        OrdenCompraCabecera.objects.select_related("solicitante","responsable","approved_by")
        .prefetch_related("lineas","seguimientos"),
        pk=oc_id
    )
    return render(request, "abastecimiento/oc_detalle.html", {"oc": oc})

# ------------------------ Aprobación OC ------------------------
@login_required
def aprobar_oc(request, oc_id):
    if request.method != "POST":
        return HttpResponseBadRequest("POST requerido.")
    oc = get_object_or_404(OrdenCompraCabecera, pk=oc_id)

    perfil = getattr(request.user, "perfil", None)
    if not perfil or not getattr(perfil, "can_approve", False):
        return HttpResponseForbidden("Sin permiso para aprobar/rechazar.")

    action = (request.POST.get("action") or "").strip().lower()
    if action == "approve":
        oc.approve(request.user)
        msg = "aprobada"
    elif action == "reject":
        oc.reject(request.user)
        msg = "rechazada"
    else:
        return HttpResponseBadRequest("Acción inválida.")

    messages.success(request, f"OC #{oc.id} {msg}.")
    return redirect("abastecimiento:detalle_oc", oc_id=oc.id)

@login_required
def aprobar_oc_api(request, oc_id):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=400)
    oc = get_object_or_404(OrdenCompraCabecera, pk=oc_id)
    perfil = getattr(request.user, "perfil", None)
    if not perfil or not getattr(perfil, "can_approve", False):
        return JsonResponse({"error": "forbidden"}, status=403)

    try:
        if request.content_type and request.content_type.startswith("application/json"):
            action = (json.loads(request.body.decode("utf-8") or "{}").get("action") or "").strip().lower()
        else:
            action = (request.POST.get("action") or "").strip().lower()
    except Exception:
        return JsonResponse({"error": "invalid payload"}, status=400)

    if action == "approve":
        oc.approve(request.user)
    elif action == "reject":
        oc.reject(request.user)
    else:
        return JsonResponse({"error": "invalid action"}, status=400)

    return JsonResponse({
        "ok": True,
        "id": oc.id,
        "estado": oc.estado,
        "approved_by": oc.approved_by.get_full_name() if oc.approved_by else "",
        "approved_at": oc.approved_at.isoformat() if oc.approved_at else "",
    })

# ------------------------ Coordinación y Recepción ------------------------
@login_required
def coordinar_entrega(request, oc_id):
    if request.method != "POST":
        return HttpResponseBadRequest("POST requerido.")
    oc = get_object_or_404(OrdenCompraCabecera, pk=oc_id)
    fecha = request.POST.get("fecha")  # YYYY-MM-DD
    nota  = request.POST.get("nota","")
    OrdenCompraSeguimiento.objects.create(
        usuario_crea=request.user, cabecera=oc, tipo="COORDINACION",
        fecha_entrega=fecha, observacion=nota
    )
    oc.fecha_compromiso = fecha or None
    oc.usuario_modifica = request.user.id
    oc.save(update_fields=["fecha_compromiso","usuario_modifica","fecha_modificacion"])
    messages.success(request, "Coordinación registrada.")
    return redirect("abastecimiento:detalle_oc", oc_id=oc.id)

@login_required
def recibir_linea(request, linea_id):
    if request.method != "POST":
        return HttpResponseBadRequest("POST requerido.")
    ln = get_object_or_404(OrdenCompraLinea.objects.select_related("cabecera"), pk=linea_id)
    try:
        qty = Decimal(str(request.POST.get("cantidad") or "0"))
    except Exception:
        return HttpResponseBadRequest("Cantidad inválida")
    nota = request.POST.get("nota","")
    ln.aplicar_recepcion(qty, request.user, nota)
    messages.success(request, "Recepción aplicada.")
    return redirect("abastecimiento:detalle_oc", oc_id=ln.cabecera_id)

# ------------------------ Join MAEPR ⋂ MAEST (consulta rápida) ------------------------
@login_required
def maepr_join(request):
    db = _safe_ident(request.GET.get("db"), "ALLENDE_HNOS")
    schema = _safe_ident(request.GET.get("schema"), "dbo")
    try:
        limit = max(1, min(int(request.GET.get("limit") or 50), 500))
    except (ValueError, TypeError):
        limit = 50
    prefixes = [p.strip().upper() for p in (request.GET.get("prefixes") or "MP,IN,PF,EN").split(",") if p.strip()]
    q = (request.GET.get("q") or "").strip()

    tbl_pr = f"[{db}].[{schema}].[MAEPR]"
    tbl_st = f"[{db}].[{schema}].[MAEST]"

    where = []
    params = []
    if prefixes:
        where.append("(" + " OR ".join(["UPPER(RTRIM(p.KOPR)) LIKE %s"] * len(prefixes)) + ")")
        params += [f"{p}%" for p in prefixes]
    if q:
        where.append("(p.NOKOPR LIKE %s OR p.KOPR LIKE %s)")
        like = f"%{q}%"
        params += [like, like]
    where_sql = " AND ".join(where) if where else "1=1"

    sql = f"""
        SELECT TOP {limit}
               RTRIM(p.KOPR) AS KOPR, RTRIM(p.NOKOPR) AS NOKOPR,
               p.UD01PR, p.UD02PR, p.PESOUBIC,
               RTRIM(s.KOSU) AS KOSU, RTRIM(s.KOBO) AS KOBO, s.STFI1, s.STFI2
        FROM {tbl_pr} p
        INNER JOIN {tbl_st} s ON RTRIM(s.KOPR)=RTRIM(p.KOPR)
        WHERE {where_sql}
        ORDER BY p.KOPR
    """
    with connections["mssql"].cursor() as c:
        c.execute(sql, tuple(params))
        cols = [col[0] for col in c.description]
        rows = c.fetchall()

    return render(
        request, "abastecimiento/maepr_join.html",
        {"cols": cols, "rows": rows, "from_join": f"{tbl_pr} ⋂ {tbl_st}",
         "limit": limit, "prefixes": ",".join(prefixes), "q": q}
    )