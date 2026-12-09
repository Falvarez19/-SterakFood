"""Ventas ya cobradas que se pueden elegir para la emisión manual."""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from desktop6c.models import WebInstallation
from desktop6e.models import Desktop6eInbox

from .arca_wsfe import ArcaError
from .models import FacturaFiscal, OperacionCobroSalon, Pedido, PedidoParaLlevar


MEDIOS = {'efectivo': 'Efectivo', 'debito': 'Débito', 'mercadopago': 'QR / Mercado Pago'}
ELECTRONICOS = ('debito', 'mercadopago')
TIPOS_EVENTO = ('venta.salon', 'cobro.para_llevar')


def pedidos_cobrados():
    """La marca del cobro depende del origen. Una carta QR sola no es un pago."""
    salon = Q(tipo_entrega='mesa', estado='entregado') | Q(
        tipo_entrega='mesa', estado='listo', nombre_cliente__startswith='POS SALON')
    para_llevar = Q(tipo_entrega='para_llevar', para_llevar__fecha_cobro__isnull=False)
    pago_web = (Q(tipo_entrega__in=('mesa', 'mostrador', 'para_llevar'), tipo_pago='mercadopago',
                  estado__in=('preparacion', 'listo', 'entregado'), mercado_pago_id__isnull=False)
                & ~Q(mercado_pago_id=''))
    return (Pedido.objects.filter(salon | para_llevar | pago_web, tipo_pago__in=MEDIOS, total__gt=0)
            .exclude(estado__in=('cancelado', 'rechazado', 'pago_rechazado'))
            .select_related('para_llevar'))


def eventos_cobrados():
    instalacion = WebInstallation.objects.filter(pk=1).values('instance_id')
    return Desktop6eInbox.objects.filter(
        installation_id__in=instalacion, tipo__in=TIPOS_EVENTO, payload__medio__in=MEDIOS)


def _importe(valor):
    try:
        numero = Decimal(valor)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ArcaError('El importe registrado no es válido.') from exc
    if not numero.is_finite() or not 0 <= numero < Decimal('10000000000') or numero.as_tuple().exponent < -2:
        raise ArcaError('El importe registrado no es válido.')
    return numero


def _uuid(valor):
    try:
        return UUID(str(valor))
    except (TypeError, ValueError, AttributeError):
        return None


@dataclass(frozen=True)
class Venta:
    clave: str
    identidad: str
    fecha: datetime
    origen: str
    etiqueta: str
    medio: str
    total: Decimal
    pedido: Pedido | None = None
    evento: Desktop6eInbox | None = None

    def factura(self):
        filtro = Q(identidad_venta=self.identidad)
        if self.pedido:
            filtro |= Q(origen_pedido=self.pedido)
        facturas = FacturaFiscal.objects.filter(filtro)
        return facturas.filter(estado='autorizada').first() or facturas.first()

    def filas(self):
        if self.pedido:
            return [
                _renglon(i.producto.nombre if i.producto else 'Producto eliminado', i.cantidad, i.precio_unitario)
                for i in self.pedido.items.select_related('producto').order_by('pk')
            ]
        datos = self.evento.payload
        if self.origen == 'para_llevar':
            original = Desktop6eInbox.objects.filter(
                installation_id=self.evento.installation_id, device_id=self.evento.device_id,
                origen=self.evento.origen, tipo='pedido.para_llevar',
                payload__solicitud_id=datos.get('solicitud_id')).first()
            datos = original.payload if original else {}
        filas = datos.get('items')
        if not isinstance(filas, list) or not 1 <= len(filas) <= 300:
            raise ArcaError('Todavía faltan los productos sincronizados de esta venta.')
        return [_renglon(fila['nombre'], fila['cantidad'], fila['unitario']) for fila in filas]

    def detalle(self):
        filas = self.filas()
        if not filas or sum((Decimal(fila['subtotal']) for fila in filas), Decimal('0.00')) != self.total:
            raise ArcaError('El detalle registrado no coincide con el total cobrado.')
        return filas


def _renglon(nombre, cantidad, unitario):
    if not isinstance(nombre, str) or type(cantidad) is not int or not 0 < cantidad <= 1000:
        raise ArcaError('Un renglón del cobro no es válido.')
    unitario = _importe(unitario)
    return {'nombre': nombre[:200], 'cantidad': cantidad, 'precio': str(unitario),
            'subtotal': str(unitario * cantidad)}


def venta_pedido(pedido, operacion=None):
    para_llevar = pedido.tipo_entrega != 'mesa'
    registro = getattr(pedido, 'para_llevar', None)
    if registro:
        identidad = f'para_llevar:{registro.solicitud_id}'
    elif operacion:
        identidad = f'salon:{operacion}'
    else:
        identidad = f'pedido:{pedido.pk}'
    fecha = registro.fecha_cobro if registro and registro.fecha_cobro else pedido.fecha_creacion
    return Venta(f'p-{pedido.pk}', identidad, fecha, 'para_llevar' if para_llevar else 'salon',
                 f'Pedido #{pedido.pk}' if para_llevar else f'Mesa {pedido.numero_mesa or "-"}',
                 pedido.tipo_pago, pedido.total, pedido=pedido)


def venta_evento(evento):
    datos = evento.payload
    para_llevar = evento.tipo == 'cobro.para_llevar'
    solicitud = _uuid(datos.get('solicitud_id'))
    operacion = _uuid(datos.get('operacion_id'))
    if para_llevar and solicitud:
        identidad = f'para_llevar:{solicitud}'
    elif not para_llevar and operacion:
        identidad = f'salon:{operacion}'
    else:
        identidad = f'evento:{evento.event_id}'
    cruda = datos.get('fecha_cobro' if para_llevar else 'fecha')
    fecha = parse_datetime(cruda) if isinstance(cruda, str) and cruda else None
    if not fecha or timezone.is_naive(fecha):
        fecha = evento.received_at
    etiqueta = f"Pedido #{datos.get('pedido_local_id', '-')}" if para_llevar else f"Mesa {datos.get('mesa', '-')}"
    return Venta(f'e-{evento.event_id}', identidad, fecha, 'para_llevar' if para_llevar else 'salon',
                 etiqueta, datos['medio'], _importe(datos['total']), evento=evento)


def buscar(clave):
    tipo, _, valor = clave.partition('-')
    if tipo == 'p' and valor.isascii() and valor.isdecimal() and 0 < len(valor) <= 18:
        pedido = pedidos_cobrados().filter(pk=int(valor)).first()
        if pedido:
            operacion = OperacionCobroSalon.objects.filter(respuesta__pedido_id=pedido.pk).values_list(
                'operacion_id', flat=True).first()
            return venta_pedido(pedido, _uuid(operacion))
    elif tipo == 'r' and (uid := _uuid(valor)):
        pedido = pedidos_cobrados().filter(para_llevar__solicitud_id=uid).first()
        if pedido:
            return venta_pedido(pedido)
        evento = eventos_cobrados().filter(tipo='cobro.para_llevar', payload__solicitud_id=str(uid)).first()
        if evento:
            return venta_evento(evento)
    elif tipo == 'e' and (uid := _uuid(valor)):
        evento = eventos_cobrados().filter(pk=uid).first()
        if evento:
            venta = venta_evento(evento)
            prefijo, _, identificador = venta.identidad.partition(':')
            if prefijo == 'para_llevar':
                pedido = pedidos_cobrados().filter(para_llevar__solicitud_id=identificador).first()
                if pedido:
                    return venta_pedido(pedido)
            if prefijo == 'salon':
                op = OperacionCobroSalon.objects.filter(operacion_id=identificador).first()
                pedido = pedidos_cobrados().filter(pk=op.respuesta.get('pedido_id')).first() if op else None
                if pedido:
                    return venta_pedido(pedido, identificador)
            return venta
    raise ArcaError('La venta no figura como cobrada en el historial.')


def recientes(solo_pendientes, pagina, tamano=25):
    pedidos, eventos = pedidos_cobrados(), eventos_cobrados()
    if solo_pendientes:
        pedidos = pedidos.filter(tipo_pago__in=ELECTRONICOS)
        eventos = eventos.filter(payload__medio__in=ELECTRONICOS)
    pedidos = pedidos.annotate(hora=Coalesce('para_llevar__fecha_cobro', 'fecha_creacion')).order_by('-hora', '-pk')
    eventos = eventos.order_by('-received_at', '-event_id')
    inicio = (pagina - 1) * tamano
    limite = pagina * tamano + 1
    while True:
        centrales, locales = list(pedidos[:limite]), list(eventos[:limite])
        visibles = _combinar(centrales, locales, solo_pendientes)
        if len(visibles) > inicio + tamano or (len(centrales) < limite and len(locales) < limite):
            return visibles[inicio:inicio + tamano], len(visibles) > inicio + tamano
        limite *= 2


def _combinar(centrales, locales, solo_pendientes):
    ids = [p.pk for p in centrales]
    operaciones = {c.respuesta['pedido_id']: _uuid(c.operacion_id) for c in OperacionCobroSalon.objects.filter(
        respuesta__pedido_id__in=ids)}
    ventas = [venta_pedido(p, operaciones.get(p.pk)) for p in centrales]
    filas = {venta.identidad: venta for venta in ventas}
    for evento in locales:
        try:
            venta = venta_evento(evento)
        except (ArcaError, KeyError, TypeError, ValueError):
            continue
        if venta.total > 0:
            filas.setdefault(venta.identidad, venta)
    facturas = FacturaFiscal.objects.filter(Q(identidad_venta__in=filas) | Q(origen_pedido_id__in=ids)).order_by('creado')
    por_venta, por_pedido = {}, {}
    for f in facturas:
        for mapa, llave in ((por_venta, f.identidad_venta), (por_pedido, f.origen_pedido_id)):
            if llave is not None and (llave not in mapa or mapa[llave].estado != 'autorizada' or f.estado == 'autorizada'):
                mapa[llave] = f
    visibles = []
    for venta in sorted(filas.values(), key=lambda v: (v.fecha, v.clave), reverse=True):
        factura = por_venta.get(venta.identidad) or (por_pedido.get(venta.pedido.pk) if venta.pedido else None)
        if not solo_pendientes or not factura or factura.estado != 'autorizada':
            visibles.append((venta, factura))
    return visibles
