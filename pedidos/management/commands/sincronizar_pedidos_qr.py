"""Replica de solo lectura para mostrar pedidos QR de Render en el panel local."""
import json
import os
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from pedidos.models import EstadoSyncQR, PedidoQRRemoto

DATA = Path(settings.BASE_DIR) / 'datos_locales'
STATUS = DATA / 'qr_sync_status.json'
CONFIG = DATA / 'sync_config.json'
URL = 'https://buffetclubsm.com.ar/api/sync/pedidos-qr/'


def save_status(**fields):
    """Indicador del lanzador; nunca escribimos la clave en el estado."""
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = STATUS.with_suffix('.tmp')
        tmp.write_text(json.dumps(fields, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, STATUS)
    except OSError:
        pass


def sync_once(token):
    cursor = 0
    vistos = 0
    while True:
        r = requests.get(URL, params={'after': cursor},
                         headers={'X-SM-SYNC-TOKEN': token, 'Accept': 'application/json'},
                         timeout=(5, 15), allow_redirects=False)
        if r.status_code == 403:
            raise ValueError('Render rechazó la clave de sincronización QR (HTTP 403)')
        if r.status_code != 200:
            raise ValueError(f'Render no respondió correctamente (HTTP {r.status_code})')
        data = r.json()
        if data.get('status') != 'ok' or not isinstance(data.get('pedidos'), list):
            raise ValueError('Respuesta inesperada de Render')
        pedidos = data['pedidos']
        if len(pedidos) > 200:
            raise ValueError('Pagina de pedidos demasiado grande')
        # Reintentos seguros: una fila por ID de Render y actualización de estado.
        with transaction.atomic():
            for fila in pedidos:
                oid = int(fila['id'])
                if oid <= cursor:
                    raise ValueError('El orden de los pedidos remotos no es válido')
                fecha = parse_datetime(fila['fecha'])
                if fecha is None:
                    raise ValueError('Fecha de pedido incorrecta')
                if timezone.is_naive(fecha):
                    raise ValueError('Fecha sin huso horario')
                items = fila.get('productos', [])
                if not isinstance(items, list):
                    raise ValueError('Detalle de pedido inválido')
                total = Decimal(str(fila.get('total', '0')))
                if not total.is_finite():
                    raise ValueError('Total inválido')
                PedidoQRRemoto.objects.update_or_create(origen_id=oid, defaults={
                    'estado': str(fila.get('estado') or '')[:20],
                    'cliente': str(fila.get('cliente') or '')[:100],
                    'telefono': str(fila.get('telefono') or '')[:20],
                    'tipo_pago': str(fila.get('tipo_pago') or '')[:50],
                    'entrega': str(fila.get('entrega') or '')[:50],
                    'mesa': str(fila.get('mesa') or '')[:10],
                    'mostrador': str(fila.get('mostrador') or '')[:80],
                    'total': total, 'fecha_remota': fecha, 'productos': items,
                })
                cursor = oid
                vistos += 1
        if not data.get('has_more'):
            break
        next_cursor = int(data.get('next_after', 0))
        if not pedidos or next_cursor != cursor:
            raise ValueError('Paginación remota inconsistente')
    ahora = timezone.now()
    EstadoSyncQR.objects.update_or_create(pk=1, defaults={
        'ultima_conexion': ahora, 'ultimo_error': '', 'ultima_cantidad': vistos,
    })
    save_status(ok=True, ultima_conexion=ahora.isoformat(), cantidad=vistos)
    return vistos


class Command(BaseCommand):
    help = 'Trae SOLO pedidos QR a la base local, sin cobros, impresiones ni cambios en Render.'

    def add_arguments(self, parser):
        parser.add_argument('--continuo', action='store_true')
        parser.add_argument('--intervalo', type=int, default=20)

    def handle(self, *args, **options):
        if not getattr(settings, 'SM_LOCAL_MODE', False):
            raise CommandError('Este comando solo está permitido en el POS local.')
        if not CONFIG.is_file():
            raise CommandError('Falta datos_locales/sync_config.json. Abrí SAN_MARTIN_POS y elegí CONFIGURAR QR.')
        config = json.loads(CONFIG.read_text(encoding='utf-8'))
        token = str(config.get('token') or '')
        if len(token) < 32:
            raise CommandError('La clave QR local todavía no está configurada.')
        intervalo = max(15, min(300, options['intervalo']))
        # Cerrojo del SO: impide dos sincronizadores aunque se abra dos veces el lanzador.
        DATA.mkdir(parents=True, exist_ok=True)
        cerrojo = open(DATA / 'sync_qr_worker.lock', 'a+b')
        try:
            cerrojo.seek(0, 2)
            if cerrojo.tell() == 0:
                cerrojo.write(b'\0')
                cerrojo.flush()
            cerrojo.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(cerrojo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(cerrojo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            cerrojo.close()
            self.stdout.write('Sincronizador QR ya está iniciado; no duplicar.')
            return
        while True:
            try:
                count = sync_once(token)
                self.stdout.write(f'QR: {count} pedidos consultados; sin duplicados de venta. {datetime.now():%H:%M:%S}')
            except (requests.RequestException, ValueError, KeyError, TypeError, InvalidOperation) as exc:
                msg = f'{type(exc).__name__}: {str(exc)[:180]}'
                EstadoSyncQR.objects.update_or_create(pk=1, defaults={'ultimo_error': msg})
                save_status(ok=False, error=msg, fecha=timezone.now().isoformat())
                self.stderr.write(f'Sync QR pendiente: {msg}')
            if not options['continuo']:
                break
            time.sleep(intervalo)
