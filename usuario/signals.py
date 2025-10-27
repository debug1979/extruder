# usuario/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import Usuario, Perfil

@receiver(post_save, sender=Usuario)
def crear_o_asegurar_perfil(sender, instance, created, **kwargs):
    # idempotente
    Perfil.objects.get_or_create(user=instance, defaults={"usuario_crea": instance})
