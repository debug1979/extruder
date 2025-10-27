"""
Servicios de dominio para la app `abastecimiento`.

Aquí van las funciones reutilizables para:
 - crear un borrador (draft) y reservar el id (start_new_request)
 - obtener/validar un borrador del usuario (get_draft_for_user)
 - añadir/crear líneas a una cabecera a partir de meta_lines (add_lines_to_oc)
 - publicar un borrador (publish_draft) aplicando auto-approve o marcando PENDIENTE
 - wrappers para lock: acquire_lock/release_lock/touch_lock
 - utilidades de validación de aprobador

Estas funciones usan transacciones donde corresponde para mantener consistencia.
"""

from typing import List, Dict, Optional, Tuple
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.contrib.auth import get_user_model

from .models import (
    OrdenCompraCabecera, OrdenCompraLinea, PREFIJOS
)

User = get_user_model()


@transaction.atomic
def start_new_request(user: User,
                      responsable: Optional[User] = None,
                      prov_rut: str = '',
                      prov_nombre: str = '',
                      comentario: str = '') -> OrdenCompraCabecera:
    """
    Crea y devuelve una cabecera en estado BORRADOR.
    - Si no se pasa 'responsable', por simplicidad se usa el mismo solicitante.
    - Se ejecuta en transaction.atomic para que el id se reserve inmediatamente.
    """
    if responsable is None:
        responsable = user

    oc = OrdenCompraCabecera.objects.create(
        usuario_crea=user,
        solicitante=user,
        responsable=responsable,
        proveedor_rut=prov_rut or "",
        proveedor_nombre=prov_nombre or "",
        comentario=comentario or "",
        estado='BORRADOR',
    )
    return oc


def get_draft_for_user(user: User, oc_id: Optional[int]) -> Optional[OrdenCompraCabecera]:
    """
    Si oc_id es proporcionado y corresponde a un borrador del usuario, devuelve la cabecera.
    Si oc_id es None o no es válida para el usuario, devuelve None.
    """
    if not oc_id:
        return None
    try:
        oc = OrdenCompraCabecera.objects.select_related('solicitante').get(pk=oc_id)
    except OrdenCompraCabecera.DoesNotExist:
        return None
    if oc.solicitante_id != user.id:
        return None
    # Sólo permitimos editar borradores (política actual)
    if oc.estado != "BORRADOR":
        return None
    return oc


@transaction.atomic
def add_lines_to_oc(oc: OrdenCompraCabecera, lines: List[Dict]) -> Tuple[int, int]:
    """
    Reemplaza (o añade) líneas en la cabecera `oc` según la lista `lines`.
    - lines: lista de dicts con al menos 'kopr' y opcionalmente 'nokopr','ud','prefijo','cantidad'
    - Esta función elimina las líneas existentes y crea las nuevas (comportamiento sencillo).
    - Devuelve (created_count, skipped_duplicates)
    """
    # Normalizar y deduplicar por KOPR (case-insensitive), conservar primera ocurrencia
    seen = set()
    to_create = []
    duplicates = 0
    for ln in lines or []:
        kopr = (ln.get('kopr') or '').strip()
        if not kopr:
            continue
        k = kopr.upper()
        if k in seen:
            duplicates += 1
            continue
        seen.add(k)
        nokopr = ln.get('nokopr') or ''
        ud = ln.get('ud') or ''
        pref = (ln.get('prefijo') or 'MP')[:2].upper()
        if pref not in dict(PREFIJOS):
            pref = 'MP'
        try:
            cantidad = Decimal(str(ln.get('cantidad') or '0'))
        except Exception:
            cantidad = Decimal('0')
        to_create.append({
            'prefijo': pref,
            'kopr': kopr,
            'nokopr': nokopr,
            'ud': ud,
            'cantidad': cantidad,
        })

    # Replacing strategy: delete existing and bulk create new ones.
    # (Alternativa posible: diff + update/insert/delete para menor churn)
    OrdenCompraLinea.objects.filter(cabecera=oc).delete()

    created = 0
    objs = []
    for d in to_create:
        objs.append(OrdenCompraLinea(
            usuario_crea=oc.usuario_crea,
            cabecera=oc,
            prefijo=d['prefijo'],
            kopr=d['kopr'],
            nokopr=d['nokopr'],
            ud=d['ud'],
            cantidad=d['cantidad'],
        ))
        created += 1
    if objs:
        OrdenCompraLinea.objects.bulk_create(objs)

    # Garantizar que el campo fecha_modificacion/usuario_modifica se actualicen en la cabecera
    oc.usuario_modifica = oc.usuario_crea.id if getattr(oc, 'usuario_crea', None) else None
    oc.save(update_fields=['usuario_modifica', 'fecha_modificacion'])
    return created, duplicates


def validate_approver(approver_id: Optional[str]) -> Optional[User]:
    """
    Valida que approver_id corresponde a un usuario activo con perfil.can_approve.
    Devuelve el objeto User o None si inválido.
    """
    if not approver_id:
        return None
    try:
        uid = int(approver_id)
    except Exception:
        return None
    try:
        user = User.objects.get(pk=uid, is_active=True)
    except User.DoesNotExist:
        return None
    perfil = getattr(user, 'perfil', None)
    if not perfil or not getattr(perfil, 'can_approve', False):
        return None
    return user


@transaction.atomic
def publish_draft(oc: OrdenCompraCabecera,
                  user: User,
                  responsable: User,
                  prov_rut: str,
                  prov_nombre: str,
                  comentario: str,
                  meta_lines: List[Dict],
                  approver_user: Optional[User] = None) -> OrdenCompraCabecera:
    """
    Publica un borrador:
    - Actualiza campos de cabecera (responsable, proveedor, comentario)
    - Reemplaza líneas por las de meta_lines
    - Si solicitante tiene auto_approve, marca APROBADA; si no, deja PENDIENTE y (opcional) guarda requested approver
    - Devuelve la cabecera actualizada.
    """
    # Validaciones mínimas
    if oc.solicitante_id != user.id:
        raise PermissionError("Sólo el solicitante puede publicar su borrador.")

    if oc.estado != "BORRADOR":
        raise ValueError("Sólo se pueden publicar borradores.")

    # Actualizar cabecera
    oc.responsable = responsable
    oc.proveedor_rut = prov_rut or ''
    oc.proveedor_nombre = prov_nombre or ''
    oc.comentario = comentario or ''
    oc.usuario_modifica = user.id
    oc.save(update_fields=["responsable", "proveedor_rut", "proveedor_nombre", "comentario", "usuario_modifica", "fecha_modificacion"])

    # Añadir líneas
    created, duplicates = add_lines_to_oc(oc, meta_lines)

    # Intentar auto-approve
    if not oc.try_auto_approve(by_user=user):
        oc.estado = "PENDIENTE"
        oc.save(update_fields=["estado", "fecha_modificacion"])
        # Si se desea guardar approver solicitado, añadir lógica aquí (campo adicional en modelo)
        # p.ej. oc.requested_approver = approver_user; oc.save(update_fields=['requested_approver'])
    # else: try_auto_approve ya marcó la cabecera como APROBADA

    return oc


# -----------------------
# Wrappers para lock
# -----------------------
def acquire_lock(oc: OrdenCompraCabecera, user: User, ttl_seconds: int = None) -> bool:
    """
    Intenta adquirir el lock para `user`. Devuelve True si ok.
    """
    ttl = ttl_seconds if ttl_seconds is not None else None
    # Delegar al método del modelo; si ttl es None, usa DEFAULT_LOCK_TTL_SECONDS del modelo
    return oc.try_acquire_lock(user)


def release_lock(oc: OrdenCompraCabecera, user: Optional[User] = None) -> bool:
    """
    Libera el lock; si user dado, solo libera si user es owner.
    """
    return oc.release_lock(user)


def touch_lock(oc: OrdenCompraCabecera, user: User) -> bool:
    """
    Extiende el lock (heartbeat) si user es el owner.
    """
    return oc.touch_lock(user)