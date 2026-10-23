"""
Django settings for PedidosSM project.
"""
# SISTEMA SM: configuración principal de Django
from pathlib import Path
import os
import dj_database_url
# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent
# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = 'django-insecure-8rap(l^@enrgtv&^(7^bn(3ro7d3unq=k&zu)3rr%gm3&+)+mi'
# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = False
ALLOWED_HOSTS = [
    'buffetclubsm.onrender.com',
    'buffetclubsm.com.ar',
    'www.buffetclubsm.com.ar',
    '127.0.0.1',
    'localhost'
]
CSRF_TRUSTED_ORIGINS = [
    'https://buffetclubsm.onrender.com',
    'https://buffetclubsm.com.ar',
    'https://www.buffetclubsm.com.ar'
]
# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'pedidos',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF = 'PedidosSM.urls'
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'pedidos.context_processors.modo_local',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
WSGI_APPLICATION = 'PedidosSM.wsgi.application'
# Database
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}
# Si Django detecta que está en Render, pisa la configuración y usa PostgreSQL
if 'RENDER' in os.environ:
    DATABASES['default'] = dj_database_url.config(
        default=os.environ.get('DATABASE_URL'),
        conn_max_age=600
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
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'static')]
# 🔥 Archivos subidos por el usuario (Fotos de los platos) 🔥
MEDIA_URL = '/media/'
MEDIA_ROOT = os.environ.get(
    'MEDIA_ROOT',
    os.path.join(BASE_DIR, 'media')
)
# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# -----------------------------------------------------------------------
# SAN MARTIN v135 — SERVIDOR AUTONOMO EN EL LOCAL
# Solo se activa desde el iniciador local: NO cambia los datos de Render.
# -----------------------------------------------------------------------
SM_LOCAL_MODE = os.getenv('SM_LOCAL_MODE') == '1'
if SM_LOCAL_MODE:
    LOCAL_DATA = BASE_DIR / 'datos_locales'
    LOCAL_DATA.mkdir(exist_ok=True)
    secret_path = LOCAL_DATA / 'django_secret.txt'
    if not secret_path.is_file():
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured('Falta la clave local. Ejecuta PREPARAR_LOCAL.bat primero.')
    SECRET_KEY = secret_path.read_text(encoding='utf-8').strip()
    DEBUG = False
    # Agrega la IP privada de ESTA PC, nunca '*'.
    local_ip = os.getenv('SM_LOCAL_IP', '').strip()
    ALLOWED_HOSTS = ['localhost', '127.0.0.1']
    if local_ip:
        ALLOWED_HOSTS.append(local_ip)
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': LOCAL_DATA / 'sanmartin_local.sqlite3',
            'OPTIONS': {'timeout': 25},
        }
    }
    MEDIA_ROOT = str(LOCAL_DATA / 'media')
    # En un servidor de caja sin internet no debe depender de CDN ni Render.
    SESSION_COOKIE_SECURE = False
    CSRF_COOKIE_SECURE = False

# Activar SOLO EN RENDER cuando el POS único LOCAL está instalado y probado.
# Impide registrar ventas desde dos cajas con estados de mesas independientes.
SM_POS_LOCAL_PRIMARY = os.getenv('SM_POS_LOCAL_PRIMARY') == '1'
