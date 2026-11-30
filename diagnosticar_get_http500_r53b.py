"""R5.3B: diagnostico protegido de fallas HTTP 500 en Render.

Unicamente consulta APIs GET autenticadas. No hace POST/PUT/PATCH/DELETE;
no toca config.json, no habilita flags, no cambia mesas, ventas ni pagos.
Nota: la autenticacion GET existente puede actualizar 'last_used_at' del token
remoto como metadato tecnico de acceso; NO es una transaccion operativa.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from uuid import UUID

EQUIPO_PILOTO = 'ba87c282-db35-451b-a0df-a9e54ca50fec'
RONDAS = 3
PAUSA_SEGUNDOS = 3
RUTAS = (
    ('cobros', '/desktop/api/v1/cobros-6f12f/'),
    ('mesas', '/desktop/api/v1/mesas-sync-6f12e/'),
    ('historial', '/desktop/api/v1/historial-ventas-6f12f/'),
)


class Bloqueo(RuntimeError):
    pass


def proyecto_actual():
    aqui = Path(__file__).resolve().parent
    for ubicacion in (aqui, *aqui.parents):
        if (ubicacion / 'manage.py').is_file() and (ubicacion / 'SisPedidos' / 'settings_desktop.py').is_file():
            return ubicacion
    raise Bloqueo('Extrae la carpeta de diagnostico dentro del proyecto SterakFood (donde esta manage.py).')


def entorno_local():
    raiz = proyecto_actual()
    sys.path.insert(0, str(raiz))
    os.chdir(raiz)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    import django
    django.setup()
    from django.conf import settings
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        raise Bloqueo('Esta herramienta exige settings_desktop (SQLite), no entorno web.')
    if not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        raise Bloqueo('Mesas sincronizadas 6F12E no estan activas en Desktop.')
    archivo = Path(settings.LOCAL_CONFIG)
    try:
        opciones = json.loads(archivo.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError, UnicodeError) as exc:
        raise Bloqueo('No se puede verificar config.json del Desktop. No se modifica nada.') from exc
    if not isinstance(opciones, dict) or opciones.get('cobros_online_r52', False) is not False:
        raise Bloqueo('El flag cobros_online_r52 NO esta confirmado como APAGADO. No diagnosticar.')
    if getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False) is not False:
        raise Bloqueo('El flag Django de cobros Desktop no esta APAGADO. Detener.')

    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
    from pedidos.models import RespaldoMesasLocal
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    checkpoint = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    respaldo = RespaldoMesasLocal.objects.filter(pk=1).first()
    if not all((link, device, checkpoint, respaldo)):
        raise Bloqueo('Falta vinculo o checkpoint en SQLite. Ningun cobro activado.')
    if str(device.uid) != EQUIPO_PILOTO or str(UUID(str(device.uid))) != EQUIPO_PILOTO:
        raise Bloqueo('Esta PC no coincide con el UUID del piloto. Solo diagnosticar en PC principal.')
    if checkpoint.conflict or not checkpoint.inicializado or checkpoint.local_version != respaldo.version:
        raise Bloqueo('SQLite o checkpoint con conflicto/atraso. No activar cobros.')
    if not isinstance(respaldo.datos, dict) or not isinstance(checkpoint.base_snapshot, dict):
        raise Bloqueo('Mesas SQLite no validas; no activar cobros.')
    print('[OK] PC piloto reconocida; flag Desktop APAGADO; checkpoint sin conflicto.', flush=True)
    print('[INFO] SQLite version %s; checkpoint Neon version %s; mesas locales abiertas %s.' % (
        respaldo.version, checkpoint.remote_version, len(respaldo.datos)), flush=True)
    return link, device, checkpoint, respaldo


def clasificar(resultados):
    """Clasificacion sin asumir que un 500 tiene causa confirmada."""
    fallos = [(nom, codigo) for ronda in resultados for nom, codigo in ronda.items() if codigo != 200]
    if not fallos:
        return ('ESTABLE', 'Todas las consultas respondieron HTTP 200 en las tres rondas.')
    codigos = {code for _, code in fallos}
    if 500 in codigos:
        errores_500 = {nom for nom, c in fallos if c == 500}
        if 'cobros' in errores_500 and 'mesas' not in errores_500 and 'historial' not in errores_500:
            return ('500_COBROS', 'El 500 afecta al receptor de cobros; revisar vista, autenticacion o base. Causa no confirmada.')
        if 'mesas' in errores_500 or 'historial' in errores_500:
            return ('500_VARIAS_APIS', 'Hay HTTP 500 tambien en otras APIs. Podria ser un servicio o BD comun; no esta confirmado.')
        return ('500_RENDER', 'Render devolvio HTTP 500. No es seguro activar cobros.')
    if any(c in (401,403) for c in codigos):
        return ('CREDENCIALES', 'Render rechazo algun GET por acceso o dispositivo. No activar.')
    if 404 in codigos:
        return ('RUTA', 'Render no encontro una API; comprobar version publicada.')
    if any(c in (429,502,503,504) for c in codigos):
        return ('INESTABLE', 'Render o su infraestructura respondieron con error temporal. No activar.')
    return ('RESPUESTA_INVALIDA', 'Uno o mas GET no respondieron HTTP 200. No activar.')


def analizar_cuerpo(nombre, data, link, device, ck, respaldo):
    if not isinstance(data, dict) or data.get('status') != 'ok':
        return 'CONTRATO_INVALIDO'
    if nombre == 'cobros':
        if (data.get('schema') != 1 or
            data.get('installation_id') != str(link.web_instance_id) or
            data.get('device_id') != str(device.uid) or
            data.get('postgresql') is not True or
            data.get('r53_guardas') != 'equipo_y_mesa' or
            data.get('cobros_habilitados') is not True):
            return 'BLOQUEADO_O_INCOMPATIBLE'
    elif nombre == 'mesas':
        if (data.get('installation_id') != str(link.web_instance_id) or
            type(data.get('version')) is not int or
            not isinstance(data.get('cuentas'), dict)):
            return 'CONTRATO_INVALIDO'
        if (data['version'] != ck.remote_version or
            data['cuentas'] != ck.base_snapshot or respaldo.datos != {} or data['cuentas'] != {}):
            return 'MESAS_NO_CONCILIADAS_O_NO_VACIAS'
    elif nombre == 'historial':
        if (data.get('schema') != 1 or data.get('origen') != 'neon' or
            not isinstance(data.get('ventas'), list)):
            return 'CONTRATO_INVALIDO'
    return None


def consultar(ruta, headers, servidor, nombre, link, device, ck, respaldo):
    import requests
    inicio = time.monotonic()
    try:
        with requests.get(servidor + ruta, headers=headers, timeout=(8, 65),
                          allow_redirects=False) as resp:
            ms = int((time.monotonic()-inicio)*1000)
            codigo = resp.status_code
            if codigo != 200:
                print('[%s] GET %s: HTTP %s (%s ms). Sin procesar contenido.' % (
                    'SERVIDOR' if codigo >= 500 else 'BLOQUEADO', nombre, codigo, ms), flush=True)
                return codigo
            if len(resp.content) > 900_000:
                print('[BLOQUEADO] GET %s: respuesta demasiado grande.' % nombre, flush=True)
                return 'RESPUESTA_GRANDE'
            try:
                body = resp.json()
            except ValueError:
                print('[BLOQUEADO] GET %s: respuesta HTTP 200 sin JSON valido.' % nombre, flush=True)
                return 'JSON_INVALIDO'
            error = analizar_cuerpo(nombre, body, link, device, ck, respaldo)
            if error:
                print('[BLOQUEADO] GET %s: %s (%s ms).' % (nombre, error, ms), flush=True)
                return error
            print('[OK] GET %s: HTTP 200, contrato validado (%s ms).' % (nombre, ms), flush=True)
            return 200
    except requests.exceptions.SSLError:
        clase = 'TLS_CERTIFICADO'
    except requests.exceptions.Timeout:
        clase = 'TIEMPO_ESPERA'
    except requests.exceptions.ConnectionError:
        clase = 'SIN_CONEXION'
    except requests.exceptions.RequestException:
        clase = 'ERROR_RED'
    print('[BLOQUEADO] GET %s: %s. No se muestran datos sensibles.' % (nombre, clase), flush=True)
    return clase


def main():
    # No solicita confirmacion porque SOLO consulta por GET.
    from control_exclusividad import exigir_desktop_cerrado
    exigir_desktop_cerrado()
    link, device, ck, respaldo = entorno_local()
    from desktop6c.security import clean_server_url, decrypt_token
    servidor = clean_server_url(link.server_url)
    token = decrypt_token(link.token_ciphertext)
    headers = {
        'Authorization': 'Bearer ' + token,
        'X-Sterak-Device': str(device.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
        'Accept': 'application/json',
    }
    print('[INFO] Solo GET autentificados. No se imprime la URL ni el token.', flush=True)
    resultados = []
    for i in range(RONDAS):
        print('--- RONDA %s/%s ---' % (i+1, RONDAS), flush=True)
        fila = {}
        for nombre, ruta in RUTAS:
            fila[nombre] = consultar(ruta, headers, servidor, nombre, link, device, ck, respaldo)
        resultados.append(fila)
        if i+1 < RONDAS:
            time.sleep(PAUSA_SEGUNDOS)
    categoria, mensaje = clasificar(resultados)
    print('--- RESULTADO ---', flush=True)
    print('[%s] %s' % (categoria, mensaje), flush=True)
    print('6F12F_R53B_DIAGNOSTICO_GET_%s' % categoria, flush=True)
    if categoria != 'ESTABLE':
        raise Bloqueo('No activar CMD 55. Pasar este diagnostico completo.')
    print('[OK] Tres rondas de GET sin errores observados. No garantiza que nunca vuelva a fallar.', flush=True)
    print('[IMPORTANTE] No ejecutar CMD 55 antes de compartir el resultado.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (Bloqueo, RuntimeError, KeyboardInterrupt) as exc:
        print('[BLOQUEADO] %s' % (str(exc) or 'Interrumpido'), file=sys.stderr, flush=True)
        sys.exit(1)
    except Exception as exc:
        # No divulgar datos de rutas, enlaces ni tokens en mensajes de excepcion.
        print('[BLOQUEADO] Diagnostico no completado (%s).' % type(exc).__name__,
              file=sys.stderr, flush=True)
        sys.exit(1)
