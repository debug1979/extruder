# apps/acceso/forms.py
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from .models import CamionRegistro
from .constants import (
    DOCS_POR_PAIS,
    TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO,
    TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA,
)

# ... (tu contenido de forms tal como lo dejamos, sin sets, con clean/validaciones)


# ================== Helpers RUT ==================
import re

_RUT_RE = re.compile(
    r'^\s*('
    r'(?:\d{1,3}(?:\.\d{3}){1,2})'  # 12.345.678
    r'|\d{7,8}'                      # 12345678
    r')-([0-9Kk])\s*$'
)

def rut_normalize(value: str) -> str:
    value = (value or "").strip()
    m = _RUT_RE.match(value)
    if not m:
        raise ValueError("RUT inválido (formato 12.345.678-5 o 12345678-K).")
    cuerpo = re.sub(r'\.', '', m.group(1))
    dv = m.group(2).upper()
    return f"{cuerpo}-{dv}"

def rut_dv(cuerpo: str) -> str:
    s, m = 0, 2
    for d in reversed(cuerpo):
        s += int(d) * m
        m = 2 if m == 7 else m + 1
    r = 11 - (s % 11)
    return "0" if r == 11 else "K" if r == 10 else str(r)

def rut_is_valid(value: str) -> bool:
    try:
        norm = rut_normalize(value)
    except ValueError:
        return False
    cuerpo, dv = norm.split("-")
    return rut_dv(cuerpo) == dv
# =================================================


class EntradaForm(forms.ModelForm):
    class Meta:
        model = CamionRegistro
        fields = [
            "fecha_ingreso", "hora_ingreso", "tipo_movimiento",
            "doc_ingreso", "empresa", "nombre_chofer",
            "pais_doc", "tipo_doc", "num_doc", "ppu", "observaciones",
        ]
        widgets = {
            "fecha_ingreso": forms.DateInput(
                format="%Y-%m-%d", attrs={"type": "date", "class": "form-control"}
            ),
            "hora_ingreso": forms.TimeInput(
                format="%H:%M", attrs={"type": "time", "class": "form-control"}
            ),
            "tipo_movimiento": forms.Select(attrs={"class": "form-select"}),
            "doc_ingreso": forms.TextInput(attrs={"class": "form-control"}),
            "empresa": forms.TextInput(attrs={"class": "form-control"}),
            "nombre_chofer": forms.TextInput(attrs={"class": "form-control"}),
            "pais_doc": forms.Select(attrs={"class": "form-select", "id": "id_pais_doc"}),
            "tipo_doc": forms.Select(attrs={"class": "form-select", "id": "id_tipo_doc"}),
            "num_doc": forms.TextInput(attrs={
                "class": "form-control", "id": "id_num_doc", "placeholder": "12.345.678-5"
            }),
            "ppu": forms.TextInput(attrs={"class": "form-control", "placeholder": "AA1234 / BBCC11"}),
            "observaciones": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        now = timezone.localtime()
        # Defaults si no vienen desde la view
        self.fields["fecha_ingreso"].initial = self.fields["fecha_ingreso"].initial or now.date()
        self.fields["hora_ingreso"].initial  = self.fields["hora_ingreso"].initial  or now.strftime("%H:%M")

        # Asegura clases bootstrap en cualquier campo no cubierto
        for f in self.fields.values():
            w = f.widget
            if getattr(w, "input_type", "") not in {"checkbox", "radio"}:
                # si no es select, añade form-control (select ya trae form-select)
                if "form-select" not in (w.attrs.get("class") or ""):
                    w.attrs["class"] = (w.attrs.get("class") or "") + " form-control"

    def clean_num_doc(self):
        """
        Normaliza/valida el documento según país/tipo.
        - Para CL/RUT: valida módulo 11 y normaliza a 12345678-K.
        - Para otros: se deja tal cual.
        """
        num = (self.cleaned_data.get("num_doc") or "").strip()
        pais = self.cleaned_data.get("pais_doc") or ""
        tipo = self.cleaned_data.get("tipo_doc") or ""

        if pais == "CL" and tipo == "RUT":
            if not rut_is_valid(num):
                raise ValidationError("RUT inválido (formato 12.345.678-5 o 12345678-K).")
            num = rut_normalize(num)

        return num

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get("tipo_movimiento")
        doc_ingreso = (cleaned.get("doc_ingreso") or "").strip()

        # Regla doc ingreso
        if tipo in TIPO_MOVIMIENTO_REQUIERE_DOC_INGRESO and not doc_ingreso:
            self.add_error("doc_ingreso", "Este tipo de movimiento requiere documento de ingreso.")

        # País -> Tipo Doc
        pais = cleaned.get("pais_doc") or ""
        tipo_doc = cleaned.get("tipo_doc") or ""
        permitidos = set(DOCS_POR_PAIS.get(pais, DOCS_POR_PAIS[""]))
        if tipo_doc and tipo_doc not in permitidos:
            self.add_error("tipo_doc", f"Tipo de documento no válido para el país seleccionado ({pais}).")

        return cleaned


class SalidaForm(forms.ModelForm):
    """
    Para el modal: añadimos fecha/hora como campos del form (readonly en el template).
    La view debe pasar instance=CamionRegistro para validar por tipo.
    """
    fecha_salida = forms.DateField(
        label="Fecha salida",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date", "class": "form-control", "readonly": "readonly"}),
        required=True,
    )
    hora_salida = forms.TimeField(
        label="Hora salida",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "class": "form-control", "readonly": "readonly"}),
        required=True,
    )

    class Meta:
        model = CamionRegistro
        fields = ["doc_salida", "observaciones"]
        widgets = {
            "doc_salida": forms.TextInput(attrs={"class": "form-control", "placeholder": "N° pesaje / N° ruta"}),
            "observaciones": forms.Textarea(attrs={"rows": 2, "class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        now = timezone.localtime()
        self.fields["fecha_salida"].initial = self.fields["fecha_salida"].initial or now.date()
        self.fields["hora_salida"].initial  = self.fields["hora_salida"].initial  or now.strftime("%H:%M")

    def clean(self):
        cleaned = super().clean()
        tipo = getattr(self.instance, "tipo_movimiento", None)
        doc_salida = (cleaned.get("doc_salida") or "").strip()

        if tipo in TIPO_MOVIMIENTO_REQUIERE_DOC_SALIDA and not doc_salida:
            self.add_error("doc_salida", "Este tipo de movimiento requiere documento de salida.")

        return cleaned
