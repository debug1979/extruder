from django.conf import settings
from django.db import models
from django.utils import timezone
from django.db.models import Q
from datetime import timedelta

from usuario.models import ClaseModelo, Usuario

PREFIJOS = (("PF","PF"),("MP","MP"),("IN","IN"),("EN","EN"))
# Añadido BORRADOR como estado posible para crear la solicitud inmediatamente (draft)
ESTADOS_OC = (("BORRADOR", "Borrador"),
              ("PENDIENTE","Pendiente"),
              ("APROBADA","Aprobada"),
              ("RECHAZADA","Rechazada"),
              ("CERRADA","Cerrada"))
ESTADOS_LINEA = (("ABIERTA","Abierta"),("PARCIAL","Parcial"),("CERRADA","Cerrada"))
TIPOS_EVT = (("COORDINACION","Coordinación"),("RECEPCION","Recepción"),
             ("AJUSTE","Ajuste"),("NOTA","Nota"))

# Tiempo por defecto del lock en segundos (TTL). Se puede sobrescribir en métodos.
DEFAULT_LOCK_TTL_SECONDS = 300  # 5 minutos


class OrdenCompraCabecera(ClaseModelo):
    solicitante  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="oc_creadas")
    responsable  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="oc_asignadas")
    proveedor_rut   = models.CharField(max_length=20, blank=True)
    proveedor_nombre= models.CharField(max_length=255, blank=True)
    estado       = models.CharField(max_length=20, choices=ESTADOS_OC, default="PENDIENTE")
    approved_by  = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="oc_aprobadas")
    approved_at  = models.DateTimeField(null=True, blank=True)
    fecha_compromiso = models.DateField(null=True, blank=True)
    comentario   = models.TextField(blank=True)

    # Campos para control de "checkout/lock" de edición
    locked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="oc_locks")
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return f"OC #{self.id} ({self.estado})"

    def try_auto_approve(self, by_user=None):
        user_to_check = by_user or self.solicitante
        perfil = getattr(user_to_check, "perfil", None)
        if perfil and getattr(perfil, "auto_approve", False):
            self.estado = "APROBADA"
            self.approved_by = user_to_check
            self.approved_at = timezone.now()
            self.save(update_fields=["estado","approved_by","approved_at","fecha_modificacion","usuario_modifica"])
            return True
        return False

    def approve(self, approver_user: Usuario):
        self.estado = "APROBADA"
        self.approved_by = approver_user
        self.approved_at = timezone.now()
        self.usuario_modifica = approver_user.id
        self.save(update_fields=["estado","approved_by","approved_at","usuario_modifica","fecha_modificacion"])

    def reject(self, approver_user: Usuario):
        self.estado = "RECHAZADA"
        self.approved_by = approver_user
        self.approved_at = timezone.now()
        self.usuario_modifica = approver_user.id
        self.save(update_fields=["estado","approved_by","approved_at","usuario_modifica","fecha_modificacion"])

    @property
    def total_lineas(self):
        return self.lineas.count()

    def cerrar_si_corresponde(self):
        if self.lineas.exists() and not self.lineas.exclude(estado="CERRADA").exists():
            self.estado = "CERRADA"
            self.save(update_fields=["estado","fecha_modificacion"])

    # --------------------------
    # Lock (checkout) helpers
    # --------------------------
    def lock_expired(self, ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
        """
        True si no hay lock o el lock actual expiró.
        """
        if not self.locked_at:
            return True
        return self.locked_at < (timezone.now() - timedelta(seconds=ttl_seconds))

    def is_locked(self, ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
        """
        True si existe un lock no-expirado.
        """
        return not self.lock_expired(ttl_seconds)

    def locked_by_user(self):
        return self.locked_by

    def try_acquire_lock(self, user, ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
        """
        Intento atómico de adquirir el lock para `user`.
        Devuelve True si se adquirió el lock (incluye el caso en que `user` ya era el owner).
        Usa un update con condiciones para que la operación sea segura frente a concurrencia.
        """
        expiry_cutoff = timezone.now() - timedelta(seconds=ttl_seconds)
        updated = OrdenCompraCabecera.objects.filter(pk=self.pk).filter(
            Q(locked_by__isnull=True) | Q(locked_at__lt=expiry_cutoff) | Q(locked_by=user)
        ).update(locked_by=user, locked_at=timezone.now())
        if updated:
            # refrescar campos de instancia si se llamó sobre instancia ya cargada
            try:
                self.refresh_from_db(fields=['locked_by', 'locked_at'])
            except Exception:
                pass
            return True
        return False

    def release_lock(self, user=None) -> bool:
        """
        Libera el lock. Si `user` es provisto, sólo libera si `user` es el owner actual.
        Si `user` es None, se libera incondicionalmente (usar con cuidado, por ejemplo endpoints administrativos).
        Devuelve True si se liberó.
        """
        qs = OrdenCompraCabecera.objects.filter(pk=self.pk)
        if user is not None:
            qs = qs.filter(locked_by=user)
        updated = qs.update(locked_by=None, locked_at=None)
        if updated:
            try:
                self.refresh_from_db(fields=['locked_by', 'locked_at'])
            except Exception:
                pass
            return True
        return False

    def touch_lock(self, user, ttl_seconds: int = DEFAULT_LOCK_TTL_SECONDS) -> bool:
        """
        Extiende (heartbeat) el lock si `user` es el owner. Devuelve True si se actualizó.
        """
        updated = OrdenCompraCabecera.objects.filter(pk=self.pk, locked_by=user).update(locked_at=timezone.now())
        if updated:
            try:
                self.refresh_from_db(fields=['locked_at'])
            except Exception:
                pass
            return True
        return False


class OrdenCompraLinea(ClaseModelo):
    cabecera = models.ForeignKey(OrdenCompraCabecera, on_delete=models.CASCADE, related_name="lineas")
    prefijo  = models.CharField(max_length=2, choices=PREFIJOS)
    kopr     = models.CharField(max_length=20)
    nokopr   = models.CharField(max_length=255)
    ud       = models.CharField(max_length=5, blank=True)
    cantidad = models.DecimalField(max_digits=14, decimal_places=3)
    cantidad_recibida = models.DecimalField(max_digits=14, decimal_places=3, default=0)
    estado   = models.CharField(max_length=10, choices=ESTADOS_LINEA, default="ABIERTA")

    class Meta:
        ordering = ["id"]
        # index útil para búsquedas/validaciones de duplicados por cabecera + kopr
        indexes = [
            models.Index(fields=['cabecera', 'kopr'], name='oc_linea_cab_kopr_idx'),
        ]

    def __str__(self):
        return f"{self.kopr} x {self.cantidad} ({self.estado})"

    def aplicar_recepcion(self, cantidad, usuario: Usuario, nota=""):
        cantidad = cantidad or 0
        self.cantidad_recibida = (self.cantidad_recibida or 0) + cantidad
        self.estado = "CERRADA" if self.cantidad_recibida >= self.cantidad else ("PARCIAL" if self.cantidad_recibida > 0 else "ABIERTA")
        self.usuario_modifica = usuario.id if usuario else None
        self.save(update_fields=["cantidad_recibida","estado","usuario_modifica","fecha_modificacion"])
        OrdenCompraSeguimiento.objects.create(
            usuario_crea=usuario, cabecera=self.cabecera, linea=self,
            tipo="RECEPCION", cantidad=cantidad, observacion=nota
        )
        self.cabecera.cerrar_si_corresponde()


class OrdenCompraSeguimiento(ClaseModelo):
    cabecera = models.ForeignKey(OrdenCompraCabecera, on_delete=models.CASCADE, related_name="seguimientos")
    linea    = models.ForeignKey(OrdenCompraLinea, on_delete=models.SET_NULL, null=True, blank=True, related_name="seguimientos")
    tipo     = models.CharField(max_length=20, choices=TIPOS_EVT)
    fecha_evento = models.DateTimeField(default=timezone.now)
    fecha_entrega = models.DateField(null=True, blank=True)   # para coordinación
    cantidad = models.DecimalField(max_digits=14, decimal_places=3, null=True, blank=True)  # para recepción/ajuste
    observacion = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha_evento","-id"]

    def __str__(self):
        base = f"OC #{self.cabecera_id} {self.tipo}"
        return f"{base} L{self.linea_id}" if self.linea_id else base

SolicitudOC = OrdenCompraLinea
SolicitudOCCabecera = OrdenCompraCabecera