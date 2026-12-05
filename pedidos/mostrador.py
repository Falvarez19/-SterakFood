from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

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
    pedidos = (Pedido.objects.filter(punto_venta=puesto, archivado_ventas=False)
               .select_related('para_llevar').prefetch_related('items__producto')
               .order_by('-numero_mostrador', '-pk')[:80])
    plantilla = ('pedidos/caja_foodtruck_pedidos.html' if request.GET.get('pedidos') == '1'
                 else 'pedidos/caja_foodtruck.html')
    return render(request, plantilla, {'puesto': puesto, 'pedidos': pedidos, 'puesto_foodtruck': True})
