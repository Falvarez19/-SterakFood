import json
import tempfile
from pathlib import Path
from uuid import UUID

import requests
from django.conf import settings
from django.db import transaction
from django.db.models import Case, Q, Value, When
from django.http import Http404, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from desktop6c.locking import sync_lock
from .impresion_foodtruck import (
    _cola_habilitada, _equipo_web, _vinculo, datos_ticket_web, encolar_ticket_web,
)
from .models import Pedido, PuntoVenta
from .mostrador import FOODTRUCK


SIGUIENTE_ESTADO = {'pendiente': 'preparacion', 'preparacion': 'listo', 'listo': 'entregado'}
LIMITE = 80
ESTADOS_MENU = ('pendiente_confirmacion', 'pendiente', 'preparacion', 'demorado', 'listo')
ACCIONES_MENU = ('preparacion', 'rechazado', 'listo', 'entregado', 'cancelado', 'verificar')



class VinculoWebRechazado(ValueError):
    pass


def _error(mensaje, status):
    return JsonResponse({'status': 'error', 'mensaje': mensaje}, status=status)


def _pedidos_web(slug=FOODTRUCK):
    return Pedido.objects.filter(
        punto_venta__slug=slug, tipo_entrega='mostrador',
        para_llevar__isnull=True,
    ).exclude(estado__in=('cancelado', 'rechazado', 'pago_rechazado')).exclude(
        Q(tipo_pago__in=['mercadopago', 'nave'], estado='pendiente') &
        (Q(mercado_pago_id__isnull=True) | Q(mercado_pago_id=''))
    )


def _pedidos_menu():
    # Los pedidos del celular pueden tener entrega en mesa o en mostrador.
    # Las ventas y tickets creados por el POS quedan fuera de esta cola.
    return (Pedido.objects.filter(Q(punto_venta__slug='menu') | Q(punto_venta__isnull=True),
                                  para_llevar__isnull=True)
            .exclude(tipo_pago='ticket_salon_temporal')
            .exclude(nombre_cliente__istartswith='POS SALON'))


def _acciones_menu(pedido, verificar_mp):
    if pedido.archivado_ventas:
        return ['entregado'] if pedido.estado == 'listo' else []
    if pedido.estado == 'pendiente_confirmacion':
        return ['preparacion', 'rechazado']
    if pedido.estado == 'pendiente' and pedido.tipo_pago in ('mercadopago', 'nave') and not pedido.mercado_pago_id:
        return (['verificar'] if pedido.tipo_pago == 'mercadopago' and verificar_mp else []) + ['cancelado']
    if pedido.tipo_entrega == 'mesa' and pedido.tipo_pago == 'efectivo' and pedido.estado == 'listo':
        # En mesa el cobro del POS conserva y cierra el consumo pendiente.
        return []
    acciones = {'pendiente': ['preparacion'], 'preparacion': ['listo'], 'demorado': ['listo'],
                'listo': ['entregado']}.get(pedido.estado, [])
    if not pedido.mercado_pago_id and not hasattr(pedido, 'mesa_qr'):
        acciones.append('cancelado')
    return acciones


def _lista_menu():
    from entregas_r25.mp_credenciales import credenciales, credenciales_por_api

    verificar_mp = bool(credenciales() or credenciales_por_api())
    pedidos = (_pedidos_menu().filter(estado__in=ESTADOS_MENU)
               .filter(Q(archivado_ventas=False) | Q(estado='listo'))
               .select_related('punto_venta').prefetch_related('items__producto')
               .order_by('-fecha_creacion', '-pk'))
    total = pedidos.count()
    datos = []
    for pedido in pedidos[:LIMITE]:
        esperando_pago = (pedido.estado == 'pendiente' and pedido.tipo_pago in ('mercadopago', 'nave')
                          and not pedido.mercado_pago_id)
        datos.append({
            'id': pedido.pk, 'numero': pedido.numero_mostrador or pedido.pk,
            'estado': pedido.estado,
            'estado_texto': 'Esperando pago' if esperando_pago else pedido.get_estado_display(),
            'pago_pendiente': esperando_pago, 'tipo_pago': pedido.tipo_pago,
            'tipo_entrega': pedido.tipo_entrega, 'mesa': pedido.numero_mesa or '',
            'cliente': pedido.nombre_cliente or '', 'total': str(pedido.total),
            'hora': timezone.localtime(pedido.fecha_creacion).strftime('%H:%M'),
            'acciones': _acciones_menu(pedido, verificar_mp),
            'items': [{'nombre': i.producto.nombre if i.producto else 'Producto eliminado',
                       'cantidad': i.cantidad,
                       'opciones': ' · '.join(filter(None, (i.variante_elegida, i.guarnicion_elegida,
                                   i.punto_coccion_elegido, i.relleno_elegido, i.salsa_elegida,
                                   i.adicional_elegido, i.hielo_elegido)))} for i in pedido.items.all()],
        })
    return {'pedidos': datos, 'total': total}


def _accion_menu(pedido_id, accion, actor):
    if accion not in ACCIONES_MENU:
        return _error('Acción no válida.', 400)
    pedidos = _pedidos_menu()
    if accion != 'verificar':
        from .views import cambiar_estado_pedido_operativo

        if accion == 'entregado' and pedidos.filter(pk=pedido_id, tipo_entrega='mesa', tipo_pago='efectivo').exclude(estado='entregado').exists():
            return _error('Cobrá el consumo desde la mesa para cerrar el pedido.', 409)
        try:
            return cambiar_estado_pedido_operativo(pedido_id, accion, actor, pedidos=pedidos)
        except Http404:
            return _error('Pedido no disponible.', 404)
    from entregas_r25.mp_credenciales import credenciales, credenciales_por_api
    from .pagos_seguros_r23 import confirmar_por_api

    pedido = pedidos.filter(pk=pedido_id).first()
    if not pedido:
        return _error('Pedido no disponible.', 404)
    cred = credenciales() or credenciales_por_api()
    if not cred:
        return _error('La consulta de Mercado Pago no está disponible.', 409)
    datos, codigo = confirmar_por_api(pedido, cred)
    if codigo != 200:
        return _error(datos.get('error', 'No se pudo verificar el pago.'), codigo)
    mensajes = {'ok': 'Pago confirmado.', 'pendiente': 'El pago todavía está pendiente.',
                'pago_rechazado': 'El pago no fue aprobado.'}
    return JsonResponse({'status': 'ok', 'mensaje': mensajes.get(datos.get('status'), 'Pago consultado.')})


@never_cache
@require_GET
def salon_pedidos_online(request):
    if not request.session.get('dashboard_auth'):
        return _error('Acceso no autorizado.', 403)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        copia = leer_pedidos_web('menu')
        return JsonResponse({'status': 'ok', 'conectado': copia['conectado'],
                             'pedidos': copia['pedidos'], 'total': copia.get('total', len(copia['pedidos']))})
    return JsonResponse({'status': 'ok', 'conectado': True, **_lista_menu()})


@never_cache
@require_POST
def salon_accion_online(request, pedido_id, accion):
    if not request.session.get('dashboard_auth'):
        return _error('Acceso no autorizado.', 403)
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return accion_local(request, pedido_id, accion, slug='menu')
    from .checkout_online import actor_panel

    return _accion_menu(pedido_id, accion, actor_panel(request))


@never_cache
@require_GET
def lista_web(request, slug=FOODTRUCK):
    if not _equipo_web(request):
        return _error('Equipo no autorizado.', 403)
    if slug == 'menu':
        return JsonResponse({'instalacion': str(UUID(request.headers['X-Sterak-Installation'])), **_lista_menu()})
    prioridad = Case(When(estado__in=(*SIGUIENTE_ESTADO, 'pendiente_confirmacion'), then=Value(0)), default=Value(1))
    if not PuntoVenta.objects.filter(slug=slug).exists():
        return _error('Mostrador no disponible.', 404)
    pedidos = (_pedidos_web(slug).filter(Q(archivado_ventas=False) | Q(estado='listo'))
               .select_related('punto_venta', 'checkout_online').prefetch_related('items__producto')
               .order_by(prioridad, '-fecha_creacion', '-pk')[:LIMITE])
    return JsonResponse({
        'instalacion': str(UUID(request.headers['X-Sterak-Installation'])),
        'pedidos': [{
            'id': p.pk, 'numero': p.numero_mostrador, 'estado': p.estado,
            'turno_anterior': bool(p.numero_mostrador and p.serie_mostrador != p.punto_venta.serie_pedidos),
            'estado_texto': p.get_estado_display(), 'siguiente': SIGUIENTE_ESTADO.get(p.estado),
            'total': str(p.total), 'impreso': p.impreso_caja,
            'imprimir_automatico': (p.estado in ('preparacion', 'listo') and not p.impreso_caja
                                    and hasattr(p, 'checkout_online')),
            'hora': timezone.localtime(p.fecha_creacion).strftime('%H:%M'),
            'cliente': p.nombre_cliente or '',
            'items': [{'nombre': i.producto.nombre if i.producto else 'Producto', 'cantidad': i.cantidad}
                      for i in p.items.all()],
        } for p in pedidos],
    })


@never_cache
@csrf_exempt
@require_POST
def accion_web(request, pedido_id, accion, slug=FOODTRUCK):
    if not _equipo_web(request):
        return _error('Equipo no autorizado.', 403)
    if slug == 'menu':
        return _accion_menu(pedido_id, accion, 'caja:' + request.headers['X-Sterak-Device'])
    pedidos = _pedidos_web(slug).filter(pk=pedido_id)
    if accion == 'imprimir':
        equipo = UUID(request.headers['X-Sterak-Device'])
        pedido = (pedidos.filter(Q(archivado_ventas=False) | Q(estado='listo'))
                  .exclude(estado='pendiente_confirmacion').first())
        if not pedido:
            return _error('El pedido web ya no está disponible para imprimir.', 404)
        try:
            return JsonResponse({'status': 'ok', **datos_ticket_web(pedido, equipo)})
        except ValueError as error:
            return _error(str(error), 409)
    if accion in ('preparacion', 'rechazado'):
        from .checkout_online import decidir_efectivo

        with transaction.atomic():
            pedido = Pedido.objects.select_for_update(of=('self',)).filter(
                pk=pedido_id, punto_venta__slug=slug, tipo_entrega='mostrador', para_llevar__isnull=True,
                estado__in=('pendiente_confirmacion', 'preparacion', 'rechazado'),
            ).first()
            if pedido and hasattr(pedido, 'checkout_online'):
                if decidir_efectivo(pedido, accion, 'caja:' + request.headers['X-Sterak-Device']):
                    return JsonResponse({'status': 'ok'})
                return _error('El pedido no admite esa decisión.', 409)
    estados = {nuevo: actual for actual, nuevo in SIGUIENTE_ESTADO.items()}
    if accion not in estados:
        return _error('Acción no válida.', 400)
    if accion != 'entregado':
        pedidos = pedidos.filter(archivado_ventas=False)
    if pedidos.filter(estado=estados[accion]).update(estado=accion) or pedidos.filter(estado=accion).exists():
        return JsonResponse({'status': 'ok'})
    return _error('El pedido cambió en la web. Revisá su estado antes de continuar.', 409)


def _directorio(slug):
    if slug == FOODTRUCK:
        return settings.DATA_DIR / 'foodtruck_web'
    return settings.DATA_DIR / 'mostradores_web' / slug


def leer_pedidos_web(slug=FOODTRUCK):
    try:
        archivo = _directorio(slug) / 'pedidos.json'
        datos = json.loads(archivo.read_text(encoding='utf-8'))
        instante = parse_datetime(datos.get('ultima_consulta', ''))
        datos['conectado'] = bool(datos.get('conectado') and instante and
                                  (timezone.now() - instante).total_seconds() < 60)
        return datos
    except (OSError, ValueError, TypeError, AttributeError):
        return {'conectado': False, 'pedidos': []}


def _guardar(datos, slug):
    carpeta = _directorio(slug)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=carpeta, delete=False) as temporal:
        json.dump(datos, temporal, ensure_ascii=False)
    ruta = Path(temporal.name)
    try:
        ruta.replace(carpeta / 'pedidos.json')
    finally:
        ruta.unlink(missing_ok=True)


def _ruta_remota(slug, pedido_id=None, accion=None):
    if slug == FOODTRUCK:
        return (reverse('pedidos:foodtruck_lista_web') if pedido_id is None else
                reverse('pedidos:foodtruck_accion_web', args=[pedido_id, accion]))
    return (reverse('pedidos:mostrador_lista_web', args=[slug]) if pedido_id is None else
            reverse('pedidos:mostrador_accion_web', args=[slug, pedido_id, accion]))


def _consultar(servidor, headers, slug):
    with requests.get(servidor + _ruta_remota(slug), headers=headers,
                      allow_redirects=False, timeout=(3, 6), stream=True) as response:
        if response.status_code in (401, 403):
            raise VinculoWebRechazado('La web rechazó el vínculo de esta caja.')
        if response.status_code != 200:
            raise ValueError('La web no respondió a la consulta de pedidos.')
        contenido = bytearray()
        for bloque in response.iter_content(65536):
            contenido.extend(bloque)
            if len(contenido) > 1024 * 1024:
                raise ValueError('La respuesta supera el límite de pedidos.')
    datos = json.loads(contenido)
    if (not isinstance(datos, dict) or datos.get('instalacion') != headers['X-Sterak-Installation'] or
            not isinstance(datos.get('pedidos'), list) or len(datos['pedidos']) > LIMITE):
        raise ValueError('La respuesta no corresponde al vínculo de esta caja.')
    _guardar({'conectado': True, 'ultima_consulta': timezone.now().isoformat(),
              'pedidos': datos['pedidos'], 'total': datos.get('total', len(datos['pedidos']))}, slug)
    dedicado = getattr(settings, 'DESKTOP_MOSTRADOR_SLUG', '') or FOODTRUCK
    if slug == dedicado and getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False) and _cola_habilitada():
        from desktop6d.models import ImpresionLocal6D
        from .impresion_foodtruck import TIPO_WEB

        candidatos = [p['id'] for p in datos['pedidos'] if p.get('imprimir_automatico')]
        en_cola = set(ImpresionLocal6D.objects.filter(tipo=TIPO_WEB, referencia_id__in=candidatos)
                      .values_list('referencia_id', flat=True))
        for pedido_id in [pk for pk in candidatos if pk not in en_cola][:5]:
            ruta = _ruta_remota(slug, pedido_id, 'imprimir')
            try:
                with requests.post(servidor + ruta, headers=headers, allow_redirects=False,
                                   timeout=(3, 6)) as ticket:
                    if ticket.status_code == 200:
                        encolar_ticket_web(ticket.json())
            except (ValueError, OSError, requests.RequestException):
                continue


def actualizar_pedidos_web(slug=FOODTRUCK):
    with sync_lock(_directorio(slug)) as adquirido:
        if not adquirido:
            return
        try:
            _consultar(*_vinculo(), slug)
            return True
        except VinculoWebRechazado:
            _guardar({**leer_pedidos_web(slug), 'conectado': False, 'rechazado': True}, slug)
        except (ValueError, OSError, requests.RequestException):
            anterior = leer_pedidos_web(slug)
            if anterior['conectado']:
                _guardar({**anterior, 'conectado': False}, slug)
        return False


@never_cache
@require_POST
def accion_local(request, pedido_id, accion, slug=FOODTRUCK):
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False) or not request.session.get('dashboard_auth'):
        return _error('Acceso exclusivo de la caja Desktop.', 403)
    if slug != 'menu' and not PuntoVenta.objects.filter(slug=slug).exists():
        return _error('Mostrador no disponible.', 404)
    permitidas = ACCIONES_MENU if slug == 'menu' else (*SIGUIENTE_ESTADO.values(), 'imprimir', 'rechazado')
    if accion not in permitidas:
        return _error('Acción no válida.', 400)
    if accion == 'imprimir' and not _cola_habilitada():
        return _error('Configurá la impresora USB como Caja y activá el agente local.', 409)
    with sync_lock(_directorio(slug)) as adquirido:
        if not adquirido:
            return _error('La lista se está actualizando. Reintentá en unos segundos.', 409)
        try:
            servidor, headers = _vinculo()
            ruta = _ruta_remota(slug, pedido_id, accion)
            with requests.post(servidor + ruta, headers=headers, allow_redirects=False, timeout=(3, 6)) as response:
                datos = response.json()
                if not isinstance(datos, dict):
                    raise ValueError('La web devolvió una respuesta inválida.')
                if response.status_code != 200:
                    return _error(datos.get('mensaje') or 'No se pudo completar el pedido web.', response.status_code)
                if datos.get('status') != 'ok':
                    raise ValueError('La web no confirmó la operación.')
            if accion == 'imprimir':
                if datos.get('pedido') != pedido_id or not isinstance(datos.get('contenido'), str):
                    raise ValueError('El ticket no corresponde al pedido solicitado.')
                if not isinstance(datos.get('acuse'), str):
                    raise ValueError('El ticket no tiene confirmación de la web.')
                trabajo = encolar_ticket_web(datos)
                if trabajo.estado == 'incierto':
                    return _error('Revisá el papel antes de volver a imprimir.', 409)
                return JsonResponse({'status': 'ok', 'mensaje': 'Ticket en la cola de Caja.'})
        except (ValueError, OSError, requests.RequestException):
            return _error('La web no confirmó la operación. Revisá el estado del pedido al reconectar.', 503)
        try:
            _consultar(servidor, headers, slug)
        except (ValueError, OSError, requests.RequestException):
            pass  # La web ya confirmó el cambio; la próxima consulta refresca la copia local.
    return JsonResponse({'status': 'ok', 'mensaje': datos.get('mensaje', 'Pedido actualizado.')})
