# intranet/settings.py
from pathlib import Path
import environ
import os

BASE_DIR = Path(__file__).resolve().parent.parent

# -------------------------
# Entorno
# -------------------------
env = environ.Env(
    DEBUG=(bool, True),
    TIME_ZONE=(str, "America/Santiago"),
    LANGUAGE_CODE=(str, "es"),
    FORCE_SSL_REDIRECT=(bool, False),  # puede sobreescribirse en .env
)
environ.Env.read_env(BASE_DIR / ".env")

# -------------------------
# Núcleo
# -------------------------
SECRET_KEY = env("SECRET_KEY", default="cambia-esta-clave-super-secreta")
DEBUG = env.bool("DEBUG", default=True)

ALLOWED_HOSTS = [
    h.strip()
    for h in env("ALLOWED_HOSTS", default="127.0.0.1,localhost").split(",")
    if h.strip()
]

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in env("CSRF_TRUSTED_ORIGINS", default="").split(",")
    if o.strip()
]

# -------------------------
# Apps
# -------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",
    "django_extensions",

    "acceso",
    "produccion",
    "calidad",
    "logistica",
    "despacho",
    "core",
    "romana",
    "abastecimiento",
    "usuario.apps.UsuarioConfig",
]

AUTH_USER_MODEL = "usuario.Usuario"

# -------------------------
# Auth
# -------------------------
AUTHENTICATION_BACKENDS = [
    "usuario.backends.UsernameOrEmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

# -------------------------
# Middleware
# -------------------------
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "intranet.urls"

# -------------------------
# Templates
# -------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "intranet.wsgi.application"
ASGI_APPLICATION = "intranet.asgi.application"

# -------------------------
# Bases de datos
# -------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("PGDATABASE", default="intranet_db"),
        "USER": env("PGUSER", default="intranet_user"),
        "PASSWORD": env("PGPASSWORD", default="changeme"),
        "HOST": env("PGHOST", default="localhost"),
        "PORT": env("PGPORT", default="5432"),
        "CONN_MAX_AGE": 60,
    },
    "mssql": {
        "ENGINE": "mssql",
        "NAME": env("MSSQL_DATABASE", default=""),
        "USER": env("MSSQL_USER", default=""),
        "PASSWORD": env("MSSQL_PASSWORD", default=""),
        "HOST": env("MSSQL_HOST", default=""),
        "PORT": env("MSSQL_PORT", default="1433"),
        "OPTIONS": {
            "driver": env("MSSQL_DRIVER", default="ODBC Driver 18 for SQL Server"),
            "extra_params": "Encrypt=yes;TrustServerCertificate={};Connection Timeout=30;".format(
                "yes" if env.bool("MSSQL_TRUST_CERT", default=True) else "no"
            ),
        },
        "CONN_MAX_AGE": 60,
    },
}

# -------------------------
# Passwords
# -------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# -------------------------
# Idioma y zona
# -------------------------
LANGUAGE_CODE = env("LANGUAGE_CODE")
TIME_ZONE = env("TIME_ZONE")
USE_I18N = True
USE_TZ = True
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGES = [("es", "Español"), ("en", "English")]

# -------------------------
# Static y media
# -------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]       # fuentes editables
STATIC_ROOT = BASE_DIR / "staticfiles"         # destino collectstatic

STORAGES = {
    # Sin manifest para evitar MissingFileError por *.map/.woff2 ausentes
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
}
WHITENOISE_MAX_AGE = 60 * 60 * 24 * 365

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# -------------------------
# DRF
# -------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
}

# -------------------------
# Seguridad
# -------------------------
FORCE_SSL_REDIRECT = env.bool("FORCE_SSL_REDIRECT", default=not DEBUG)

if DEBUG:
    # Dev: nunca fuerces HTTPS ni leas cabeceras del proxy
    SECURE_SSL_REDIRECT = False
    SECURE_PROXY_SSL_HEADER = None
    USE_X_FORWARDED_HOST = False
    X_FRAME_OPTIONS = "SAMEORIGIN"
else:
    # Prod detrás de Nginx/Traefik que termina TLS
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = FORCE_SSL_REDIRECT

    SECURE_HSTS_SECONDS = int(env("SECURE_HSTS_SECONDS", default="0"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False)
    SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)

    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "SAMEORIGIN"
    CSRF_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CSRF_COOKIE_SAMESITE = "Lax"

# -------------------------
# Miscelánea
# -------------------------
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
APPEND_SLASH = True
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# -------------------------
# Email
# -------------------------
if DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    DEFAULT_FROM_EMAIL = "intranet@localhost"
else:
    EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
    EMAIL_HOST = env("EMAIL_HOST", default="")
    EMAIL_PORT = env.int("EMAIL_PORT", default=587)
    EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
    EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
    EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER or "intranet@localhost")
    SERVER_EMAIL = env("SERVER_EMAIL", default=DEFAULT_FROM_EMAIL)

# -------------------------
# Logging
# -------------------------
LOG_LEVEL = "DEBUG" if DEBUG else "INFO"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[{levelname}] {asctime} {name} {message}", "style": "{"},
        "simple": {"format": "[{levelname}] {message}", "style": "{"},
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": True},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": True},
    },
}

# -------------------------
# Cache
# -------------------------
if env.bool("ENABLE_LOC_MEM_CACHE", default=True):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "unique-intranet-cache",
        }
    }

# -------------------------
# Permisos uploads
# -------------------------
FILE_UPLOAD_PERMISSIONS = 0o644
