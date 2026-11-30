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


class ConflictoSync(RuntimeError):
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
            if str(item.get('origen') or '') == 'web':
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
            digest = hashlib.sha256(json.dumps(l, sort_keys=True, ensure_ascii=False,
                               separators=(',', ':')).encode('utf-8')).hexdigest()
            if digest in validos[mesa]:
                # Server confirmed an atomic paid close; no stale re-opening POST.
                continue
        if l == r:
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
            raise ConflictoSync('Neon recibió otros cambios; se conserva la cuenta local y se reintentará')
        if resp.status_code != 200 or len(resp.content) > 16384:
            raise ValueError('Neon no confirmó la escritura de mesas (HTTP %s)' % resp.status_code)
        ack = resp.json()
        if ack.get('status') != 'ok' or type(ack.get('version')) is not int:
            raise ValueError('Acuse remoto inválido')
        return ack['version']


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
               'Accept': 'application/json'}
    try:
        # Pasar productos IDs propios a IDs del catálogo Neon y viceversa.
        maps = list(RemoteObjectMap.objects.filter(kind='producto').values_list('local_id','remote_id'))
        local_to_remote = dict(maps)
        remote_to_local = {remote: local for local, remote in maps}
        local_raw = _ocupadas(row.datos or {})
        local = _ocupadas(row.datos or {}, local_to_remote)
        answer = _get(url, token, headers)
        if answer.get('installation_id') != str(link.web_instance_id):
            raise ConflictoSync('La identidad Neon no coincide con este restaurante')
        remote = _ocupadas(answer['cuentas'])
        base = checkpoint.base_snapshot if checkpoint.inicializado else {}
        candidate = _merge(base, local, remote, str(device.uid),
                       cierres=answer.get('cierres_confirmados'),
                       version_base=checkpoint.remote_version,
                       local_sin_ediciones=(checkpoint.local_version == row.version))
        version = answer['version']
        if candidate != remote or not checkpoint.inicializado:
            version = _post(url, token, headers, version, candidate)
        # Descarga local; en ningún caso pisar una modificación concurrente del POS.
        nuevo_local = _ocupadas(candidate, remote_to_local)
        with transaction.atomic():
            if nuevo_local != local_raw:
                changed = RespaldoMesasLocal.objects.filter(
                    pk=1, version=row.version).update(
                    datos=nuevo_local, version=F('version') + 1,
                    modificado=timezone.now())
                if changed != 1:
                    raise ConflictoSync('El operador cambió las mesas mientras se descargaban: no se pisó SQLite')
            checkpoint.base_snapshot = candidate
            checkpoint.remote_version = version
            checkpoint.local_version = row.version + (1 if nuevo_local != local_raw else 0)
            checkpoint.inicializado = True
            checkpoint.conflict = False
            checkpoint.last_error = ''
            checkpoint.last_success = timezone.now()
            checkpoint.save()
        return 'Mesas conciliadas con Neon · versión ' + str(version)
    except ConflictoSync as exc:
        checkpoint.conflict = True
        checkpoint.last_error = str(exc)[:250]
        checkpoint.save(update_fields=['conflict', 'last_error'])
        raise
    except (ValueError, requests.RequestException) as exc:
        checkpoint.last_error = (type(exc).__name__ + ': conexión no disponible')[:250]
        checkpoint.save(update_fields=['last_error'])
        raise
