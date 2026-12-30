"""6F.12E: conciliación conservadora de COMANDAS, no de cobros.

Usa snapshots/versiones con 3-way merge solo para mesas distintas. Una misma
mesa cambiada en Desktop y Neon requiere conciliación manual; nunca se pisa.
"""
from __future__ import annotations
import copy
import hashlib
import json
from decimal import Decimal, InvalidOperation
import requests
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from desktop6c.models import DesktopLink, RemoteObjectMap
from desktop6c.security import clean_server_url, decrypt_token
from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
from pedidos.models import RespaldoMesasLocal
from uuid import UUID


class ConflictoSync(RuntimeError):
    """Cambio incompatible de una misma mesa; requiere conciliacion."""
    pass


class ReintentoSync(RuntimeError):
    """Carrera CAS remota: volver a leer antes de fusionar, sin bloqueo."""
    pass


def _ocupadas(datos, producto_map=None, inverso=False):
    """Proyección operativa; nunca compartir ticket, pago, CAE o deuda."""
    if not isinstance(datos, dict) or len(datos) > 200:
        raise ValueError('Respaldo de mesas local inválido')
    resultado = {}
    for num, cuenta in datos.items():
        num = str(num)
        if not num.isdecimal() or not 1 <= int(num) <= 200 or not isinstance(cuenta, dict):
            raise ValueError('Mesa no válida')
        salientes = []
        for item in cuenta.get('items', []):
            if not isinstance(item, dict):
                raise ValueError('Producto inválido')
            try:
                cantidad = Decimal(str(item.get('cantidad', 0)))
                precio = Decimal(str(item.get('precio', 0)))
            except (TypeError, InvalidOperation, ValueError):
                raise ValueError('Precio/cantidad inválido')
            if not cantidad.is_finite() or cantidad <= 0:
                continue
            if (cantidad != cantidad.to_integral_value() or cantidad > 1000 or
                    not precio.is_finite() or precio < 0 or precio > 99999999.99):
                raise ValueError('Precio/cantidad fuera de rango')
            qr = item.get('qr_mesa') is True
            if str(item.get('origen') or '') == 'web' and not qr:
                raise ConflictoSync('Mesa con pedido QR: no se fusiona automáticamente')
            pid = int(item.get('producto_id') or 0)
            if pid > 0 and producto_map is not None:
                if pid not in producto_map:
                    raise ConflictoSync('Producto sin mapeo de catálogo: sincronizá primero los productos')
                pid = producto_map[pid]
            linea = {
                'producto_id': pid,
                'codigo': str(item.get('codigo') or '')[:80],
                'nombre': str(item.get('nombre') or '')[:200],
                'precio': float(precio),
                'cantidad': int(cantidad),
                'seleccionado': False,
                'cant_pagar': 1,
            }
            if qr:
                if (item.get('origen') != 'web' or type(item.get('detalle_id')) is not int
                        or type(item.get('pedido_id')) is not int or min(item['detalle_id'], item['pedido_id']) <= 0):
                    raise ConflictoSync('Pedido QR sin referencia de origen.')
                linea.update(origen='web', qr_mesa=True, pedido_id=item['pedido_id'], detalle_id=item['detalle_id'])
            if not linea['nombre']:
                raise ValueError('Nombre de producto faltante')
            salientes.append(linea)
        if salientes:
            nueva = {
                'mozo_id': None,
                'mozo_nombre': str(cuenta.get('mozo_nombre') or '')[:100],
                'items': salientes,
                'total': float(sum(Decimal(str(x['precio'])) * x['cantidad'] for x in salientes)),
            }
            if cuenta.get('_sf12e_device'):
                nueva['_sf12e_device'] = str(cuenta['_sf12e_device'])
            if cuenta.get('pos_id'):
                nueva['pos_id'] = str(UUID(cuenta['pos_id']))
            for campo in ('pos_cobro_parcial', 'pos_legada'):
                if cuenta.get(campo) is True:
                    nueva[campo] = True
            resultado[str(int(num))] = nueva
    return resultado


def _merge(base, local, remoto, device_uid, cierres=None, version_base=None,
           local_sin_ediciones=True):
    elegido, conflictos = {}, []
    # Closes validated by Neon for this exact device and exact normalized bill.
    # Never discard a newly edited local comanda or an unrelated table.
    validos = {}
    if isinstance(cierres, list) and type(version_base) is int and local_sin_ediciones:
        for cierre in cierres[:120]:
            if not isinstance(cierre, dict):
                continue
            num, digest, version = cierre.get('mesa'), cierre.get('cuenta_hash'), cierre.get('version')
            if (isinstance(num, str) and num.isdecimal() and type(version) is int and
                    version > version_base and isinstance(digest, str) and len(digest) == 64):
                validos.setdefault(num, set()).add(digest)
    for mesa in sorted(set(base) | set(local) | set(remoto), key=int):
        b, l, r = base.get(mesa), local.get(mesa), remoto.get(mesa)
        if l is not None and r is None and validos.get(mesa):
            posibles = [l]
            # SF_R12_CIERRE_TITULAR: si el navegador perdio SOLO la marca de
            # esta PC, comprobar el hash EXACTO que firmo Neon al cobrar.
            # No se acepta un hash parcial ni se alteran cantidades/precios.
            if not l.get('_sf12e_device'):
                con_dueno = copy.deepcopy(l)
                con_dueno['_sf12e_device'] = device_uid
                posibles.append(con_dueno)
            for posible in posibles:
                digest = hashlib.sha256(json.dumps(posible, sort_keys=True, ensure_ascii=False,
                                   separators=(',', ':')).encode('utf-8')).hexdigest()
                if digest in validos[mesa]:
                    # Acuse de cierre confirmado, nunca volver a abrir la mesa.
                    break
            else:
                digest = None
            if digest is not None:
                continue
        # SF_R12_MISMA_COMANDA_TITULAR: un navegador puede perder solo
        # el campo de propietario. Si productos, mozo y total son EXACTAMENTE
        # iguales y Neon reconoce ESTA PC, recuperar el titular no es
        # un conflicto comercial ni autoriza tocar mesas de otra PC.
        misma_comanda = (isinstance(l, dict) and isinstance(r, dict) and
            {k: v for k, v in l.items() if k != '_sf12e_device'} ==
            {k: v for k, v in r.items() if k != '_sf12e_device'})
        if (misma_comanda and r.get('_sf12e_device') == device_uid and
                l.get('_sf12e_device') in (None, '', device_uid)):
            final = copy.deepcopy(r)
        elif l == r:
            final = l
        elif l == b:
            final = r
        elif r == b:
            final = copy.deepcopy(l)
            if final and not final.get('_sf12e_device'):
                final['_sf12e_device'] = device_uid
        else:
            conflictos.append(mesa)
            continue
        if final:
            elegido[mesa] = final
    if conflictos:
        raise ConflictoSync('Cambios simultáneos en mesa(s) ' + ', '.join(conflictos[:10]) + '. No se sobrescribieron.')
    return elegido


def _get(url, token, headers):
    with requests.get(url, headers={'Authorization': 'Bearer ' + token, **headers},
                      timeout=(6, 27), allow_redirects=False) as resp:
        if resp.status_code != 200:
            raise ValueError('Neon no disponible para compartir mesas (HTTP %s)' % resp.status_code)
        if len(resp.content) > 900_000:
            raise ValueError('Estado remoto demasiado grande')
        data = resp.json()
        if data.get('status') != 'ok' or type(data.get('version')) is not int or not isinstance(data.get('cuentas'), dict):
            raise ValueError('Respuesta de mesas incompatible')
        return data


def _post(url, token, headers, version, merged):
    body = {'schema': 1, 'expected_version': version, 'cuentas': merged}
    with requests.post(url, json=body, headers={'Authorization': 'Bearer ' + token, **headers},
                       timeout=(6, 27), allow_redirects=False) as resp:
        if resp.status_code == 409:
            # SF_R12_409_NO_ES_CONFLICTO: version global cambio; la siguiente
            # consulta debe hacer de nuevo el merge con la nueva base.
            raise ReintentoSync('Neon cambio de version durante el POST; se releera antes de reintentar')
        if resp.status_code != 200 or len(resp.content) > 16384:
            raise ValueError('Neon no confirmó la escritura de mesas (HTTP %s)' % resp.status_code)
        ack = resp.json()
        if ack.get('status') != 'ok' or type(ack.get('version')) is not int:
            raise ValueError('Acuse remoto inválido')
        return ack['version']


def _cobro_central_activo():
    if not getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False):
        return False
    try:
        config = json.loads(settings.LOCAL_CONFIG.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return False
    return isinstance(config, dict) and config.get('cobros_online_r52') is True


def sincronizar_una_vez():
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return 'Solo disponible en Desktop'
    if not getattr(settings, 'STERAK_6F12E_PILOTO', False):
        return 'Piloto 6F.12E desactivado'
    link = DesktopLink.objects.first()
    if not link:
        return 'Desktop no vinculado'
    device, _ = Desktop6eDevice.objects.get_or_create(pk=1)
    checkpoint, _ = Desktop6f12SyncCheckpoint.objects.get_or_create(pk=1)
    row, _ = RespaldoMesasLocal.objects.get_or_create(pk=1)
    url = clean_server_url(link.server_url) + '/desktop/api/v1/mesas-sync-6f12e/'
    token = decrypt_token(link.token_ciphertext)
    headers = {'X-Sterak-Device': str(device.uid),
               'X-Sterak-Installation': str(link.web_instance_id),
               'X-Sterak-Cobro-Central': '1' if _cobro_central_activo() else '0',
               'Accept': 'application/json'}
    try:
        # Pasar productos IDs propios a IDs del catálogo Neon y viceversa.
        maps = list(RemoteObjectMap.objects.filter(kind='producto').values_list('local_id','remote_id'))
        local_to_remote = dict(maps)
        remote_to_local = {remote: local for local, remote in maps}
        answer = _get(url, token, headers)
        if answer.get('installation_id') != str(link.web_instance_id):
            raise ConflictoSync('La identidad Neon no coincide con este restaurante')
        from pedidos.cobros_remotos import procesar_en_desktop as procesar_cobro
        if procesar_cobro(clean_server_url(link.server_url), token, headers,
                          answer.get('solicitudes_cobro'), local_to_remote, str(device.uid), str(link.web_instance_id)):
            return 'Solicitud de cobro procesada; conciliando mesas'
        from pedidos.anulaciones_remotas import procesar_en_desktop
        if procesar_en_desktop(clean_server_url(link.server_url), token, headers,
                              answer.get('solicitudes_anulacion'), local_to_remote, str(device.uid)):
            return 'Solicitud de anulación procesada; conciliando mesas'
        # If the register was used despite a web handoff, keep the real local
        # payment and raise a conflict instead of silently treating it as the
        # same central operation. Outbox records remain available for review.
        from pedidos.models import OperacionCobroSalon
        for cierre in answer.get('cierres_confirmados') or []:
            if not cierre.get('contingencia') or not cierre.get('cuenta_id'):
                continue
            cobros = OperacionCobroSalon.objects.filter(
                cuenta_pos_id=cierre['cuenta_id'], respuesta__status='ok')
            if cierre.get('operacion_id'):
                cobros = cobros.exclude(pk=cierre['operacion_id'])
            if cobros.exists():
                raise ConflictoSync('La mesa ' + cierre['mesa'] +
                    ' tiene un cobro local y un cierre web de contingencia. Revisá ambas operaciones.')
        local_raw = _ocupadas(row.datos or {})
        if not checkpoint.inicializado and local_raw:
            raise ConflictoSync('Incorporación bloqueada: hay mesas locales pendientes; conciliarlas antes de activar el modo bidireccional.')
        local = _ocupadas(row.datos or {}, local_to_remote)
        remote = _ocupadas(answer['cuentas'])
        base = checkpoint.base_snapshot if checkpoint.inicializado else {}
        candidate = _merge(base, local, remote, str(device.uid),
                       cierres=answer.get('cierres_confirmados'),
                       version_base=checkpoint.remote_version,
                       local_sin_ediciones=(checkpoint.local_version == row.version))
        # SF_R10_CARRERA_LOCAL_NO_ES_CONFLICTO: si hubo otra edición durante
        # el GET remoto, no publicar todavía una comanda desactualizada.
        version_vigente = RespaldoMesasLocal.objects.filter(pk=1).values_list(
            'version', flat=True).first()
        if version_vigente != row.version:
            return 'Mesa editada durante la consulta; se reintentará con el estado nuevo'
        version = answer['version']
        if candidate != remote or not checkpoint.inicializado:
            version = _post(url, token, headers, version, candidate)
        # Si el POST remoto ya fue confirmado, SIEMPRE avanzar la base de
        # conciliación al snapshot aceptado por Neon. Una escritura local
        # concurrente debe quedar pendiente para el siguiente ciclo, sin
        # bloquear de forma permanente ni sobrescribir la SQLite.
        nuevo_local = _ocupadas(candidate, remote_to_local)
        edicion_local_en_curso = False
        version_local_confirmada = row.version
        with transaction.atomic():
            if nuevo_local != local_raw:
                changed = RespaldoMesasLocal.objects.filter(
                    pk=1, version=row.version).update(
                    datos=nuevo_local, version=F('version') + 1,
                    modificado=timezone.now())
                if changed:
                    version_local_confirmada += 1
                else:
                    edicion_local_en_curso = True
            else:
                # También es posible que el operador haya modificado SQLite
                # aunque no hubiera una descarga que aplicar.
                vigente = RespaldoMesasLocal.objects.filter(pk=1).values_list(
                    'version', flat=True).first()
                if vigente != row.version:
                    edicion_local_en_curso = True
            checkpoint.base_snapshot = candidate
            checkpoint.remote_version = version
            checkpoint.local_version = version_local_confirmada
            checkpoint.inicializado = True
            checkpoint.conflict = False
            checkpoint.last_error = ('Hay una edición local pendiente de enviar; reintentando'
                                     if edicion_local_en_curso else '')
            checkpoint.last_success = timezone.now()
            checkpoint.save()
        if edicion_local_en_curso:
            return 'Comanda modificada durante la descarga; conservada en SQLite, pendiente de enviar'
        return 'Mesas conciliadas con Neon · versión ' + str(version)
    except ReintentoSync as exc:
        # No marcar conflicto permanente por una carrera de CAS a nivel global.
        # Si ya existia un conflicto real, NO lo limpiamos aca.
        checkpoint.last_error = str(exc)[:250]
        checkpoint.save(update_fields=['last_error'])
        return 'Mesas cambiaron en Neon durante el POST; se reintentara con datos nuevos'
    except ConflictoSync as exc:
        checkpoint.conflict = True
        checkpoint.last_error = str(exc)[:250]
        checkpoint.save(update_fields=['conflict', 'last_error'])
        raise
    except (ValueError, requests.RequestException) as exc:
        checkpoint.last_error = (type(exc).__name__ + ': conexión no disponible')[:250]
        checkpoint.save(update_fields=['last_error'])
        raise
