"""
Django settings for STERAKFOOD project.
"""

from pathlib import Path
import os
import dj_database_url

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY', '')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').strip().lower() in {'1', 'true', 'yes', 'on'}

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get('ALLOWED_HOSTS', '127.0.0.1,localhost,sterakfood-igel.onrender.com').split(',')
    if host.strip()
]

# 🔥 ARREGLO CLAVE: Agregamos el dominio de Render para que funcionen los botones y Mercado Pago
CSRF_TRUSTED_ORIGINS = [
    'http://127.0.0.1:8000',
    'http://localhost:8000',
    'https://sterakfood-igel.onrender.com',
]
CSRF_TRUSTED_ORIGINS += [
    origin.strip()
    for origin in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]

if not SECRET_KEY:
    raise RuntimeError('SECRET_KEY es obligatoria; configurar mediante el entorno.')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'pedidos',
    'marca',
    'sterak_modules',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'pedidos.seguridad_r20.PrivacidadOperativaMiddleware',
    'pedidos.seguridad_r20.LimiteAccesoMiddleware',
    'sterak_modules.plan_access.PlanAccessMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'SisPedidos.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'pedidos.context_processors.branding',
                'marca.context_processors.marca_context',
                'sterak_modules.authorization.permissions',
            ],
        },
    },
]

WSGI_APPLICATION = 'SisPedidos.wsgi.application'

# Base local por defecto: SQLite.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

# Si existe DATABASE_URL (Render/Railway/PostgreSQL), se usa automáticamente.
if os.environ.get('DATABASE_URL'):
    DATABASES['default'] = dj_database_url.config(
        default=os.environ.get('DATABASE_URL'),
        conn_max_age=60,
        conn_health_checks=True,
    )

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',},
]

# Internationalization
LANGUAGE_CODE = 'es-ar'
TIME_ZONE = 'America/Argentina/Buenos_Aires'
USE_I18N = True
USE_TZ = True

# ==========================================
# ARCHIVOS ESTÁTICOS Y MULTIMEDIA (FOTOS)
# ==========================================

# Archivos del sistema (CSS, JS, Logos de la app)
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [p for p in [os.path.join(BASE_DIR, 'static')] if os.path.isdir(p)]

# van las fotos subidas aca
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ==========================================================================
# CONFIGURACIÓN REUTILIZABLE DEL RESTAURANTE
# ==========================================================================
# Si queda vacía, la tarjeta de Google no se muestra.
GOOGLE_REVIEW_URL = os.environ.get('GOOGLE_REVIEW_URL', '').strip()

# Nombre general para procesos externos como ticketera.py.
RESTAURANT_NAME = os.environ.get('RESTAURANT_NAME', '').strip() or 'SterakFood'
SM_GESTION_NOMBRE = os.environ.get('SM_GESTION_NOMBRE', '').strip()[:40] or 'Gestión'
SM_VAPID_PUBLICA = os.environ.get('SM_VAPID_PUBLICA', '').strip()
SM_VAPID_PRIVADA = os.environ.get('SM_VAPID_PRIVADA', '').strip()
SM_VAPID_CONTACTO = os.environ.get('SM_VAPID_CONTACTO', '').strip()
STERAK_MENU_FONDO_SOLO_ENCABEZADO = os.environ.get('STERAK_MENU_FONDO_SOLO_ENCABEZADO', '0') == '1'

# Requerido en cada instalación antes de permitir acceso al panel.
PANEL_PIN = (os.environ.get('PANEL_PIN') or os.environ.get('DASHBOARD_PIN') or '').strip()
# Facturación instalada pero DESACTIVADA hasta homologar y configurar cada CUIT.
ARCA_FISCAL_ENABLED = os.environ.get('ARCA_FISCAL_ENABLED', '0') == '1'

# STERAKFOOD_DESKTOP_6C_INSTALLED
if 'desktop6c' not in INSTALLED_APPS:
    INSTALLED_APPS += ['desktop6c']
STERAK_DESKTOP_MODE = False

# STERAKFOOD_6E_SETTINGS
if not any(app == 'desktop6e' or app.startswith('desktop6e.') for app in INSTALLED_APPS):
    INSTALLED_APPS += ['desktop6e.apps.Desktop6eConfig']

# SF_NEON_MEDIA_R4_START
# Solo web Django + PostgreSQL. En Desktop settings_desktop se mantiene el
# almacenamiento original por archivos y SQLite local.
if (os.environ.get('DJANGO_SETTINGS_MODULE', 'SisPedidos.settings') == 'SisPedidos.settings'
        and os.environ.get('DATABASE_URL', '').startswith(('postgresql://', 'postgres://'))):
    if 'sf_neon_media.apps.SfNeonMediaConfig' not in INSTALLED_APPS:
        INSTALLED_APPS.append('sf_neon_media.apps.SfNeonMediaConfig')
    STORAGES = {
        'default': {'BACKEND': 'sf_neon_media.storage.NeonCatalogStorage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }
# SF_NEON_MEDIA_R4_END


# SF_6F12D_WEB_SHARED — piloto APAGADO hasta comprobar deploy y respaldo.
STERAK_WEB_MESAS_COMPARTIDAS = (
    os.environ.get('STERAK_WEB_MESAS_COMPARTIDAS', '0').strip() == '1'
)


# SF_6F12E_PILOTO_WEB_FLAG
STERAK_6F12E_PILOTO = os.environ.get('STERAK_6F12E_PILOTO', '0').strip() == '1'


# SF_6F12F_R2_COBROS_FLAGS
# Predeterminado: SIEMPRE desactivado. No habilitar durante pruebas de R2.
STERAK_6F12F_COBROS_SERVIDOR = os.environ.get('STERAK_6F12F_COBROS_SERVIDOR', '0').strip() == '1'
# Explicit promotion from mesa 99 pilot to registered/activated Desktop terminals.
# Does NOT enable offline, QR, credit, partial or fiscal payments.
STERAK_6F12F_COBROS_DIRECTOS = os.environ.get('STERAK_6F12F_COBROS_DIRECTOS', '0').strip() == '1'
STERAK_COBRO_CRUZADO_WEB = os.environ.get('STERAK_COBRO_CRUZADO_WEB', '0').strip() == '1'

# SF_6F12F_R53_GUARDAS: restricciones obligatorias del piloto central.
# Sin UUID de equipo y numero de mesa expresamente configurados, no hay POST.
STERAK_6F12F_R53_PILOTO_EQUIPO = os.environ.get('STERAK_6F12F_R53_PILOTO_EQUIPO', '').strip().lower()
STERAK_6F12F_R53_PILOTO_MESA = os.environ.get('STERAK_6F12F_R53_PILOTO_MESA', '').strip()


# Ruta técnica configurable por instalación. No sustituye autenticación ni permisos.
import re as _sf_re
STERAK_ADMIN_PATH = os.environ.get('STERAK_ADMIN_PATH', 'nextComp').strip('/')
if (not _sf_re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{3,63}', STERAK_ADMIN_PATH)
        or STERAK_ADMIN_PATH.lower() in {'admin', 'desktop', 'dashboard', 'mi-negocio', 'media', 'static', 'salon', 'menu', 'desktop-assets'}):
    raise ValueError('STERAK_ADMIN_PATH no válida o reservada.')

# R24: perfil de producción explícito; Render lo activa automáticamente.
# Desktop usa HTTP exclusivamente sobre loopback y configura su propio perfil.
PRODUCTION = (
    os.environ.get('DJANGO_SETTINGS_MODULE', 'SisPedidos.settings') == 'SisPedidos.settings'
    and (os.environ.get('RENDER', '').lower() == 'true'
         or os.environ.get('STERAK_PRODUCTION', '0') == '1')
)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000
DATA_UPLOAD_MAX_NUMBER_FILES = 10
if PRODUCTION:
    if DEBUG:
        raise RuntimeError('DEBUG no puede activarse en producción.')
    if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith('django-insecure-'):
        raise RuntimeError('Configurar una SECRET_KEY de producción suficientemente fuerte.')
    # Solo nombres de host exactos; sin comodines, protocolos ni puertos.
    import re
    if not ALLOWED_HOSTS or any(not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?', h) or '..' in h for h in ALLOWED_HOSTS):
        raise RuntimeError('ALLOWED_HOSTS debe contener hosts exactos.')
    # Django valida Origin; el origen propio no necesita aparecer aquí.
    CSRF_TRUSTED_ORIGINS = [o for o in CSRF_TRUSTED_ORIGINS if o.startswith('https://')]
    if any('*' in o for o in CSRF_TRUSTED_ORIGINS):
        raise RuntimeError('No se permiten orígenes CSRF comodín.')
    if os.environ.get('RENDER', '').lower() == 'true':
        # Render termina TLS en su proxy. No usar esta cabecera en servidores
        # directos que no limpien cabeceras del cliente.
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    # No incluir subdominios/preload sin confirmar control de todo el dominio.
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_HSTS_PRELOAD = False

# STERAK_R25F4_CATALOGO
if 'catalogo_r25.apps.CatalogoR25Config' not in INSTALLED_APPS:
    INSTALLED_APPS += ['catalogo_r25.apps.CatalogoR25Config']
# R25G3_ENTREGAS
INSTALLED_APPS += ['entregas_r25']

# R26: compresión de CSS/JS en collectstatic, sin cambiar las URLs existentes.
# Solo producción web; se conserva el backend de imágenes de Neon.
if PRODUCTION:
    LOGGING = {
        'version': 1,
        'disable_existing_loggers': False,
        'handlers': {
            'request_errors': {
                'class': 'logging.StreamHandler',
                'level': 'ERROR',
            },
        },
        'loggers': {
            'django.request': {
                'handlers': ['request_errors'],
                'level': 'ERROR',
                'propagate': False,
            },
        },
    }
    STORAGES = {**globals().get('STORAGES', {
        'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    }), 'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'}}
