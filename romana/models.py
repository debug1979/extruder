from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

class PesajeItem(models.Model):
    """
    Ítems (productos) asociados a un pesaje.
    Permite que un mismo camión traiga/saque múltiples productos.
    """
    UNIDADES = (
        ("kg", "Kilogramos"),
        ("und", "Unidad(es)"),
        ("m3", "Metro cúbico"),
        ("lt", "Litros"),
    )
    TIPO = (
        ("entrada", "Entrada"),
        ("salida", "Salida"),
    )

    cabecera = models.ForeignKey(
        'PesajeCabecera',
        on_delete=models.CASCADE,
        related_name="items",
    )
    tipo = models.CharField(max_length=10, choices=TIPO, default="entrada")
    descripcion = models.CharField(max_length=160)              # libre: p.ej. "Pallet de Harina"
    sku = models.CharField(max_length=60, blank=True)           # opcional
    unidad = models.CharField(max_length=10, choices=UNIDADES, default="kg")
    cantidad = models.DecimalField(max_digits=12, decimal_places=3, default=0)

    # Si quieres “amarrar” al peso neto, puedes usarlo para repartir:
    peso_asignado_kg = models.IntegerField(null=True, blank=True)  # opcional

    observacion = models.CharField(max_length=200, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Ítem de pesaje"
        verbose_name_plural = "Ítems de pesaje"
        ordering = ["id"]

    def __str__(self):
        return f"{self.cabecera.folio} - {self.tipo} - {self.descripcion}"

class Balanza(models.Model):
    """
    Representa una balanza física. Mantiene el último peso leído para mostrar en vivo.
    Un proceso externo (lector RS-232) va actualizando last_weight vía API.
    """
    nombre = models.CharField(max_length=80, default="Balanza Principal")
    codigo = models.CharField(max_length=40, unique=True, default="BAL-1")

    last_weight = models.IntegerField(default=0, help_text="Último peso leído (kg)")
    last_update = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Balanza"
        verbose_name_plural = "Balanzas"
        ordering = ["codigo"]
        indexes = [
            models.Index(fields=["codigo"]),
        ]

    def __str__(self) -> str:
        return f"{self.nombre} ({self.codigo})"

    def set_weight(self, kg: int) -> None:
        """Actualiza el peso en vivo (desde API)."""
        self.last_weight = max(0, int(kg))
        self.last_update = timezone.now()
        self.save(update_fields=["last_weight", "last_update"])


class PesajeCabecera(models.Model):
    """
    Cabecera del pesaje para una visita de camión (CamionRegistro).
    OneToOne con acceso.CamionRegistro para no duplicar la visita del portón.
    Denormaliza PPU/empresa/chofer para reportes rápidos.
    """
    MODO = (
        ("completo", "Completo (1 eje)"),
        ("parcial", "Parcial (2 ejes)"),
    )
    ESTADO = (
        ("en_transito", "En tránsito"),
        ("completo", "Completado"),
        ("anulado", "Anulado"),
    )

    folio = models.BigAutoField(primary_key=True)

    # Relación 1:1 con la visita del portón (acceso)
    registro_acceso = models.OneToOneField(
        "acceso.CamionRegistro",
        on_delete=models.PROTECT,
        related_name="pesaje",
        help_text="Visita del camión (entrada/salida) registrada en ACCESO.",
    )

    balanza = models.ForeignKey(Balanza, on_delete=models.PROTECT)
    modo = models.CharField(max_length=10, choices=MODO, default="completo")
    ejes_requeridos = models.PositiveIntegerField(
        default=1,
        help_text="1 para completo, 2 para parcial (se ajusta automáticamente según modo).",
    )

    # Datos denormalizados (se copian desde registro_acceso al crear)
    ppu = models.CharField(max_length=10, db_index=True)
    empresa = models.CharField(max_length=120)
    nombre_chofer = models.CharField(max_length=120)

    # Totales (se recalculan desde el detalle)
    entrada_total_kg = models.IntegerField(null=True, blank=True)
    salida_total_kg = models.IntegerField(null=True, blank=True)
    neto_kg = models.IntegerField(null=True, blank=True)

    estado = models.CharField(max_length=15, choices=ESTADO, default="en_transito")
    created_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    observacion = models.CharField(max_length=240, blank=True)

    class Meta:
        verbose_name = "Pesaje"
        verbose_name_plural = "Pesajes"
        ordering = ["-created_at", "-folio"]
        indexes = [
            models.Index(fields=["estado"]),
            models.Index(fields=["ppu", "estado"]),
        ]

    def __str__(self) -> str:
        return f"Folio {self.folio} – {self.ppu} ({self.estado})"

    # ---------- Helpers de negocio ----------
    @property
    def en_transito(self) -> bool:
        return self.estado == "en_transito"

    @property
    def entrada_completa(self) -> bool:
        return self.detalles.filter(momento="entrada").count() >= self.ejes_requeridos

    @property
    def salida_completa(self) -> bool:
        return self.detalles.filter(momento="salida").count() >= self.ejes_requeridos

    def _sum(self, momento: str) -> int:
        return sum(self.detalles.filter(momento=momento).values_list("peso_kg", flat=True))

    def recomputar_totales(self, save: bool = True) -> None:
        """
        Recalcula entrada_total_kg, salida_total_kg y neto_kg desde el detalle.
        """
        total_in = self._sum("entrada")
        total_out = self._sum("salida")

        self.entrada_total_kg = total_in if total_in > 0 else None
        self.salida_total_kg = total_out if total_out > 0 else None

        if self.entrada_total_kg is not None and self.salida_total_kg is not None:
            self.neto_kg = self.salida_total_kg - self.entrada_total_kg
        else:
            self.neto_kg = None

        if save:
            self.save(update_fields=["entrada_total_kg", "salida_total_kg", "neto_kg"])

    def cerrar_si_corresponde(self) -> None:
        """
        Si ya se completaron los ejes de entrada y salida, cierra el pesaje automáticamente.
        """
        if self.en_transito and self.entrada_completa and self.salida_completa:
            self.estado = "completo"
            self.closed_at = timezone.now()
            # neto_kg ya queda calculado por recomputar_totales() desde el detalle
            self.save(update_fields=["estado", "closed_at", "entrada_total_kg", "salida_total_kg", "neto_kg"])

    # ---------- Integridad mínima ----------
    def clean(self) -> None:
        # Asegurar coherencia de ejes con el modo (si alguien lo cambió manualmente)
        expected = 1 if self.modo == "completo" else 2
        self.ejes_requeridos = expected

    def save(self, *args, **kwargs) -> None:
        # Ajustar ejes según modo antes de guardar
        self.ejes_requeridos = 1 if self.modo == "completo" else 2
        super().save(*args, **kwargs)


class PesajeDetalle(models.Model):
    """
    Detalle por eje y momento para un pesaje:
      - momento: 'entrada' o 'salida'
      - eje_n: 1, 2, ... (en esta operación solo usamos 1 o 2)
      - peso_kg: valor capturado (desde balanza en vivo o ingresado manual)
    Al guardar, recalcula totales en cabecera y la cierra si corresponde.
    """
    MOMENTO = (
        ("entrada", "Entrada"),
        ("salida", "Salida"),
    )
    ORIGEN = (
        ("balanza", "Balanza"),
        ("manual", "Manual"),
        ("api", "API"),
    )

    cabecera = models.ForeignKey(
        'PesajeCabecera',
        on_delete=models.CASCADE,
        related_name="detalles",
    )
    momento = models.CharField(max_length=10, choices=MOMENTO)
    eje_n = models.PositiveIntegerField()  # 1, 2, ...
    peso_kg = models.IntegerField()
    origen = models.CharField(max_length=10, choices=ORIGEN, default="api")
    ts = models.DateTimeField(default=timezone.now)

    # Quién registró (si aplica)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        verbose_name = "Detalle de pesaje"
        verbose_name_plural = "Detalles de pesaje"
        ordering = ["momento", "eje_n", "ts"]
        unique_together = (("cabecera", "momento", "eje_n"),)
        indexes = [
            models.Index(fields=["momento"]),
            models.Index(fields=["cabecera", "momento"]),
        ]

    def __str__(self) -> str:
        return f"{self.cabecera.folio} {self.momento} eje{self.eje_n}: {self.peso_kg} kg"

    # ---------- Reglas mínimas ----------
    def clean(self) -> None:
        # No permitir eje_n=0
        if self.eje_n < 1:
            raise ValueError("eje_n debe ser >= 1")

        # Respetar el máximo de ejes requeridos por momento (salvo actualización del mismo eje)
        if self.pk is None:
            count_momento = self.cabecera.detalles.filter(momento=self.momento).count()
            if count_momento >= self.cabecera.ejes_requeridos:
                # permitir actualizar si ese eje ya existe; impedir crear uno nuevo extra.
                if not self.cabecera.detalles.filter(momento=self.momento, eje_n=self.eje_n).exists():
                    raise ValueError(
                        f"Ya existen {self.cabecera.ejes_requeridos} ejes en {self.momento} para este pesaje."
                    )

    def save(self, *args, **kwargs) -> None:
        super().save(*args, **kwargs)
        # Después de guardar, recalcular totales y cerrar si corresponde
        self.cabecera.recomputar_totales(save=True)
        self.cabecera.cerrar_si_corresponde()

class IOEstado(models.Model):
    """Estado de IO ‘lógico’ de la caseta (UI y/o PLC)."""
    balanza = models.OneToOneField(Balanza, on_delete=models.CASCADE, related_name="io")

    # Semáforo principal (entrada a la romana)
    sem_rojo = models.BooleanField(default=True)
    sem_amarillo = models.BooleanField(default=False)
    sem_verde = models.BooleanField(default=False)

    # Barrera / relés opcionales
    barrera_abierta = models.BooleanField(default=False)
    impresora_online = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    def set_semaforo(self, rojo: bool, amarillo: bool, verde: bool):
        self.sem_rojo, self.sem_amarillo, self.sem_verde = bool(rojo), bool(amarillo), bool(verde)
        self.save(update_fields=["sem_rojo", "sem_amarillo", "sem_verde", "updated_at"])

    def __str__(self):
        return f"IO {self.balanza.codigo}"