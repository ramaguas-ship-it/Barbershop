"""Configuración de Django para Barbershop.

Base de datos: PostgreSQL en Supabase, conectada con el motor de Django (django.db.backends.postgresql).
Los datos de conexión salen de BARBERSHOP_DB_URL en .env. El acceso desde la aplicación está en servicios/
(sobre django.db), que respeta los procedimientos, triggers y vistas del modelo. Las sesiones viajan en una
cookie firmada: Django no crea tablas propias en la base.
"""
from pathlib import Path

from servicios import config

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = config.valor("DJANGO_DEBUG", "1") == "1"

SECRET_KEY = config.valor("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Falta DJANGO_SECRET_KEY en .env (obligatoria cuando DJANGO_DEBUG=0).")
    SECRET_KEY = "solo-desarrollo-no-usar-en-produccion"

ALLOWED_HOSTS = [h.strip() for h in config.valor("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
# Orígenes https permitidos para formularios (por ejemplo la URL del túnel o del hosting).
CSRF_TRUSTED_ORIGINS = [o.strip() for o in config.valor("DJANGO_CSRF_ORIGENES", "").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.acceso.apps.AccesoConfig",
    "apps.cliente",
    "apps.barbero",
    "apps.administrador",
    "apps.publico",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.acceso.middleware.UsuarioSesion",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "barbershop.urls"
WSGI_APPLICATION = "barbershop.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": False,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

_bd = config.datos_bd() or {}
_opciones = {"connect_timeout": 10}
if _bd.get("SSLMODE"):
    _opciones["sslmode"] = _bd["SSLMODE"]
if config.valor("DJANGO_DB_POOL", "1") == "1":
    from psycopg_pool import ConnectionPool      # pool de Django; el controlador de PostgreSQL lo exige Django
    _opciones["pool"] = {
        "min_size": 1, "timeout": 15, "max_size": int(config.valor("BARBERSHOP_DB_POOL", "8")),
        # Supabase cierra conexiones inactivas: se comprueba cada conexión antes de entregarla y se renuevan las viejas.
        "check": ConnectionPool.check_connection, "max_idle": 120, "max_lifetime": 1800,
    }

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": _bd.get("NAME", ""), "USER": _bd.get("USER", ""), "PASSWORD": _bd.get("PASSWORD", ""),
    "HOST": _bd.get("HOST", ""), "PORT": _bd.get("PORT", ""),
    "CONN_MAX_AGE": 0,
    "OPTIONS": _opciones,
}}

# Sesión en cookie firmada: sin tablas de Django en la base.
SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
MESSAGE_STORAGE = "django.contrib.messages.storage.cookie.CookieStorage"

LANGUAGE_CODE = "es-ec"
TIME_ZONE = config.ZONA
USE_TZ = False          # la capa de servicios entrega fechas locales (America/Guayaquil) sin zona
USE_I18N = False

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

LOGIN_URL = "/ingresar/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
