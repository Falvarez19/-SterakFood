"""R5.3B: preflight, activacion local reversible y auditoria GET de un solo pago piloto.

JAMAS emite POST, ni ejecuta cobros, ni altera SQLite/Neon. El unico archivo
operativo que puede editar, bajo confirmacion, es config.json de Desktop.
Requiere manualmente configuracion protegida del receptor en Render.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID

MESA = '99'
EQUIPO = 'ba87c282-db35-451b-a0df-a9e54ca50fec'
MAX_TOTAL = Decimal('30000.00')
R53 = 'equipo_y_mesa'
BASELINE = 'piloto_6f12f_r53b_historial_previo.json'


class Detenido(RuntimeError):
    pass


def proyecto():
    aqui = Path(__file__).resolve().parent
    for p in (aqui, *aqui.parents):
        if (p / 'manage.py').is_file() and (p / 'SisPedidos' / 'settings_desktop.py').is_file():
            return p
    raise Detenido('Extrae la carpeta R5.3B dentro del proyecto, junto a manage.py.')


def preparar_django():
    raiz = proyecto()
    sys.path.insert(0, str(raiz))
    os.chdir(raiz)
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    import django
    django.setup()
    from django.conf import settings
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        raise Detenido('Este equipo no esta en modo Desktop.')
    if not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        raise Detenido('Piloto de mesas 6F12E inactivo: no habilitar pagos.')
    return settings


def configuracion(settings):
    p = Path(settings.LOCAL_CONFIG)
    if not p.is_file():
        raise Detenido('No existe config.json del perfil Desktop. No crear configuraciones nuevas.')
    try:
        raw = p.read_bytes()
        obj = json.loads(raw.decode('utf-8-sig'))
    except (ValueError, OSError, UnicodeError) as ex:
        raise Detenido('config.json no puede leerse correctamente; no modificar.') from ex
    if not isinstance(obj, dict):
        raise Detenido('config.json no es un objeto JSON.')
    return p, raw, obj


def assert_flag(settings, expected):
    _, _, obj = configuracion(settings)
    local = obj.get('cobros_online_r52', False)
    if local is not expected or getattr(settings, 'STERAK_6F12F_R52_DESKTOP', None) is not expected:
        estado = 'ENCENDIDO' if expected else 'APAGADO'
        raise Detenido('Flag Desktop no coincide con %s. Verificar config.json y reiniciar Desktop.' % estado)


def escritorio_cerrado():
    from control_exclusividad import exigir_desktop_cerrado
    exigir_desktop_cerrado()


def datos_locales():
    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
    from pedidos.models import RespaldoMesasLocal
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    ck = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
    row = RespaldoMesasLocal.objects.filter(pk=1).first()
    if not link or not device or not ck or not row:
        raise Detenido('Falta vinculacion, registro de comandas o checkpoint local.')
    if str(device.uid) != EQUIPO or str(UUID(str(device.uid))) != EQUIPO:
        raise Detenido('ESTA PC NO ES LA AUTORIZADA PARA COBRAR. No activar en otras cajas.')
    if not ck.inicializado or ck.conflict or ck.local_version != row.version:
        raise Detenido('Checkpoint y SQLite no estan conciliados. No activar ni cobrar.')
    if not isinstance(row.datos, dict) or not isinstance(ck.base_snapshot, dict):
        raise Detenido('Datos de mesas o checkpoint invalidos.')
    return link, device, ck, row


def remoto(link, device, ruta, max_bytes=900_000):
    """GET autenticado. Tolera cold-start sin reintentar POST ni exponer secretos.

    Los reintentos son exclusivamente consultas GET. Un GET 403/404 o JSON
    incompatible se bloquea inmediatamente; errores transitorios se explican
    con clase/status, nunca con URL, token o cuerpo de respuesta.
    """
    import requests
    import time
    from desktop6c.security import clean_server_url, decrypt_token
    recurso = ruta.strip('/').split('/')[-1]
    try:
        servidor = clean_server_url(link.server_url)
        cabeceras = {
            'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
            'X-Sterak-Device': str(device.uid),
            'X-Sterak-Installation': str(link.web_instance_id),
            'Accept': 'application/json',
        }
    except (ValueError, OSError) as ex:
        raise Detenido('No se pudo validar el enlace/credencial de Render (sin revelar datos).') from ex

    reintentos = 3
    transient_http = {429, 502, 503, 504}
    for intento in range(1, reintentos + 1):
        try:
            # Render Free puede despertarse lentamente tras un periodo inactivo.
            # GET read timeout mayor que R5.3B original (18 s); no hay POST aqui.
            with requests.get(servidor + ruta, headers=cabeceras, timeout=(8, 65),
                              allow_redirects=False) as resp:
                codigo = resp.status_code
                if codigo in transient_http and intento < reintentos:
                    print('[INFO] GET %s: Render HTTP %s, repetire SOLO la consulta GET (%s/%s).' %
                          (recurso, codigo, intento, reintentos), flush=True)
                    time.sleep(3)
                    continue
                if codigo != 200:
                    raise Detenido('GET %s: Render respondio HTTP %s. No continuar.' % (recurso, codigo))
                if len(resp.content) > max_bytes:
                    raise Detenido('GET %s: respuesta Render demasiado grande. No continuar.' % recurso)
                try:
                    dato = resp.json()
                except ValueError as ex:
                    raise Detenido('GET %s: Render respondio HTTP 200 pero NO JSON valido.' % recurso) from ex
                break
        except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectTimeout) as ex:
            clase = type(ex).__name__
            if intento < reintentos:
                print('[INFO] GET %s: %s (posible arranque lento de Render), reintento %s/%s.' %
                      (recurso, clase, intento + 1, reintentos), flush=True)
                time.sleep(3)
                continue
            raise Detenido('GET %s: %s en %s intentos; verificar Render Live y la red.' %
                          (recurso, clase, reintentos)) from ex
        except requests.exceptions.SSLError as ex:
            raise Detenido('GET %s: fallo TLS/certificado. No desactivar seguridad HTTPS.' % recurso) from ex
        except requests.exceptions.ProxyError as ex:
            raise Detenido('GET %s: problema de proxy/red. No activar cobros.' % recurso) from ex
        except requests.exceptions.ConnectionError as ex:
            if intento < reintentos:
                print('[INFO] GET %s: ConnectionError, reintento GET %s/%s.' %
                      (recurso, intento + 1, reintentos), flush=True)
                time.sleep(3)
                continue
            raise Detenido('GET %s: ConnectionError en %s intentos; revisar DNS/red/Render.' %
                          (recurso, reintentos)) from ex
        except requests.RequestException as ex:
            raise Detenido('GET %s: error de red %s. No continuar.' %
                          (recurso, type(ex).__name__)) from ex
    else:
        raise Detenido('Render no respondio de forma estable. No continuar.')
    if not isinstance(dato, dict) or dato.get('status') != 'ok':
        raise Detenido('Respuesta GET %s: estado de Render no valido. No activar.' % recurso)
    return dato

def estado_render(link, device, habilitado):
    r = remoto(link, device, '/desktop/api/v1/cobros-6f12f/', 18000)
    if (r.get('schema') != 1 or r.get('installation_id') != str(link.web_instance_id)
            or r.get('device_id') != str(device.uid) or r.get('postgresql') is not True
            or r.get('r53_guardas') != R53 or r.get('cobros_habilitados') is not habilitado):
        raise Detenido('Receptor R5.3 no coincide con el estado requerido (%s). NO activar.' % habilitado)
    return r


def mesas_neon(link, device, ck):
    r = remoto(link, device, '/desktop/api/v1/mesas-sync-6f12e/')
    if (r.get('installation_id') != str(link.web_instance_id) or
            type(r.get('version')) is not int or not isinstance(r.get('cuentas'), dict)):
        raise Detenido('Snapshot Neon invalido o pertenece a otro restaurante.')
    if r['version'] != ck.remote_version:
        raise Detenido('La version Neon (%s) no coincide con checkpoint (%s). Esperar sync o diagnosticar.'
                       % (r['version'], ck.remote_version))
    return r


def no_hay_mesas(row, ck, neon):
    if row.datos != {} or ck.base_snapshot != {} or neon.get('cuentas') != {}:
        raise Detenido('Hay mesas abiertas o estado de referencia no vacio. No iniciar piloto.')


def comprobar_vacio(settings, habilitado, flag):
    assert_flag(settings, flag)
    link, device, ck, row = datos_locales()
    estado_render(link, device, habilitado)
    neon = mesas_neon(link, device, ck)
    no_hay_mesas(row, ck, neon)
    print('[OK] PC piloto e instalacion reconocidas; 6F12E sin conflictos.', flush=True)
    print('[OK] SQLite y Neon vacios y conciliados. Local=%s / Neon=%s.' % (row.version, neon['version']), flush=True)
    print('[OK] Cobros Render %s y Desktop %s.' % ('HABILITADOS' if habilitado else 'APAGADOS',
                                                  'HABILITADOS' if flag else 'APAGADOS'), flush=True)
    return link, device, ck, row, neon


def guardar_flag(settings, activo):
    p, original, obj = configuracion(settings)
    if obj.get('cobros_online_r52', False) is activo:
        raise Detenido('El flag ya esta en el estado solicitado. No es necesario escribir.')
    if not isinstance(obj.get('cobros_online_r52', False), bool):
        raise Detenido('El flag de cobro actual es ambiguo; detener.')
    copia = p.parent / 'respaldos_6f12f' / ('r53b_config_%s_%s.json' %
                                           ('activar' if activo else 'apagar', datetime.now().strftime('%Y%m%d_%H%M%S_%f')))
    copia.parent.mkdir(parents=True, exist_ok=True)
    with copia.open('xb') as f:
        f.write(original)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(copia, 0o600)
    except OSError:
        pass
    obj['cobros_online_r52'] = activo
    nuevo = (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    tmp = p.with_name(p.name + '.r53b_nuevo')
    if tmp.exists():
        raise Detenido('Existe un archivo temporal anterior. No sobrescribir; revisar.')
    try:
        with tmp.open('xb') as f:
            f.write(nuevo)
            f.flush()
            os.fsync(f.fileno())
        if p.read_bytes() != original:
            raise Detenido('config.json cambio mientras se preparaba. No escribir.')
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()
    _, _, verificado = configuracion(settings)
    if verificado.get('cobros_online_r52') is not activo:
        raise Detenido('No se pudo verificar el flag guardado. Conservar respaldo.')
    print('[OK] Respaldo local de config.json creado (SIN mostrar PIN):', copia, flush=True)
    print('[OK] SOLO config.json modificado. No se toco SQLite/Neon.', flush=True)


def historial(link, device):
    r = remoto(link, device, '/desktop/api/v1/historial-ventas-6f12f/', 70000)
    if r.get('origen') != 'neon' or r.get('schema') != 1 or not isinstance(r.get('ventas'), list):
        raise Detenido('Historial central no disponible o incompatible.')
    for v in r['ventas']:
        if type(v.get('id')) is not int or not isinstance(v.get('mesa'), str):
            raise Detenido('Una venta remota tiene formato no valido.')
    return r


def archivo_baseline(settings):
    return Path(settings.DATA_DIR) / BASELINE


def escribir_baseline(settings, data):
    p = archivo_baseline(settings)
    if p.exists():
        raise Detenido('Ya hay una prueba pendiente de verificar. No reemplazar referencia anterior.')
    with p.open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    print('[OK] Referencia de historial antes de cobrar guardada en el perfil Desktop.', flush=True)


def baseline(settings):
    p = archivo_baseline(settings)
    if not p.is_file():
        raise Detenido('Falta referencia anterior al cobro. No se puede afirmar si hubo duplicados.')
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError) as ex:
        raise Detenido('Archivo de referencia ilegible.') from ex
    if (data.get('schema') != 1 or data.get('mesa') != MESA or data.get('equipo') != EQUIPO
            or not isinstance(data.get('ventas_ids'), list) or data.get('tipo_pago') != 'efectivo'):
        raise Detenido('Referencia anterior incompatible.')
    return data


def modo_preparar(settings):
    escritorio_cerrado()
    comprobar_vacio(settings, habilitado=False, flag=False)
    if archivo_baseline(settings).exists():
        raise Detenido('Existe una referencia de prueba previa. No empezar una nueva.')
    print('6F12F_R53B_PREPARACION_GET_OK_SIN_COBROS', flush=True)
    print('Proximo paso: configurar SOLO 3 variables en Render y esperar Live.', flush=True)


def modo_validar_render(settings):
    escritorio_cerrado()
    comprobar_vacio(settings, habilitado=True, flag=False)
    print('6F12F_R53B_RENDER_APTO_UNA_PC', flush=True)
    print('La mesa autorizada NO se expone por GET: confirmar valor %s en Render.' % MESA, flush=True)


def modo_activar(settings):
    escritorio_cerrado()
    comprobar_vacio(settings, habilitado=True, flag=False)
    if archivo_baseline(settings).exists():
        raise Detenido('Hay una prueba pendiente de auditar. No activar nuevamente.')
    print('SE ACTIVARA EL FLAG DE COBROS SOLO EN ESTA PC, PARA UN PILOTO EN MESA %s.' % MESA, flush=True)
    print('IMPORTANTE: se creara una venta de prueba en la BD REAL Neon cuando cobres desde el POS.', flush=True)
    print('NO habilita facturacion, cuenta corriente, parcial ni offline.', flush=True)
    if input('Para confirmar escribi exactamente ACTIVAR PILOTO MESA 99: ').strip() != 'ACTIVAR PILOTO MESA 99':
        raise Detenido('Cancelado sin cambios.')
    escritorio_cerrado()
    comprobar_vacio(settings, habilitado=True, flag=False)
    guardar_flag(settings, True)
    print('6F12F_R53B_DESKTOP_ACTIVADO_MESA99', flush=True)
    print('Ahora podes abrir la PC principal. Deja la segunda PC cerrada.', flush=True)


def modo_precobro(settings):
    assert_flag(settings, True)
    link, device, ck, row = datos_locales()
    estado_render(link, device, True)
    if archivo_baseline(settings).exists():
        raise Detenido('Existe un precobro previo. No repetir: verificar primero el resultado.')
    if set(row.datos.keys()) != {MESA}:
        raise Detenido('El piloto requiere que SOLO la mesa 99 este abierta en SQLite.')
    from desktop6e.preflight_cobro_6f12f import revisar_mesa, PreflightNoListo
    try:
        verificado = revisar_mesa(MESA, exigir_cobros_habilitados=True)
    except PreflightNoListo as ex:
        raise Detenido('Comanda NO conciliada: '+str(ex)) from ex
    total = Decimal(str(verificado.get('total')))
    cuenta = row.datos.get(MESA) or {}
    items = cuenta.get('items')
    if (not isinstance(items, list) or len(items) != 1 or
            type(items[0].get('cantidad')) is not int or items[0]['cantidad'] != 1):
        raise Detenido('Para la prueba usar un solo producto con cantidad 1 en mesa 99.')
    if not (Decimal('0.00') < total <= MAX_TOTAL):
        raise Detenido('Total fuera del limite del piloto: ARS 0 a ARS %s.' % MAX_TOTAL)
    h = historial(link, device)
    data = {'schema': 1, 'mesa': MESA, 'equipo': EQUIPO,
            'total': format(total, '.2f'), 'tipo_pago': 'efectivo',
            'ventas_ids': [v['id'] for v in h['ventas']],
            'version_local': row.version, 'version_neon': verificado['version_neon'],
            'fecha_creacion_utc': datetime.now(timezone.utc).isoformat()}
    escribir_baseline(settings, data)
    print('[OK] Mesa 99 validada en SQLite, checkpoint y Neon.', flush=True)
    print('[OK] Una unidad de un producto. Total de prueba: ARS', data['total'], flush=True)
    print('6F12F_R53B_PRECOBRO_VALIDADO_SIN_POST', flush=True)
    print('Ahora: efectuar UNA SOLA vez el cobro completo en EFECTIVO desde el POS Desktop.', flush=True)
    print('Si hay error/timeout: NO repetir ni usar otro UUID; consultar antes el resultado.', flush=True)


def modo_post(settings):
    data = baseline(settings)
    link, device, ck, row = datos_locales()
    h = historial(link, device)
    prev = set(data['ventas_ids'])
    nuevas = [v for v in h['ventas'] if v['id'] not in prev]
    if len(nuevas) != 1:
        raise Detenido('Historial central muestra %s ventas nuevas (se esperaba 1). Verificar antes de seguir.' % len(nuevas))
    v = nuevas[0]
    if (v['mesa'] != MESA or v.get('medio') != 'efectivo'
            or Decimal(str(v.get('total'))) != Decimal(data['total'])):
        raise Detenido('La venta nueva NO corresponde exactamente con mesa 99 y total esperado.')
    # Verificar ticket real con los detalles guardados; GET exclusivo.
    ticket = remoto(link, device, '/desktop/api/v1/historial-ticket-6f12f/%s/' % v['id'], 100000)
    t = ticket.get('ticket')
    if (ticket.get('origen') != 'neon' or not isinstance(t, dict) or
            t.get('id') != v['id'] or t.get('mesa') != MESA or
            Decimal(str(t.get('total'))) != Decimal(data['total']) or
            t.get('estado') != 'Cobrado' or len(t.get('items', [])) != 1):
        raise Detenido('El comprobante central no confirma un unico producto cobrado.')
    neon = mesas_neon(link, device, ck)
    if MESA in neon['cuentas'] or MESA in row.datos:
        raise Detenido('Mesa 99 sigue abierta en Neon/SQLite. Verificar sincronizacion antes de repetir.')
    if ck.base_snapshot != neon['cuentas']:
        raise Detenido('Checkpoint y Neon no coinciden tras cobro.')
    print('[OK] Una sola venta nueva en historial Neon. ID central:', v['id'], flush=True)
    print('[OK] Ticket: una linea y total ARS %s. Mesa 99 libre en ambas bases.' % data['total'], flush=True)
    print('[OK] Checkpoint conciliado: SQLite %s | Neon %s.' % (row.version, neon['version']), flush=True)
    print('6F12F_R53B_PRIMER_COBRO_VERIFICADO_UNICO', flush=True)
    print('IMPORTANTE: esta venta ficticia quedo en el historial REAL de Neon.', flush=True)
    print('Desactivar ahora Render y luego Desktop. Conservar ID para tratamiento posterior.', flush=True)


def modo_desactivar(settings):
    escritorio_cerrado()
    p, _, obj = configuracion(settings)
    if obj.get('cobros_online_r52', False) is not True:
        raise Detenido('Desktop ya esta apagado o el flag no es booleano True. Revisar antes.')
    if input('Para APAGAR el piloto Desktop escribi DESACTIVAR PILOTO: ').strip() != 'DESACTIVAR PILOTO':
        raise Detenido('Cancelado. El piloto Desktop sigue activo.')
    escritorio_cerrado()
    guardar_flag(settings, False)
    print('6F12F_R53B_DESKTOP_APAGADO', flush=True)
    print('No elimina ventas ni mesas. Verificar que en Render STERAK_6F12F_COBROS_SERVIDOR=0.', flush=True)


def modo_verificar_apagado(settings):
    escritorio_cerrado()
    assert_flag(settings, False)
    link, device, ck, row = datos_locales()
    estado_render(link, device, False)
    neon = mesas_neon(link, device, ck)
    if MESA in row.datos or MESA in neon['cuentas']:
        raise Detenido('La mesa piloto sigue presente: revisar sin borrar ventas.')
    print('[OK] Render y Desktop con cobros apagados. Mesa 99 no aparece abierta.', flush=True)
    print('6F12F_R53B_PILOTO_TOTALMENTE_APAGADO', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('paso', choices=['preparar','validar-render','activar','precobro','post','desactivar','verificar-apagado'])
    args = parser.parse_args()
    settings = preparar_django()
    print('=== STERAKFOOD 6F12F R5.3B · %s ===' % args.paso.upper(), flush=True)
    {'preparar':modo_preparar,'validar-render':modo_validar_render,
     'activar':modo_activar,'precobro':modo_precobro,
     'post':modo_post,'desactivar':modo_desactivar,
     'verificar-apagado':modo_verificar_apagado}[args.paso](settings)


if __name__ == '__main__':
    try:
        main()
    except (Detenido, RuntimeError, KeyboardInterrupt) as ex:
        print('[BLOQUEADO] '+str(ex or 'Cancelado por teclado'), file=sys.stderr, flush=True)
        sys.exit(1)
    except Exception as ex:
        print('[BLOQUEADO] Error inesperado (%s). NO habilitar ni repetir cobros sin revisar.' %
              type(ex).__name__, file=sys.stderr, flush=True)
        sys.exit(1)
