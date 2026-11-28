#!/usr/bin/env python3
"""SterakFood Neon R6: recuperar identidad/credencial de UNA PC desde Desktop.

No modifica SQLite local ni Render. Solo crea (o valida) la identidad, el hash del
acceso y el registro de terminal en Neon. NO se transfieren ventas ni mesas.
La URL se pega manualmente en una ventana protegida; no se imprime ni se guarda.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

ROOT = Path(__file__).resolve().parent
EXPECTED_RENDER = 'https://sterakfood-igel.onrender.com'
EXPECTED_DATABASE = 'SterakFood'


def stop(msg: str) -> None:
    print('\nOPERACIÓN DETENIDA:', msg)
    print('No se modificaron Render ni la base SQLite de Desktop.')
    raise SystemExit(1)


def pedir_url_en_ventana() -> str:
    """Permite pegar la URL de Neon en una ventana de Windows (Ctrl+V o botón).

    Nunca escribe la contraseña en la consola ni en un archivo. El valor se
    utiliza solo durante esta ejecución. Requiere Tkinter de Python Windows.
    """
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
    except Exception:
        stop('No se pudo abrir la ventana para pegar. Verificá que Python tenga Tkinter instalado.')

    valor = {'url': None}
    root.title('SterakFood R6E - Conexión directa de Neon')
    root.geometry('780x215')
    root.minsize(650, 200)
    root.resizable(True, False)
    root.configure(bg='#171717')
    root.attributes('-topmost', True)

    tk.Label(root, text='Pegá la Connection string DIRECTA de Neon',
             fg='#ff872f', bg='#171717', font=('Segoe UI', 13, 'bold')).pack(
                 anchor='w', padx=20, pady=(14, 3))
    tk.Label(root,
             text='Hacé clic en el campo y usá Ctrl+V. También tenés el botón Pegar.\n'
                  'La URL se oculta para que no se vea tu contraseña.',
             justify='left', fg='#efefef', bg='#171717', font=('Segoe UI', 10)).pack(
                 anchor='w', padx=20, pady=(0, 7))
    entrada = tk.Entry(root, show='●', width=105, font=('Consolas', 11),
                       bg='#292929', fg='#f7f7f7', insertbackground='white',
                       relief='solid', bd=1)
    entrada.pack(fill='x', padx=20, ipady=7)

    botones = tk.Frame(root, bg='#171717')
    botones.pack(fill='x', padx=20, pady=11)

    def pegar():
        try:
            contenido = root.clipboard_get()
        except Exception:
            messagebox.showwarning('Portapapeles vacío',
                                   'Copiá la Connection string en Neon o pegala con Ctrl+V.',
                                   parent=root)
            return
        entrada.delete(0, 'end')
        entrada.insert(0, contenido.strip())
        entrada.focus_set()

    def confirmar():
        texto = entrada.get().strip()
        if not texto:
            messagebox.showwarning('Falta la URL',
                                   'Pegá la conexión de Neon en el campo de arriba.',
                                   parent=root)
            entrada.focus_set()
            return
        valor['url'] = texto
        entrada.delete(0, 'end')
        root.destroy()

    def cancelar():
        root.destroy()

    tk.Button(botones, text='Pegar', command=pegar, bg='#454545', fg='white',
              activebackground='#555555', relief='flat', padx=14, pady=6).pack(side='left')
    tk.Button(botones, text='Cancelar', command=cancelar, bg='#454545', fg='white',
              relief='flat', padx=14, pady=6).pack(side='right', padx=(7, 0))
    tk.Button(botones, text='Continuar', command=confirmar, bg='#ff7b21', fg='#111111',
              activebackground='#ff8e47', relief='flat', padx=17, pady=6).pack(side='right')
    root.bind('<Return>', lambda _event: confirmar())
    root.protocol('WM_DELETE_WINDOW', cancelar)
    root.after(150, entrada.focus_force)
    root.mainloop()
    if valor['url'] is None:
        stop('Cancelaste la entrada de la URL. No se cambió ninguna base.')
    return valor['url']


def extraer_url_ingresada(texto: str) -> str:
    """Acepta URL directa o cadena DATABASE_URL=... pegada, sin mostrar secretos."""
    import re
    if not isinstance(texto, str) or len(texto) > 16000:
        stop('La dirección pegada no tiene un formato válido.')
    candidatos = re.findall(r"(?i)\bpostgres(?:ql)?://[^\s\x27\x22<>]+", texto)
    if len(candidatos) != 1:
        stop('No se encontró una única URL postgresql:// en el campo. '
             'En Neon > Connect copiá Connection string y pegala con Ctrl+V en la ventana.')
    url = candidatos[0].rstrip(');,`')
    if len(url) > 4096:
        stop('La URL pegada es demasiado larga. Copiá solo Connection string.')
    return url


def validate_url(raw: str):
    """Informe preciso sin revelar servidor, usuario ni contraseña."""
    try:
        uri = urlsplit(raw)
    except (ValueError, TypeError):
        stop('La URL pegada no se pudo interpretar.')
    if uri.scheme not in ('postgresql', 'postgres'):
        stop('La conexión no empieza con postgresql://. Copiá Connection string desde Neon.')
    host = (uri.hostname or '').lower()
    if not host.endswith('.neon.tech'):
        stop('El servidor copiado no corresponde a Neon. Revisá el proyecto en Connect.')
    if '-pooler' in host:
        stop('La dirección copiada todavía es la de Connection pooling. '
             'Desactivá el interruptor y presioná Copy Connection string otra vez.')
    if not uri.username or not uri.password:
        stop('La URL no incluye usuario y contraseña. Copiá la conexión completa.')
    if unquote(uri.path.lstrip('/')) != EXPECTED_DATABASE:
        stop('En Neon > Connect seleccioná Database: SterakFood y volvé a copiar.')
    args = parse_qs(uri.query)
    if args.get('sslmode', [''])[0] not in ('require', 'verify-full', 'verify-ca'):
        stop('La conexión no trae sslmode=require. Copiá la cadena PostgreSQL completa.')
    print('URL DIRECTA DE NEON VALIDADA (secreto oculto).')
    return uri


ETAPA_R6D = 'inicio'

def main():
    global ETAPA_R6D
    ETAPA_R6D = 'verificacion de archivos'
    if not (ROOT / 'manage.py').is_file():
        stop('Descomprimí el ZIP junto a manage.py en la carpeta principal del proyecto.')
    if not (ROOT / 'NEON_IMPORTACION_OK.txt').is_file() or not (ROOT / 'NEON_FOTOS_OK.txt').is_file():
        stop('Falta una verificación R3/R4. Primero comprobá catálogo y fotos con el CMD R5.')

    print('STERAKFOOD NEON R6E — RECUPERACIÓN SEGURA DE IDENTIDAD Y CLAVE DE ESTA PC')
    print('La base SQLite local NO se modifica. No se copian ventas, mesas ni claves visibles.')
    print('Se abrirá una ventana para pegar la URL con Ctrl+V o con el botón Pegar.')
    ETAPA_R6D = 'entrada manual de la URL'
    raw = extraer_url_ingresada(pedir_url_en_ventana())
    validate_url(raw)
    ETAPA_R6D = 'inicializacion de Django Desktop'

    # Cargar la CONFIGURACIÓN DE DESKTOP para leer SU SQLite y SU clave cifrada.
    # La URL Neon no se agrega al entorno: siempre queda aislada en la conexión 'neon'.
    os.environ['DJANGO_SETTINGS_MODULE'] = 'SisPedidos.settings_desktop'
    import django
    django.setup()
    ETAPA_R6D = 'importacion de modelos locales'
    import dj_database_url
    from django.conf import settings
    from django.db import connections, transaction
    from django.contrib.auth import get_user_model
    from desktop6c.models import (DesktopAccessToken, DesktopLink, DesktopRegisteredDevice,
                                  WebInstallation)
    from desktop6c.security import decrypt_token, token_hash
    from desktop6e.models import Desktop6eDevice
    from pedidos.models import Producto, Categoria, PuntoVenta, Configuracion

    ETAPA_R6D = 'lectura de la base Desktop'
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        stop('No se detectó la configuración de Desktop. No se continúa.')
    if connections['default'].vendor != 'sqlite':
        stop('La base local no es SQLite. Operación detenida.')
    base_local = Path(connections['default'].settings_dict['NAME'])
    if not base_local.is_file():
        stop('No existe el archivo SQLite de Desktop para ESTA carpeta del proyecto.')

    enlaces = list(DesktopLink.objects.using('default').all()[:2])
    if len(enlaces) != 1:
        stop('No hay exactamente una vinculación de Desktop en esta laptop. '
             'No crearemos otra identidad por accidente.')
    local = enlaces[0]
    if local.server_url.rstrip('/') != EXPECTED_RENDER:
        stop('Esta PC está vinculada a una web diferente. No mezclamos restaurantes.')
    try:
        token = decrypt_token(local.token_ciphertext)
    except Exception:
        stop('No se pudo recuperar la clave cifrada de Desktop. '
             'No borres ni cambies el secret.key de la PC.')
    digest = token_hash(token)
    local_device = Desktop6eDevice.objects.using('default').filter(pk=1).first()

    ETAPA_R6D = 'comprobacion de catalogo Neon'
    # Segunda conexión Django, exclusivamente a Neon. No modificar default.
    # Django 5.1 completa varios campos obligatorios cuando inicializa DATABASES.
    # Como la alias 'neon' se agrega después de django.setup(), hay que darles
    # los valores por defecto explícitamente; de lo contrario aparece KeyError
    # en DatabaseWrapper antes de hacer el primer SELECT.
    neon_cfg = dj_database_url.parse(raw, conn_max_age=0)
    for campo, valor in (
        ('ATOMIC_REQUESTS', False),
        ('AUTOCOMMIT', True),
        ('CONN_HEALTH_CHECKS', False),
        ('TIME_ZONE', None),
        ('OPTIONS', {}),
        ('TEST', {}),
        ('NAME', ''), ('USER', ''), ('PASSWORD', ''), ('HOST', ''), ('PORT', ''),
    ):
        neon_cfg.setdefault(campo, valor)
    connections.databases['neon'] = neon_cfg
    try:
        with connections['neon'].cursor() as c:
            c.execute('SELECT current_database()')
            current = c.fetchone()[0]
            # La app de fotos se registra SOLO en settings web. En Desktop
            # importar su modelo causa RuntimeError por no estar INSTALLED_APPS.
            # Esta consulta es de solo lectura y no registra la app en SQLite.
            c.execute('SELECT COUNT(*) FROM sf_neon_media_storedmedia')
            fotos_neon = c.fetchone()[0]
        if current != EXPECTED_DATABASE or connections['neon'].vendor != 'postgresql':
            stop('La conexión no corresponde a la base PostgreSQL SterakFood.')
        counts = (
            Producto.objects.using('neon').count(),
            Categoria.objects.using('neon').count(),
            PuntoVenta.objects.using('neon').count(),
            Configuracion.objects.using('neon').count(),
            fotos_neon,
        )
        if counts != (84, 19, 1, 1, 58):
            stop('Neon no tiene el catálogo/fotos esperados. No se cambia su identidad.')
        if not get_user_model().objects.using('neon').filter(is_superuser=True, is_active=True).exists():
            stop('No hay administrador activo en Neon. No continuar.')
        identidad = WebInstallation.objects.using('neon').filter(pk=1).first()
        if identidad and identidad.instance_id != local.web_instance_id:
            stop('Neon tiene una ID de restaurante diferente de la que guarda Desktop. '
                 'No se sobrescribe: requiere revisión antes de conectar Render.')
        existente = DesktopAccessToken.objects.using('neon').filter(token_hash=digest).first()
        if existente and not existente.active:
            stop('La clave recuperada existe pero está revocada en Neon. No se reactiva.')
        equipo = None
        if local_device:
            equipo = DesktopRegisteredDevice.objects.using('neon').filter(device_uid=local_device.uid).first()
            if equipo and (equipo.installation_id != local.web_instance_id or equipo.revoked_at):
                stop('El dispositivo ya figura en Neon con una identidad distinta o revocado.')
            asignado = DesktopRegisteredDevice.objects.using('neon').filter(token__token_hash=digest).first()
            if asignado and asignado.device_uid != local_device.uid:
                stop('La clave recuperada está registrada para otra PC. No se reutiliza.')
            if equipo and existente and equipo.token_id != existente.pk:
                stop('El equipo figura con una clave distinta en Neon. No se reemplaza.')
            if equipo and not existente:
                stop('Neon registra el equipo, pero no su clave antigua. Revisión necesaria.')
    except SystemExit:
        raise
    except KeyError as exc:
        # Mostrar solo nombres de parámetros de Django, jamás datos de conexión.
        clave = str(exc.args[0]) if exc.args else ''
        opciones = {'ATOMIC_REQUESTS', 'AUTOCOMMIT', 'CONN_MAX_AGE',
                    'CONN_HEALTH_CHECKS', 'TIME_ZONE', 'OPTIONS', 'TEST',
                    'NAME', 'USER', 'PASSWORD', 'HOST', 'PORT', 'ENGINE'}
        detalle = clave if clave in opciones else 'interno'
        stop('Falta una opción en la configuración de Django (' + detalle + ').')
    except Exception as exc:
        stop('Falló la lectura de Neon (' + type(exc).__name__ + '). '
             'La operación de recuperación aún no escribió registros.')

    print('\nCOMPROBACIÓN PREVIA:')
    print('  Catálogo Neon: 84 productos, 19 categorías, 58 fotos.')
    print('  Desktop local: vínculo cifrado disponible; NO se modificará.')
    print('  Identidad del restaurante:', 'ya coincide' if identidad else 'pendiente de copiar')
    print('  Clave anterior:', 'ya registrada' if existente else 'pendiente de registrar (solo su hash)')
    print('  Identidad única de esta PC:', 'disponible' if local_device else 'aún no inicializada')
    print('  Otras computadoras: NO se alterarán.')
    if not local_device:
        print('  AVISO: sin ID local de 6E; se conservará la clave, pero esta PC '
              'aún no quedará registrada en la lista nueva de equipos.')
    print('\nPara crear solo estos registros en NEON, escribí exactamente RECUPERAR.')
    if input('Confirmación: ').strip() != 'RECUPERAR':
        stop('No hubo confirmación. No se modificó Neon.')

    try:
        with transaction.atomic(using='neon'):
            web = WebInstallation.objects.using('neon').select_for_update().filter(pk=1).first()
            if web:
                if web.instance_id != local.web_instance_id:
                    raise ValueError('Conflicto de identidad web.')
            else:
                WebInstallation.objects.using('neon').create(pk=1, instance_id=local.web_instance_id)
            access = DesktopAccessToken.objects.using('neon').select_for_update().filter(token_hash=digest).first()
            if access:
                if not access.active:
                    raise ValueError('Clave revocada.')
            else:
                access = DesktopAccessToken.objects.using('neon').create(
                    label='PC existente recuperada R6', token_hash=digest, active=True,
                )
            if local_device:
                caja = DesktopRegisteredDevice.objects.using('neon').select_for_update().filter(device_uid=local_device.uid).first()
                if caja:
                    if (caja.installation_id != local.web_instance_id or caja.revoked_at or
                            caja.token_id != access.pk):
                        raise ValueError('Conflicto de registro de equipo.')
                else:
                    DesktopRegisteredDevice.objects.using('neon').create(
                        device_uid=local_device.uid, installation_id=local.web_instance_id,
                        label='PC existente recuperada R6', token=access)
        # Releer sin inventar confirmaciones.
        assert WebInstallation.objects.using('neon').get(pk=1).instance_id == local.web_instance_id
        assert DesktopAccessToken.objects.using('neon').get(token_hash=digest).active
        if local_device:
            assert DesktopRegisteredDevice.objects.using('neon').filter(
                device_uid=local_device.uid, installation_id=local.web_instance_id, token__token_hash=digest
            ).exists()
    except Exception as exc:
        stop('No se completó la operación en Neon (' + type(exc).__name__ + '). '
             'La transacción se revierte ante errores; no conectes Render.')
    finally:
        connections['neon'].close()

    print('\nR6 IDENTIDAD NEON OK')
    print('La ID del restaurante y el hash de la credencial antigua ya están en Neon.')
    print('Desktop conservó su SQLite, credencial cifrada y datos operativos.')
    print('No se actualizaron otras computadoras; requieren revisión posterior.')
    print('No se configuró DATABASE_URL en Render.')
    print('Siguiente: configurar Render de manera controlada y comprobar login/catálogo.')


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        # No imprimir traceback, rutas privadas, contraseña ni clave descifrada.
        print('ERROR R6E:', type(exc).__name__, '- etapa:', ETAPA_R6D)
        print('No conectes Render hasta revisar el error; no compartas credenciales.')
        raise SystemExit(2)
