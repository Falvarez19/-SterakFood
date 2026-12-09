"""Configuración Desktop: SIEMPRE SQLite local, aunque haya DATABASE_URL de Render."""
import hashlib
import json
import os
import secrets
from configparser import ConfigParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_PROFILE = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
PROFILE_ID = hashlib.sha256(str(PROJECT_ROOT.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
DATA_DIR = BASE_PROFILE / 'SterakFood' / 'Desktop' / PROFILE_ID
DATA_DIR.mkdir(parents=True, exist_ok=True)
SECRET_FILE = DATA_DIR / 'secret.key'
if not SECRET_FILE.exists():
    with SECRET_FILE.open('x', encoding='ascii') as f:
        f.write(secrets.token_urlsafe(60))
try:
    SECRET_DESKTOP = SECRET_FILE.read_text(encoding='ascii').strip()
except OSError as exc:
    raise RuntimeError('No se puede leer la clave local del Desktop.') from exc
if len(SECRET_DESKTOP) < 50:
    raise RuntimeError('La clave local no cumple el tamaño mínimo.')
os.environ['SECRET_KEY'] = SECRET_DESKTOP

from .settings import *  # noqa: F401,F403,E402

DESKTOP_FOODTRUCK_OFFLINE = (PROJECT_ROOT / 'DESKTOP_FOODTRUCK_OFFLINE').is_file()
_mostrador_instalado = PROJECT_ROOT / 'DESKTOP_MOSTRADOR_SLUG'
DESKTOP_MOSTRADOR_SLUG = (
    _mostrador_instalado.read_text(encoding='ascii').strip()
    if _mostrador_instalado.is_file() else 'foodtruck' if DESKTOP_FOODTRUCK_OFFLINE else ''
)
_instalacion = PROJECT_ROOT / 'DESKTOP_NAME'
DESKTOP_INSTALL_NAME = _instalacion.read_text(encoding='utf-8-sig').strip() if _instalacion.is_file() else ''
_accesos = ConfigParser(interpolation=None)
_accesos.read(PROJECT_ROOT / 'Caja Foodtruck.url', encoding='ascii')
DESKTOP_FOODTRUCK_WEB_URL = _accesos.get('InternetShortcut', 'URL', fallback='')

SECRET_KEY = SECRET_DESKTOP
DEBUG = False
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
CSRF_TRUSTED_ORIGINS = ['http://127.0.0.1:8765', 'http://localhost:8765']
DATABASES = {'default': {'ENGINE': 'django.db.backends.sqlite3', 'NAME': DATA_DIR / 'desktop.sqlite3', 'OPTIONS': {'timeout': 20}}}
MEDIA_ROOT = str(DATA_DIR / 'media')
STATIC_ROOT = str(DATA_DIR / 'staticfiles')
# STERAK_DESKTOP_ASSETS_LOCAL_FALLBACK_R1
# Ruta distinta a /static/ para evitar caché de recursos viejos en Desktop.
# No cambia Render, no afecta SQLite ni las ventas.
STATIC_URL = '/desktop-assets/'
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_PROXY_SSL_HEADER = None
ARCA_FISCAL_ENABLED = False
STERAK_DESKTOP_MODE = True
# STERAKFOOD_DESKTOP_6D_LOCAL
SM_LOCAL_MODE = True
DESKTOP_OPERACION_6D = True
if 'desktop6d' not in INSTALLED_APPS:
    INSTALLED_APPS += ['desktop6d']
STATICFILES_DIRS = [p for p in STATICFILES_DIRS if Path(p).is_dir()]

# Las operaciones fiscales no se emiten offline. El operador debe usar la web autorizada.
os.environ['ARCA_FISCAL_ENABLED'] = '0'
LOCAL_CONFIG = DATA_DIR / 'config.json'
if LOCAL_CONFIG.is_file():
    try:
        _local = json.loads(LOCAL_CONFIG.read_text(encoding='utf-8'))
        PANEL_PIN = str(_local.get('panel_pin') or '')
    except (ValueError, OSError):
        PANEL_PIN = ''
else:
    PANEL_PIN = ''


# SF_6F12E_PILOTO_DESKTOP_FLAG
try:
    STERAK_6F12E_PILOTO = (LOCAL_CONFIG.is_file() and
        bool(json.loads(LOCAL_CONFIG.read_text(encoding='utf-8')).get('mesas_bidireccionales_piloto', False)))
except (ValueError, OSError):
    STERAK_6F12E_PILOTO = False

# SF_6F12F_R52_ONLINE: OFF por defecto. No habilitar en este instalador.
# Activación requiere decisión explícita y receptor Neon listo.
try:
    STERAK_6F12F_R52_DESKTOP = (LOCAL_CONFIG.is_file() and
        json.loads(LOCAL_CONFIG.read_text(encoding='utf-8')).get('cobros_online_r52', False) is True)
except (ValueError, OSError):
    STERAK_6F12F_R52_DESKTOP = False


# R25L: después de vincular, solo el propietario validado por la web.
AUTHENTICATION_BACKENDS = ['desktop6c.owner_identity.DesktopOwnerBackend']
