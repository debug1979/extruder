from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from usuario.models import Usuario

@login_required
def home(request):
    ctx = {
        "usuarios_activos": Usuario.objects.filter(is_active=True).count()
    }
    return render(request, "core/home.html", ctx)