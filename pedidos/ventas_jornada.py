"""Consulta compartida del conjunto de ventas registradas del día."""
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from desktop6c.models import WebInstallation
from desktop6e.models import Desktop6eInbox
from .models import CorteHistorialVentas, FacturaFiscal, OperacionCobroSalon, Pedido, PedidoParaLlevar, PuntoVenta
from .mostrador import FOODTRUCK
from .ventas_foodtruck import MEDIOS, directas_desktop, operaciones_foodtruck


ETIQUETAS_PAGO = {**MEDIOS, 'cuenta_corriente': 'A cuenta', 'modo': 'MODO', 'transferencia': 'Transferencia'}


def ventas_salon_desktop(dia, corte):
    instalacion = WebInstallation.objects.filter(pk=1).values_list('instance_id', flat=True).first()
    if not instalacion:
        return []
    inicio = timezone.make_aware(datetime.combine(dia, time.min))
    fin = inicio + timedelta(days=1)
    consulta = Q(payload__fecha__startswith=dia.isoformat()) | Q(payload__fecha__startswith=fin.date().isoformat())
    if dia > datetime.min.date():
        consulta |= Q(payload__fecha__startswith=(dia - timedelta(days=1)).isoformat())
    candidatas = Desktop6eInbox.objects.filter(consulta, installation_id=instalacion, tipo='venta.salon')
    candidatas = list(candidatas.values_list('device_id', 'origen', 'payload'))
    operaciones = {p['operacion_id'] for _, _, p in candidatas if isinstance(p.get('operacion_id'), str) and p['operacion_id']}
    contabilizadas = set(OperacionCobroSalon.objects.filter(operacion_id__in=operaciones, respuesta__status='ok')
                         .values_list('operacion_id', flat=True))
    ventas = []
    for _, origen, datos in candidatas:
        operacion = datos.get('operacion_id')
        if not isinstance(operacion, str) or not operacion or operacion in contabilizadas:
            continue  # Historial anterior sin identificador común requiere conciliación.
        medio = datos.get('medio')
        try:
            fecha = parse_datetime(datos['fecha'])
            total = Decimal(datos['total'])
        except (KeyError, TypeError, ValueError, InvalidOperation):
            continue
        if (medio not in ETIQUETAS_PAGO or not fecha or timezone.is_naive(fecha) or not inicio <= fecha < fin
                or (corte and fecha <= corte) or not total.is_finite() or total <= 0):
            continue
        contabilizadas.add(operacion)
        ventas.append({'fecha': fecha, 'total': total, 'tipo_pago': medio, 'canal': 'Desktop',
                       'numero': datos.get('mesa') or origen})
    return ventas


def ventas_registradas(dia=None, *, incluir_archivadas=False):
    dia = dia or timezone.localdate()
    ventas = (Pedido.objects.filter(fecha_creacion__date=dia)
              .filter(Q(estado__in=('listo', 'entregado')) |
                      Q(tipo_entrega='para_llevar', checkout_online__isnull=True,
                        tipo_pago__in=('efectivo', 'debito', 'mercadopago')))
              .exclude(estado='listo', mesa_qr__isnull=False)
              .exclude(estado='cancelado', tipo_entrega='para_llevar')
              .exclude(tipo_pago__in=('ticket_salon_temporal', 'pendiente_para_llevar')))
    return ventas if incluir_archivadas else ventas.filter(archivado_ventas=False)


def resumen_cajas(dia=None, *, puestos=None, incluir_recientes=False, incluir_archivadas=False):
    dia = dia or timezone.localdate()
    puestos = sorted(puestos if puestos is not None else PuntoVenta.objects.order_by('pk'),
                     key=lambda puesto: puesto.slug != 'menu')
    nombres = {'menu': 'Caja principal', **{puesto.slug: puesto.nombre_caja for puesto in puestos}}
    cajas = {
        slug: {'slug': slug, 'nombre': nombre, 'total': Decimal(0), 'recaudado': Decimal(0),
               'efectivo': Decimal(0), 'cantidad': 0, 'por_medio': defaultdict(Decimal)}
        for slug, nombre in nombres.items()
    }
    for puesto in puestos:
        cajas[puesto.slug]['puesto'] = puesto

    ventas = ventas_registradas(dia, incluir_archivadas=incluir_archivadas).exclude(punto_venta__slug=FOODTRUCK)
    grupos = list(ventas.values('punto_venta__slug', 'tipo_pago')
                  .annotate(total=Sum('total'), cantidad=Count('pk')).order_by())
    sincronizadas = {}
    if FOODTRUCK in cajas:
        sincronizadas[FOODTRUCK] = operaciones_foodtruck(
            Pedido.objects.filter(punto_venta__slug=FOODTRUCK), dia, solo_vigentes=not incluir_archivadas)
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        cortes = (CorteHistorialVentas.objects.filter(confirmado=True, operacion_id__isnull=False)
                  .exclude(origen='r192_desktop'))
        directas_web = PedidoParaLlevar.objects.filter(fecha_cobro__date=dia)
        for slug in cajas.keys() - {FOODTRUCK}:
            alcance = Q(pedido__punto_venta__slug=slug)
            if slug == 'menu':
                alcance |= Q(pedido__punto_venta__isnull=True)
            solicitudes = {str(s) for s in directas_web.filter(alcance).values_list('solicitud_id', flat=True)}
            corte = None
            if not incluir_archivadas:
                corte = cortes.filter(mostrador__in=('', slug)).values_list('fecha', flat=True).first()
            sincronizadas[slug] = list(directas_desktop(dia, solicitudes, corte, mostrador=slug))
            if slug == 'menu':
                sincronizadas[slug].extend(ventas_salon_desktop(dia, corte))
    for slug, operaciones in sincronizadas.items():
        por_medio = defaultdict(lambda: {'total': Decimal(0), 'cantidad': 0})
        for venta in operaciones:
            medio = por_medio[venta['tipo_pago']]
            medio['total'] += venta['total']
            medio['cantidad'] += 1
        grupos.extend({'punto_venta__slug': slug, 'tipo_pago': clave, **importes}
                      for clave, importes in por_medio.items())

    medios = defaultdict(lambda: {'total': Decimal(0), 'cantidad': 0})
    for grupo in grupos:
        caja = cajas[grupo['punto_venta__slug'] or 'menu']
        medio = medios[grupo['tipo_pago']]
        for acumulado in (caja, medio):
            acumulado['total'] += grupo['total']
            acumulado['cantidad'] += grupo['cantidad']
        if grupo['tipo_pago'] != 'cuenta_corriente':
            caja['recaudado'] += grupo['total']
        if grupo['tipo_pago'] == 'efectivo':
            caja['efectivo'] += grupo['total']
        caja['por_medio'][grupo['tipo_pago']] += grupo['total']

    medios = sorted(
        ({'tipo_pago': clave, 'nombre': ETIQUETAS_PAGO.get(clave, clave.replace('_', ' ').capitalize() or 'Sin medio'),
          **importes} for clave, importes in medios.items()),
        key=lambda medio: (-medio['total'], medio['tipo_pago']),
    )
    recientes = []
    if incluir_recientes:
        recientes = [
            {'numero': pedido.numero_mostrador or pedido.pk, 'fecha': pedido.fecha_creacion, 'total': pedido.total,
             'caja': nombres[pedido.punto_venta.slug if pedido.punto_venta else 'menu']}
            for pedido in ventas.select_related('punto_venta').order_by('-fecha_creacion', '-pk')[:15]
        ]
        recientes.extend({**venta, 'caja': nombres[slug]}
                         for slug, operaciones in sincronizadas.items() for venta in operaciones)
        recientes = sorted(recientes, key=lambda venta: venta['fecha'], reverse=True)[:15]

    return {
        'cajas': cajas, 'medios': medios, 'ventas_recientes': recientes,
        'total': sum((caja['total'] for caja in cajas.values()), Decimal(0)),
        'recaudado': sum((caja['recaudado'] for caja in cajas.values()), Decimal(0)),
        'cantidad_ventas': sum(caja['cantidad'] for caja in cajas.values()),
    }


def comprobantes_autorizados(dia=None, *, origen=None):
    """Totales de comprobantes reales de producción, por fecha de emisión y origen."""
    from .fiscal_integral_5j import TIPOS

    facturas = FacturaFiscal.objects.filter(
        entorno='produccion',
        estado='autorizada',
        tipo_comprobante__in=TIPOS,
        numero__gt=0,
        cae__regex=r'^[0-9]{14}$',
    )
    if dia is not None:
        facturas = facturas.filter(fecha_comprobante=dia.strftime('%Y%m%d'))
    if origen is not None:
        facturas = facturas.filter(origen=origen)
    return facturas.aggregate(total=Sum('total', default=Decimal(0)), cantidad=Count('pk'))


def control_ventas_y_facturas(dia=None, *, total_ventas=None):
    """Compara el registro completo del día con los comprobantes emitidos en esa fecha."""
    dia = dia or timezone.localdate()
    facturas = comprobantes_autorizados(dia)
    return {
        'total_ventas': resumen_cajas(dia, incluir_archivadas=True)['total'] if total_ventas is None else total_ventas,
        'facturado_arca': facturas['total'],
        'cantidad_facturas_arca': facturas['cantidad'],
    }
