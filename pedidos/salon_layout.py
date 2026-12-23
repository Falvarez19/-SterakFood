"""Plano de salón compartido: no lee ni modifica ventas, caja ni comandas.

Web/Neon es autoridad. Desktop usa su vinculación HTTPS existente y conserva
la última copia de solo-lectura si Render no responde.
"""
from __future__ import annotations

import json
import logging
import requests
from cryptography.fernet import InvalidToken
from django.conf import settings
from django.db import connection, transaction
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from .models import DistribucionSalon

LOG = logging.getLogger(__name__)
MAX_BODY = 65_536
CAMPOS_TAMANO = ('tamano_numeradas', 'tamano_nombradas')


def _res(d, code=200):
    response = JsonResponse(d, status=code, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'no-store, private'
    return response


def mesas_visibles(mesas, cantidad_inicial):
    """IDs operativos en orden de grilla, con compatibilidad con planos anteriores."""
    meta = (mesas or {}).get('__config__') or {}
    if 'visibles' in meta:
        return meta['visibles']
    cantidad = max(1, min(200, meta.get('cantidad', cantidad_inicial)))
    return list(range(1, cantidad + 1))


def _validar(data):
    """Verifica únicamente datos de diseño; ningún identificador POS se renumera.

    Las claves numéricas son IDs operativos estables (1..200). "numero_visible" y
    "etiqueta" son lo que ve el operador, nunca un ID de transacción/cobro.
    """
    if not isinstance(data, dict):
        raise ValueError('Datos del plano inválidos.')
    modo = data.get('modo')
    mesas = data.get('mesas')
    if modo not in ('cuadros', 'plano') or not isinstance(mesas, dict) or len(mesas) > 201:
        raise ValueError('Modo o cantidad de mesas inválidos.')
    meta = mesas.get('__config__')
    seleccion = None
    if meta is not None:
        if not isinstance(meta, dict) or set(meta) - {'cantidad', 'tema_menu', 'modo', 'visibles'}:
            raise ValueError('Configuración visual inválida.')
        cantidad = meta.get('cantidad')
        if type(cantidad) is not int or not 1 <= cantidad <= 200:
            raise ValueError('Cantidad de mesas inválida.')
        if 'visibles' in meta:
            seleccion = meta['visibles']
            if (not isinstance(seleccion, list) or len(seleccion) != cantidad
                    or any(type(n) is not int or not 1 <= n <= 200 for n in seleccion)
                    or len(set(seleccion)) != cantidad):
                raise ValueError('Elegí mesas distintas del 1 al 200.')
        tema = meta.get('tema_menu', 'oscuro')
        if tema not in ('oscuro', 'crema'):
            raise ValueError('Tema del menú inválido.')
        if meta.get('modo', modo) != modo:
            raise ValueError('Modo de vista inconsistente.')
    else:
        cantidad = 200
        tema = 'oscuro'
    limpio = {}
    for numero, posicion in mesas.items():
        if numero == '__config__':
            continue
        if (not isinstance(numero, str) or not numero.isascii() or
                not numero.isdecimal() or numero != str(int(numero)) or
                not 1 <= int(numero) <= 200 or not isinstance(posicion, dict)):
            raise ValueError('Número o posición de mesa inválido.')
        permitidos = {'x', 'y', 'forma', 'etiqueta', 'numero_visible', 'ancho', 'alto', 'sillas'}
        if not {'x', 'y', 'forma'}.issubset(posicion) or set(posicion) - permitidos:
            raise ValueError('Estructura de mesa inválida.')
        x, y, forma = posicion['x'], posicion['y'], posicion['forma']
        if (type(x) is not int or type(y) is not int or
                not 0 <= x <= 90 or not 0 <= y <= 90 or
                forma not in ('redonda', 'rectangular')):
            raise ValueError('Coordenadas o forma de mesa fuera del plano.')
        etiqueta = posicion.get('etiqueta', '')
        if not isinstance(etiqueta, str) or len(etiqueta) > 40 or any(ord(c) < 32 for c in etiqueta):
            raise ValueError('Nombre de mesa inválido.')
        n_visible = posicion.get('numero_visible', int(numero))
        if type(n_visible) is not int or not 1 <= n_visible <= 99999:
            raise ValueError('Número visible de mesa inválido.')
        ancho = posicion.get('ancho', 68)
        alto = posicion.get('alto', 60)
        sillas = posicion.get('sillas', 4)
        if (type(ancho) is not int or not 48 <= ancho <= 180 or
                type(alto) is not int or not 45 <= alto <= 120 or
                type(sillas) is not int or not 0 <= sillas <= 12):
            raise ValueError('Tamaño o sillas de mesa inválidos.')
        limpio[numero] = {'x': x, 'y': y, 'forma': forma, 'ancho': ancho, 'alto': alto,
                          'sillas': sillas, 'etiqueta': etiqueta.strip(), 'numero_visible': n_visible}
    ids_activos = seleccion if seleccion is not None else [int(k) for k in limpio if int(k) <= cantidad]
    numeros = set()
    nombres = set()
    for numero in ids_activos:
        posicion = limpio.get(str(numero), {})
        visible = posicion.get('numero_visible', numero)
        nombre = posicion.get('etiqueta', '').casefold()
        if visible in numeros:
            raise ValueError('Dos mesas activas tienen el mismo número visible.')
        if nombre and nombre in nombres:
            raise ValueError('Dos mesas activas tienen el mismo nombre.')
        numeros.add(visible)
        nombres.add(nombre)
    if meta is not None:
        limpio['__config__'] = {'cantidad': cantidad, 'tema_menu': tema, 'modo': modo}
        if seleccion is not None:
            limpio['__config__']['visibles'] = seleccion
    return modo, limpio


def _tamanos(data, row=None):
    # Both API fields remain readable for earlier Desktop versions, while
    # the selected numbered-table size is the shared setting for all cards.
    permitidos = dict(DistribucionSalon.TAMANOS)
    for campo in CAMPOS_TAMANO:
        if campo in data and (not isinstance(data[campo], str) or data[campo] not in permitidos):
            raise ValueError('Tamaño de cuadros inválido.')
    valor = data.get('tamano_numeradas', data.get('tamano_nombradas',
                                                getattr(row, 'tamano_numeradas', 'automatico')))
    if not isinstance(valor, str) or valor not in permitidos:
        raise ValueError('Tamaño de cuadros inválido.')
    return dict.fromkeys(CAMPOS_TAMANO, valor)


def _estado(row, **extras):
    return {'status': 'ok', 'version': row.version, 'modo': row.modo,
            'mesas': row.mesas, **_tamanos({}, row), **extras}


def _almacenar(data):
    modo, mesas = _validar(data)
    version = data.get('version')
    if type(version) is not int or not 0 <= version < 2**63 - 1:
        raise ValueError('Versión de plano inválida.')
    with transaction.atomic():
        row, _ = DistribucionSalon.objects.select_for_update().get_or_create(pk=1)
        tamanos = _tamanos(data, row)
        if row.modo == modo and row.mesas == mesas and all(getattr(row, campo) == valor for campo, valor in tamanos.items()):
            return _estado(row)
        if row.version != version:
            return {'status': 'conflicto', 'mensaje': 'Otra computadora modificó el plano. Recargalo antes de guardar.'}
        row.modo, row.mesas = modo, mesas
        for campo, valor in tamanos.items():
            setattr(row, campo, valor)
        row.version += 1
        row.save(update_fields=['modo', 'mesas', 'version', 'actualizado', *CAMPOS_TAMANO])
    return _estado(row)


def _cachear_remoto(data):
    modo, mesas = _validar(data)
    version = data.get('version')
    if type(version) is not int or version < 0:
        raise ValueError('Versión de plano incompatible.')
    with transaction.atomic():
        row, _ = DistribucionSalon.objects.select_for_update().get_or_create(pk=1)
        tamanos = _tamanos(data, row)
        if (row.modo, row.mesas, row.version) != (modo, mesas, version) or any(getattr(row, campo) != valor for campo, valor in tamanos.items()):
            row.modo, row.mesas, row.version = modo, mesas, version
            for campo, valor in tamanos.items():
                setattr(row, campo, valor)
            row.save(update_fields=['modo', 'mesas', 'version', 'actualizado', *CAMPOS_TAMANO])
    return _estado(row)


def _remoto(method, body=None):
    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eDevice
    from desktop6c.security import clean_server_url, decrypt_token
    link = DesktopLink.objects.first()
    device = Desktop6eDevice.objects.filter(pk=1).first()
    if not link or not device:
        raise ValueError('Desktop no vinculado a Render.')
    headers = {
        'Authorization': 'Bearer ' + decrypt_token(link.token_ciphertext),
        'X-Sterak-Device': str(device.uid),
        'X-Sterak-Installation': str(link.web_instance_id),
        'Accept': 'application/json',
    }
    url = clean_server_url(link.server_url) + '/desktop/api/v1/distribucion-salon/'
    if method == 'POST':
        headers['Content-Type'] = 'application/json'
    with requests.request(method, url, headers=headers, json=body if method == 'POST' else None,
                          timeout=(3, 5) if method == 'GET' else (6, 35), allow_redirects=False) as r:
        if len(r.content) > MAX_BODY or r.status_code not in (200, 409):
            raise ValueError('Render no confirmó el plano (HTTP %s).' % r.status_code)
        dato = r.json()
        if not isinstance(dato, dict):
            raise ValueError('Plano remoto incompatible.')
        return dato, r.status_code


def escritorio_con_plano_central():
    if (not getattr(settings, 'STERAK_DESKTOP_MODE', False)
            or not getattr(settings, 'DESKTOP_INSTALL_NAME', '')
            or getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False)):
        return False
    from desktop6c.models import DesktopLink
    return DesktopLink.objects.exists()


def plano_del_servidor():
    """Actualiza la copia visual con el mismo enlace que autentica el equipo."""
    from desktop6c.locking import sync_lock

    try:
        with sync_lock(settings.DATA_DIR / 'plano-salon') as adquirido:
            if adquirido:
                data, status = _remoto('GET')
                if status == 200 and data.get('status') == 'ok':
                    return _cachear_remoto(data)
    except (InvalidToken, OSError, ValueError, requests.RequestException):
        return None


@never_cache
@require_http_methods(['GET', 'POST'])
def salon_layout_api(request):
    """Browser session: same URL for Web and Desktop; edits on Neon only."""
    if not request.session.get('dashboard_auth'):
        return _res({'status': 'error', 'mensaje': 'No autorizado.'}, 403)
    desktop = getattr(settings, 'STERAK_DESKTOP_MODE', False)
    central = escritorio_con_plano_central()
    if request.method == 'GET':
        if central:
            data = plano_del_servidor()
            if data:
                return _res({**data, 'sincronizacion': 'neon'})
        row, _ = DistribucionSalon.objects.get_or_create(pk=1)
        return _res(_estado(row, sincronizacion='offline' if desktop else 'neon'))
    if len(request.body) > MAX_BODY:
        return _res({'status': 'error', 'mensaje': 'Plano demasiado grande.'}, 413)
    try:
        payload = json.loads(request.body.decode('utf-8'))
        _validar(payload)
        _tamanos(payload)
    except (TypeError, ValueError, UnicodeDecodeError) as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, 400)
    if central:
        from desktop6c.locking import sync_lock

        try:
            with sync_lock(settings.DATA_DIR / 'plano-salon') as adquirido:
                if not adquirido:
                    return _res({'status': 'error', 'mensaje': 'El plano se está actualizando. Intentá de nuevo.'}, 409)
                resultado, status = _remoto('POST', payload)
                if status == 200 and resultado.get('status') == 'ok':
                    resultado = {**_cachear_remoto(resultado), 'sincronizacion': 'neon'}
                return _res(resultado, status)
        except (InvalidToken, OSError, ValueError, requests.RequestException):
            return _res({'status': 'error', 'mensaje': 'Conectate a la web para guardar la distribución.'}, 503)
    resultado = _almacenar(payload)
    return _res(resultado, 409 if resultado['status'] == 'conflicto' else 200)


@csrf_exempt
@never_cache
@require_http_methods(['GET', 'POST'])
def desktop_layout_api(request):
    """Plano: equipo registrado y token vigente, sin exigir autorización de cobros."""
    from desktop6c.api import _authenticate, _denied
    from desktop6e.cobros_6f12f import _identidad_registrada, RechazoCobro
    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or connection.vendor != 'postgresql':
        return _res({'status': 'error', 'mensaje': 'Solo servidor central.'}, 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _identidad_registrada(request, token)
    except RechazoCobro as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, exc.status)
    if request.method == 'GET':
        row, _ = DistribucionSalon.objects.get_or_create(pk=1)
        return _res(_estado(row))
    if len(request.body) > MAX_BODY or request.content_type != 'application/json':
        return _res({'status': 'error', 'mensaje': 'Solicitud inválida.'}, 400)
    try:
        data = json.loads(request.body.decode('utf-8'))
        resultado = _almacenar(data)
    except (TypeError, ValueError, UnicodeDecodeError) as exc:
        return _res({'status': 'error', 'mensaje': str(exc)}, 400)
    return _res(resultado, 409 if resultado['status'] == 'conflicto' else 200)

@never_cache
@require_http_methods(['GET'])
def estado_enlace_salon(request):
    """Una consulta de salud explicativa; NUNCA habilita pagos ni envía ventas."""
    if not request.session.get('dashboard_auth'):
        return _res({'status': 'error', 'mensaje': 'No autorizado.'}, 403)
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return _res({'status': 'ok' if connection.vendor == 'postgresql' else 'offline',
                     'mensaje': 'Web conectada a Neon' if connection.vendor == 'postgresql' else 'Sin PostgreSQL central',
                     'cobros_directos': bool(getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False)
                                             and getattr(settings, 'STERAK_6F12F_COBROS_SERVIDOR', False))})
    try:
        import requests
        from desktop6c.models import DesktopLink
        from desktop6c.security import clean_server_url, decrypt_token
        from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
        from django.utils import timezone
        link = DesktopLink.objects.first()
        device = Desktop6eDevice.objects.filter(pk=1).first()
        if not link or not device:
            return _res({'status': 'offline', 'mensaje': 'Esta PC no está vinculada a Neon.'})
        servidor = clean_server_url(link.server_url)
        cabeceras = {'Authorization':'Bearer ' + decrypt_token(link.token_ciphertext),
                     'X-Sterak-Device':str(device.uid),
                     'X-Sterak-Installation':str(link.web_instance_id),
                     'Accept':'application/json'}
        respuestas = {}
        for nombre, ruta in [('mesas', '/desktop/api/v1/mesas-sync-6f12e/'),
                             ('cobros', '/desktop/api/v1/cobros-6f12f/')]:
            with requests.get(servidor+ruta,headers=cabeceras,timeout=(3,5),allow_redirects=False) as r:
                if r.status_code != 200 or len(r.content) > 900_000:
                    # A 403 is an authorization rejection, not proof that the network failed.
                    if r.status_code in (401, 403):
                        return _res({'status':'pendiente', 'mensaje':'Render responde; autorización pendiente en '+nombre+' (HTTP '+str(r.status_code)+').'})
                    return _res({'status':'offline', 'mensaje':'Render no respondió '+nombre+' (HTTP '+str(r.status_code)+'). Reconectando automáticamente.'})
                data = r.json()
                if not isinstance(data, dict) or data.get('status') != 'ok' or data.get('installation_id') != str(link.web_instance_id):
                    return _res({'status':'offline','mensaje':'Respuesta incompatible en '+nombre+'.'})
                respuestas[nombre] = data
        ck = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
        if not ck or ck.conflict:
            return _res({'status':'pendiente','mensaje':'Render conectado; conflicto de sincronización local.'})
        ultima = (timezone.now() - ck.last_success).total_seconds() if ck.last_success else None
        if ultima is None or ultima > 120:
            return _res({'status':'pendiente','mensaje':'Render conectado; el sincronizador Desktop no tiene actividad reciente.'})
        if ck.remote_version != respuestas['mesas'].get('version'):
            return _res({'status':'pendiente','mensaje':'Render conectado; hay mesas por sincronizar.'})
        return _res({'status':'ok','mensaje':'Desktop y Render conectados · Neon v'+str(ck.remote_version),
                     'cobros_directos':respuestas['cobros'].get('cobros_directos') is True,
                     'cobros_habilitados':respuestas['cobros'].get('cobros_habilitados') is True})
    except Exception as exc:
        LOG.warning('Estado de enlace a Render: %s', type(exc).__name__)
        return _res({'status':'offline','mensaje':'Sin conexión con Render. Reconectando automáticamente.'})

@never_cache
@require_http_methods(['GET', 'POST'])
def cobros_directos_pc(request):
    """Local opt-in: changes ONLY this PC's config, after Render verifies.

    The Django process must be restarted for settings_desktop to load the flag.
    Never alters SQLite, Neon sales, fiscal or remote environment variables.
    """
    if not request.session.get('dashboard_auth'):
        return _res({'status':'error','mensaje':'No autorizado'},403)
    if not getattr(settings,'STERAK_DESKTOP_MODE',False):
        return _res({'status':'error','mensaje':'Configuración exclusiva de Desktop.'},404)
    import os
    import pathlib
    from datetime import datetime
    from desktop6e.models import Desktop6f12SyncCheckpoint
    p = pathlib.Path(settings.LOCAL_CONFIG)
    try:
        original=p.read_bytes()
        conf=json.loads(original.decode('utf-8-sig'))
        if not isinstance(conf,dict) or type(conf.get('cobros_online_r52',False)) is not bool:
            raise ValueError('Configuración local inválida')
    except (OSError,ValueError,UnicodeDecodeError):
        return _res({'status':'error','mensaje':'config.json no puede leerse con seguridad.'},409)
    activo = conf.get('cobros_online_r52', False)
    if request.method == 'GET':
        return _res({'status':'ok', 'activo':activo,
                     'requiere_reinicio':activo != getattr(settings,'STERAK_6F12F_R52_DESKTOP',False)})
    try:
        data=json.loads(request.body.decode('utf-8'))
        nuevo=data.get('activar')
        if type(nuevo) is not bool or data.get('confirmacion') != 'COBROS ONLINE':
            raise ValueError('Confirmación inválida.')
    except (ValueError,TypeError,UnicodeDecodeError):
        return _res({'status':'error','mensaje':'Confirmación inválida.'},400)
    if nuevo == activo:
        return _res({'status':'ok','activo':activo,'requiere_reinicio':False,'mensaje':'Ya estaba configurado.'})
    if not nuevo:
        from pedidos.models import RespaldoMesasLocal

        respaldo = RespaldoMesasLocal.objects.filter(pk=1).first()
        punto = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
        pendientes = (respaldo.datos if respaldo else {}, punto.base_snapshot if punto else {})
        if any(cuenta.get('items') for mesas in pendientes
               if isinstance(mesas, dict) for cuenta in mesas.values() if isinstance(cuenta, dict)):
            return _res({'status': 'error', 'mensaje':
                         'Cerrá y sincronizá las mesas abiertas antes de volver al cobro local.'}, 409)
    if nuevo:
        try:
            from django.utils import timezone
            from desktop6c.models import DesktopLink
            from desktop6e.models import Desktop6eDevice
            from desktop6c.security import clean_server_url, decrypt_token
            import requests
            link=DesktopLink.objects.first(); device=Desktop6eDevice.objects.filter(pk=1).first()
            ck=Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
            if not link or not device or not ck or ck.conflict or not ck.last_success:
                return _res({'status':'error','mensaje':'Primero resolvé la sincronización con Neon.'},409)
            from pedidos.models import RespaldoMesasLocal
            registro = RespaldoMesasLocal.objects.filter(pk=1).first()
            if not registro or registro.version != ck.local_version:
                return _res({'status':'error','mensaje':'Mesas locales pendientes de sincronizar.'},409)
            if (timezone.now()-ck.last_success).total_seconds() > 120:
                return _res({'status':'error','mensaje':'El sincronizador no está actualizado.'},409)
            url=clean_server_url(link.server_url)
            headers={'Authorization':'Bearer '+decrypt_token(link.token_ciphertext),
                     'X-Sterak-Device':str(device.uid),
                     'X-Sterak-Installation':str(link.web_instance_id),
                     'Accept':'application/json'}
            with requests.get(url+'/desktop/api/v1/cobros-6f12f/',headers=headers,timeout=(6,35),allow_redirects=False) as r:
                if r.status_code != 200 or len(r.content) > 12000:
                    raise ValueError('Receptor de cobros no disponible.')
                remoto=r.json()
            with requests.get(url+'/desktop/api/v1/mesas-sync-6f12e/',headers=headers,timeout=(6,35),allow_redirects=False) as r:
                if r.status_code != 200 or len(r.content) > 900000:
                    raise ValueError('Mesas compartidas no disponibles.')
                mesas=r.json()
            if not (isinstance(remoto,dict) and remoto.get('cobros_directos') is True and
                    remoto.get('cobros_habilitados') is True and
                    remoto.get('installation_id') == str(link.web_instance_id) and
                    remoto.get('device_id') == str(device.uid) and
                    isinstance(mesas,dict) and mesas.get('installation_id') == str(link.web_instance_id) and
                    ck.remote_version == mesas.get('version')):
                return _res({'status':'error','mensaje':'Render no autorizó cobros directos o las mesas no están conciliadas.'},409)
        except Exception as exc:
            LOG.warning('Habilitar cobro Desktop: %s',type(exc).__name__)
            return _res({'status':'error','mensaje':'No se pudo verificar Neon. No se activó nada.'},503)
    copia=p.parent / 'respaldos_6f12f' / ('config_antes_cobros_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json')
    temporal=p.with_name(p.name+'.sf_nuevo')
    try:
        # This endpoint runs INSIDE Desktop: do not demand the server be stopped.
        # Compare original file again before writing atomically.
        if p.read_bytes()!=original or temporal.exists():
            return _res({'status':'error','mensaje':'Cambió config.json. Volvé a cargar.'},409)
        copia.parent.mkdir(parents=True,exist_ok=True)
        with copia.open('xb') as f:
            f.write(original); f.flush(); os.fsync(f.fileno())
        conf['cobros_online_r52']=nuevo
        raw=(json.dumps(conf,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        with temporal.open('xb') as f:
            f.write(raw); f.flush(); os.fsync(f.fileno())
        os.replace(temporal,p)
    except (OSError,ValueError) as exc:
        LOG.warning('Configuración de cobros local no escrita: %s',type(exc).__name__)
        return _res({'status':'error','mensaje':'No se pudo guardar config.json; se conservó respaldo.'},503)
    finally:
        if temporal.exists():
            try: temporal.unlink()
            except OSError: pass
    return _res({'status':'ok','activo':nuevo,'requiere_reinicio':True,
                 'mensaje':'Configuración guardada. Cerrá y reiniciá Desktop antes de operar.'})
