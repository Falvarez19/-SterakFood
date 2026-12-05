"""R17.5B: plan congelado de impresión, solo para nuevos pedidos POS local."""
import base64
import binascii
import textwrap
from django.db import transaction
from django.conf import settings
from pedidos.models import Categoria
from .models import AjustesDesktop6D, ImpresionLocal6D, ImpresoraAdicional
from . import printing

OPCIONES = ('variante_elegida','guarnicion_elegida','punto_coccion_elegido',
            'relleno_elegido','salsa_elegida','adicional_elegido','hielo_elegido')


def destinos():
    result = {'cocina': ('Cocina',32), 'barra': ('Barra',32)}
    for imp in ImpresoraAdicional.objects.all():
        result['extra:'+str(imp.pk)] = (imp.nombre,32 if imp.ancho == 58 else 40)
    return result


def opciones_ui(ajuste):
    opciones = destinos()
    rutas = ajuste.rutas_categorias or {}
    cats = [{'id':cat.pk,'nombre':cat.nombre,'destino':rutas.get(str(cat.pk),'cocina')}
            for cat in Categoria.objects.exclude(nombre='Salon').order_by('nombre','pk')]
    return cats, [{'id':k,'nombre':v[0]} for k,v in opciones.items()]


@transaction.atomic
def guardar_ruteo(post):
    if not getattr(settings,'STERAK_DESKTOP_MODE',False):
        raise ValueError('Solo Desktop.')
    ajuste,_ = AjustesDesktop6D.objects.get_or_create(pk=1)
    opciones = destinos()
    nuevas = {}
    for cat in Categoria.objects.exclude(nombre='Salon'):
        destino = post.get('cat_'+str(cat.pk),'cocina')
        if destino not in opciones:
            raise ValueError('Una impresora ya no existe. Volvé a cargar la pantalla.')
        if destino != 'cocina':
            nuevas[str(cat.pk)] = destino
    ajuste.rutas_categorias = nuevas
    ajuste.ruteo_activo = post.get('ruteo_activo') == 'on'
    ajuste.save(update_fields=['rutas_categorias','ruteo_activo','actualizado'])


def _ticket(pedido, detalles, nombre, ancho):
    def wrap(s):
        return textwrap.wrap(printing._texto(s),width=ancho) or ['']
    fecha,hora = printing._fecha_hora_ticket()
    # R25G3_ENTREGAS: no address on kitchen ticket.
    modalidad = getattr(getattr(pedido,'entrega_r25',None),'modalidad','')
    lines = ['COMANDA PARA LLEVAR', 'PEDIDO #'+str(pedido.pk)]
    if modalidad:
        lines.append('ENVIO A DOMICILIO' if modalidad=='domicilio' else 'RETIRA EN LOCAL')
    lines += wrap('DESTINO: '+nombre.upper())
    lines += wrap('FECHA: '+fecha+' HORA: '+hora)
    if pedido.nombre_cliente:
        lines += wrap('CLIENTE: '+pedido.nombre_cliente)
    lines.append('-'*ancho)
    for d in detalles:
        prod = d.producto.nombre if d.producto else 'Producto eliminado'
        lines += wrap(str(d.cantidad)+'x '+prod.upper())
        for campo in OPCIONES:
            valor = getattr(d,campo,'')
            if valor:
                lines += wrap(' > '+printing._sin_importes(valor))
        if d.aviso_celiaco:
            lines.append('*** CELIACO: REVISAR ***')
    notas = getattr(getattr(pedido,'para_llevar',None),'observaciones','')
    if notas:
        # Observaciones generales y alertas de cada producto no se pierden.
        lines += wrap('OBS: '+notas[:350]) if len(notas)<=200 else textwrap.wrap('OBS: '+notas.replace('\r',' ').replace('\n',' ')[:350],width=ancho)
    lines.append('-'*ancho)
    return printing._raw(lines)


@transaction.atomic
def crear_trabajos(pedido):
    """Llamado dentro de la transacción de creación. No toca pedidos anteriores."""
    if not getattr(settings,'STERAK_DESKTOP_MODE',False) or pedido.tipo_entrega != 'para_llevar':
        return 0
    ajuste = AjustesDesktop6D.objects.filter(pk=1).first()
    if not ajuste or not ajuste.ruteo_activo:
        return 0
    if ImpresionLocal6D.objects.filter(tipo='pedido',referencia_id=pedido.pk).exists():
        return 0
    opciones = destinos()
    rutas = ajuste.rutas_categorias or {}
    grupos = {}
    for d in pedido.items.select_related('producto__categoria').order_by('pk'):
        cat = str(d.producto.categoria_id) if d.producto else ''
        destino = rutas.get(cat,'cocina')
        if destino not in opciones:
            # Una ruta inconsistente no debe perder platos: cocina es el destino base.
            destino = 'cocina'
        grupos.setdefault(destino,[]).append(d)
    trabajos=[]
    for destino, detalles in grupos.items():
        nombre,ancho=opciones[destino]
        datos=_ticket(pedido,detalles,nombre,ancho)
        trabajos.append(ImpresionLocal6D(tipo='pedido',referencia_id=pedido.pk,destino=destino,
            nombre_destino=nombre,comanda_b64=base64.b64encode(datos).decode('ascii')))
    ImpresionLocal6D.objects.bulk_create(trabajos)
    return len(trabajos)


def bytes_congelados(reg):
    try:
        datos = base64.b64decode(reg.comanda_b64,validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError('Contenido de comanda inválido; revisar antes de imprimir.') from exc
    if not datos.startswith(b'\x1b@') or not datos.endswith(b'\x1dV\x00'):
        raise ValueError('Contenido de comanda inválido.')
    return datos


def enviar_adicional(destino, datos):
    from .views import _ip_local
    if not destino.startswith('extra:') or not destino[6:].isdigit():
        raise printing.PrinterNotReady('Destino adicional inválido.')
    imp = ImpresoraAdicional.objects.filter(pk=int(destino[6:])).first()
    if not imp:
        raise printing.PrinterNotReady('Impresora adicional no encontrada. Revisar configuración.')
    if imp.modo == 'windows' and imp.cola_windows:
        printing._send_windows(imp.cola_windows,datos)
    elif imp.modo == 'tcp' and imp.ip:
        try:
            ip = _ip_local(imp.ip)
        except ValueError as exc:
            raise printing.PrinterNotReady('IP de impresora inválida.') from exc
        printing._send_network(ip,datos)
    else:
        raise printing.PrinterNotReady('Configurá la conexión de '+imp.nombre)
