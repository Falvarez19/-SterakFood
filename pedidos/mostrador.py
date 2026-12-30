from django.conf import settings
from django.db import connection
from django.db.models import Count, F, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .models import Pedido, PuntoVenta


FOODTRUCK = 'foodtruck'


def ruta_mostrador(slug):
    if slug == FOODTRUCK:
        return reverse('pedidos:caja_foodtruck')
    return reverse('pedidos:caja_mostrador', args=[slug])


@never_cache
@require_GET
def caja_mostrador(request, slug):
    if slug == FOODTRUCK:
        return redirect('pedidos:caja_foodtruck')
    if slug == 'menu':
        from sterak_modules.authorization import operational_access
        access = operational_access(request)
        if access['sterak_salon'] and not access['sterak_plan_controlled']:
            return redirect('pedidos:salon')
    return _caja(request, slug)


def tomar_numero(puesto):
    """Se llama dentro de la transacción que crea el pedido."""
    if puesto is None:
        return None, 0
    mostrador = PuntoVenta.objects.filter(pk=puesto.pk)
    mostrador.update(ultimo_numero_pedido=F('ultimo_numero_pedido') + 1)
    return mostrador.values_list('ultimo_numero_pedido', 'serie_pedidos').get()


def _estado_desktop(puesto, copia):
    from desktop6c.models import DesktopLink
    from desktop6e.models import Desktop6eOutbox
    from .models import Producto

    link = DesktopLink.objects.first()
    catalogo = Producto.objects.filter(puntos_venta=puesto, disponible=True).exclude(categoria__nombre='Salon')
    pendientes = Desktop6eOutbox.objects.filter(
        tipo='cobro.para_llevar', payload__mostrador=puesto.slug if puesto else FOODTRUCK)
    por_enviar = pendientes.filter(status='pendiente')
    en_revision = pendientes.filter(status='revision')
    al_dia = bool(puesto and link and link.last_sync_at and (timezone.now() - link.last_sync_at).total_seconds() < 180)
    return {
        'vinculada': bool(link), 'catalogo_ok': al_dia, 'catalogo_fecha': link.last_sync_at if link else None,
        'productos': catalogo.count() if puesto else 0, 'pendientes': por_enviar.count(),
        'envio_demorado': por_enviar.exclude(error='').exists(), 'enlace_ok': copia['conectado'],
        'ventas_revision': en_revision.count(), 'revision_reciente': en_revision.first(),
        'ultimo_envio': pendientes.filter(status='confirmado').order_by('-acknowledged_at').first(),
        'enlace_rechazado': copia.get('rechazado', False),
    }


@never_cache
@require_GET
def caja_foodtruck(request):
    if not getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False):
        url_web = getattr(settings, 'DESKTOP_FOODTRUCK_WEB_URL', '')
        if url_web and request.session.get('dashboard_auth'):
            return redirect(url_web)
    return _caja(request, FOODTRUCK)


def _caja(request, slug):
    offline = getattr(settings, 'STERAK_DESKTOP_MODE', False)
    ruta = ruta_mostrador(slug)
    if not request.session.get('dashboard_auth'):
        if offline:
            return redirect(reverse('pedidos:login_dashboard', query={'next': ruta}))
        return redirect('pedidos:login_dashboard')
    from entregas_r25.mp_credenciales import credenciales_por_api

    dedicado = getattr(settings, 'DESKTOP_MOSTRADOR_SLUG', '') or FOODTRUCK
    puesto = (PuntoVenta.objects.filter(slug=slug).first() if offline and slug == dedicado
              else get_object_or_404(PuntoVenta, slug=slug))
    pedidos = (Pedido.objects.filter(punto_venta=puesto).filter(Q(archivado_ventas=False) | Q(estado='listo'))
               if puesto else Pedido.objects.none())
    en_curso = Q(estado__in=['pendiente_confirmacion', 'pendiente', 'preparacion'])
    listos = Q(estado='listo')
    resumen = pedidos.aggregate(
        en_curso=Count('pk', filter=en_curso),
        listos=Count('pk', filter=listos),
        online=Count('pk', filter=(en_curso | listos) & Q(para_llevar__isnull=True)),
        ultimo_local=Max('pk', filter=en_curso | listos),
    )
    canal = request.GET.get('canal', 'todos')
    contexto_ventas = {}
    if canal == 'ventas':
        from .ventas_foodtruck import ventas_foodtruck

        # Permitir consultar fechas anteriores después de cerrar la caja.
        contexto_ventas = ventas_foodtruck(Pedido.objects.filter(punto_venta=puesto) if puesto
                                          else Pedido.objects.none(), request.GET.get('fecha'), offline, mostrador=slug)
    if canal in ('online', 'directa'):
        pedidos = pedidos.filter(para_llevar__isnull=(canal == 'online'))
    elif canal != 'ventas':
        canal = 'todos'
    pedidos_web = []
    ultimo_web = 0
    web_conectada = False
    if offline:
        from .foodtruck_web import leer_pedidos_web

        copia = leer_pedidos_web(slug)
        web_conectada = copia['conectado']
        remotos = copia['pedidos']
        resumen['en_curso'] += sum(p['estado'] in ('pendiente_confirmacion', 'pendiente', 'preparacion') for p in remotos)
        resumen['listos'] += sum(p['estado'] == 'listo' for p in remotos)
        activos_web = [p for p in remotos if p['estado'] in ('pendiente_confirmacion', 'pendiente', 'preparacion', 'listo')]
        resumen['online'] = len(activos_web)
        ultimo_web = max((p['id'] for p in activos_web), default=0)
        if canal != 'directa':
            pedidos_web = remotos
        if canal == 'online':
            pedidos = pedidos.none()
    estado = _estado_desktop(puesto, copia) if offline else {'enlace_ok': connection.vendor == 'postgresql'}
    if canal == 'ventas':
        pedidos = pedidos.none()
    pedidos = (pedidos.select_related('para_llevar', 'punto_venta').prefetch_related('items__producto')
               .order_by('-fecha_creacion', '-pk')[:80])
    plantilla = ('pedidos/caja_foodtruck_pedidos.html' if request.GET.get('pedidos') == '1'
                 else 'pedidos/caja_foodtruck.html')
    return render(request, plantilla, {
        'puesto': puesto, 'pedidos': pedidos, 'puesto_foodtruck': slug == FOODTRUCK,
        'mostrador_directo': puesto, 'slug_caja': slug, 'ruta_caja': ruta,
        'nombre_caja': puesto.nombre_caja if puesto else 'Caja de mostrador',
        'canal': canal, 'resumen': resumen, 'foodtruck_offline': offline,
        'verificacion_mp': bool(credenciales_por_api()),
        'pedidos_web': pedidos_web, 'web_conectada': web_conectada, 'conexion_foodtruck': estado,
        'ultimo_web': ultimo_web,
        **contexto_ventas,
    })


@never_cache
@require_GET
def ticket_foodtruck(request, pedido_id):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    pedidos = (Pedido.objects.filter(punto_venta__slug=FOODTRUCK)
               .exclude(estado__in=Pedido.ESTADOS_SIN_COCINA)
               .exclude(estado='pendiente', tipo_pago='mercadopago')
               .prefetch_related('items__producto'))
    pedido = get_object_or_404(pedidos, pk=pedido_id)
    return render(request, 'pedidos/ticket_foodtruck.html', {'pedido': pedido})
