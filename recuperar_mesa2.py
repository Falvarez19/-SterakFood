"""SterakFood 6F12F - conciliacion 3 vias de mesa 2, validada en cada ejecucion.

Recupera SOLO si el diagnostico actual vuelve a confirmar Mesa 2 como
CAMBIO_SOLO_SQLITE y ninguna mesa presenta otras diferencias.

La escritura final utiliza EXCLUSIVAMENTE el sincronizador existente 6F12E:
  - GET remoto + merge de tres vias
  - POST CAS (expected_version) a Neon
  - update SQLite versionado en transaction.atomic
  - checkpoint guarda nuevas versiones y levanta conflict.
No crea pedidos, pagos ni facturas y no altera configuracion de cobros.
NO reemplaza una conciliacion manual si la situacion ha cambiado.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from comparar_conflicto import (
    BloqueoSeguro, raiz_proyecto, perfil, copia_sqlite, db_readonly, tabla,
    json_dict, credenciales, obtener_neon, proyectar, clasificar,
    formato_ocupadas, guardar_json_seguro
)
from datetime import datetime
import secrets
from control_exclusividad import exigir_desktop_cerrado, DesktopAunActivo

REGLA = {'1': 'SIN_CAMBIOS', '2': 'CAMBIO_SOLO_SQLITE',
         '3': 'SIN_CAMBIOS', '4': 'SIN_CAMBIOS', '7': 'SIN_CAMBIOS'}


def estado_archivo(copia, prof):
    with db_readonly(copia) as con:
        registro = tabla(con, 'pedidos_respaldomesaslocal')
        check = tabla(con, 'desktop6e_desktop6f12synccheckpoint')
        if registro is None or check is None:
            raise BloqueoSeguro('Falta respaldo o checkpoint del piloto.')
        local = json_dict(registro['datos'], 'mesas SQLite')
        base = json_dict(check['base_snapshot'], 'base checkpoint')
        mapa = dict(con.execute("SELECT local_id, remote_id FROM desktop6c_remoteobjectmap WHERE kind='producto'"))
        server, instalacion, equipo, token = credenciales(con, prof)
        return {
            'local': local, 'base': base, 'mapa': mapa,
            'version_local': registro['version'], 'ck_local': check['local_version'],
            'ck_remote': check['remote_version'], 'ck_conflict': bool(check['conflict']),
            'server': server, 'instalacion': instalacion, 'equipo': equipo,
            'token': token,
        }


def check_local_vivo(db, inicio):
    # Comprobar que nadie modifico ni el respaldo ni el checkpoint (incluye
    # contenido, no solamente version) desde el snapshot de SQLite.
    with db_readonly(db) as con:
        r = tabla(con, 'pedidos_respaldomesaslocal')
        c = tabla(con, 'desktop6e_desktop6f12synccheckpoint')
        if not r or not c:
            raise BloqueoSeguro('SQLite cambio de estructura; recuperacion cancelada.')
        igual = (r['version'] == inicio['version_local'] and
                 c['local_version'] == inicio['ck_local'] and
                 c['remote_version'] == inicio['ck_remote'] and
                 bool(c['conflict']) == inicio['ck_conflict'] and
                 json_dict(r['datos'],'mesas actuales') == inicio['local'] and
                 json_dict(c['base_snapshot'],'base actual') == inicio['base'])
        if not igual:
            raise BloqueoSeguro('SQLite cambio desde el respaldo. No se escribio nada; repetir diagnostico.')


def obtener_neon_estable(inicio):
    args=(inicio['server'],inicio['instalacion'],inicio['equipo'],inicio['token'])
    uno=obtener_neon(*args)
    dos=obtener_neon(*args)
    if uno['version']!=dos['version'] or uno['cuentas'] != dos['cuentas']:
        raise BloqueoSeguro('Neon cambio entre dos lecturas. Otra caja esta escribiendo; no recuperar ahora.')
    return dos


def verificar_ventana(inicio, neon):
    # Reutilizar exactamente el contrato de comparacion de la entrega anterior.
    base=proyectar(inicio['base'])
    local=proyectar(inicio['local'], inicio['mapa'])
    remoto=proyectar(neon['cuentas'])
    clases=clasificar(base,local,remoto)
    # El sincronizador 6F12E descarga luego los IDs Neon de todas las mesas.
    # Verificar ANTES del POST que el catalogo pueda mapear cada producto.
    ids_remotos={item['producto_id'] for cuenta in remoto.values() for item in cuenta.get('items', [])}
    if (any(type(pid) is not int or pid <= 0 for pid in ids_remotos) or
            not ids_remotos.issubset(set(inicio['mapa'].values())) or
            len(set(inicio['mapa'].values())) != len(inicio['mapa'])):
        raise BloqueoSeguro('Mapeo del catalogo remoto incompleto; no arriesgar actualizacion SQLite.')
    print('Mesas SQLite:', ', '.join(formato_ocupadas(local)) or 'ninguna')
    print('Mesas Neon:', ', '.join(formato_ocupadas(remoto)) or 'ninguna')
    print('Version SQLite=%s | checkpoint local=%s | checkpoint Neon=%s | Neon actual=%s' % (
        inicio['version_local'],inicio['ck_local'],inicio['ck_remote'],neon['version']))
    print('Clasificacion:', ', '.join('%s:%s'%(n,c) for n,c in clases.items()))
    if not inicio['ck_conflict']:
        raise BloqueoSeguro('Checkpoint ya no esta en conflicto: verificar antes de reparar.')
    if clases != REGLA:
        raise BloqueoSeguro('La situacion CAMBIO respecto del diagnostico inicial. No se fusiono ninguna mesa.')
    if inicio['version_local'] <= inicio['ck_local']:
        raise BloqueoSeguro('Versiones locales inesperadas, no recuperar.')
    if neon['version'] < inicio['ck_remote']:
        raise BloqueoSeguro('Neon retrocedio de version; no recuperar.')
    # Simulacion estricta de la fusion real: el POST SOLO debe sumar la mesa 2.
    # No aceptar diferencias de propiedad de mesa ni cambios en otras mesas.
    from copy import deepcopy
    candidato = {}
    conflictos = []
    for numero in sorted(set(base) | set(local) | set(remoto), key=int):
        previo, ahora, central = base.get(numero), local.get(numero), remoto.get(numero)
        if ahora == central:
            final = ahora
        elif ahora == previo:
            final = central
        elif central == previo:
            final = deepcopy(ahora)
            if final and not final.get('_sf12e_device'):
                final['_sf12e_device'] = inicio['equipo']
        else:
            conflictos.append(numero)
            continue
        if final:
            candidato[numero] = final
    if conflictos:
        raise BloqueoSeguro('La fusion real detectaria conflicto de mesas. No escribir.')
    cambios = sorted((m for m in set(candidato) | set(remoto)
                      if candidato.get(m) != remoto.get(m)), key=int)
    if cambios != ['2'] or candidato.get('2', {}).get('_sf12e_device') != inicio['equipo']:
        raise BloqueoSeguro('La fusion cambiaria mas que la mesa 2 o su propietario no coincide. No escribir.')
    # No ejecutar una conciliacion de cobros ni de cuentas corrientes.
    print('[OK] Solo la mesa 2 tiene cambios pendientes; las otras cuatro no se modificaran.')


def guardia_cobros_apagados(inicio):
    """Consulta estatus autorizado: si hay cobros reales habilitados, aborta."""
    import requests
    url=inicio['server']+'/desktop/api/v1/cobros-6f12f/'
    h={'Authorization': 'Bearer '+inicio['token'], 'X-Sterak-Device': inicio['equipo'],
       'X-Sterak-Installation': inicio['instalacion'], 'Accept': 'application/json'}
    try:
        with requests.get(url,headers=h,timeout=(5,15),allow_redirects=False) as res:
            if res.status_code != 200 or len(res.content)>16000:
                raise BloqueoSeguro('No se confirmo el estado del receptor central de cobros.')
            dat=res.json()
    except requests.RequestException as exc:
        raise BloqueoSeguro('No hay conexion confiable al receptor central.') from exc
    if (dat.get('status') != 'ok' or dat.get('installation_id') != inicio['instalacion'] or
            dat.get('device_id') != inicio['equipo'] or
            dat.get('postgresql') is not True or dat.get('cobros_habilitados') is not False):
        raise BloqueoSeguro('Cobros online activados o estado desconocido: detener reconciliacion.')
    print('[OK] Receptor central de cobros bloqueado.')


def verificar_final(db, inicio):
    with db_readonly(db) as con:
        r=tabla(con,'pedidos_respaldomesaslocal')
        ck=tabla(con,'desktop6e_desktop6f12synccheckpoint')
        if not r or not ck:
            raise BloqueoSeguro('No se pudo validar el checkpoint al finalizar.')
        if bool(ck['conflict']) or not ck['inicializado'] or ck['local_version'] != r['version']:
            raise BloqueoSeguro('Checkpoint no conciliado; no volver a editar ni repetir a ciegas.')
        local=proyectar(json_dict(r['datos'],'SQLite final'),inicio['mapa'])
        base=proyectar(json_dict(ck['base_snapshot'],'base final'))
        if set(formato_ocupadas(local)) != set(REGLA):
            raise BloqueoSeguro('No coinciden las cinco mesas esperadas en SQLite final.')
        if local != base:
            raise BloqueoSeguro('SQLite final no coincide con el checkpoint; requiere revision.')
        version_esperada=ck['remote_version']
    remote=obtener_neon_estable(inicio)
    remoto=proyectar(remote['cuentas'])
    if local != remoto or remote['version'] != version_esperada:
        raise BloqueoSeguro('Neon o el checkpoint cambiaron: verificar manualmente, NO forzar reintento.')
    print('[OK] SQLite, checkpoint y Neon concuerdan en las 5 mesas.')
    print('[OK] Mesa 2 disponible en Neon; conflicto de checkpoint resuelto.')
    print('6F12F_RECUPERACION_EXCLUSIVA_VALIDADA')
    print('6F12F_RECUPERACION_MESA2_VALIDADA')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--aplicar',action='store_true')
    p.add_argument('--verificar',action='store_true')
    opts=p.parse_args()
    print('=== STERAKFOOD 6F12F · RECUPERACION EXCLUSIVA, SIN BUCLE ACTIVO ===',flush=True)
    # El bucle de Desktop sincroniza cada cinco segundos. Si sigue vivo,
    # puede generar HTTP 409 a la par del recuperador. Abortamos antes del backup.
    exigir_desktop_cerrado()
    root=raiz_proyecto()
    prof=perfil(root)
    db=prof/'desktop.sqlite3'
    config=prof/'config.json'
    if not config.is_file() or not db.is_file():
        raise BloqueoSeguro('Falta perfil/configuracion SQLite, no crear bases nuevas.')
    flags=json_dict(config.read_text(encoding='utf-8'),'Configuracion Desktop')
    if flags.get('cobros_online_r52') is True:
        raise BloqueoSeguro('Cobros Desktop activos: no realizar conciliacion de mesas.')
    if not flags.get('mesas_bidireccionales_piloto') is True:
        raise BloqueoSeguro('El piloto de comandas ya no esta activo.')
    dest=prof/'resguardos_conflicto_6f12f'/('recuperar_mesa2_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3))
    dest.mkdir(parents=True,exist_ok=False)
    copia=dest/'desktop_snapshot.sqlite3'
    copia_sqlite(db,copia)
    inicio=estado_archivo(copia,prof)
    print('[OK] Respaldo SQLite consistente:',dest)
    if opts.verificar:
        with db_readonly(db) as con:
            r=tabla(con,'pedidos_respaldomesaslocal')
            ck=tabla(con,'desktop6e_desktop6f12synccheckpoint')
            if not r or not ck or ck['conflict'] or ck['local_version']!=r['version']:
                raise BloqueoSeguro('Checkpoint sigue en conflicto; recuperar antes de verificar.')
        verificar_final(db,inicio)
        return

    neon=obtener_neon_estable(inicio)
    guardar_json_seguro(dest/'neon_snapshot.json',{'version':neon['version'],'cuentas':neon['cuentas']})
    verificar_ventana(inicio,neon)
    guardia_cobros_apagados(inicio)
    check_local_vivo(db,inicio)
    if not opts.aplicar:
        print('6F12F_MESA2_APTA_PARA_RECUPERACION_SIN_ESCRIBIR')
        print('[FIN] Simulacion segura. No se hizo POST ni se escribio SQLite operativa.')
        return
    print('\nATENCION: este siguiente paso SI sincronizara mesas con Neon y actualizara checkpoint SQLite.')
    print('No creara pagos, ni ventas, ni facturas.')
    confirmacion=input('Para autorizar la recuperacion escribi RECUPERAR: ').strip()
    if confirmacion!='RECUPERAR':
        print('[CANCELADO] No se realizaron cambios operativos.')
        return
    # No aceptar la reapertura de Desktop durante la confirmacion del operador.
    exigir_desktop_cerrado()
    # Revalidacion justo antes del llamado con escrituras. No esperar a que el
    # viejo snapshot siga valido si otro proceso o una segunda caja lo cambio.
    check_local_vivo(db,inicio)
    neon_final=obtener_neon_estable(inicio)
    if neon_final['version']!=neon['version'] or neon_final['cuentas']!=neon['cuentas']:
        raise BloqueoSeguro('Neon cambio durante la confirmacion. No se envio POST.')
    guardia_cobros_apagados(inicio)

    # Cargar el codigo real de SterakFood; esto revalida versiones y realiza el
    # POST versionado; JAMAS escribir directamente el JSON ni el checkpoint.
    sys.path.insert(0,str(root))
    os.environ['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
    import django
    django.setup()
    from django.conf import settings
    from desktop6e.bidirectional_client_6f12e import sincronizar_una_vez
    if not settings.STERAK_DESKTOP_MODE or not settings.STERAK_6F12E_PILOTO or getattr(settings,'STERAK_6F12F_R52_DESKTOP',False):
        raise BloqueoSeguro('Configuracion Django no segura para recuperar.')
    exigir_desktop_cerrado()
    print('>>> Ejecutando conciliacion existente 6F12E (GET + merge 3 vias + CAS)...',flush=True)
    try:
        resp=sincronizar_una_vez()
    except Exception as exc:
        raise BloqueoSeguro('Sincronizador detuvo la fusion ('+type(exc).__name__+'). '\
                            'No repetir sin verificar el estado Neon/SQLite.') from exc
    if not str(resp).startswith('Mesas conciliadas con Neon'):
        raise BloqueoSeguro('Resultado inesperado del sincronizador: no repetir a ciegas.')
    print('[OK] '+str(resp))
    try:
        verificar_final(db,inicio)
    except BloqueoSeguro:
        print('[AVISO] La operacion podria estar aplicada pero el estado volvio a cambiar. NO reintentar. Pedime diagnostico.',flush=True)
        raise


if __name__=='__main__':
    try:
        main()
    except (BloqueoSeguro, DesktopAunActivo) as exc:
        print('[BLOQUEADO] '+str(exc),file=sys.stderr)
        sys.exit(1)
    except sqlite3.Error:
        print('[BLOQUEADO] SQLite no disponible; no manipular bases.',file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print('\n[CANCELADO] No continuar operando hasta confirmar el estado.')
        sys.exit(1)
    except Exception as exc:
        print('[BLOQUEADO] Error inesperado ('+type(exc).__name__+'). NO repetir ciegamente.',file=sys.stderr)
        sys.exit(1)
