"""Cierre operativo R19.2. Archiva ventas, nunca elimina pedidos, deudas ni CAE."""
import json
import logging
from decimal import Decimal
from uuid import UUID, uuid4

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_POST

from pedidos.models import Pedido, CorteHistorialVentas, PuntoVenta
from desktop6c.api import _authenticate, _denied
from desktop6e.cobros_6f12f import _identidad, _disponible_r53, RechazoCobro
from desktop6e.cobros_online_r52 import _conexion, CobroR52Bloqueado

LOG = logging.getLogger(__name__)


def respuesta(data, status=200):
    r = JsonResponse(data, status=status)
    r['Cache-Control'] = 'private, no-store'
    return r


def candidatos(mostrador=''):
    # Un para llevar cobrado es venta incluso si aún está en cocina.
    pedidos = (Pedido.objects.filter(archivado_ventas=False)
            .filter(Q(estado__in=['listo', 'entregado', 'cancelado', 'rechazado']) |
                    Q(tipo_entrega='para_llevar', checkout_online__isnull=True, tipo_pago__in=['efectivo', 'debito', 'mercadopago']))
            .exclude(tipo_pago__in=['ticket_salon_temporal', 'pendiente_para_llevar']))
    if not mostrador:
        return pedidos
    alcance = Q(punto_venta__slug=mostrador)
    if mostrador == 'menu':
        alcance |= Q(punto_venta__isnull=True)
    return pedidos.filter(alcance)


def _archivar(corte, qs):
    # El mismo candado que usa tomar_numero deja los pedidos nuevos del otro lado del corte.
    puestos = PuntoVenta.objects.all()
    if corte.mostrador:
        puestos = puestos.filter(slug=corte.mostrador)
    mostradores = list(puestos.select_for_update().order_by('pk').values_list('pk', flat=True))
    if corte.mostrador:
        corte.fecha = timezone.now()
    PuntoVenta.objects.filter(pk__in=mostradores).update(
        ultimo_numero_pedido=0, serie_pedidos=F('serie_pedidos') + 1,
    )
    filas = list(qs.select_for_update(of=('self',)).order_by('pk').values_list('pk', 'estado', 'total'))
    total = sum((monto or Decimal('0.00') for _, estado, monto in filas
                 if estado not in ('cancelado', 'rechazado')), Decimal('0.00'))
    if filas:
        Pedido.objects.filter(pk__in=[pk for pk, _, _ in filas]).update(
            archivado_ventas=True, corte_ventas=corte)
    corte.cantidad_pedidos = len(filas)
    corte.total_archivado = total
    corte.confirmado = True
    corte.candidatos_locales = None
    corte.save(update_fields=['fecha', 'cantidad_pedidos', 'total_archivado', 'confirmado',
                              'candidatos_locales', 'corte_remoto_id', 'cantidad_remota'])


def _acuse(corte):
    data = {'status': 'ok', 'operacion_id': str(corte.operacion_id),
            'mensaje': 'Historial reiniciado. El próximo pedido de cada mostrador empieza en 1.',
            'corte_id': corte.pk, 'cantidad_archivada': corte.cantidad_pedidos,
            'total_archivado': str(corte.total_archivado)}
    if corte.mostrador:
        data['mensaje'] = 'Historial del mostrador archivado. El próximo pedido empieza en 1.'
    if corte.origen == 'r192_desktop':
        data['corte_remoto_id'] = corte.corte_remoto_id
        data['cantidad_archivada_local'] = corte.cantidad_pedidos
        data['cantidad_archivada_central'] = corte.cantidad_remota
        data['cantidad_archivada'] += corte.cantidad_remota
    return data


def archivar_central(operacion, origen, *, mostrador=''):
    with transaction.atomic():
        corte, _ = CorteHistorialVentas.objects.get_or_create(
            operacion_id=operacion,
            defaults={'origen': origen, 'mostrador': mostrador, 'confirmado': False})
        corte = CorteHistorialVentas.objects.select_for_update().get(pk=corte.pk)
        if corte.origen != origen or corte.mostrador != mostrador:
            raise ValueError('Operación de cierre perteneciente a otro origen o mostrador.')
        if not corte.confirmado:
            _archivar(corte, candidatos(mostrador))
            from .gestion.push import registrar_aviso
            registrar_aviso('cierre', corte.pk)
        return _acuse(corte)


def _datos(request, obligatorio=False):
    if request.content_type != 'application/json' or len(request.body) > 2048:
        raise ValueError('Solicitud de cierre inválida.')
    data = json.loads(request.body.decode('utf-8'))
    if not isinstance(data, dict) or data.get('confirmacion') != 'REINICIAR':
        raise ValueError('Confirmación de cierre requerida.')
    raw = data.get('operacion_id')
    if raw is None and not obligatorio:
        return uuid4()
    if not isinstance(raw, str) or len(raw) != 36:
        raise ValueError('Identificador de cierre inválido.')
    op = UUID(raw)
    if str(op) != raw.lower():
        raise ValueError('Identificador de cierre inválido.')
    return op


def _remoto(operacion):
    base, _, _, headers = _conexion()
    with requests.post(base + '/desktop/api/v1/cierre-ventas-r192/',
                       headers=headers, json={'confirmacion': 'REINICIAR', 'operacion_id': str(operacion)},
                       timeout=(8, 45), allow_redirects=False) as r:
        if r.status_code != 200 or len(r.content) > 12000:
            raise ValueError('Neon no confirmó el cierre (HTTP %s).' % r.status_code)
        data = r.json()
        if (not isinstance(data, dict) or data.get('status') != 'ok' or
                data.get('operacion_id') != str(operacion) or
                type(data.get('corte_id')) is not int or data['corte_id'] <= 0 or
                type(data.get('cantidad_archivada')) is not int or data['cantidad_archivada'] < 0):
            raise ValueError('Acuse de cierre central inválido.')
        return data


def cerrar_desktop(operacion):
    # Persistir un plan local antes de la red. Si se pierde la respuesta se
    # reutiliza el mismo UUID y los mismos pedidos, no se archivan nuevas ventas.
    with transaction.atomic():
        corte = CorteHistorialVentas.objects.filter(operacion_id=operacion).first()
        if corte and corte.confirmado:
            if corte.origen != 'r192_desktop':
                raise ValueError('Origen de cierre inválido.')
            return _acuse(corte)
        pendiente = CorteHistorialVentas.objects.filter(
            origen='r192_desktop', confirmado=False).order_by('pk').first()
        if pendiente:
            corte = pendiente
        else:
            corte = CorteHistorialVentas.objects.create(
                operacion_id=operacion, origen='r192_desktop', confirmado=False,
                candidatos_locales=list(candidatos().values_list('pk', flat=True)))
    remoto = _remoto(corte.operacion_id)
    with transaction.atomic():
        corte = CorteHistorialVentas.objects.select_for_update().get(pk=corte.pk)
        if not corte.confirmado:
            corte.corte_remoto_id = remoto['corte_id']
            corte.cantidad_remota = remoto['cantidad_archivada']
            _archivar(corte, candidatos().filter(pk__in=corte.candidatos_locales or []))
        return _acuse(corte)


@never_cache
@csrf_exempt
@require_POST
def cierre_desktop_api(request):
    # Exclusivamente autenticación Bearer + identidad gestionada y permiso
    # de cobros directos. No acepta la sesión web como autorización de API.
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return respuesta({'status': 'error', 'mensaje': 'Solo servidor central.'}, 404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        _, equipo = _identidad(request, token)
        if not getattr(settings, 'STERAK_6F12F_COBROS_DIRECTOS', False) or not _disponible_r53(equipo):
            return respuesta({'status': 'error', 'mensaje': 'Caja no autorizada para cierre central.'}, 403)
        op = _datos(request, obligatorio=True)
        return respuesta(archivar_central(op, 'pc_' + str(equipo).replace('-', '')))
    except RechazoCobro as exc:
        return respuesta({'status': 'error', 'mensaje': str(exc)}, exc.status)
    except (ValueError, TypeError, UnicodeError):
        return respuesta({'status': 'error', 'mensaje': 'Solicitud de cierre inválida.'}, 400)


@never_cache
@csrf_protect
def cierre_operativo(request):
    if not request.session.get('dashboard_auth'):
        return respuesta({'status': 'error', 'mensaje': 'No autorizado'}, 403)
    if request.method != 'POST':
        return respuesta({'status': 'error', 'mensaje': 'Se requiere POST'}, 405)
    try:
        op = _datos(request)
    except (ValueError, TypeError, UnicodeError):
        return respuesta({'status': 'error', 'mensaje': 'Datos o confirmación de cierre inválidos.'}, 400)
    if (getattr(settings, 'STERAK_DESKTOP_MODE', False) and
            getattr(settings, 'STERAK_6F12E_PILOTO', False) and
            (getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False) or not getattr(settings, 'DESKTOP_INSTALL_NAME', ''))):
        if not getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False):
            return respuesta({'status': 'error', 'mensaje': 'Habilitá cobros online antes del cierre central.'}, 409)
        try:
            return respuesta(cerrar_desktop(op))
        except (ValueError, requests.RequestException, OSError, CobroR52Bloqueado) as exc:
            LOG.warning('Cierre central no confirmado: %s', type(exc).__name__)
            return respuesta({'status': 'error', 'mensaje':
                'No se confirmó el cierre central. No se archivaron ventas locales. Reintentá el mismo cierre sin iniciar otra jornada.'}, 503)
    try:
        return respuesta(archivar_central(op, 'salon_o_panel'))
    except ValueError:
        return respuesta({'status': 'error', 'mensaje': 'Identificador de cierre ya utilizado.'}, 409)
