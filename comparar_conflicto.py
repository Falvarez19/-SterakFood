"""SterakFood 6F12F - Inspeccion conservadora de conflicto SQLite/Neon.

NUNCA hace POST, migraciones, UPDATE o DELETE contra la base operativa.
Primero genera una copia SQLite consistente con sqlite3.backup desde mode=ro.
Consulta la API de comandas con GET autenticado; no cambia sus comandas.
NOTA: la API GET existente puede actualizar 'ultimo contacto' de la terminal.
Los backups quedan en el perfil local fuera del repositorio Git.
"""
from __future__ import annotations

import base64
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import sys
from urllib.parse import urlsplit
from uuid import UUID

MAX_RESPONSE = 950_000
MAX_MESAS = 110


class BloqueoSeguro(Exception):
    pass


def raiz_proyecto() -> Path:
    here = Path(__file__).resolve().parent
    for p in (here, *here.parents):
        if (p / 'manage.py').is_file() and (p / 'SisPedidos' / 'settings_desktop.py').is_file():
            return p
    raise BloqueoSeguro('No encuentro manage.py. Extrae la carpeta dentro del proyecto SterakFood.')


def perfil(root: Path) -> Path:
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    ident = hashlib.sha256(str(root.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
    return base / 'SterakFood' / 'Desktop' / ident


def copia_sqlite(origen: Path, dest: Path) -> None:
    if not origen.is_file():
        raise BloqueoSeguro('No existe SQLite operativa. No se creo una base nueva.')
    fuente = sqlite3.connect(origen.resolve().as_uri() + '?mode=ro', uri=True, timeout=12)
    salida = None
    try:
        fuente.execute('PRAGMA query_only=ON')
        salida = sqlite3.connect(str(dest), timeout=12)
        fuente.backup(salida, pages=128, sleep=0.1)
        comprobacion = salida.execute('PRAGMA quick_check(1)').fetchone()
        if comprobacion is None or comprobacion[0] != 'ok':
            raise BloqueoSeguro('El respaldo SQLite no supero la comprobacion de integridad.')
    finally:
        if salida is not None:
            salida.close()
        fuente.close()
    try:
        os.chmod(dest, 0o600)
    except OSError:
        pass


def db_readonly(path: Path):
    con = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=7)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA query_only=ON')
    return con


def tabla(con, name: str):
    # Los nombres usados son constantes fijas, no entradas de usuario.
    return con.execute('SELECT * FROM "' + name + '" ORDER BY id LIMIT 1').fetchone()


def json_dict(value, origen):
    try:
        obj = json.loads(value or '{}') if isinstance(value, (str, bytes)) else value
    except (ValueError, TypeError) as exc:
        raise BloqueoSeguro(origen + ': contenido JSON invalido.') from exc
    if not isinstance(obj, dict):
        raise BloqueoSeguro(origen + ': no es un diccionario.')
    return obj


def uu(valor, titulo):
    try:
        return str(UUID(str(valor)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise BloqueoSeguro(titulo + ' invalido.') from exc


def solo_https_publica(raw):
    p = urlsplit(str(raw or '').strip().rstrip('/'))
    host = (p.hostname or '').lower().rstrip('.')
    if (p.scheme != 'https' or p.username or p.password or p.query or
            p.fragment or p.path not in ('', '/') or not host or '.' not in host or
            p.port not in (None, 443) or not re.fullmatch(r'[a-z0-9.-]+', host) or
            '..' in host or host.endswith(('.local', '.internal', '.localhost', '.test', '.invalid', '.example'))):
        raise BloqueoSeguro('La URL del servidor vinculado no es HTTPS publica valida.')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise BloqueoSeguro('Se requiere un dominio publico, no una IP.')
    try:
        ips = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        if not ips or any(not ipaddress.ip_address(i[4][0]).is_global for i in ips):
            raise BloqueoSeguro('La URL del servidor no apunta a una IP publica.')
    except OSError as exc:
        raise BloqueoSeguro('No se pudo resolver el dominio HTTPS del servidor.') from exc
    return 'https://' + host


def credenciales(con, directorio):
    link = tabla(con, 'desktop6c_desktoplink')
    device = tabla(con, 'desktop6e_desktop6edevice')
    if not link or not device:
        raise BloqueoSeguro('Falta vinculo Desktop/Neon en la copia SQLite.')
    secreto = directorio / 'secret.key'
    if not secreto.is_file():
        raise BloqueoSeguro('No se encontro secret.key del perfil. No crees una nueva.')
    try:
        from cryptography.fernet import Fernet
        clave = secreto.read_text(encoding='ascii').strip()
        fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(clave.encode('utf-8')).digest()))
        token = fernet.decrypt(link['token_ciphertext'].encode('ascii')).decode('ascii')
    except (ImportError, ValueError, TypeError, OSError, Exception) as exc:
        # No imprimir excepciones de criptografia ni valores privados.
        raise BloqueoSeguro('No se pudo descifrar la vinculacion de este perfil Desktop.') from exc
    if not re.fullmatch(r'[A-Za-z0-9_-]{30,128}', token):
        raise BloqueoSeguro('El token vinculado no supero la validacion.')
    return (solo_https_publica(link['server_url']), uu(link['web_instance_id'], 'Restaurante'),
            uu(device['uid'], 'Equipo'), token)


def obtener_neon(base, installation, device, token):
    try:
        import requests
    except ImportError as exc:
        raise BloqueoSeguro('Falta el paquete requests de Python.') from exc
    url = base + '/desktop/api/v1/mesas-sync-6f12e/'
    headers = {'Authorization': 'Bearer ' + token, 'X-Sterak-Device': device,
               'X-Sterak-Installation': installation, 'Accept': 'application/json'}
    try:
        with requests.get(url, headers=headers, timeout=(5, 23), allow_redirects=False) as resp:
            if resp.status_code != 200:
                raise BloqueoSeguro('La API Neon respondio HTTP ' + str(resp.status_code) + '. Sin comparacion.')
            if len(resp.content) > MAX_RESPONSE:
                raise BloqueoSeguro('Respuesta Neon demasiado grande.')
            data = resp.json()
    except BloqueoSeguro:
        raise
    except (requests.RequestException, ValueError) as exc:
        raise BloqueoSeguro('Sin respuesta HTTPS/JSON confiable de Neon. No se modifico nada.') from exc
    if (not isinstance(data, dict) or data.get('status') != 'ok' or
            type(data.get('version')) is not int or data['version'] < 0 or
            not isinstance(data.get('cuentas'), dict) or len(data['cuentas']) > MAX_MESAS or
            data.get('installation_id') != installation):
        raise BloqueoSeguro('Respuesta Neon incompatible o identidad incorrecta.')
    return data


def proyectar(datos, mapeo=None):
    """La misma proyeccion operativa de _ocupadas (6F12E), sin escribir datos."""
    if not isinstance(datos, dict) or len(datos) > MAX_MESAS:
        raise BloqueoSeguro('Las cuentas no tienen una estructura aceptada por el sincronizador.')
    resultado = {}
    for num, cuenta in datos.items():
        num = str(num)
        if (not num.isdecimal() or not 1 <= int(num) <= 100 or
                not isinstance(cuenta, dict)):
            raise BloqueoSeguro('Existe un numero de mesa o cuenta invalida.')
        salientes = []
        for it in cuenta.get('items', []):
            if not isinstance(it, dict):
                raise BloqueoSeguro('Existe un producto invalido en el respaldo.')
            try:
                qty = Decimal(str(it.get('cantidad', 0)))
                price = Decimal(str(it.get('precio', 0)))
            except (ValueError, TypeError, InvalidOperation) as exc:
                raise BloqueoSeguro('Cantidad o precio invalido en los datos.') from exc
            if not qty.is_finite() or qty <= 0:
                continue
            if (qty != qty.to_integral_value() or qty > 1000 or not price.is_finite()
                    or price < 0 or price > Decimal('99999999.99')):
                raise BloqueoSeguro('Cantidad o precio fuera de rango.')
            if str(it.get('origen') or '') == 'web':
                raise BloqueoSeguro('Mesa con pedido QR: no se puede conciliar automaticamente.')
            try:
                pid = int(it.get('producto_id') or 0)
            except (ValueError, TypeError) as exc:
                raise BloqueoSeguro('ID de producto invalido.') from exc
            if pid > 0 and mapeo is not None:
                if pid not in mapeo:
                    raise BloqueoSeguro('Un producto local no tiene mapeo Neon; no fusionar.')
                pid = mapeo[pid]
            linea = {'producto_id': pid, 'codigo': str(it.get('codigo') or '')[:80],
                     'nombre': str(it.get('nombre') or '')[:200], 'precio': float(price),
                     'cantidad': int(qty), 'seleccionado': False, 'cant_pagar': 1}
            if not linea['nombre']:
                raise BloqueoSeguro('Nombre de producto faltante.')
            salientes.append(linea)
        if salientes:
            nueva = {'mozo_id': None, 'mozo_nombre': str(cuenta.get('mozo_nombre') or '')[:100],
                     'items': salientes,
                     'total': float(sum(Decimal(str(x['precio'])) * x['cantidad'] for x in salientes))}
            if cuenta.get('_sf12e_device'):
                nueva['_sf12e_device'] = str(cuenta['_sf12e_device'])
            resultado[str(int(num))] = nueva
    return resultado


def clasificar(base, local, neon):
    resultado = {}
    for mesa in sorted(set(base) | set(local) | set(neon), key=int):
        b, l, n = base.get(mesa), local.get(mesa), neon.get(mesa)
        if l == n and l == b:
            estado = 'SIN_CAMBIOS'
        elif l == n:
            estado = 'COINCIDEN_LOCAL_Y_NEON'
        elif l == b:
            estado = 'CAMBIO_SOLO_NEON'
        elif n == b:
            estado = 'CAMBIO_SOLO_SQLITE'
        else:
            estado = 'CONFLICTO_MISMA_MESA'
        resultado[mesa] = estado
    return resultado


def formato_ocupadas(cuentas):
    return sorted((k for k, v in cuentas.items() if isinstance(v, dict) and v.get('items')),
                  key=lambda s: int(s))


def guardar_json_seguro(dest, value):
    dest.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    try:
        os.chmod(dest, 0o600)
    except OSError:
        pass


def main():
    print('=== STERAKFOOD 6F12F · CONFLICTO SQLITE/NEON · SOLO LECTURA ===', flush=True)
    print('NO POST, NO COBROS, NO CAMBIOS EN MESAS, NO BORRAR DATOS', flush=True)
    root = raiz_proyecto()
    prof = perfil(root)
    config = prof / 'config.json'
    if not config.is_file():
        raise BloqueoSeguro('No se encontro la configuracion de este perfil.')
    flags = json_dict(config.read_text(encoding='utf-8'), 'Configuracion')
    if flags.get('cobros_online_r52') is True:
        raise BloqueoSeguro('Cobros Desktop activados: NO ejecutar recuperacion mientras haya pagos.')
    db = prof / 'desktop.sqlite3'
    destino = prof / 'resguardos_conflicto_6f12f' / (datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + secrets.token_hex(3))
    destino.mkdir(parents=True, exist_ok=False)
    snapshot_sqlite = destino / 'desktop_snapshot.sqlite3'
    copia_sqlite(db, snapshot_sqlite)
    print('[OK] Copia consistente SQLite guardada fuera del repositorio.', flush=True)
    print('Resguardo:', destino, flush=True)
    with db_readonly(snapshot_sqlite) as con:
        local_row = tabla(con, 'pedidos_respaldomesaslocal')
        ck = tabla(con, 'desktop6e_desktop6f12synccheckpoint')
        if not local_row or not ck:
            raise BloqueoSeguro('Faltan tablas/filas operativas de mesas o checkpoint.')
        local_raw = json_dict(local_row['datos'], 'SQLite mesas')
        base_raw = json_dict(ck['base_snapshot'], 'Checkpoint anterior')
        mapa = dict(con.execute("SELECT local_id, remote_id FROM desktop6c_remoteobjectmap WHERE kind='producto'"))
        servidor, instalacion, equipo, token = credenciales(con, prof)
        local_version, ck_local, ck_remote = local_row['version'], ck['local_version'], ck['remote_version']
        ck_conflicto = bool(ck['conflict'])
    # Respuestas GET: Neon puede registrar ultimo contacto de la PC, pero no cambia mesas/ventas.
    remoto1 = obtener_neon(servidor, instalacion, equipo, token)
    remoto2 = obtener_neon(servidor, instalacion, equipo, token)
    remoto = remoto2
    guardar_json_seguro(destino / 'neon_snapshot_solo_mesasyversion.json',
                        {'version': remoto['version'], 'installation_id': remoto['installation_id'], 'cuentas': remoto['cuentas']})
    print('[OK] Snapshot de Neon guardado en el mismo resguardo, sin credenciales.', flush=True)
    print('Versiones: SQLite=%s | checkpoint local=%s | checkpoint Neon=%s | Neon AHORA=%s' %
          (local_version, ck_local, ck_remote, remoto['version']))
    print('Checkpoint en conflicto:', 'SI' if ck_conflicto else 'NO')
    if remoto1['version'] != remoto2['version'] or remoto1['cuentas'] != remoto2['cuentas']:
        print('[ALERTA] Neon CAMBIO entre las dos lecturas. Otra PC o proceso esta editando.')
        print('No se deben sincronizar ni fusionar cuentas hasta estabilizar versiones.')
        print('6F12F_COMPARACION_NEON_CAMBIANTE')
        return
    try:
        base = proyectar(base_raw)
        local = proyectar(local_raw, mapa)
        neon = proyectar(remoto['cuentas'])
    except BloqueoSeguro as exc:
        print('[ALERTA] No se puede comparar con el contrato actual: ' + str(exc))
        print('Las copias estan resguardadas. No hay cambios automaticos.')
        print('6F12F_COMPARACION_BLOQUEADA')
        return
    diferencias = clasificar(base, local, neon)
    print('Mesas con consumo en SQLite:', ', '.join(formato_ocupadas(local)) or 'ninguna')
    print('Mesas con consumo en Neon:', ', '.join(formato_ocupadas(neon)) or 'ninguna')
    print('--- CLASIFICACION POR MESA (sin imprimir productos ni datos personales) ---')
    for mesa, estado in diferencias.items():
        print('Mesa %s: %s' % (mesa, estado))
    conflictos = [m for m, st in diferencias.items() if st == 'CONFLICTO_MISMA_MESA']
    pendiente_local = [m for m, st in diferencias.items() if st == 'CAMBIO_SOLO_SQLITE']
    pendiente_neon = [m for m, st in diferencias.items() if st == 'CAMBIO_SOLO_NEON']
    print('--- RESUMEN ---')
    print('Cambios solo SQLite:', len(pendiente_local))
    print('Cambios solo Neon:', len(pendiente_neon))
    print('Conflictos sobre la misma mesa:', len(conflictos))
    if conflictos:
        print('[BLOQUEADO] No fusionar automaticamente. Hay mesas modificadas en ambos lados.')
        print('6F12F_COMPARACION_CONFLICTOS_REALES')
    elif local_version != ck_local or remoto['version'] != ck_remote or ck_conflicto:
        print('[INFO] No se detectaron ediciones divergentes de la misma mesa en esta lectura.')
        print('AUN ASI NO CAMBIAR CHECKPOINT: falta revalidacion atomica antes de recuperar.')
        print('6F12F_COMPARACION_SIN_SOLAPAMIENTO')
    else:
        print('[INFO] Las tres copias parecen coherentes; investigar el bloqueo del navegador.')
        print('6F12F_COMPARACION_COHERENTE')
    # Volver a leer la version SQLite al finalizar para detectar cambios posteriores al respaldo.
    try:
        with db_readonly(db) as original:
            actual = tabla(original, 'pedidos_respaldomesaslocal')
            if actual and actual['version'] != local_version:
                print('[ALERTA] SQLite cambio DURANTE el diagnostico (%s -> %s).' %
                      (local_version, actual['version']))
                print('NO utilizar esta comparacion para decidir una fusion aun.')
    except sqlite3.Error:
        print('[AVISO] No se pudo verificar si SQLite cambio al finalizar.')
    print('[FIN] Solo lectura sobre SQLite operativa. Se guardo copia externa y GET Neon.')


if __name__ == '__main__':
    try:
        main()
    except BloqueoSeguro as exc:
        print('[BLOQUEADO] ' + str(exc), file=sys.stderr)
        sys.exit(1)
    except sqlite3.Error:
        print('[BLOQUEADO] No se pudo leer/copy SQLite de forma consistente.', file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, TypeError, KeyError):
        print('[BLOQUEADO] Diagnostico interrumpido por un error de entorno o datos.', file=sys.stderr)
        sys.exit(1)
