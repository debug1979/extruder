from django.utils import timezone
from .models import PesajeCabecera, PesajeDetalle, Balanza
from django.apps import apps

CamionRegistro = lambda: apps.get_model("acceso","CamionRegistro")

def crear_pesaje_desde_registro(registro_id:int, modo:str="completo", balanza_codigo:str="BAL-1"):
    reg = CamionRegistro().objects.select_for_update().get(pk=registro_id)
    balanza = Balanza.objects.get(codigo=balanza_codigo)
    ejes_req = 1 if modo=="completo" else 2

    cab = PesajeCabecera.objects.create(
        registro_acceso=reg,
        balanza=balanza,
        modo=modo,
        ejes_requeridos=ejes_req,
        ppu=reg.ppu,
        empresa=reg.empresa,
        nombre_chofer=reg.nombre_chofer,
    )
    # Captura inicial: Entrada eje 1 con peso en vivo
    PesajeDetalle.objects.create(
        cabecera=cab, momento="entrada", eje_n=1,
        peso_kg=balanza.last_weight, origen="api"
    )
    return cab

def agregar_captura(cabecera:PesajeCabecera, momento:str, eje:int, peso:int|None=None, origen="api", user=None):
    if peso is None: peso = cabecera.balanza.last_weight
    det, _ = PesajeDetalle.objects.update_or_create(
        cabecera=cabecera, momento=momento, eje_n=eje,
        defaults={"peso_kg": int(peso), "origen": origen, "usuario": user}
    )
    return det
