"""Configuración central que una caja vinculada puede usar sin Internet."""
import json
from collections import defaultdict

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Max, Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from catalogo_r25 import data as catalogo
from catalogo_r25.models import Binding
from entregas_r25.models import AjustesTicketEfectivo, PreferenciasPago
from pedidos.models import Categoria, CategoriaMostrador, Configuracion, CorteHistorialVentas, Mozo, Producto, PuntoVenta

from .api import _authenticate, _denied
from .locking import sync_lock
from .models import DesktopLink


CONFIGURACION = catalogo.CONFIG + ('descuento_efectivo_activo', 'descuento_efectivo_porcentaje')
LIMITE_MOZOS = 1000
LIMITE_CATEGORIAS = 5000
CAMPOS_CATEGORIAS = ('producto_id', 'puesto_id', 'categoria_id')


def _ajustes(modelo, campos):
    registro = modelo.objects.filter(pk=1).first() or modelo()
    return {campo: getattr(registro, campo) for campo in campos}


@never_cache
@require_GET
def operativa(request):
    from desktop6e.cobros_6f12f import RechazoCobro, _identidad_registrada

    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or connection.vendor != 'postgresql':
        return JsonResponse({'error': 'Disponible en el servidor central.'}, status=404)
    token = _authenticate(request)
    if not token:
        return _denied()
    try:
        instalacion, _ = _identidad_registrada(request, token)
    except RechazoCobro as exc:
        return JsonResponse({'error': str(exc)}, status=exc.status)
    personal = list(Mozo.objects.order_by('pk').values('id', 'nombre')[:LIMITE_MOZOS + 1])
    if len(personal) > LIMITE_MOZOS:
        return JsonResponse({'error': 'La lista supera el límite de personal.'}, status=413)
    datos = {
        'schema': 1,
        'installation_id': str(instalacion),
        'mozos': personal,
        'configuracion': _ajustes(Configuracion, CONFIGURACION),
        'pagos': _ajustes(PreferenciasPago, catalogo.FIELDS['pagos']),
        'ticket_efectivo': _ajustes(AjustesTicketEfectivo, catalogo.FIELDS['ticket_efectivo']),
    }
    if request.GET.get('cierres') == '1':
        datos['cierres'] = list(CorteHistorialVentas.objects.filter(confirmado=True, operacion_id__isnull=False)
                               .exclude(origen='r192_desktop').order_by().values('mostrador').annotate(hasta=Max('fecha')))
    protocolo_categorias = request.GET.get('categorias_mostrador')
    if protocolo_categorias in ('1', '2'):
        categorias = list(CategoriaMostrador.objects.order_by('pk').values(*CAMPOS_CATEGORIAS)[:LIMITE_CATEGORIAS + 1])
        if len(categorias) > LIMITE_CATEGORIAS:
            return JsonResponse({'error': 'La configuración de categorías supera el límite.'}, status=413)
        if protocolo_categorias == '1':
            primeras = {}
            for fila in categorias:
                primeras.setdefault((fila['producto_id'], fila['puesto_id']), fila)
            categorias = list(primeras.values())
        datos['categorias_mostrador'] = categorias
    return JsonResponse(datos)


def _validar(datos, instalacion):
    if not isinstance(datos, dict) or datos.get('schema') != 1 or datos.get('installation_id') != str(instalacion):
        raise ValueError('La configuración no corresponde al restaurante vinculado.')
    config = datos.get('configuracion')
    if not isinstance(config, dict) or set(config) != set(CONFIGURACION):
        raise ValueError('Configuración operativa incompleta.')
    catalogo.validate('config', {campo: config[campo] for campo in catalogo.CONFIG})
    if (type(config['descuento_efectivo_activo']) is not bool
            or type(config['descuento_efectivo_porcentaje']) is not int
            or not 0 <= config['descuento_efectivo_porcentaje'] <= 100):
        raise ValueError('Descuento inválido.')
    for seccion in ('pagos', 'ticket_efectivo'):
        catalogo.validate(seccion, datos.get(seccion))
    personal = datos.get('mozos')
    if not isinstance(personal, list) or len(personal) > LIMITE_MOZOS:
        raise ValueError('Personal inválido.')
    ids, nombres = set(), set()
    for fila in personal:
        if not isinstance(fila, dict) or set(fila) != {'id', 'nombre'}:
            raise ValueError('Registro de personal inválido.')
        ident, nombre = fila['id'], fila['nombre']
        if (type(ident) is not int or not 1 <= ident < 2**63 or ident in ids
                or not isinstance(nombre, str) or not 1 <= len(nombre.strip()) <= 100
                or nombre.strip() != nombre or nombre in nombres or '\x00' in nombre):
            raise ValueError('Identidad o nombre de personal inválido.')
        ids.add(ident)
        nombres.add(nombre)


def _copiar_mozos(personal):
    enlaces = {b.remote_id: b for b in Binding.objects.filter(kind='mozo', remote_id__isnull=False)}
    ids_remotos = {fila['id'] for fila in personal}
    conflictos = 0
    for b in enlaces.values():
        if b.remote_id in ids_remotos or b.pending is not None:
            continue
        mozo = Mozo.objects.filter(pk=b.local_id).first()
        if mozo and b.base_local != {'nombre': mozo.nombre}:
            continue
        if mozo:
            mozo.delete()
        b.delete()
    usados = set(Binding.objects.filter(kind='mozo').values_list('local_id', flat=True))
    for fila in personal:
        rid, nombre = fila['id'], fila['nombre']
        enlace = enlaces.get(rid)
        if enlace and enlace.pending is not None:
            conflictos += 1
            continue
        mozo = Mozo.objects.filter(pk=enlace.local_id).first() if enlace else None
        por_nombre = Mozo.objects.filter(nombre=nombre).first()
        if mozo and mozo.nombre != nombre:
            if por_nombre:
                conflictos += 1
                continue
            mozo.nombre = nombre
            mozo.save(update_fields=['nombre'])
        elif mozo is None:
            if por_nombre and por_nombre.pk in usados and (not enlace or enlace.local_id != por_nombre.pk):
                conflictos += 1
                continue
            if por_nombre:
                mozo = por_nombre
            else:
                codigo = rid if rid not in usados and not Mozo.objects.filter(pk=rid).exists() else None
                mozo = Mozo.objects.create(pk=codigo, nombre=nombre)
        if enlace and enlace.local_id != mozo.pk:
            enlace.delete()
        valor = {'nombre': nombre}
        Binding.objects.update_or_create(kind='mozo', local_id=mozo.pk, defaults={
            'remote_id': rid, 'initialized': True, 'base_local': valor, 'base_remote': valor, 'error': '',
        })
        usados.add(mozo.pk)
    return conflictos


@transaction.atomic
def aplicar_operativa(datos, instalacion):
    _validar(datos, instalacion)
    Configuracion.objects.update_or_create(pk=1, defaults=datos['configuracion'])
    PreferenciasPago.objects.update_or_create(pk=1, defaults=datos['pagos'])
    AjustesTicketEfectivo.objects.update_or_create(pk=1, defaults=datos['ticket_efectivo'])
    _aplicar_cierres(datos.get('cierres', []))
    if 'categorias_mostrador' in datos:
        _copiar_categorias(datos['categorias_mostrador'])
    return _copiar_mozos(datos['mozos'])


def _copiar_categorias(filas):
    if not isinstance(filas, list) or len(filas) > LIMITE_CATEGORIAS:
        raise ValueError('Categorías por mostrador inválidas.')
    combinaciones = set()
    for fila in filas:
        if not isinstance(fila, dict) or set(fila) != set(CAMPOS_CATEGORIAS) or any(
            type(fila[campo]) is not int or not 0 < fila[campo] < 2**63 for campo in CAMPOS_CATEGORIAS
        ):
            raise ValueError('Referencia de categoría inválida.')
        clave = tuple(fila[campo] for campo in CAMPOS_CATEGORIAS)
        if clave in combinaciones:
            raise ValueError('Categoría repetida para un mostrador.')
        combinaciones.add(clave)

    mapas = {}
    for tipo, modelo in (('producto', Producto), ('puesto', PuntoVenta), ('categoria', Categoria)):
        enlazados = Binding.objects.filter(kind=tipo, remote_id__isnull=False)
        vigentes = modelo.objects.filter(pk__in=enlazados.values('local_id')).values('pk')
        mapas[tipo] = dict(enlazados.filter(local_id__in=vigentes).values_list('remote_id', 'local_id'))
    pendientes = set()
    asignadas = defaultdict(set)
    for fila in filas:
        producto = mapas['producto'].get(fila['producto_id'])
        puesto = mapas['puesto'].get(fila['puesto_id'])
        categoria = mapas['categoria'].get(fila['categoria_id'])
        if producto is None:
            continue
        if puesto is None or categoria is None:
            pendientes.add(producto)
            continue
        asignadas[producto].add((puesto, categoria))
    reemplazados = set(mapas['producto'].values()) - pendientes
    vigentes = {
        (producto_id, puesto_id, categoria_id): pk
        for pk, producto_id, puesto_id, categoria_id in CategoriaMostrador.objects.filter(
            producto_id__in=reemplazados,
        ).values_list('pk', 'producto_id', 'puesto_id', 'categoria_id')
    }
    esperadas = {
        (producto_id, puesto_id, categoria_id)
        for producto_id in reemplazados
        for puesto_id, categoria_id in asignadas[producto_id]
    }
    bajas = vigentes.keys() - esperadas
    if bajas:
        CategoriaMostrador.objects.filter(pk__in=[vigentes[clave] for clave in bajas]).delete()
    altas = esperadas - vigentes.keys()
    if altas:
        CategoriaMostrador.objects.bulk_create([
            CategoriaMostrador(producto_id=producto, puesto_id=puesto, categoria_id=categoria)
            for producto, puesto, categoria in altas
        ])


def _aplicar_cierres(cierres):
    from pedidos.cierre_sincronizado_r192 import candidatos

    if not isinstance(cierres, list):
        raise ValueError('Estado de cierres inválido.')
    for cierre in cierres:
        slug, fecha = cierre.get('mostrador'), cierre.get('hasta')
        instante = parse_datetime(fecha) if isinstance(fecha, str) else None
        if not isinstance(slug, str) or len(slug) > 50 or instante is None or timezone.is_naive(instante):
            raise ValueError('Cierre de caja inválido.')
        candidatos(slug).filter(Q(para_llevar__fecha_cobro__lte=instante) | Q(
            para_llevar__fecha_cobro__isnull=True, fecha_creacion__lte=instante)).update(archivado_ventas=True)


def actualizar_operativa():
    from catalogo_r25.client import Remote

    if not getattr(settings, 'STERAK_DESKTOP_MODE', False) or not getattr(settings, 'DESKTOP_INSTALL_NAME', ''):
        return
    link = DesktopLink.objects.first()
    if not link:
        return
    with sync_lock(settings.DATA_DIR / 'operativa') as disponible:
        if disponible:
            remoto = Remote(link)
            url = remoto.base.removesuffix('catalogo-r25/') + 'configuracion-operativa/'
            datos = json.loads(remoto.request(
                'GET', url, 1024 * 1024, params={'cierres': '1', 'categorias_mostrador': '2'},
            ))
            return aplicar_operativa(datos, link.web_instance_id)
