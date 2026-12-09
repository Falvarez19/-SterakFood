"""Consultas centrales de gestión. Las copias de terminales son de solo lectura."""
from decimal import Decimal

from django.db.models import Count, Sum

from pedidos.comprobantes_digitales import ErrorComprobante, importe
from pedidos.contingencia import contexto_contingencia, copias_mesas
from pedidos.models import Configuracion, CorteHistorialVentas, CuentaCorriente, DistribucionSalon, Pedido
from pedidos.salon_layout import mesas_visibles
from pedidos.ventas_jornada import control_ventas_y_facturas, resumen_cajas


def cuentas_activas():
    return CuentaCorriente.objects.filter(activa=True).annotate(saldo=Sum('movimientos__monto', default=0))


def consumos_centrales(copias=None):
    copias = copias_mesas() if copias is None else copias
    mesas = []
    for origen, fuente, snapshot, fecha in copias:
        for numero, datos in snapshot.items():
            if not isinstance(datos, dict) or not datos.get('items'):
                continue
            lineas = []
            for item in datos['items']:
                try:
                    cantidad = int(item['cantidad'])
                    precio = importe(item['precio'])
                    if cantidad < 1:
                        continue
                except (ErrorComprobante, KeyError, TypeError, ValueError):
                    continue
                lineas.append({'nombre': item.get('nombre', 'Producto'), 'cantidad': cantidad,
                               'precio': precio, 'subtotal': cantidad * precio})
            mesas.append({'numero': numero, 'origen': origen, 'fuente': fuente, 'fecha': fecha,
                          'mozo': datos.get('mozo_nombre', ''), 'lineas': lineas,
                          'total': sum((linea['subtotal'] for linea in lineas), Decimal('0.00'))})
    return sorted(mesas, key=lambda m: (m['origen'] != 'salon', int(m['numero']) if m['numero'].isdecimal() else 0))


def caja_jornada(dia=None, *, con_control=False):
    resumen = resumen_cajas(dia, incluir_recientes=True)
    maximo = max((m['total'] for m in resumen['medios']), default=Decimal(0))
    for medio in resumen['medios']:
        medio['porcentaje'] = round(100 * medio['total'] / maximo) if maximo > 0 else 0
    corte = (CorteHistorialVentas.objects.filter(confirmado=True, operacion_id__isnull=False, mostrador='')
             .exclude(origen='r192_desktop').first())
    if con_control:
        resumen['control_ventas'] = control_ventas_y_facturas(dia)
    return {**resumen, 'corte': corte}


def inicio_gestion():
    copias = copias_mesas()
    mesas = consumos_centrales(copias)
    centrales = {m['numero'] for m in mesas if m['origen'] == 'salon'}
    capacidad = Configuracion.objects.filter(pk=1).values_list('numero_mesas_visibles', flat=True).first()
    libres = None
    if capacidad is not None and any(c[0] == 'salon' for c in copias):
        plano = DistribucionSalon.objects.filter(pk=1).values_list('mesas', flat=True).first()
        libres = sum(str(i) not in centrales for i in mesas_visibles(plano, capacidad))
    deudas = cuentas_activas().filter(saldo__lt=0).aggregate(cantidad=Count('pk'), total=-Sum('saldo', default=0))
    pendientes = Pedido.objects.filter(estado__in=('pendiente_confirmacion', 'pendiente', 'preparacion')).exclude(
        tipo_pago='ticket_salon_temporal').count()
    estado = contexto_contingencia(copias=copias, incluir_listados=False)
    return {**caja_jornada(), **estado, 'abiertas': len(centrales), 'libres': libres,
            'mesas_conocidas': any(c[0] == 'salon' for c in copias),
            'deudas': deudas, 'pendientes': pendientes,
            'consumos': sum((m['total'] for m in mesas if m['origen'] == 'salon'), Decimal(0))}
