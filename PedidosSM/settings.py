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
SECRET_KEY = os.environ.get('SECRET_KEY', '').strip()
if not SECRET_KEY:
    if os.environ.get('RENDER') or os.environ.get('DATABASE_URL'):
        raise RuntimeError('Falta SECRET_KEY en Environment de Render')
    SECRET_KEY = 'solo-desarrollo-local-sin-uso-en-produccion' 
# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'false').strip().lower() in ('1', 'true', 'yes') and not os.environ.get('RENDER')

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
if os.environ.get('DATABASE_URL'):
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


# Fotos persistentes para instalaciones web comerciales (opcional).
# Se activa SOLO al configurar las variables del almacenamiento externo.
# Sin estas variables se conserva MEDIA_ROOT actual; NO se migran imágenes existentes.
if os.environ.get('SM_MEDIA_S3_BUCKET', '').strip():
    INSTALLED_APPS.append('storages')
    STORAGES = {
        'default': {
            'BACKEND': 'storages.backends.s3.S3Storage',
            'OPTIONS': {
                'bucket_name': os.environ['SM_MEDIA_S3_BUCKET'].strip(),
                'region_name': os.environ.get('SM_MEDIA_S3_REGION', '').strip() or None,
                'endpoint_url': os.environ.get('SM_MEDIA_S3_ENDPOINT', '').strip() or None,
                'access_key': os.environ.get('SM_MEDIA_S3_ACCESS_KEY', '').strip() or None,
                'secret_key': os.environ.get('SM_MEDIA_S3_SECRET_KEY', '').strip() or None,
                'custom_domain': os.environ.get('SM_MEDIA_S3_PUBLIC_HOST', '').strip() or None,
                'location': 'media',
                'querystring_auth': False,  # fotos públicas de menú; nunca certificados fiscales
                'file_overwrite': False,
            },
        },
        'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
    }
