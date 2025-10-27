from django import forms
from django.apps import apps
from .models import PesajeCabecera, PesajeDetalle, Balanza
from django import forms
from django.forms import inlineformset_factory
from .models import PesajeItem, PesajeCabecera

class PesajeItemForm(forms.ModelForm):
    class Meta:
        model = PesajeItem
        fields = ["tipo", "descripcion", "sku", "unidad", "cantidad", "peso_asignado_kg", "observacion"]
        widgets = {
            "tipo": forms.Select(attrs={"class": "form-select form-select-sm"}),
            "descripcion": forms.TextInput(attrs={"class": "form-control form-control-sm", "placeholder": "Descripción"}),
            "sku": forms.TextInput(attrs={"class": "form-control form-control-sm", "placeholder": "SKU (opcional)"}),
            "unidad": forms.Select(attrs={"class": "form-select form-select-sm"}),
            "cantidad": forms.NumberInput(attrs={"class": "form-control form-control-sm", "step": "0.001", "min": "0"}),
            "peso_asignado_kg": forms.NumberInput(attrs={"class": "form-control form-control-sm", "step": "1", "min": "0"}),
            "observacion": forms.TextInput(attrs={"class": "form-control form-control-sm", "placeholder": "Obs."}),
        }

PesajeItemFormSet = inlineformset_factory(
    parent_model=PesajeCabecera,
    model=PesajeItem,
    form=PesajeItemForm,
    extra=1,           # cuántas filas vacías por defecto
    can_delete=True,   # permitir eliminar filas
)

CamionRegistro = lambda: apps.get_model("acceso", "CamionRegistro")

class CrearPesajeDesdeRegistroForm(forms.Form):
    # Permite crear el pesaje desde el Dashboard
    registro_id = forms.IntegerField(required=False, label="ID registro acceso (opcional)")
    ppu = forms.CharField(required=False, label="Patente (PPU)")
    balanza = forms.ModelChoiceField(queryset=Balanza.objects.all(), empty_label=None)
    modo = forms.ChoiceField(choices=(("completo","Completo (1 eje)"), ("parcial","Parcial (2 ejes)")))

    def clean(self):
        c = super().clean()
        reg_id, ppu = c.get("registro_id"), (c.get("ppu") or "").strip()
        if not reg_id and not ppu:
            raise forms.ValidationError("Indica un ID de registro o una PPU.")
        # Resolver registro abierto
        reg = None
        if reg_id:
            reg = CamionRegistro().objects.filter(pk=reg_id).first()
        if not reg and ppu:
            reg = CamionRegistro().get_ultimo_abierto_por_ppu(ppu)
        if not reg:
            raise forms.ValidationError("No se encontró un CamionRegistro ABIERTO con esos datos.")
        c["registro"] = reg
        return c

class CapturaEjeForm(forms.Form):
    momento = forms.ChoiceField(choices=(("entrada","Entrada"),("salida","Salida")))
    eje_n = forms.IntegerField(min_value=1, label="Eje N°")
    peso = forms.IntegerField(required=False, label="Peso (kg)",
                              help_text="Vacío = usar peso en vivo de la balanza.")

class BuscarPorPPUForm(forms.Form):
    ppu = forms.CharField(label="Buscar por PPU", required=False)
