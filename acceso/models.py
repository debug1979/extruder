from django.db import models
from django.core.exceptions import ValidationError
from django.db.models import Q
import re

TIPO_MOVIMIENTO = [
    ("MP", "Ingreso con materia prima"),
    ("VACIO", "Ingreso camión vacío"),
    ("CARGADO", "Ingreso camión cargado"),
]

PAISES_ISO = [
    ("CL", "Chile"),
    ("AR", "Argentina"),
    ("PE", "Perú"),
    ("BO", "Bolivia"),
    ("BR", "Brasil"),
    ("UY", "Uruguay"),
    ("PY", "Paraguay"),
    ("US", "Estados Unidos"),
    ("ES", "España"),
    ("OT", "Otro"),
]

TIPO_DOC = [
    ("RUT", "RUT"),
    ("DNI", "DNI"),
    ("PAS", "Pasaporte"),
    ("OTR", "Otro"),
]

def _validar_rut_chileno(rut: str) -> bool:
    if not rut:
        return False
    rut = rut.replace(".", "").replace("-", "").upper().strip()
    if not re.match(r"^\d{7,8}[0-9K]$", rut):
        return False
    cuerpo, dv = rut[:-1], rut[-1]
    factores = [2,3,4,5,6,7]
    s, i = 0, 0
    for d in map(int, reversed(cuerpo)):
        s += d * factores[i % len(factores)]
        i += 1
    resto = 11 - (s % 11)
    dv_calc = "0" if resto == 11 else "K" if resto == 10 else str(resto)
    return dv == dv_calc

def _validar_doc_extranjero(num: str) -> bool:
    if not num:
        return False
    return bool(re.match(r"^[A-Z0-9][A-Z0-9\-\.\/]{1,18}[A-Z0-9]$", num.strip().upper()))

def _validar_ppu(ppu: str) -> bool:
    if not ppu:
        return False
    p = ppu.replace("-", "").upper().strip()
    return bool(re.match(r"^[A-Z]{2}\d{4}$", p)) or bool(re.match(r"^[A-Z]{2,4}\d{2,4}$", p))

class CamionRegistro(models.Model):
    # Datos de ENTRADA
    fecha_ingreso = models.DateField()
    hora_ingreso = models.TimeField()
    tipo_movimiento = models.CharField(max_length=10, choices=TIPO_MOVIMIENTO)
    doc_ingreso = models.CharField(max_length=50, blank=True, null=True,
                                   help_text="Para MP: guía/factura.")

    empresa = models.CharField(max_length=120)
    nombre_chofer = models.CharField(max_length=120)

    pais_doc = models.CharField(max_length=3, choices=PAISES_ISO, default="CL")
    tipo_doc = models.CharField(max_length=3, choices=TIPO_DOC, default="RUT")
    num_doc = models.CharField("N° documento (RUT/DNI/Pasaporte)", max_length=30)

    # Patente
    ppu = models.CharField("Patente (PPU)", max_length=10, db_index=True)

    # Datos de SALIDA
    fecha_salida = models.DateField(blank=True, null=True)
    hora_salida = models.TimeField(blank=True, null=True)
    doc_salida = models.CharField(
        max_length=50, blank=True, null=True,
        help_text="Para vacío: N° pesaje. Para cargado: N° ruta."
    )

    observaciones = models.TextField(blank=True, null=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Registro de camión"
        verbose_name_plural = "Registros de camiones"
        ordering = ["-fecha_ingreso", "-hora_ingreso", "-id"]
        # Constraint clave:
        # Solo puede existir 1 registro "abierto" (sin salida) por PPU
        constraints = [
            models.UniqueConstraint(
                fields=["ppu"],
                condition=Q(fecha_salida__isnull=True, hora_salida__isnull=True),
                name="unique_open_by_ppu"
            )
        ]
        indexes = [
            models.Index(fields=["ppu", "fecha_ingreso", "hora_ingreso"]),
        ]

    # Estado: abierto si no tiene fecha/hora de salida
    @property
    def esta_abierto(self) -> bool:
        return self.fecha_salida is None and self.hora_salida is None

    def clean(self):
        # Validación de documento
        ndoc = (self.num_doc or "").strip()
        if self.pais_doc == "CL" and self.tipo_doc == "RUT":
            if not _validar_rut_chileno(ndoc):
                raise ValidationError("RUT inválido (formato 12.345.678-5 o 12345678-K).")
        else:
            if not _validar_doc_extranjero(ndoc):
                raise ValidationError("Documento extranjero inválido (3–20 alfanuméricos).")

        # Patente
        if not _validar_ppu(self.ppu):
            raise ValidationError("La PPU no parece válida (formato).")

        # Reglas de documentos:
        # - Al crear ENTRADA: si tipo = MP → doc_ingreso requerido
        #   (Se valida a nivel de formulario Entrada; reforzamos aquí si no hay salida aún)
        if self.esta_abierto and self.tipo_movimiento == "MP" and not self.doc_ingreso:
            raise ValidationError("Para 'Ingreso con materia prima' debes indicar 'Doc. Ingreso'.")

        # - Al registrar SALIDA: para VACIO/CARGADO → doc_salida requerido
        #   (si ya se está cerrando el registro)
        if not self.esta_abierto and self.tipo_movimiento in ("VACIO", "CARGADO") and not self.doc_salida:
            raise ValidationError("Para 'Vacío' o 'Cargado' debes indicar 'Doc. Salida' al salir.")

    def __str__(self):
        estado = "ABIERTO" if self.esta_abierto else "CERRADO"
        return f"{self.ppu} [{estado}] {self.fecha_ingreso} {self.hora_ingreso} - {self.empresa}"

    # Utilidad: obtener el último registro ABIERTO por PPU
    @staticmethod
    def get_ultimo_abierto_por_ppu(ppu: str):
        return (CamionRegistro.objects
                .filter(ppu__iexact=ppu.strip(), fecha_salida__isnull=True, hora_salida__isnull=True)
                .order_by("-fecha_ingreso", "-hora_ingreso", "-id")
                .first())
