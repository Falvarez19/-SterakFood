from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .models import Pedido, PuntoVenta


FOODTRUCK = 'foodtruck'


def tomar_numero(puesto):
    """Se llama dentro de la transacción que crea el pedido."""
    if puesto is None or puesto.slug != FOODTRUCK:
        return None
    mostrador = PuntoVenta.objects.filter(pk=puesto.pk)
    mostrador.update(ultimo_numero_pedido=F('ultimo_numero_pedido') + 1)
    return mostrador.values_list('ultimo_numero_pedido', flat=True).get()


@never_cache
@require_GET
def caja_foodtruck(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    puesto = get_object_or_404(PuntoVenta, slug=FOODTRUCK)
    pedidos = Pedido.objects.filter(punto_venta=puesto, archivado_ventas=False)
    en_curso = Q(estado__in=['pendiente', 'preparacion'])
    resumen = pedidos.aggregate(
        en_curso=Count('pk', filter=en_curso),
        listos=Count('pk', filter=Q(estado='listo')),
        online=Count('pk', filter=(en_curso | Q(estado='listo')) & Q(para_llevar__isnull=True)),
    )
    canal = request.GET.get('canal', 'todos')
    if canal in ('online', 'directa'):
        pedidos = pedidos.filter(para_llevar__isnull=(canal == 'online'))
    else:
        canal = 'todos'
    pedidos = (pedidos.select_related('para_llevar').prefetch_related('items__producto')
               .order_by(F('numero_mostrador').desc(nulls_last=True), '-pk')[:80])
    plantilla = ('pedidos/caja_foodtruck_pedidos.html' if request.GET.get('pedidos') == '1'
                 else 'pedidos/caja_foodtruck.html')
    return render(request, plantilla, {
        'puesto': puesto, 'pedidos': pedidos, 'puesto_foodtruck': True,
        'canal': canal, 'resumen': resumen,
    })


@never_cache
@require_http_methods(['GET', 'POST'])
def ticket_foodtruck(request, pedido_id):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    pedidos = (Pedido.objects.filter(punto_venta__slug=FOODTRUCK)
               .exclude(estado='cancelado')
               .prefetch_related('items__producto'))
    pedido = get_object_or_404(pedidos, pk=pedido_id)
    if request.method == 'POST':
        pedidos.filter(pk=pedido.pk, impreso_caja=False).update(impreso_caja=True)
        return redirect('pedidos:caja_foodtruck')
    return render(request, 'pedidos/ticket_foodtruck.html', {'pedido': pedido})
