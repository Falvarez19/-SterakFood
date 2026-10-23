"""Check POS remote authorization without sending sales or exposing the token."""
import json
import sys
from pathlib import Path

import requests

CONFIG = Path(__file__).resolve().parent.parent / 'datos_locales' / 'sync_pos_config.json'
URL = 'https://buffetclubsm.com.ar/api/sync/pos/catalogo/'


def main():
    try:
        token = json.loads(CONFIG.read_text(encoding='utf-8')).get('token', '')
    except (OSError, ValueError, TypeError):
        print('SIN VINCULAR: todavia no hay una clave valida en esta PC.')
        return 2
    if not isinstance(token, str) or len(token) < 32:
        print('SIN VINCULAR: la clave guardada no es valida.')
        return 2
    try:
        response = requests.get(
            URL, headers={'X-SM-POS-TOKEN': token},
            timeout=(5, 12), allow_redirects=False,
        )
    except requests.RequestException:
        print('SIN CONEXION: no pude comunicarme con Render. No se enviaron ventas.')
        return 3
    if response.status_code == 200:
        try:
            data = response.json()
        except ValueError:
            print('RENDER RESPONDIO, pero devolvio un formato inesperado.')
            return 4
        if data.get('status') == 'ok' and isinstance(data.get('productos'), list):
            print('RENDER VINCULADO: autenticacion y lectura de catalogo correctas.')
            print('Esto NO comprueba cobros, impresion ni sincronizacion de ventas.')
            return 0
        print('RENDER RESPONDIO, pero no confirmo el catalogo POS.')
        return 4
    if response.status_code == 403:
        print('CLAVE RECHAZADA (403): revisa SM_POS_PUSH_TOKEN en Render y esta PC.')
        return 5
    if response.status_code == 404:
        print('RUTA NO ENCONTRADA (404): comproba el deploy y las URLs de Render.')
        return 6
    print('RENDER NO LISTO: HTTP ' + str(response.status_code) + '.')
    return 7


if __name__ == '__main__':
    sys.exit(main())
