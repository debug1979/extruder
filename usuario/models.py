# usuario/models.py
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.db.models.signals import post_save
from django.dispatch import receiver


class ClaseModelo(models.Model):
    estado = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_modificacion = models.DateTimeField(auto_now=True)

    usuario_crea = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s_creados",
        related_query_name="%(class)s_creado",
        null=True, blank=True,
    )
    usuario_modifica = models.IntegerField(blank=True, null=True)

    class Meta:
        abstract = True


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, username, email, password, **extra_fields):
        if not username:
            raise ValueError("El username es obligatorio")
        if not email:
            raise ValueError("El email es obligatorio")
        email = self.normalize_email(email)
        user = self.model(username=username, email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser debe tener is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser debe tener is_superuser=True")
        return self._create_user(username, email, password, **extra_fields)


class Usuario(AbstractBaseUser, PermissionsMixin):
    username = models.CharField(max_length=50, unique=True)
    email = models.EmailField(_('direccion_email'), max_length=254)

    first_name = models.CharField(_('nombres'), max_length=30, blank=True)
    last_name = models.CharField(_('apellidos'), max_length=30, blank=True)

    is_staff = models.BooleanField(_('es staff'), default=False, help_text=_('Puede iniciar sesión en admin'))
    is_active = models.BooleanField(_('activo'), default=True, help_text=_('Use esto en lugar de eliminar cuentas'))
    date_joined = models.DateTimeField(_('fecha registro'), default=timezone.now)

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = ['email']

    objects = UsuarioManager()

    class Meta:
        verbose_name = _('usuario')
        verbose_name_plural = _('usuarios')

    def __str__(self):
        return self.get_full_name() or self.username

    def get_full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

    def get_short_name(self):
        return self.first_name or self.username


class TipoPerfil(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.TextField(blank=True)

    class Meta:
        verbose_name = "tipo de perfil"
        verbose_name_plural = "tipos de perfil"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Perfil(ClaseModelo):
    user = models.OneToOneField(
        Usuario,
        on_delete=models.CASCADE,
        related_name="perfil",
        related_query_name="perfil",
    )
    foto = models.ImageField(upload_to="photos/perfiles", blank=True)

    # catálogo
    tipo = models.ForeignKey(
        TipoPerfil,
        on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="perfiles",
    )

    auto_approve = models.BooleanField(
        default=False,
        help_text="Si True, las solicitudes creadas por este usuario se aprueban automáticamente.",
    )
    can_approve = models.BooleanField(
        default=False,
        help_text="Si True, este usuario puede aprobar/rechazar solicitudes de otros usuarios.",
    )

    def __str__(self):
        return f"{self.user.username} ({self.tipo or 'Sin tipo'})"


@receiver(post_save, sender=Usuario)
def ensure_user_has_perfil(sender, instance, created, **kwargs):
    if created:
        Perfil.objects.get_or_create(user=instance, defaults={"usuario_crea": instance})
