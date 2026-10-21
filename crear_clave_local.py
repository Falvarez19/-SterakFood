"""Genera una clave unica para la instalacion local. NO ejecuta migraciones."""
from pathlib import Path
from secrets import token_urlsafe

base = Path(__file__).resolve().parent / 'datos_locales'
base.mkdir(parents=True, exist_ok=True)
clave = base / 'django_secret.txt'
if not clave.exists():
    with clave.open('x', encoding='utf8') as archivo:
        archivo.write(token_urlsafe(64))
    print('Clave de la caja local creada.')
else:
    print('Clave de la caja local conservada. No fue reemplazada.')
