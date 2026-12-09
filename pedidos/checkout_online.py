
"""Identidad, idempotencia y decisiones de los pedidos de la carta."""
import json
import logging
import os
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .comprobantes_digitales import ErrorComprobante, enlace_whatsapp, moneda, numero_whatsapp
from .models import CheckoutPedido, WhatsAppAjustes


LOG = logging.getLogger(__name__)


def huella(tipo, valor):
    return salted_hmac('pedidos.online.' + tipo, valor, algorithm='sha256').hexdigest()


def revision_carrito(request, carrito):
    return request.session.get('revision_carrito') or huella(
        'carrito', json.dumps(carrito, sort_keys=True, ensure_ascii=True),
    )


def pedido_de_checkout(request, meta, revision):
    ids = list(request.session.get('pedidos_propios_r23', []))
    if meta.pedido_id not in ids:
        request.session['pedidos_propios_r23'] = ids[-99:] + [meta.pedido_id]
    if revision == revision_carrito(request, request.session.get('carrito', {})):
        request.session['carrito'] = {}
        request.session.pop('revision_carrito', None)


def contacto_hash(numero):
    try:
        return huella('contacto', numero_whatsapp(numero))
    except ErrorComprobante:
        return ''


def exceso_pedidos(sesion, contacto):
    ahora = timezone.now()
    por_sesion = CheckoutPedido.objects.filter(sesion=sesion, creado__gte=ahora - timedelta(minutes=10))
    if por_sesion.count() >= 6:
        return True
    return bool(contacto and CheckoutPedido.objects.filter(
        contacto=contacto, creado__gte=ahora - timedelta(minutes=30),
    ).count() >= 10)


def _ajustes_whatsapp():
    return WhatsAppAjustes.objects.filter(pk=1).values_list('datos', flat=True).first() or {}


def _telefono_mostrador(puesto, ajustes, *, preferir_puesto=False):
    local = getattr(puesto, 'telefono', '')
    principal = os.environ.get('RESTAURANT_WHATSAPP')
    numero_general = ajustes.get('principal')
    numeros = (ajustes.get('telefono_negocio'), local, numero_general, principal) if preferir_puesto else (
        principal, local, numero_general)
    for numero in numeros:
        if numero:
            try:
                return numero_whatsapp(numero, ajustes.get('region') or 'AR')
            except ErrorComprobante:
                continue
    return ''


def whatsapp_mostrador(puesto):
    return _telefono_mostrador(puesto, _ajustes_whatsapp())


def contacto_carta(puesto):
    ajustes = _ajustes_whatsapp()
    modo = ajustes.get('contacto_carta', 'whatsapp')
    if modo not in ('whatsapp', 'llamada'):
        return {}
    numero = _telefono_mostrador(puesto, ajustes, preferir_puesto=True)
    if not numero:
        return {}
    if modo == 'llamada':
        return {'url': f'tel:+{numero}', 'whatsapp': False}
    return {'url': enlace_whatsapp(numero, 'Hola, tengo una consulta.'), 'whatsapp': True}


def datos_whatsapp(pedido, numero):
    if not numero:
        return {}
    lineas = ['Hola, quiero confirmar este pedido para pagar en efectivo.', '', 'Mi pedido:']
    for item in pedido.items.select_related('producto'):
        nombre = ' '.join((item.producto.nombre if item.producto else 'Producto').split())
        opciones = [getattr(item, campo) for campo in (
            'variante_elegida', 'guarnicion_elegida', 'punto_coccion_elegido',
            'relleno_elegido', 'salsa_elegida', 'adicional_elegido', 'hielo_elegido',
        ) if getattr(item, campo)]
        nombre += ' (' + ' · '.join(opciones) + ')' if opciones else ''
        lineas.append(f"- {item.cantidad} {nombre} — {moneda(item.cantidad * item.precio_unitario).replace('$ ', '$')}")
    lineas.extend(['', f"Total: {moneda(pedido.total).replace('$ ', '$')}", '', 'Medio de pago: Efectivo'])
    texto = '\n'.join(lineas)
    try:
        return {'whatsapp_url': enlace_whatsapp(numero, texto)}
    except ErrorComprobante:
        return {'whatsapp_url': enlace_whatsapp(numero, ''), 'whatsapp_texto_largo': texto}


def actor_panel(request):
    if request.user.is_authenticated:
        return f'usuario:{request.user.pk}'
    return 'panel:' + huella('operador', request.session.session_key or '')[:24]


def decidir_efectivo(pedido, nuevo_estado, actor):
    """El llamador mantiene bloqueada la fila de Pedido."""
    if pedido.tipo_pago != 'efectivo' or pedido.archivado_ventas:
        return False
    if pedido.estado == nuevo_estado and nuevo_estado in ('preparacion', 'rechazado'):
        return True
    if pedido.estado != 'pendiente_confirmacion' or nuevo_estado not in ('preparacion', 'rechazado'):
        return False
    cambiados = CheckoutPedido.objects.filter(pedido=pedido, fecha_decision__isnull=True).update(
        actor_decision=actor, fecha_decision=timezone.now(),
    )
    if not cambiados:
        return False
    pedido.estado = nuevo_estado
    pedido.save(update_fields=['estado'])
    LOG.info('Decisión de pedido online: pedido=%s estado=%s actor=%s', pedido.pk, nuevo_estado, actor)
    return True


def datos_checkout(meta):
    pedido = meta.pedido
    datos = {
        'status': 'ok', 'pedido_id': pedido.pk, 'numero_mostrador': pedido.numero_mostrador,
        'tipo_pago': pedido.tipo_pago, 'estado': pedido.estado, 'mp_id': meta.preferencia_mp if meta.preferencia_mp not in ('', '!') else None,
        'seguimiento_url': reverse('pedidos:seguimiento_pedido', args=[pedido.pk]),
    }
    if pedido.estado == 'pendiente_confirmacion':
        datos.update(datos_whatsapp(pedido, meta.whatsapp))
    return datos
