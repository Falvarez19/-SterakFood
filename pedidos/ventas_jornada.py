"""Consulta compartida del conjunto de ventas registradas del día."""
from django.db.models import Q
from django.utils import timezone

from .models import Pedido


def ventas_registradas(dia=None):
    dia = dia or timezone.localdate()
    return (Pedido.objects.filter(fecha_creacion__date=dia, archivado_ventas=False)
            .filter(Q(estado__in=('listo', 'entregado')) |
                    Q(tipo_entrega='para_llevar', checkout_online__isnull=True, tipo_pago__in=('efectivo', 'debito', 'mercadopago')))
            .exclude(estado='cancelado', tipo_entrega='para_llevar')
            .exclude(tipo_pago__in=('ticket_salon_temporal', 'pendiente_para_llevar')))
