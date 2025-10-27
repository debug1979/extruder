# usuario/forms.py
from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import Usuario, Perfil, TipoPerfil


class CrearUsuarioForm(UserCreationForm):
    # campos de Perfil
    foto = forms.ImageField(required=False)
    tipo = forms.ModelChoiceField(
        queryset=TipoPerfil.objects.all(), required=False, empty_label="--------"
    )
    auto_approve = forms.BooleanField(required=False)
    can_approve = forms.BooleanField(required=False)

    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = ("username", "email", "first_name", "last_name")

    def save(self, commit=True):
        user = super().save(commit=commit)
        perf, _ = Perfil.objects.get_or_create(user=user)
        cd = self.cleaned_data
        if cd.get("foto") is not None:
            perf.foto = cd["foto"]
        perf.tipo = cd.get("tipo")
        perf.auto_approve = cd.get("auto_approve", False)
        perf.can_approve = cd.get("can_approve", False)
        perf.save()
        return user


class EditarUsuarioPerfilForm(forms.ModelForm):
    # campos de Perfil
    foto = forms.ImageField(required=False)
    tipo = forms.ModelChoiceField(
        queryset=TipoPerfil.objects.all(), required=False, empty_label="--------"
    )
    auto_approve = forms.BooleanField(required=False)
    can_approve = forms.BooleanField(required=False)

    class Meta:
        model = Usuario
        fields = ("username", "email", "first_name", "last_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        perf = getattr(self.instance, "perfil", None)
        if perf:
            self.fields["foto"].initial = perf.foto
            self.fields["tipo"].initial = perf.tipo_id
            self.fields["auto_approve"].initial = perf.auto_approve
            self.fields["can_approve"].initial = perf.can_approve

    def save(self, commit=True):
        user = super().save(commit=commit)
        perf, _ = Perfil.objects.get_or_create(user=user)
        cd = self.cleaned_data
        if cd.get("foto") is not None:
            perf.foto = cd["foto"]
        perf.tipo = cd.get("tipo")
        perf.auto_approve = cd.get("auto_approve", False)
        perf.can_approve = cd.get("can_approve", False)
        perf.save()
        return user
