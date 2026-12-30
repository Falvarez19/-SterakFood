"""# QR_POR_MESA · Un código por mesa y una autorización por cuenta abierta."""
import base64
from decimal import Decimal
from io import BytesIO
import os
from uuid import UUID

import qrcode
from django.conf import settings
from django.utils.crypto import salted_hmac
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from desktop6e.models import WebSharedSalon
from desktop6e.web_shared_salon_6f12d import ConflictoWeb
from pedidos.models import Configuracion, DistribucionSalon, Pedido
from pedidos.salon_layout import mesas_visibles
from .authorization import allowed, desktop, refresh_web
from .models import MesaQR, PedidoMesaQR
from .whatsapp import PendingPOS, active_account


def visibles():
    plano = DistribucionSalon.objects.filter(pk=1).values_list('mesas', flat=True).first() or {}
    config = Configuracion.objects.filter(pk=1).first()
    return plano, mesas_visibles(plano, config.numero_mesas_visibles if config else 100)


def etiqueta(plano, numero):
    mesa = plano.get(str(numero), {})
    return mesa.get('etiqueta') or f"Mesa {mesa.get('numero_visible') or numero}"


@never_cache
@require_GET
def imprimir(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    if desktop():
        raise Http404
    plano, numeros = visibles()
    seleccionado = request.GET.get('mesa')
    if seleccionado and seleccionado not in {str(n) for n in numeros}:
        raise Http404
    host = os.environ.get('STERAK_QR_PUBLIC_HOST', '').strip().lower()
    if host and host not in settings.ALLOWED_HOSTS:
        raise Http404('El dominio de los QR todavía no está habilitado.')
    codigos = []
    for numero in numeros:
        if seleccionado and str(numero) != seleccionado:
            continue
        mesa, _ = MesaQR.objects.get_or_create(numero=numero)
        ruta = reverse('sterak_modules:qr_mesa', args=[mesa.pk])
        link = f'https://{host}{ruta}' if host else request.build_absolute_uri(ruta)
        imagen = BytesIO()
        qrcode.make(link, box_size=6, border=4).save(imagen, format='PNG')
        codigos.append({'numero': numero, 'nombre': etiqueta(plano, numero), 'url': link,
                        'imagen': base64.b64encode(imagen.getvalue()).decode('ascii')})
    return render(request, 'sterak_modules/qr_mesas.html', {'codigos': codigos, 'seleccionado': seleccionado})


def habilitado():
    if desktop():
        return False
    refresh_web()
    return allowed('qr.mesa')


def cuenta_actual(numero, cuenta=None):
    try:
        actual = active_account(str(numero), UUID(cuenta) if cuenta else None)
        if not WebSharedSalon.objects.get(pk=1).datos[str(numero)].get('items'):
            return None
        return str(actual)
    except (PendingPOS, ValueError):
        return None


@never_cache
@require_GET
def abrir(request, codigo):
    from pedidos.views import inicio
    from pedidos.models import PuntoVenta

    if desktop():
        raise Http404
    mesa = get_object_or_404(MesaQR, pk=codigo)
    plano, numeros = visibles()
    activa = habilitado() and mesa.numero in numeros
    with transaction.atomic():
        cuenta = cuenta_actual(mesa.numero) if activa else None
    contexto = {'codigo': str(mesa.pk), 'numero': str(mesa.numero), 'cuenta': cuenta,
                'prueba': salted_hmac('qr.mesa', f'{mesa.pk}:{cuenta}').hexdigest() if cuenta else '',
                'nombre': etiqueta(plano, mesa.numero), 'activo': activa}
    if request.session.get('qr_mesa') != contexto:
        request.session.pop('revision_carrito', None)
        request.session.pop('ultimo_checkout_online', None)
        request.session['carrito'] = {}
    request.session['qr_mesa'] = contexto
    punto = get_object_or_404(PuntoVenta, slug='menu')
    return inicio(request, puesto_unico=punto, qr_mesa=contexto)


def validar(request, tipo_entrega, numero, pago):
    contexto = request.session.get('qr_mesa')
    if not contexto:
        if request.POST.get('qr_mesa') or (tipo_entrega == 'mesa' and habilitado()):
            raise ValueError('Escaneá el QR de tu mesa para pedir.')
        return None
    if (not contexto.get('cuenta') or not habilitado() or tipo_entrega != 'mesa' or pago != 'efectivo'
            or numero != contexto['numero'] or request.POST.get('qr_mesa') != contexto['codigo']
            or request.POST.get('qr_cuenta') != contexto['prueba']):
        raise ValueError('Volvé a escanear el QR de la mesa para confirmar el pedido.')
    mesa = MesaQR.objects.filter(pk=contexto['codigo'], numero=numero).first()
    if not mesa or mesa.numero not in visibles()[1] or not cuenta_actual(numero, contexto['cuenta']):
        raise ValueError('La cuenta de la mesa cambió. Escaneá el QR de nuevo.')
    return contexto


def agregar_pedido(pedido, vinculo):
    """Se ejecuta al confirmar el carrito, en la misma transacción que lo envía a cocina."""
    from pedidos.cobros_remotos import validar_cierre
    from pedidos.anulaciones_remotas import validar_cierre_pendiente

    try:
        validar_cierre(vinculo.cuenta)
        validar_cierre_pendiente(vinculo.cuenta)
    except ValueError:
        return False
    estado = WebSharedSalon.objects.select_for_update().get(pk=1)
    cuenta = estado.datos[pedido.numero_mesa]
    filas = list(cuenta['items'])
    detalles = list(pedido.items.select_related('producto'))
    if not detalles or len(filas) + len(detalles) > 200:
        return False
    for detalle in detalles:
        producto = detalle.producto
        if not producto:
            return False
        opciones = [getattr(detalle, key) for key in ('variante_elegida', 'guarnicion_elegida',
                    'punto_coccion_elegido', 'relleno_elegido', 'salsa_elegida', 'adicional_elegido',
                    'hielo_elegido') if getattr(detalle, key)]
        nombre = ' · '.join([producto.nombre, *opciones])
        filas.append({'origen': 'web', 'qr_mesa': True, 'pedido_id': pedido.pk, 'detalle_id': detalle.pk,
                      'producto_id': producto.pk, 'codigo': str(producto.codigo_rapido or producto.pk),
                      'nombre': nombre[:200], 'cantidad': detalle.cantidad, 'precio': float(detalle.precio_unitario),
                      'seleccionado': False, 'cant_pagar': 1})
    cuenta['items'] = filas
    cuenta['total'] = float(sum(Decimal(str(fila['precio'])) * fila['cantidad'] for fila in filas))
    estado.version += 1
    estado.save(update_fields=['datos', 'version', 'modificado'])
    return True


def proteger(actuales, nuevas):
    def filas(cuentas):
        return sorted((numero, str(cuenta.get('pos_id')), str(item.get('detalle_id')), str(item.get('pedido_id')),
                       str(item.get('producto_id')), str(item.get('codigo')), str(item.get('nombre')),
                       Decimal(str(item['precio'])), int(item['cantidad']))
                      for numero, cuenta in cuentas.items() for item in cuenta.get('items', [])
                      if item.get('qr_mesa') is True)

    if filas(actuales) != filas(nuevas):
        raise ConflictoWeb('Los pedidos QR se gestionan desde Pedidos y se cobran desde la mesa.')


def cerrar_desde_escritorio(cuenta, mesa, medio, mozo):
    """Conserva el pedido original en cocina y deja una única venta de caja."""
    filas = [item for item in cuenta['items'] if item.get('qr_mesa') is True]
    if not filas:
        return
    pedidos = {item['pedido_id'] for item in filas}
    if len({item['detalle_id'] for item in filas}) != len(filas):
        raise ValueError('Renglones repetidos.')
    vinculados = PedidoMesaQR.objects.select_for_update().filter(cuenta=cuenta['pos_id'], pedido_id__in=pedidos)
    if set(vinculados.values_list('pedido_id', flat=True)) != pedidos:
        raise ValueError('El pedido QR pertenece a otra cuenta.')
    for pedido in Pedido.objects.select_for_update().filter(pk__in=pedidos):
        if pedido.numero_mesa != mesa or pedido.estado not in ('preparacion', 'listo') or pedido.tipo_pago != 'efectivo':
            raise ValueError('El pedido QR ya cambió de estado.')
        detalles = {d.pk: (d.producto_id, d.cantidad, d.precio_unitario) for d in pedido.items.all()}
        solicitados = {i['detalle_id']: (i['producto_id'], i['cantidad'], Decimal(str(i['precio'])))
                       for i in filas if i['pedido_id'] == pedido.pk}
        if solicitados != detalles:
            raise ValueError('El pedido QR cambió. Actualizá la mesa.')
        pedido.estado = 'entregado'
        pedido.tipo_pago = medio
        pedido.mozo = mozo
        pedido.archivado_ventas = True
        pedido.save(update_fields=['estado', 'tipo_pago', 'mozo', 'archivado_ventas'])
