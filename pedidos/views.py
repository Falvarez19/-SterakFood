import secrets
import hashlib
import logging
import uuid
import unicodedata
# SISTEMA SM: vistas, carrito, dashboard, impresión y APIs
from decimal import Decimal, InvalidOperation
import json
import re
import os
import tarfile
from django.db import OperationalError, transaction
from django.db.models import Count, Q, Sum, F
from django.conf import settings
from django.core.management import call_command
from django.shortcuts import render, get_object_or_404, redirect
from django.template.loader import render_to_string
from django.urls import reverse
from django.http import JsonResponse, HttpResponse, Http404
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.utils.timezone import localtime
from django.utils import timezone
from django.core.cache import cache
from .forms import ProductoForm
from .validacion_entrada import entero, objeto_json, texto
from .publicaciones import multimedia_mostrador
from .models import (Producto, Pedido, DetallePedido, PuntoVenta, Categoria, Configuracion, OpinionCliente, Mozo, CuentaCorriente, MovimientoCuentaCorriente, ComprobanteCuentaCorriente, ImpresionComprobanteCuenta)
from .mostrador import FOODTRUCK
from django.contrib.staticfiles import finders
from .models import BorradorFiscal, ConfiguracionFiscal, OperacionCobroSalon
from uuid import UUID
from .models import RespaldoMesasLocal  # SterakFood 6D.7 - respaldo de mesas local
from .models import DistribucionSalon  # UI salón y tema público: sin efectos en cobros
from desktop6e.web_shared_salon_6f12d import (activo as _sf12d_activo, preparar_cobro as _sf12d_preparar, confirmar_cobro as _sf12d_confirmar, ConflictoWeb as _Sf12dConflicto)

# ==========================================================================
# CONFIGURACIÓN GLOBAL DEL SISTEMA
# ==========================================================================

def _nombre_comercial():
    """Nombre vigente por instalación, para títulos de cobros y mensajes."""
    from marca.context_processors import datos_marca
    return datos_marca()['nombre']


def _fiscal_5j_lista():
    """No anunciar emisión si bóveda, tipo fiscal o activación no coinciden."""
    try:
        from marca.arca_vault_5a import runtime_emision
        runtime=runtime_emision()
        return runtime.entorno=='homologacion'
    except Exception:
        return False


def obtener_configuracion():
    config, _ = Configuracion.objects.get_or_create(id=1)
    return config


def descuento_efectivo_vigente(config):
    return bool(getattr(config, 'descuento_efectivo_activo', False))


def cierre_automatico_en_curso(config):
    """Compatibilidad con plantillas anteriores. v136 opera SOLO manualmente.

    Incluso si la base antigua tiene 'cierre_automatico_activo=True',
    nunca se cambian pedidos por reloj, navegador cerrado ni desconexion.
    """
    return False




def modalidades_web(access, config, puesto_slug, qr_mesa=None):
    from entregas_r25.service import preferencias_entrega
    if not access['sterak_pedidos']:
        return set()
    principal = puesto_slug in ('menu', None, '')
    salon = access['sterak_salon'] and (not access['sterak_plan_controlled'] or config.salon_habilitado)
    if qr_mesa:
        return {'mesa'} if salon and principal and config.salon_habilitado and qr_mesa.get('cuenta') else set()
    opciones = preferencias_entrega()
    modos = set()
    if opciones.retiro:
        modos.add('mostrador')
    if principal and opciones.domicilio:
        modos.add('domicilio')
    if principal and salon and not access['sterak_qr']:
        modos.add('mesa')
    return modos


def pedidos_online_habilitados(config):
    """Leer unicamente el interruptor explicitamente configurado en Render."""
    return bool(config.buffet_habilitado)




POPUP_BIENVENIDA_MAX = 3
POPUP_BIENVENIDA_EXTS = ['webp', 'png', 'jpg', 'jpeg']


def carpeta_popup_bienvenida():
    carpeta_popup = os.path.join(settings.MEDIA_ROOT, 'popup')
    os.makedirs(carpeta_popup, exist_ok=True)
    return carpeta_popup


def obtener_popup_bienvenida_archivos():
    carpeta_popup = carpeta_popup_bienvenida()
    archivos = []

    for nombre in os.listdir(carpeta_popup):
        nombre_lower = nombre.lower()

        # Soporta la imagen vieja bienvenida_popup.ext
        # y las nuevas bienvenida_popup_1.ext / _2 / _3.
        if not nombre_lower.startswith('bienvenida_popup'):
            continue

        extension = os.path.splitext(nombre_lower)[1].replace('.', '')
        if extension not in POPUP_BIENVENIDA_EXTS:
            continue

        ruta = os.path.join(carpeta_popup, nombre)
        if os.path.isfile(ruta):
            archivos.append(ruta)

    def ordenar_popup(ruta):
        nombre = os.path.basename(ruta).lower()
        match = re.search(r'bienvenida_popup_(\d+)', nombre)
        if match:
            return int(match.group(1))
        return 1

    return sorted(archivos, key=ordenar_popup)[:POPUP_BIENVENIDA_MAX]


def obtener_popup_bienvenida_archivo():
    archivos = obtener_popup_bienvenida_archivos()

    if archivos:
        return archivos[0]

    ruta_static = finders.find('img/bienvenida_buffet.webp')
    if ruta_static:
        return ruta_static

    return None


def bienvenida_disponible():
    return bool(obtener_popup_bienvenida_archivo())


def bienvenida_popup_urls():
    urls = []

    for ruta in obtener_popup_bienvenida_archivos():
        nombre_archivo = os.path.basename(ruta)
        version = int(os.path.getmtime(ruta))
        urls.append({
            'nombre': nombre_archivo,
            'url': f"{settings.MEDIA_URL}popup/{nombre_archivo}?v={version}",
        })

    # Fallback viejo del static, solo cuando no hay imágenes subidas.
    if not urls:
        ruta_static = finders.find('img/bienvenida_buffet.webp')
        if ruta_static:
            urls.append({
                'nombre': 'bienvenida_buffet.webp',
                'url': f"{settings.STATIC_URL}img/bienvenida_buffet.webp",
            })

    return urls


def bienvenida_popup_url():
    urls = bienvenida_popup_urls()
    return urls[0]['url'] if urls else ''


def limpiar_popup_bienvenida_media(nombre_archivo=None):
    carpeta_popup = carpeta_popup_bienvenida()

    if nombre_archivo:
        nombre_seguro = os.path.basename(nombre_archivo)

        if not nombre_seguro.lower().startswith('bienvenida_popup'):
            return

        ruta = os.path.join(carpeta_popup, nombre_seguro)

        if os.path.exists(ruta):
            os.remove(ruta)

        return

    for ruta in obtener_popup_bienvenida_archivos():
        if os.path.exists(ruta):
            os.remove(ruta)


# ==========================================================================
# MÓDULO 1: VISTAS DEL CLIENTE (MENÚ PÚBLICO)
# ==========================================================================

@never_cache
def bienvenida(request):
    from django.db.models import Exists, OuterRef
    from .models import ImagenMostrador

    config = obtener_configuracion()
    from sterak_modules.authorization import operational_access
    buffet_habilitado = pedidos_online_habilitados(config) and operational_access(request)['sterak_pedidos']
    puestos = list(PuntoVenta.objects.filter(abierto=True).annotate(
        tiene_tarjeta=Exists(ImagenMostrador.objects.filter(puesto=OuterRef('pk'), tipo='tarjeta')),
    ))
    # #rendimiento-maqueta: entrar a la carta en la misma respuesta con un mostrador.
    if len(puestos) == 1:
        return inicio(request, puesto_unico=puestos[0], config=config)
    return render(request, 'pedidos/bienvenida.html', {
        'puestos': puestos,
        'buffet_habilitado': buffet_habilitado
    })
@never_cache
def inicio(request, carta_preview=False, puesto_unico=None, config=None, qr_mesa=None):
    from time import perf_counter
    from .categorias_carta import agrupar_productos
    from .horarios_mostrador import acepta_pedidos
    started = perf_counter()
    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    config = config if config is not None else obtener_configuracion()
    web_por_plan = access['sterak_pedidos']
    buffet_habilitado = not carta_preview and pedidos_online_habilitados(config) and web_por_plan
    descuento_activo = web_por_plan and descuento_efectivo_vigente(config)
    if not carta_preview and not qr_mesa and request.session.pop('qr_mesa', None):
        request.session['carrito'] = {}
        request.session.pop('revision_carrito', None)
    if qr_mesa:
        descuento_activo = False
    # ==========================================================
    # MOSTRADOR ACTUAL
    # ==========================================================
    puesto_slug = (
        request.GET.get('puesto')
        or
        request.session.get('puesto_carrito')
    )
    if puesto_unico is not None:
        puesto_activo = puesto_unico
    elif puesto_slug:
        try:
            texto(puesto_slug, 50)
        except ValueError as exc:
            raise Http404('Mostrador no disponible.') from exc
        puesto_activo = (
            PuntoVenta.objects
            .filter(
                slug=puesto_slug
            )
            .first()
        )
    else:
        puesto_activo = (
            PuntoVenta.objects
            .first()
        )
    # ==========================================================
    # PRODUCTOS DEL MOSTRADOR
    # ==========================================================
    if puesto_slug and puesto_activo is None:
        raise Http404('Mostrador no disponible.')
    mostrador_recibe_pedidos = acepta_pedidos(puesto_activo)
    modos = modalidades_web(access, config, puesto_activo.slug if puesto_activo else puesto_slug, qr_mesa)
    buffet_habilitado = buffet_habilitado and bool(modos)
    if puesto_activo:
        productos = (
            Producto.objects
            .filter(
                disponible=True,
                puntos_venta=puesto_activo
            )
            .exclude(
                categoria__nombre='Salon'
            )
            .select_related(
                'categoria'
            )
            .order_by(
                'categoria__nombre',
                'orden',
                'nombre'
            )
        )
        if not carta_preview and (
            request.session.get(
                'puesto_carrito'
            )
            !=
            puesto_activo.slug
        ):
            request.session[
                'carrito'
            ] = {}
            request.session.pop('revision_carrito', None)
            request.session[
                'puesto_carrito'
            ] = puesto_activo.slug
            request.session.modified = True
    else:
        productos = (
            Producto.objects
            .filter(
                disponible=True
            )
            .exclude(
                categoria__nombre='Salon'
            )
            .select_related(
                'categoria'
            )
            .order_by(
                'categoria__nombre',
                'orden',
                'nombre'
            )
        )
    from .models import ImagenMostrador
    imagenes_mostrador = set(
        ImagenMostrador.objects.filter(puesto=puesto_activo).values_list('tipo', flat=True)
    ) if puesto_activo else set()
    # ==========================================================
    # PROMOCIONES
    # ==========================================================
    #
    # Solo aparecen productos que:
    #
    # - Vos marcaste como PROMO desde el Dashboard.
    # - Están disponibles.
    # - Pertenecen al mostrador que está viendo el cliente.
    #
    # ==========================================================
    productos = list(productos)
    promociones = (
        sorted((producto for producto in productos if producto.en_promocion),
               key=lambda producto: (producto.orden, producto.nombre))
        if getattr(config, 'mostrar_promociones', True)
        else []
    )
    # Resolver las imágenes de bienvenida una sola vez y solo si se usan.
    request.sterak_ui_puesto = puesto_activo.slug if puesto_activo else None
    request.sterak_ui_carta = True
    popup_urls = bienvenida_popup_urls() if not carta_preview and getattr(config, 'mostrar_bienvenida', False) else []
    contacto = {}
    if not carta_preview and not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        from .checkout_online import contacto_carta
        contacto = contacto_carta(puesto_activo)
    # ==========================================================
    # RENDER
    # ==========================================================
    qr_por_mesa_activo = access['sterak_qr'] and buffet_habilitado and not qr_mesa
    response = render(
        request,
        'pedidos/inicio.html',
        {
            'puesto_activo':
                puesto_activo,
            'imagenes_mostrador': imagenes_mostrador,
            'multimedia_carta': multimedia_mostrador(puesto_activo, imagenes_mostrador),
            'productos':
                productos,
            'categorias_lista': agrupar_productos(productos, puesto_activo),
            'promociones':
                promociones,
            'buffet_habilitado':
                buffet_habilitado and mostrador_recibe_pedidos,
            'mostrador_recibe_pedidos': mostrador_recibe_pedidos,
            'web_por_plan': web_por_plan,
            'qr_mesa': qr_mesa,
            'permitir_mesa': 'mesa' in modos,
            'permitir_retiro': 'mostrador' in modos,
            'permitir_domicilio': 'domicilio' in modos,
            'sin_modalidades': not modos and web_por_plan and pedidos_online_habilitados(config),
            'solo_mesa_qr': not qr_mesa and buffet_habilitado and qr_por_mesa_activo,
            'recibe_solo_retiro': modos == {'mostrador'},
            'descuento_activo':
                descuento_activo,
            'mozos':
                Mozo.objects.all().order_by('nombre'),
            'descuento_porcentaje': getattr(config, 'descuento_efectivo_porcentaje', 10),
            'mostrar_promociones': getattr(config, 'mostrar_promociones', True),
            'carta_preview': carta_preview,
            'contacto_carta': contacto,
            **({'wifi_clientes': None} if carta_preview else {}),
            'mostrar_opiniones': not carta_preview and getattr(config, 'mostrar_opiniones', True),
            'mostrar_google_reviews': not carta_preview and getattr(config, 'mostrar_google_reviews', True),
            'welcome_modal_enabled': bool(popup_urls),
            'bienvenida_popup_url': popup_urls[0]['url'] if popup_urls else '',
            'bienvenida_popup_urls': popup_urls,
            'salon_habilitado': getattr(config, 'salon_habilitado', True),
            'cierre_automatico_en_curso': cierre_automatico_en_curso(config),
            'google_review_url': getattr(settings, 'GOOGLE_REVIEW_URL', ''),
            'tema_menu_publico': ((DistribucionSalon.objects.filter(pk=1).values_list('mesas', flat=True).first() or {}).get('__config__', {}).get('tema_menu', 'oscuro')),
        }
    )
    response['Server-Timing'] = f'app;dur={(perf_counter() - started) * 1000:.1f}'
    return response
# ==========================================================================
# MÓDULO 2: LÓGICA INTERNA DEL CARRITO DE COMPRAS (SESIONES)
# ==========================================================================

def obtener_carrito_seguro(request):
    carrito = request.session.get('carrito', {})
    if any(not isinstance(data, dict) for data in carrito.values()):
        carrito = {}
        request.session['carrito'] = carrito
        request.session['revision_carrito'] = secrets.token_hex(16)
        request.session.modified = True
    return carrito
def agregar_al_carrito(request, producto_id):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    if not access['sterak_pedidos']:
        return JsonResponse({'status': 'error', 'mensaje': 'Esta carta es solo para consulta.'}, status=403)
    config = obtener_configuracion()
    if not config.buffet_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'Los pedidos están desactivados temporalmente.'})
    slug = request.GET.get('puesto') or request.session.get('puesto_carrito')
    if not modalidades_web(access, config, slug, request.session.get('qr_mesa')):
        return JsonResponse({'status': 'error', 'mensaje': 'No hay modalidades disponibles.'}, status=409)
    producto = get_object_or_404(Producto, id=producto_id)
    variante = request.GET.get('variante', '')
    guarnicion = request.GET.get('guarnicion', '')
    punto = request.GET.get('punto', '')
    relleno = request.GET.get('relleno', '')
    salsa = request.GET.get('salsa', '')
    adicional = request.GET.get('adicional', '')
    hielo = request.GET.get('hielo', '')
    puesto_sesion = request.session.get('puesto_carrito')
    puesto_actual = request.GET.get('puesto') or puesto_sesion
    if puesto_actual:
        from .horarios_mostrador import acepta_pedidos
        try:
            texto(puesto_actual, 50)
        except ValueError:
            return JsonResponse({'status': 'error', 'mensaje': 'Mostrador inválido.'}, status=400)
        puesto = PuntoVenta.objects.filter(slug=puesto_actual).first()
        if not puesto or not acepta_pedidos(puesto):
            return JsonResponse({'status': 'error', 'mensaje': 'Este mostrador está fuera de horario o cerrado.'}, status=409)
    elif PuntoVenta.objects.exists():
        return JsonResponse({'status': 'error', 'mensaje': 'Elegí un mostrador antes de agregar productos.'}, status=400)
    from .pagos_seguros_r23 import validar_linea
    try:
        validar_linea(producto, {'cantidad':1, 'variante':variante, 'guarnicion':guarnicion,
            'punto':punto, 'relleno':relleno, 'salsa':salsa, 'adicional':adicional, 'hielo':hielo}, puesto_actual)
    except (ValueError, InvalidOperation):
        return JsonResponse({'status':'error','mensaje':'Producto u opciones inválidas.'}, status=400)
    carrito = obtener_carrito_seguro(request)
    if puesto_actual and puesto_actual != puesto_sesion:
        carrito = {}
        request.session['puesto_carrito'] = puesto_actual
    llave_str = hashlib.sha256(json.dumps([producto_id, variante, guarnicion, punto, relleno,
                            salsa, adicional, hielo], ensure_ascii=False).encode('utf-8')).hexdigest()
    if llave_str in carrito:
        if carrito[llave_str]['cantidad'] >= 99:
            return JsonResponse({'status':'error','mensaje':'Cantidad máxima alcanzada.'}, status=400)
        carrito[llave_str]['cantidad'] += 1
    else:
        if len(carrito) >= 50:
            return JsonResponse({'status':'error','mensaje':'Máximo de 50 líneas por pedido.'}, status=400)
        carrito[llave_str] = {
            'producto_id': producto_id,
            'cantidad': 1,
            'variante': variante,
            'guarnicion': guarnicion,
            'punto': punto,
            'relleno': relleno,
            'salsa': salsa,
            'adicional': adicional,
            'hielo': hielo,
        }
    request.session['carrito'] = carrito
    request.session['revision_carrito'] = secrets.token_hex(16)
    request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values())
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def ver_carrito(request):
    from .fotos_r174 import foto_url

    carrito = obtener_carrito_seguro(request)
    items = []
    total_general = 0
    # Una consulta de productos para todo el carrito; la validación de precio,
    # disponibilidad, mostrador y opciones permanece por cada línea.
    from .pagos_seguros_r23 import validar_linea
    ids = set()
    for data in carrito.values():
        try:
            pk = int(data['producto_id'])
            if 0 < pk < 2**63:
                ids.add(pk)
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    puesto = request.session.get('puesto_carrito')
    catalogo = Producto.objects.select_related('categoria')
    if puesto:
        catalogo = catalogo.prefetch_related('puntos_venta')
    productos = catalogo.in_bulk(ids)
    fotos = request.GET.get('fotos') == '1'
    for llave, data in carrito.items():
        try:
            prod = productos[int(data['producto_id'])]
            _, _, precio_decimal = validar_linea(prod, data, puesto)
            precio_final = float(precio_decimal)
            sub = precio_final * data['cantidad']
            total_general += sub
            nombre_completo = prod.nombre
            opciones = []
            if data.get('variante'): opciones.append(data['variante'])
            if data.get('guarnicion'): opciones.append(data['guarnicion'])
            if data.get('punto'): opciones.append(f"Punto: {data['punto']}")
            if data.get('relleno'): opciones.append(f"Relleno: {data['relleno']}")
            if data.get('salsa'): opciones.append(f"Salsa: {data['salsa']}")
            if data.get('adicional'): opciones.append(f"Extra: {data['adicional']}")
            if data.get('hielo'): opciones.append(f"Hielo: {data['hielo']}")
            if opciones: nombre_completo += f" ({' + '.join(opciones)})"
            items.append({
                'llave': llave,
                'nombre': nombre_completo,
                'nombre_base': prod.nombre,
                'opciones': opciones,
                'foto': foto_url(prod.imagen, 320) if fotos and prod.imagen else '',
                'precio': float(precio_final),
                'cantidad': data['cantidad'],
                'subtotal': float(sub)
            })
        except (Producto.DoesNotExist, ValueError, TypeError, InvalidOperation, KeyError, OverflowError):
            pass
    from .checkout_online import revision_carrito

    return JsonResponse({'items': items, 'total_general': total_general,
                         'revision': revision_carrito(request, carrito),
                         'seguimiento_url': request.session.get('ultimo_seguimiento_online', '')})
def sumar_carrito(request, llave):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    config = obtener_configuracion()
    if not pedidos_online_habilitados(config):
        return JsonResponse({'status': 'error', 'mensaje': 'Los pedidos están pausados.'}, status=409)
    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    if not access['sterak_pedidos']:
        return JsonResponse({'status': 'error', 'mensaje': 'Esta carta es solo para consulta.'}, status=403)
    if not modalidades_web(access, config, request.session.get('puesto_carrito'), request.session.get('qr_mesa')):
        return JsonResponse({'status': 'error', 'mensaje': 'No hay modalidades disponibles.'}, status=409)
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        if carrito[llave]['cantidad'] >= 99:
            return JsonResponse({'status':'error','mensaje':'Cantidad máxima alcanzada.'}, status=400)
        carrito[llave]['cantidad'] += 1
        request.session['carrito'] = carrito
        request.session['revision_carrito'] = secrets.token_hex(16)
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def restar_del_carrito(request, llave):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        if carrito[llave]['cantidad'] > 1:
            carrito[llave]['cantidad'] -= 1
        else:
            del carrito[llave]
        request.session['carrito'] = carrito
        request.session['revision_carrito'] = secrets.token_hex(16)
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def eliminar_del_carrito(request, llave):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        del carrito[llave]
        request.session['carrito'] = carrito
        request.session['revision_carrito'] = secrets.token_hex(16)
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def limpiar_carrito(request):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    if 'carrito' in request.session:
        del request.session['carrito']
        request.session.pop('revision_carrito', None)
        request.session.modified = True
    return JsonResponse({'status': 'ok', 'mensaje': 'Carrito vaciado'})
# ==========================================================================
# MÓDULO 3: CHECKOUT, BASE DE DATOS Y PAGOS
# ==========================================================================

@never_cache
@require_POST
def procesar_pedido(request):
    from django.contrib.sessions.models import Session
    from .checkout_online import datos_checkout, huella, pedido_de_checkout, revision_carrito
    from .models import CheckoutPedido

    carrito = obtener_carrito_seguro(request)
    revision_actual = revision_carrito(request, carrito)
    revision = request.POST.get('revision') or (
        revision_actual if carrito else request.session.get('ultimo_checkout_online', '')
    )
    if not request.session.session_key or not re.fullmatch(r'[a-f0-9]{32}|[a-f0-9]{64}', revision):
        return JsonResponse({'status': 'error', 'mensaje': 'El carrito está vacío o vencido.'}, status=400)
    sesion = huella('sesion', request.session.session_key)
    clave = huella('operacion', f'{sesion}:{revision}')
    try:
        with transaction.atomic():
            if not Session.objects.select_for_update().filter(
                    pk=request.session.session_key, expire_date__gt=timezone.now()).exists():
                return JsonResponse({'status': 'error', 'mensaje': 'Volvé a abrir el carrito.'}, status=409)
            checkout = CheckoutPedido.objects.select_related('pedido').filter(clave=clave).first()
            if checkout is None:
                if not carrito or revision != revision_actual:
                    return JsonResponse({'status': 'error', 'mensaje': 'Revisá el carrito antes de confirmar.'}, status=409)
                checkout = _crear_checkout_online(request, carrito, clave, sesion)
                if isinstance(checkout, JsonResponse):
                    return checkout
    except OperationalError as error:
        if 'locked' not in str(error).lower() and getattr(error.__cause__, 'pgcode', '') not in ('40001', '40P01'):
            raise
        return JsonResponse({'status': 'error', 'mensaje': 'Volvé a confirmar para recuperar el mismo pedido.'}, status=503)

    pedido_de_checkout(request, checkout, revision)
    request.session['ultimo_checkout_online'] = revision
    if checkout.pedido.tipo_pago == 'mercadopago' and checkout.pedido.estado == 'pendiente':
        from .pagos_seguros_r23 import preparar_checkout_mp

        checkout = preparar_checkout_mp(request, checkout)
    datos = datos_checkout(checkout)
    request.session['ultimo_seguimiento_online'] = datos['seguimiento_url']
    return JsonResponse(datos)


def _crear_checkout_online(request, carrito, clave, sesion):
    from .checkout_online import contacto_hash, exceso_pedidos, whatsapp_mostrador
    from .horarios_mostrador import acepta_pedidos
    from .models import CheckoutPedido

    config = obtener_configuracion()
    if not pedidos_online_habilitados(config):
        return JsonResponse({'status': 'error', 'mensaje': 'Los pedidos por el celular estan desactivados por alta demanda.'})
    from .pagos_seguros_r23 import validar_linea, MAX_TOTAL
    nombre = request.POST.get('nombre_cliente', '').strip()
    pago = request.POST.get('tipo_pago', 'mercadopago')
    tipo_entrega = request.POST.get('tipo_entrega', 'mostrador')
    telefono = '' if tipo_entrega == 'mesa' else request.POST.get('telefono_cliente', '').strip()
    puesto_slug = request.session.get('puesto_carrito')
    if not puesto_slug and PuntoVenta.objects.exists():
        return JsonResponse({'status': 'error', 'mensaje': 'Elegí el mostrador antes de confirmar.'}, status=400)
    if puesto_slug and puesto_slug != 'menu' and tipo_entrega != 'mostrador':
        return JsonResponse({'status': 'error', 'mensaje': 'Este mostrador solo admite pedidos para retirar.'}, status=400)
    numero_mesa = request.POST.get('numero_mesa', '').strip()
    if (len(nombre) > 100 or len(telefono) > 20 or pago not in ('efectivo','mercadopago','nave')
            or tipo_entrega not in ('mostrador','mesa','para_llevar','domicilio') or len(numero_mesa) > 10):
        return JsonResponse({'status':'error','mensaje':'Datos de pedido inválidos.'}, status=400)
    try:
        texto(nombre, 100)
        texto(telefono, 20)
        texto(numero_mesa, 10)
        if nombre.upper().startswith('POS SALON'):
            raise ValueError('Ingresá un nombre de cliente válido.')
    except ValueError as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)}, status=400)
    contacto = contacto_hash(telefono)
    if exceso_pedidos(sesion, contacto):
        logging.getLogger(__name__).warning('Límite de pedidos online: sesión=%s', sesion[:12])
        return JsonResponse({'status': 'error', 'mensaje': 'Ya enviaste varios pedidos. Esperá unos minutos.'}, status=429)
    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    if not access['sterak_pedidos'] or (tipo_entrega == 'mesa' and not access['sterak_salon']):
        return JsonResponse({'status': 'error', 'mensaje': 'Esta modalidad no está habilitada.'}, status=403)
    modos = modalidades_web(access, config, puesto_slug, request.session.get('qr_mesa'))
    modo = 'mostrador' if tipo_entrega == 'para_llevar' else tipo_entrega
    if modo in ('mostrador', 'domicilio') and modo not in modos:
        return JsonResponse({'status': 'error', 'mensaje': 'Esa modalidad ya no está disponible. Recargá la carta.'}, status=409)
    if tipo_entrega == 'mesa':
        try:
            numero_mesa = str(entero(numero_mesa, maximo=200))
        except ValueError:
            return JsonResponse({'status':'error','mensaje':'Número de mesa inválido.'}, status=400)
    else:
        numero_mesa = ''
    from sterak_modules.qr_mesas import validar
    try:
        qr = validar(request, tipo_entrega, numero_mesa, pago)
    except ValueError as error:
        return JsonResponse({'status': 'error', 'mensaje': str(error)}, status=409)
    if tipo_entrega == 'mesa' and 'mesa' not in modos:
        return JsonResponse({'status': 'error', 'mensaje': 'La mesa no admite pedidos en este momento.'}, status=409)
    # R25G3_ENTREGAS - validate only delivery here, preserve legacy clients.
    info_entrega = None
    if tipo_entrega == 'domicilio':
        from entregas_r25.service import validate, phone_key, clean
        try:
            nombre = clean(nombre, 100, True)
            telefono = phone_key(telefono)
            info_entrega = validate(request.POST, 'domicilio', public=True)
        except ValueError as exc:
            return JsonResponse({'status':'error','mensaje':str(exc)}, status=400)
    # R25G4_PAGOS: only new public orders; current settings on the server.
    from entregas_r25.pagos import preferencias
    if not qr and pago in ('mercadopago','efectivo') and not getattr(preferencias(),pago):
        return JsonResponse({'status':'error','mensaje':'Este medio de pago no está disponible. Recargá el menú y elegí otro.'}, status=409)
    if pago == 'nave':
        return JsonResponse({'status':'error','mensaje':'Nave todavía no está habilitado para pagos online.'}, status=503)
    # R25G6B_MP: resolve once before creating a new order.
    from entregas_r25.mp_credenciales import credenciales_checkout
    mp_cred = credenciales_checkout() if pago == 'mercadopago' else None
    if pago == 'mercadopago' and mp_cred is None:
        return JsonResponse({'status':'error','mensaje':'Mercado Pago online no está configurado de forma segura.'}, status=503)
    punto_venta = PuntoVenta.objects.select_for_update().filter(slug=puesto_slug).first() if puesto_slug else None
    if puesto_slug and (not punto_venta or not acepta_pedidos(punto_venta)):
        return JsonResponse({'status': 'error', 'mensaje': 'Este mostrador está fuera de horario o cerrado.'}, status=409)
    if not 1 <= len(carrito) <= 50:
        return JsonResponse({'status':'error','mensaje':'Cantidad de productos inválida.'}, status=400)
    try:
        with transaction.atomic():
            filas = []
            total = Decimal('0.00')
            ids = {int(datos['producto_id']) for datos in carrito.values()}
            if any(not 0 < pk < 2**63 for pk in ids):
                raise ValueError
            productos = Producto.objects.select_related('categoria').prefetch_related('puntos_venta').in_bulk(ids)
            for datos in carrito.values():
                producto = productos[int(datos['producto_id'])]
                cantidad, campos, precio = validar_linea(producto, datos, puesto_slug)
                filas.append((producto, cantidad, campos, precio))
                total += precio * cantidad
            if not qr and pago == 'efectivo' and descuento_efectivo_vigente(config):
                porcentaje = Decimal(str(getattr(config, 'descuento_efectivo_porcentaje', 10) or 0))
                if not porcentaje.is_finite() or not 0 <= porcentaje < 100:
                    raise ValueError
                total = (total * (1 - porcentaje / 100)).quantize(Decimal('.01'))
            if info_entrega:
                total += info_entrega['envio']
            if not 0 < total <= MAX_TOTAL:
                raise ValueError
            numero_whatsapp = whatsapp_mostrador(punto_venta) if pago == 'efectivo' and not qr else ''
            if pago == 'efectivo' and not qr and not numero_whatsapp:
                return JsonResponse({'status': 'error', 'mensaje': 'El WhatsApp del local no está disponible. Elegí otro medio de pago.'}, status=503)
            from .mostrador import tomar_numero
            numero_mostrador, serie_mostrador = tomar_numero(punto_venta)
            pedido = Pedido.objects.create(
                estado='preparacion' if qr else ('pendiente_confirmacion' if pago == 'efectivo' else 'pendiente'),
                total=total,
                nombre_cliente=nombre, telefono_cliente=telefono, tipo_entrega=tipo_entrega,
                numero_mesa=numero_mesa, tipo_pago=pago, punto_venta=punto_venta,
                numero_mostrador=numero_mostrador, serie_mostrador=serie_mostrador)
            if info_entrega:
                from entregas_r25.service import save_order
                save_order(pedido, info_entrega, remember=False)
            DetallePedido.objects.bulk_create([
                DetallePedido(pedido=pedido, producto=prod, cantidad=cant,
                              precio_unitario=precio, **campos)
                for prod, cant, campos, precio in filas])
            checkout = CheckoutPedido.objects.create(
                pedido=pedido, clave=clave, sesion=sesion, contacto=contacto, whatsapp=numero_whatsapp,
            )
            if qr:
                from sterak_modules.models import PedidoMesaQR
                from sterak_modules.qr_mesas import agregar_pedido
                vinculo = PedidoMesaQR.objects.create(pedido=pedido, cuenta=qr['cuenta'])
                if not agregar_pedido(pedido, vinculo):
                    transaction.set_rollback(True)
                    return JsonResponse({'status': 'error', 'mensaje': 'La cuenta cambió. Pedile ayuda al mozo.'}, status=409)
            if pago == 'efectivo':
                from .gestion.push import registrar_aviso

                registrar_aviso('pedido', pedido.pk)
    except (Producto.DoesNotExist, ValueError, TypeError, KeyError, InvalidOperation, OverflowError):
        return JsonResponse({'status':'error','mensaje':'El menú cambió o el carrito contiene datos inválidos. Revisá el pedido.'}, status=400)
    return checkout


@csrf_exempt
def webhook_mercadopago(request):
    from .pagos_seguros_r23 import webhook
    return webhook(request)


def _pedido_visible(request, pedido_id):
    if not request.session.get('dashboard_auth') and pedido_id not in request.session.get('pedidos_propios_r23', []):
        raise Http404('Pedido no disponible.')
    return get_object_or_404(Pedido, id=pedido_id)


def pago_exitoso(request, pedido_id):
    return seguimiento_pedido(request, pedido_id, retorno_mp=True)


@never_cache
@require_POST
def confirmar_pago_mercadopago(request, pedido_id):
    from entregas_r25.mp_credenciales import credenciales, credenciales_por_api
    from .pagos_seguros_r23 import confirmar_por_api

    pedido = _pedido_visible(request, pedido_id)
    cred = credenciales() or credenciales_por_api()
    if not cred:
        raise Http404('Consulta no disponible.')
    if request.POST.get('accion') == 'reintentar':
        from urllib.parse import urlencode
        from .pagos_seguros_r23 import preparar_checkout_mp

        meta = getattr(pedido, 'checkout_online', None)
        if pedido.tipo_pago == 'mercadopago' and pedido.estado == 'pendiente' and meta and not pedido.archivado_ventas:
            meta = preparar_checkout_mp(request, meta)
            if meta.preferencia_mp not in ('', '!'):
                query = urlencode({'pref_id': meta.preferencia_mp})
                return redirect('https://www.mercadopago.com.ar/checkout/v1/redirect?' + query)
        messages.warning(request, 'Mercado Pago todavía no pudo abrir el enlace. Volvé a intentar en unos segundos.')
        return redirect('pedidos:seguimiento_pedido', pedido_id=pedido.pk)
    datos, codigo = confirmar_por_api(pedido, cred)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse(datos, status=codigo)
    if datos.get('status') == 'ok':
        messages.success(request, f'Pago confirmado para el pedido #{pedido.numero_mostrador or pedido.pk}.')
    elif datos.get('status') == 'pago_rechazado':
        messages.warning(request, 'Mercado Pago no aprobó el pago.')
    else:
        messages.warning(request, datos.get('error') or f'El pedido #{pedido.numero_mostrador or pedido.pk} sigue pendiente de pago.')
    origen = request.POST.get('origen')
    if request.session.get('dashboard_auth'):
        if origen == 'pedidos':
            return redirect(reverse('pedidos:panel_control', query={
                'tab': 'pedidos', 'mostrador': request.POST.get('mostrador', ''),
            }))
        if origen == 'foodtruck' and pedido.punto_venta and pedido.punto_venta.slug == FOODTRUCK:
            return redirect('pedidos:caja_foodtruck')
    return redirect('pedidos:seguimiento_pedido', pedido_id=pedido.pk)


@csrf_exempt
def webhook_nave(request):
    if request.method == 'POST':
        return JsonResponse({'error':'Integración no habilitada'}, status=503)
    return JsonResponse({"error": "Método no permitido"}, status=405)
def pago_exitoso_nave(request, pedido_id):
    pedido = _pedido_visible(request, pedido_id)
    return render(request, 'pedidos/seguimiento.html', {
        'multimedia_carta': multimedia_mostrador(pedido.punto_venta), 'pedido': pedido,
    })
# ==========================================================================
# MÓDULO 4: PANEL DE CONTROL DE ADMINISTRACIÓN
# ==========================================================================

def login_dashboard(request):
    from .ayuda_pin import opciones_ayuda_pin
    from .mostrador import ruta_mostrador

    destinos = {reverse('pedidos:salon')}
    if getattr(settings, 'DESKTOP_FOODTRUCK_OFFLINE', False):
        destinos.add(ruta_mostrador(getattr(settings, 'DESKTOP_MOSTRADOR_SLUG', '') or FOODTRUCK))
    siguiente = request.GET.get('next') or request.POST.get('next')
    destino = siguiente if siguiente in destinos else 'pedidos:panel_control'
    if request.session.get('dashboard_auth'):
        return redirect(destino)
    if request.method == 'POST':
        if settings.PANEL_PIN and secrets.compare_digest(str(request.POST.get('pin', '')).encode('utf-8'), settings.PANEL_PIN.encode('utf-8')):
            request.session.cycle_key()
            request.session['dashboard_auth'] = True
            request.session.set_expiry(0)
            return redirect(destino)
        else:
            messages.error(request, "PIN incorrecto. Acceso denegado.")
    return render(request, 'pedidos/login_dashboard.html', {
        'siguiente_pos': siguiente if siguiente in destinos else '', **opciones_ayuda_pin(),
    })


def _redirect_tab_cuentas(cuenta_id=None):
    url = reverse('pedidos:panel_control') + '?tab=cuentas'
    if cuenta_id:
        url += f'#cuenta-{cuenta_id}'
    else:
        url += '#tab-cuentas'
    return redirect(url)


def _decimal_desde_form(valor):
    valor = str(valor or '').strip().replace('$', '').replace(' ', '')
    if not valor:
        return Decimal('0.00')
    if ',' in valor and '.' in valor:
        valor = valor.replace('.', '').replace(',', '.')
    else:
        valor = valor.replace(',', '.')
    monto = Decimal(valor)
    if not monto.is_finite() or monto.copy_abs() > Decimal('9999999999.99') or monto != monto.quantize(Decimal('.01')):
        raise ValueError('Monto fuera de rango o con más de dos decimales.')
    return monto


def _preparar_cuentas_corrientes():
    cuentas = list(
        CuentaCorriente.objects
        .prefetch_related('movimientos__comprobante_pos')
        .all()
    )
    # Orden A-Z independientemente de tildes y mayúsculas.
    cuentas.sort(
        key=lambda c: (
            ''.join(
                letra for letra in unicodedata.normalize('NFD', c.nombre.casefold())
                if not unicodedata.combining(letra)
            ),
            c.pk,
        )
    )

    total_deuda = Decimal('0.00')
    total_favor = Decimal('0.00')

    for cuenta in cuentas:
        saldo = sum((movimiento.monto for movimiento in cuenta.movimientos.all()), Decimal('0.00'))
        cuenta.saldo_panel = saldo
        cuenta.saldo_abs = abs(saldo)

        if saldo < 0:
            cuenta.estado_panel = 'Debe'
            cuenta.estado_clase = 'debe'
            total_deuda += abs(saldo)
        elif saldo > 0:
            cuenta.estado_panel = 'A favor'
            cuenta.estado_clase = 'favor'
            total_favor += saldo
        else:
            cuenta.estado_panel = 'Al día'
            cuenta.estado_clase = 'aldia'

    return cuentas, total_deuda, total_favor

@never_cache
def panel_menu_ventana(request):
    """Editor de catálogo sin cargar pedidos, ventas ni cuentas."""
    if not request.session.get('dashboard_auth'):
        return HttpResponse('Sesión vencida. Volvé al panel e iniciá sesión.', status=403)
    if request.method != 'GET':
        return HttpResponse(status=405)
    from sterak_modules.authorization import operational_access
    salon_permitido = operational_access(request)['sterak_salon']
    catalogo = request.GET.get('catalogo', 'todos') if salon_permitido else 'publico'
    if catalogo not in ('todos', 'publico', 'salon'):
        catalogo = 'todos'
    productos = Producto.objects.select_related('categoria').prefetch_related('puntos_venta', 'categorias_mostrador')
    if catalogo == 'salon':
        productos = productos.filter(categoria__nombre='Salon')
    elif catalogo == 'publico':
        productos = productos.exclude(categoria__nombre='Salon')
    return render(request, 'pedidos/menu_admin_ventana.html', {
        'productos': productos.order_by('categoria__nombre', 'orden', 'nombre'),
        'puestos': PuntoVenta.objects.all(),
        'categorias': Categoria.objects.order_by('nombre', 'pk'),
        'form_categorias_menu': ProductoForm(auto_id='menu-editor-%s'),
        'catalogo': catalogo,
        'opciones_catalogo': [('todos','Todos'), ('publico','Menú público'), ('salon','Solo Salón')]
        if salon_permitido else [('publico','Menú público')],
        'modo_precios': request.GET.get('modo') == 'precios',
    })


def _contexto_tablero_pedidos(request):
    from entregas_r25.mp_credenciales import credenciales_por_api

    pendientes_mp = Q(estado='pendiente', tipo_pago='mercadopago')
    activos = Q(estado__in=['pendiente_confirmacion', 'pendiente', 'preparacion', 'listo'])
    pedidos = pedidos_del_panel().exclude(tipo_pago='nave', estado='pendiente')
    ultimo_activo = pedidos.filter(activos).order_by('-pk').values_list('pk', flat=True).first()
    puestos = list(PuntoVenta.objects.order_by('pk'))
    mostrador = request.GET.get('mostrador', '')
    filtrados = pedidos
    if any(puesto.slug == mostrador for puesto in puestos):
        filtro = Q(punto_venta__slug=mostrador)
        if mostrador == 'menu':
            filtro |= Q(punto_venta__isnull=True)
        filtrados = pedidos.filter(filtro)
    else:
        mostrador = ''

    cerrados = request.GET.get('cerrados') == '1'
    listado = filtrados.exclude(activos) if cerrados else filtrados.filter(activos)
    listado = (listado.select_related('punto_venta', 'entrega_r25')
               .prefetch_related('items__producto').order_by('-fecha_creacion', '-pk'))
    return {
        'pedidos': listado,
        'puestos': puestos,
        'mostrador_pedidos': mostrador,
        'pedidos_cerrados': cerrados,
        'verificacion_mp': bool(credenciales_por_api()),
        'ultimo_pedido_activo': ultimo_activo or 0,
        'resumen_mostrador': filtrados.aggregate(
            nuevos=Count('pk', filter=Q(estado__in=['pendiente', 'pendiente_confirmacion']) & ~pendientes_mp),
            por_pagar=Count('pk', filter=pendientes_mp),
            preparacion=Count('pk', filter=Q(estado='preparacion')),
            listos=Count('pk', filter=Q(estado='listo')),
        ),
    }, pedidos


@never_cache
def panel_control(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    if not access['sterak_pedidos']:
        if request.GET.get('fragmento') == 'pedidos':
            return HttpResponse(status=403)
        productos = Producto.objects.exclude(categoria__nombre='Salon').select_related('categoria').prefetch_related(
            'puntos_venta', 'categorias_mostrador').order_by('categoria__nombre', 'orden', 'nombre')
        return render(request, 'pedidos/panel.html', {
            'productos': productos if access['sterak_carta'] else (),
            'categorias': Categoria.objects.exclude(nombre='Salon').order_by('nombre', 'pk'),
            'puestos': PuntoVenta.objects.all(),
            'form_categorias_menu': ProductoForm(auto_id='menu-editor-%s'),
        })
    tablero, pedidos = _contexto_tablero_pedidos(request)
    if request.method == 'GET' and request.GET.get('fragmento') == 'pedidos':
        return render(request, 'pedidos/pedidos_panel.html', tablero)

    salon_permitido = access['sterak_salon']
    if salon_permitido:
        Categoria.objects.get_or_create(nombre='Salon')
    config = obtener_configuracion()
    productos = (
        Producto.objects.select_related('categoria').prefetch_related('puntos_venta', 'categorias_mostrador')
        .order_by('categoria__nombre', 'orden', 'nombre')
    )
    if not salon_permitido:
        productos = productos.exclude(categoria__nombre='Salon')
    filtro_categoria = request.GET.get('categoria')
    filtro_puesto = request.GET.get('puesto')
    if filtro_categoria:
        productos = productos.filter(categoria__id=filtro_categoria)
    if filtro_puesto:
        productos = productos.filter(puntos_venta__id=filtro_puesto)

    opiniones = OpinionCliente.objects.all().order_by('-fecha_creacion')
    opiniones_no_leidas = opiniones.filter(leida=False).count()
    cuentas_corrientes, cuentas_total_deuda, cuentas_total_favor = _preparar_cuentas_corrientes()

    from .anulaciones_salon import resumen as resumen_anulaciones
    from .ventas_jornada import resumen_cajas
    hoy = timezone.localdate()
    ventas_hoy = resumen_cajas(hoy, puestos=tablero['puestos'])
    ventas_hoy_total = ventas_hoy['total']
    for fila in ventas_hoy['medios']:
        fila['porcentaje'] = int(100 * fila['total'] / ventas_hoy_total) if ventas_hoy_total > 0 else 0

    pedidos_pendientes_count = pedidos.filter(estado__in=['pendiente', 'pendiente_confirmacion']).exclude(tipo_pago='mercadopago').count()
    pedidos_preparacion_count = pedidos.filter(estado='preparacion').count()
    pedidos_listos_count = pedidos.filter(estado='listo').count()
    productos_activos_count = Producto.objects.filter(disponible=True).count()
    productos_pausados_count = Producto.objects.filter(disponible=False).count()

    return render(request, 'pedidos/panel.html', {
        **tablero,
        'cajas_mostradores': ventas_hoy['cajas'].values(),
        'productos': productos,
        'categorias': Categoria.objects.order_by('nombre', 'pk'),
        'form_categorias_menu': ProductoForm(auto_id='menu-editor-%s'),
        'filtro_categoria': filtro_categoria,
        'filtro_puesto': filtro_puesto,
        'buffet_habilitado': config.buffet_habilitado,
        'opiniones': opiniones,
        'opiniones_no_leidas': opiniones_no_leidas,
        'cuentas_corrientes': cuentas_corrientes,
        'cuentas_total_deuda': cuentas_total_deuda,
        'cuentas_total_favor': cuentas_total_favor,
        'mozos': Mozo.objects.all().order_by('nombre'),
        'configuracion': config,
        'sm_local_mode': bool(getattr(settings, 'SM_LOCAL_MODE', False)),
        'salon_habilitado': getattr(config, 'salon_habilitado', True),
        'welcome_image_available': bienvenida_disponible(),
        'welcome_image_url': bienvenida_popup_url(),
        'welcome_images': bienvenida_popup_urls(),
        'ventas_hoy_total': ventas_hoy_total,
        'ventas_hoy_recaudado': ventas_hoy['recaudado'],
        'ventas_hoy_a_cuenta': ventas_hoy_total - ventas_hoy['recaudado'],
        'anulado_salon_hoy': resumen_anulaciones(hoy),
        'dia_resumen': hoy,
        'cobros_por_medio': ventas_hoy['medios'],
        'pedidos_pendientes_count': pedidos_pendientes_count,
        'pedidos_preparacion_count': pedidos_preparacion_count,
        'pedidos_listos_count': pedidos_listos_count,
        'productos_activos_count': productos_activos_count,
        'productos_pausados_count': productos_pausados_count,
    })


def cuentas_ventana_salon(request):
    """Cuentas corrientes embebidas en ventana de Salon: no carga el dashboard completo."""
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    cuentas, total_deuda, total_favor = _preparar_cuentas_corrientes()
    context = {
        'cuentas_corrientes': cuentas,
        'cuentas_total_deuda': total_deuda,
        'cuentas_total_favor': total_favor,
    }
    # La ventana del Salón solicita solo el fragmento; no usar iframes
    # (XFrameOptionsMiddleware de Django bloquea su renderizado).
    template = ('pedidos/_cuentas_panel.html'
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest'
                else 'pedidos/cuentas_ventana.html')
    return render(request, template, context)


def crear_cuenta_corriente(request):
    sin_acceso = _acceso_cuentas(request)
    if sin_acceso is not None:
        return sin_acceso
    if request.method != 'POST':
        return _redirect_tab_cuentas()

    nombre = request.POST.get('nombre', '').strip()
    telefono = request.POST.get('telefono', '').strip()
    nota = request.POST.get('nota', '').strip()
    saldo_inicial = request.POST.get('saldo_inicial', '').strip()
    estado_inicial = request.POST.get('estado_inicial', 'debe')

    if not nombre:
        return _error_cuentas(request, 'Ingresá el nombre de la persona.')
    try:
        texto(nombre, 120)
        texto(telefono, 30)
        texto(nota)
        if estado_inicial not in ('debe', 'favor'):
            raise ValueError('Estado inicial inválido.')
        monto = abs(_decimal_desde_form(saldo_inicial))
        if not monto.is_finite() or monto > Decimal('9999999999.99'):
            raise ValueError('Monto fuera de rango')
    except (InvalidOperation, ValueError):
        return _error_cuentas(request, 'Ingresá un monto inicial válido.')

    with transaction.atomic():
        cuenta = CuentaCorriente.objects.create(nombre=nombre, telefono=telefono, nota=nota)
        if monto > 0:
            if estado_inicial == 'favor':
                monto_final, tipo, descripcion = monto, 'favor', 'Saldo inicial a favor'
            else:
                monto_final, tipo, descripcion = -monto, 'consumo', 'Deuda inicial'
            MovimientoCuentaCorriente.objects.create(
                cuenta=cuenta, tipo=tipo, descripcion=descripcion, monto=monto_final,
            )
    return _ok_cuentas(request, f'Cuenta creada para {cuenta.nombre}.', cuenta.id)




def agregar_movimiento_cuenta(request, cuenta_id):
    sin_acceso = _acceso_cuentas(request)
    if sin_acceso is not None:
        return sin_acceso
    if request.method != 'POST':
        return _redirect_tab_cuentas()

    tipo_form = request.POST.get('tipo', 'consumo')
    descripcion = request.POST.get('descripcion', '').strip()
    try:
        texto(descripcion, 180)
        monto = abs(_decimal_desde_form(request.POST.get('monto', '0')))
    except (InvalidOperation, ValueError):
        return _error_cuentas(request, 'Ingresá un monto válido.', cuenta_id)
    if not monto.is_finite() or monto <= 0 or monto > Decimal('9999999999.99'):
        return _error_cuentas(request, 'El monto debe ser mayor a cero y válido.', cuenta_id)

    if tipo_form == 'consumo':
        monto_final, tipo = -monto, 'consumo'
        descripcion = descripcion or 'Consumo manual'
    elif tipo_form == 'pago':
        monto_final, tipo = monto, 'pago'
        descripcion = descripcion or 'Pago recibido'
    elif tipo_form == 'favor':
        monto_final, tipo = monto, 'favor'
        descripcion = descripcion or 'Dinero a favor'
    elif tipo_form == 'ajuste_debe':
        monto_final, tipo = -monto, 'ajuste'
        descripcion = descripcion or 'Ajuste: debe'
    elif tipo_form == 'ajuste_favor':
        monto_final, tipo = monto, 'ajuste'
        descripcion = descripcion or 'Ajuste: a favor'
    else:
        return _error_cuentas(request, 'Tipo de movimiento inválido.', cuenta_id)

    with transaction.atomic():
        cuenta = get_object_or_404(CuentaCorriente.objects.select_for_update(), id=cuenta_id)
        MovimientoCuentaCorriente.objects.create(
            cuenta=cuenta, tipo=tipo, descripcion=descripcion, monto=monto_final,
        )
    return _ok_cuentas(request, f'Movimiento agregado a {cuenta.nombre}.', cuenta.id)




def eliminar_movimiento_cuenta(request, movimiento_id):
    sin_acceso = _acceso_cuentas(request)
    if sin_acceso is not None:
        return sin_acceso
    if request.method != 'POST':
        return _redirect_tab_cuentas()
    with transaction.atomic():
        # La cuenta se bloquea antes de eliminar, igual que al saldarla.
        movimiento_original = get_object_or_404(MovimientoCuentaCorriente, id=movimiento_id)
        cuenta = get_object_or_404(CuentaCorriente.objects.select_for_update(), pk=movimiento_original.cuenta_id)
        movimiento = get_object_or_404(MovimientoCuentaCorriente, id=movimiento_id, cuenta=cuenta)
        from desktop6e.cuentas_sync import registrar_baja
        registrar_baja(movimiento, 'movimiento')
        movimiento.delete()
    return _ok_cuentas(request, f'Movimiento eliminado de {cuenta.nombre}.', cuenta.id)




def eliminar_cuenta_corriente(request, cuenta_id):
    sin_acceso = _acceso_cuentas(request)
    if sin_acceso is not None:
        return sin_acceso
    if request.method != 'POST':
        return _redirect_tab_cuentas()
    with transaction.atomic():
        cuenta = get_object_or_404(CuentaCorriente.objects.select_for_update(), id=cuenta_id)
        nombre = cuenta.nombre
        from desktop6e.cuentas_sync import registrar_baja
        registrar_baja(cuenta, 'cuenta')
        cuenta.delete()
    return _ok_cuentas(request, f'Cuenta eliminada: {nombre}.', cuenta_id, eliminado=True)



def agregar_producto(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method not in ('GET','POST'):
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    # La categoría Salon siempre debe existir para los productos internos del POS.
    Categoria.objects.get_or_create(nombre='Salon')

    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES)

        if form.is_valid():
            producto_nuevo = form.save()
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({
                    'status': 'ok',
                    'mensaje': 'Producto agregado correctamente.',
                    'producto': {
                        'id': producto_nuevo.pk,
                        'codigo': producto_nuevo.codigo_rapido or str(producto_nuevo.pk),
                        'nombre': producto_nuevo.nombre,
                        'precio': str(producto_nuevo.precio),
                        'disponible': producto_nuevo.disponible,
                        'es_salon': producto_nuevo.categoria.nombre == 'Salon',
                    },
                })
            messages.success(
                request,
                'Producto guardado. Podés cargar otro sin salir de esta pantalla.'
            )

            # Después de guardar vuelve al mismo formulario vacío.
            # Esto agiliza la carga de varios productos seguidos.
            if request.GET.get('embed') == '1':
                return redirect(reverse('pedidos:agregar_producto') + '?embed=1')
            return redirect('pedidos:agregar_producto')
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            errores = [f'{campo}: {msg}' for campo, mensajes in form.errors.items() for msg in mensajes]
            return JsonResponse({'status': 'error', 'mensaje': ' | '.join(errores) or 'Revisá los campos.'}, status=400)
    else:
        form = ProductoForm()

    return render(request, 'pedidos/formulario_producto.html', {
        'form': form,
        'accion': 'Agregar Nuevo Producto'
    })


def editar_producto(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method not in ('GET','POST'):
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    Categoria.objects.get_or_create(nombre='Salon')
    producto = get_object_or_404(Producto, id=producto_id)
    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES, instance=producto)
        if form.is_valid():
            form.save()
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'ok', 'producto': {'id': producto.pk, 'nombre': producto.nombre}})
            return redirect('pedidos:panel_control')
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            errores = []
            for campo, mensajes in form.errors.items():
                for mensaje in mensajes:
                    errores.append(f'{campo}: {mensaje}')
            return JsonResponse({
                'status': 'error',
                'mensaje': ' | '.join(errores) or 'Revisá los datos del producto.'
            }, status=400)
    else:
        form = ProductoForm(instance=producto)
    return render(request, 'pedidos/formulario_producto.html', {
        'form': form,
        'accion': f'Editar: {producto.nombre}',
        'producto': producto
    })


def eliminar_producto(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    get_object_or_404(Producto, id=producto_id).delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')
def editar_precio(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    if request.method == 'POST':
        prod = get_object_or_404(Producto, id=producto_id)
        precio_limpio = request.POST.get('precio', '').replace(',', '.')
        try:
            valor = Decimal(precio_limpio)
            if not valor.is_finite() or not Decimal('0') <= valor <= Decimal('99999999.99') or valor != valor.quantize(Decimal('.01')):
                raise ValueError
        except (InvalidOperation, ValueError):
            return JsonResponse({'status':'error','mensaje':'Precio inválido'}, status=400)
        prod.precio = valor
        prod.save(update_fields=['precio'])
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')
def cambiar_estado_puesto(request, puesto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    puesto = get_object_or_404(PuntoVenta, id=puesto_id)
    puesto.abierto = not puesto.abierto
    puesto.save()
    return JsonResponse({'esta_abierto': puesto.abierto})
def cambiar_disponibilidad(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    prod = get_object_or_404(Producto, id=producto_id)
    prod.disponible = not prod.disponible
    prod.save()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok', 'disponible': prod.disponible})
    return redirect('pedidos:panel_control')
def eliminar_pedido(request, pedido_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    with transaction.atomic():
        pedido = get_object_or_404(Pedido.objects.select_for_update(), id=pedido_id)
        if (pedido.archivado_ventas or pedido.estado != 'pendiente' or pedido.mercado_pago_id
                or (pedido.nombre_cliente or '').upper().startswith('POS SALON')
                or hasattr(pedido, 'checkout_online')):
            return JsonResponse({'status': 'error', 'mensaje': 'Usá Cancelar pedido para conservar su historial.'}, status=409)
        pedido.delete()
    return redirect('pedidos:panel_control')


def eliminar_item_pedido(request, item_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    with transaction.atomic():
        previo = get_object_or_404(DetallePedido, pk=item_id)
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=previo.pedido_id)
        item = get_object_or_404(DetallePedido, pk=item_id, pedido=pedido)
        if (pedido.archivado_ventas or pedido.estado != 'pendiente' or pedido.mercado_pago_id
                or (pedido.nombre_cliente or '').upper().startswith('POS SALON')
                or hasattr(pedido, 'checkout_online')):
            return JsonResponse({'status': 'error', 'mensaje': 'No se modifica un pedido con un importe confirmado para pago.'}, status=409)
        item.delete()
        nuevo_total = sum((i.cantidad * i.precio_unitario) for i in pedido.items.all())
        if nuevo_total == 0:
            pedido.delete()
        else:
            pedido.total = nuevo_total
            pedido.save(update_fields=['total'])
    return redirect('pedidos:panel_control')


def actualizar_producto_puestos(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    producto = get_object_or_404(Producto, id=producto_id)
    try:
        ids = {entero(valor) for valor in request.POST.getlist('puestos')}
    except ValueError:
        return JsonResponse({'status': 'error', 'mensaje': 'Mostrador inválido.'}, status=400)
    puestos = list(PuntoVenta.objects.filter(pk__in=ids))
    if len(puestos) != len(ids):
        return JsonResponse({'status': 'error', 'mensaje': 'Un mostrador ya no existe.'}, status=400)
    producto.puntos_venta.set(puestos)
    return redirect('pedidos:panel_control')
def cambiar_estado_pedido(request, pedido_id, nuevo_estado):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    from .checkout_online import actor_panel

    respuesta = cambiar_estado_pedido_operativo(pedido_id, nuevo_estado, actor_panel(request))
    if respuesta.status_code != 200 or request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return respuesta
    return redirect(reverse('pedidos:panel_control', query={'tab': 'pedidos'}))


def cambiar_estado_pedido_operativo(pedido_id, nuevo_estado, actor, pedidos=None):
    # El panel y las cajas vinculadas comparten las mismas validaciones y bloqueo.
    if nuevo_estado not in ('pendiente','preparacion','listo','entregado','cancelado','rechazado'):
        return JsonResponse({'status':'error','mensaje':'Estado inválido'}, status=400)
    with transaction.atomic():
        disponibles = pedidos if pedidos is not None else Pedido.objects.all()
        pedido = get_object_or_404(disponibles.select_for_update(of=('self',)), id=pedido_id)
        registro_salon = ((pedido.nombre_cliente or '').upper().startswith('POS SALON')
                          or pedido.tipo_pago == 'ticket_salon_temporal')
        entrega_de_archivado = nuevo_estado == 'entregado' and pedido.estado in ('listo', 'entregado')
        if registro_salon:
            return JsonResponse({'status': 'error', 'mensaje': 'Esta operación se gestiona desde Salón/POS.'}, status=409)
        if pedido.archivado_ventas and not entrega_de_archivado:
            return JsonResponse({'status': 'error', 'mensaje': 'La venta ya está archivada y su historial está protegido.'}, status=409)
        if nuevo_estado in ('cancelado', 'entregado') and hasattr(pedido, 'mesa_qr'):
            return JsonResponse({'status': 'error', 'mensaje': 'Gestioná el pedido desde la cuenta de la mesa.'}, status=409)
        if pedido.estado == 'pendiente_confirmacion' or nuevo_estado == 'rechazado':
            from .checkout_online import decidir_efectivo

            if not decidir_efectivo(pedido, nuevo_estado, actor):
                return JsonResponse({'status': 'error', 'mensaje': 'El pedido no admite esa decisión.'}, status=409)
            return JsonResponse({'status': 'ok', 'estado': nuevo_estado})
        pago_pendiente = (pedido.tipo_pago in ('mercadopago', 'nave')
                          and pedido.estado in ('pendiente', 'pago_rechazado') and not pedido.mercado_pago_id)
        if pedido.estado in ('cancelado', 'entregado', 'rechazado') and pedido.estado != nuevo_estado:
            return JsonResponse({'status': 'error', 'mensaje': 'El pedido ya está cerrado.'}, status=409)
        if hasattr(pedido, 'checkout_online') and pedido.estado != nuevo_estado:
            siguientes = {'pendiente': ('cancelado',), 'pago_rechazado': ('cancelado',),
                          'preparacion': ('listo', 'cancelado'), 'listo': ('entregado', 'cancelado')}
            if nuevo_estado not in siguientes.get(pedido.estado, ()):
                return JsonResponse({'status': 'error', 'mensaje': 'El pedido no admite ese cambio de estado.'}, status=409)
        if nuevo_estado == 'cancelado' and pedido.tipo_pago == 'mercadopago' and not hasattr(pedido, 'para_llevar'):
            if pedido.mercado_pago_id:
                return JsonResponse({'status': 'error', 'mensaje':
                                     'Este pedido ya está cobrado. Revisá el pago en Mercado Pago.'}, status=409)
            if pago_pendiente:
                from entregas_r25.mp_credenciales import credenciales, credenciales_por_api
                from .pagos_seguros_r23 import cerrar_checkout_sin_cobro

                impedimento = cerrar_checkout_sin_cobro(pedido, credenciales() or credenciales_por_api())
                if impedimento:
                    mensaje, codigo = impedimento
                    return JsonResponse({'status': 'error', 'mensaje': mensaje}, status=codigo)
        if pago_pendiente and nuevo_estado not in ('pendiente', 'cancelado'):
            return JsonResponse({'status':'error','mensaje':'Pago pendiente de confirmación'}, status=409)
        if (nuevo_estado == 'entregado' and pedido.estado != 'entregado'
                and pedido.tipo_entrega == 'para_llevar' and hasattr(pedido, 'para_llevar')):
            from .para_llevar import impedimento_entrega

            if mensaje := impedimento_entrega(pedido, request):
                return JsonResponse({'status': 'error', 'mensaje': mensaje}, status=409)
        if pedido.estado != nuevo_estado:
            estado_anterior = pedido.estado
            campos = ['estado']
            pedido.estado = nuevo_estado
            if nuevo_estado == 'preparacion':
                pedido.impreso_caja = False
                campos.append('impreso_caja')
                cache.delete(f'solo_cuenta_{pedido.id}')
            pedido.save(update_fields=campos)
            if nuevo_estado == 'cancelado' and estado_anterior in ('preparacion', 'listo'):
                from sterak_modules.authorization import allowed
                from sterak_modules.stock import register_cancellation, sale_identity
                if allowed('stock.write'):
                    register_cancellation(f'Anulación pedido {pedido.pk}', uuid.uuid5(sale_identity(), f'pedido:{pedido.pk}'),
                                          pedido.items.values_list('producto_id', 'cantidad'), order_id=pedido.pk)
            if (pedido.tipo_pago == 'efectivo' and not hasattr(pedido, 'para_llevar')
                    and ((pedido.tipo_entrega != 'mesa' and nuevo_estado == 'listo')
                         or (nuevo_estado == 'entregado' and (estado_anterior != 'listo' or pedido.tipo_entrega == 'mesa')))):
                from sterak_modules.stock import register_sale
                register_sale(pedido)
    return JsonResponse({'status': 'ok', 'estado': nuevo_estado})


def eliminar_todo_historial(request):
    # Compatibility for old bookmarked route: NEVER delete order history on GET.
    # Reset uses a POST+CSRF+explicit confirmation, keeping originals for audit.
    return reiniciar_historial_ventas(request)



# ==========================================================================
# MOZOS / PERSONAL DE SALÓN
# ==========================================================================

def agregar_mozo(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    nombre = request.POST.get('nombre', '').strip()
    if len(nombre) < 2 or len(nombre) > 100 or '\x00' in nombre:
        return JsonResponse({'status': 'error', 'mensaje': 'Ingresá un nombre válido.'}, status=400)

    if Mozo.objects.filter(nombre__iexact=nombre).exists():
        return JsonResponse({'status': 'error', 'mensaje': 'Ese mozo ya está cargado.'}, status=400)

    mozo = Mozo.objects.create(nombre=nombre[:100])

    return JsonResponse({
        'status': 'ok',
        'mozo': {
            'id': mozo.id,
            'nombre': mozo.nombre,
            'eliminar_url': f'/dashboard/mozo/{mozo.id}/eliminar/'
        }
    })




def eliminar_mozo(request, mozo_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    mozo = get_object_or_404(Mozo, id=mozo_id)
    nombre = mozo.nombre
    mozo.delete()

    return JsonResponse({'status': 'ok', 'nombre': nombre})




# ==========================================================================
# OPINIONES PRIVADAS DE CLIENTES
# ==========================================================================

def enviar_opinion(request):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    mesa = request.POST.get('mesa', '').strip()
    nombre = request.POST.get('nombre', '').strip()
    mozo = request.POST.get('mozo', '').strip()
    mensaje = request.POST.get('mensaje', '').strip()

    try:
        texto(mesa, 20)
        texto(nombre, 100)
        texto(mozo, 100)
        texto(mensaje, 1000)
    except ValueError:
        return JsonResponse({'status': 'error', 'mensaje': 'Revisá los datos de la opinión.'}, status=400)
    if not mesa:
        return JsonResponse({'status': 'error', 'mensaje': 'Ingresá el número de mesa.'}, status=400)
    if not nombre:
        return JsonResponse({'status': 'error', 'mensaje': 'Ingresá tu nombre.'}, status=400)
    if not mozo:
        return JsonResponse({'status': 'error', 'mensaje': 'Indicá qué mozo te atendió.'}, status=400)
    if len(mensaje) < 3:
        return JsonResponse({'status': 'error', 'mensaje': 'Escribí tu opinión para poder enviarla.'}, status=400)

    OpinionCliente.objects.create(
        tipo='atencion',
        mensaje=mensaje[:1000],
        mesa=mesa[:20],
        nombre=nombre[:100],
        mozo=mozo[:100]
    )

    return JsonResponse({'status': 'ok'})


def marcar_opinion_leida(request, opinion_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    opinion = get_object_or_404(OpinionCliente, id=opinion_id)
    opinion.leida = True
    opinion.save(update_fields=['leida'])
    return JsonResponse({'status': 'ok'})


def eliminar_opinion(request, opinion_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    opinion = get_object_or_404(OpinionCliente, id=opinion_id)
    opinion.delete()
    return JsonResponse({'status': 'ok'})

# ==========================================================================
# MÓDULO 5: API PARA LA TICKETERA LOCAL (IMPRESORA) Y PANTALLA ESTADO
# ==========================================================================

def _opcion_sin_precio_cocina(texto):
    """Quita SOLO modificadores de importe del menú, sin perder variantes o puntos.

    Ej.: 'Napolitana (+2500)' -> 'Napolitana'. No cambia el precio real
    guardado en DetallePedido ni las opciones mostradas al operador/caja.
    """
    import re
    return re.sub(r'\s*\(\s*[+-]\s*\$?\s*\d+(?:[.,]\d{1,2})?\s*\)', '',
                  str(texto or '')).strip()


def api_pedidos_pendientes(request):
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    ticketera = _token_ticketera_valido(request)
    if not (request.session.get('dashboard_auth') or ticketera):
        return JsonResponse({'status': 'error', 'mensaje': 'Sin autorización de impresión'}, status=403)
    pedidos_nuevos = Pedido.objects.filter(
        Q(estado__in=['preparacion', 'listo']) | Q(estado='pendiente', tipo_pago='efectivo'),
        impreso_caja=False
    ).exclude(punto_venta__slug=FOODTRUCK).prefetch_related('items__producto__categoria').select_related('para_llevar', 'checkout_online')
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        from desktop6d.models import ImpresionLocal6D
        gestionados = ImpresionLocal6D.objects.filter(tipo='pedido').exclude(comanda_b64='').values('referencia_id')
        pedidos_nuevos = pedidos_nuevos.exclude(pk__in=gestionados)
    from entregas_r25.pagos import descuento_ticket_activo
    from .comandas_online import destino_item

    oferta_efectivo = descuento_ticket_activo()
    data = []
    for p in pedidos_nuevos:
        es_para_llevar = p.tipo_entrega == 'para_llevar'
        moderno = hasattr(p, 'checkout_online') and not cache.get(f'solo_cuenta_{p.pk}')
        if moderno and ticketera and request.headers.get('X-Ticketera-Protocolo') != '2':
            continue
        items_cocina = []
        items_barra = []
        items_caja = []
        for item in p.items.all():
            detalle_texto = item.producto.nombre if item.producto else 'Producto'
            ops = []
            if getattr(item, 'variante_elegida', None): ops.append(item.variante_elegida)
            if getattr(item, 'guarnicion_elegida', None): ops.append(item.guarnicion_elegida)
            if getattr(item, 'punto_coccion_elegido', None): ops.append(f"Punto: {item.punto_coccion_elegido}")
            if getattr(item, 'relleno_elegido', None): ops.append(f"Relleno: {item.relleno_elegido}")
            if getattr(item, 'salsa_elegida', None): ops.append(f"Salsa: {item.salsa_elegida}")
            if getattr(item, 'adicional_elegido', None): ops.append(f"Extra: {item.adicional_elegido}")
            if getattr(item, 'hielo_elegido', None): ops.append(f"Hielo: {item.hielo_elegido}")
            texto_opciones = f" ({' | '.join(ops)})" if ops else ""
            descripcion_completa = f"{item.cantidad}x {detalle_texto}{texto_opciones}"
            subtotal_item = item.cantidad * item.precio_unitario
            items_caja.append({
                'descripcion': descripcion_completa,
                'subtotal': f"${subtotal_item:.2f}"
            })
            # La comanda de preparación NO transporta importes. Los números
            # entre paréntesis son suplementos del menú, no instrucciones para cocina.
            ops_cocina = [_opcion_sin_precio_cocina(op) for op in ops]
            ops_cocina = [op for op in ops_cocina if op]
            item_data = {'nombre': detalle_texto + (f" ({' | '.join(ops_cocina)})" if ops_cocina else ''),
                         'cantidad': item.cantidad, 'plato': detalle_texto,
                         'opciones': ops_cocina,
                         'aviso_celiaco': bool(item.aviso_celiaco)}
            if destino_item(p, item) == 'barra':
                items_barra.append(item_data)
            else:
                items_cocina.append(item_data)
        hora_pedido = localtime(p.fecha_creacion).strftime('%H:%M')
        alerta_celiaco = any(i['aviso_celiaco'] for i in (items_cocina + items_barra))
        notas_llevar = ''
        if es_para_llevar:
            meta = getattr(p, 'para_llevar', None)
            notas_llevar = meta.observaciones if meta else ''
        es_ticket_salon = (p.tipo_pago == 'ticket_salon_temporal')
        es_solo_cuenta = cache.get(f'solo_cuenta_{p.id}') or es_ticket_salon
        if es_solo_cuenta:
            items_cocina = []
            items_barra = []
            imprimir_cobro = True
        elif p.tipo_pago == 'efectivo' and p.estado == 'pendiente':
            items_cocina = []
            items_barra = []
            imprimir_cobro = True
        else:
            imprimir_cobro = False
        nombre_final = p.nombre_cliente or "Sin Nombre"
        if getattr(p, 'mozo', ''):
            nombre_final += f" · Mozo: {p.mozo}"
        if p.telefono_cliente:
            nombre_final += f" (Tel: {p.telefono_cliente})"
        data.append({
            'id': p.id,
            'protocolo_comanda': 2 if moderno else 1,
            'hora': hora_pedido,
            'cliente': nombre_final,
            'notas': notas_llevar,
            'alerta_celiaco': alerta_celiaco,
            'entrega': p.tipo_entrega.upper() if p.tipo_entrega else "MOSTRADOR",
            'modalidad': getattr(getattr(p,'entrega_r25',None),'modalidad',''),
            'mesa': p.numero_mesa if p.numero_mesa else '-',
            # La ticketera imprime MOZO con pedido['mozo']. Sin este campo
            # usaba siempre su valor de respaldo "CAJA", aunque la mesa
            # tuviera un mozo seleccionado y guardado en la base.
            'mozo': str(getattr(p, 'mozo', '') or '').strip(),
            'pago': ('NO PAGADO' if p.tipo_pago == 'pendiente_para_llevar' else p.tipo_pago.upper() if p.tipo_pago else 'EFECTIVO'),
            'total': f"${p.total:.2f}",
            'oferta_efectivo': es_ticket_salon and oferta_efectivo,
            'imprimir_ticket_cobro': imprimir_cobro,
            'items_caja': items_caja,
            'items_cocina': items_cocina,
            'items_barra': items_barra
        })
    return JsonResponse({'status': 'ok', 'pedidos': data})


@csrf_exempt
@require_POST
def api_comanda_online(request, pedido_id):
    if not _token_ticketera_valido(request):
        return JsonResponse({'error': 'Sin autorización de impresión.'}, status=403)
    from .comandas_online import comanda

    datos, codigo = comanda(pedido_id, request.POST.get('destino'), request.POST.get('accion'),
                           request.POST.get('reserva', ''))
    return JsonResponse(datos, status=codigo)


@csrf_exempt
def api_marcar_impreso(request, pedido_id):
    # Agente autenticado por token; sesión de navegador siempre con CSRF.
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    if _token_ticketera_valido(request):
        return _marcar_impreso_autorizado(request, pedido_id)
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Sin autorización de impresión'}, status=403)
    from django.views.decorators.csrf import csrf_protect
    return csrf_protect(_marcar_impreso_autorizado)(request, pedido_id)


def _marcar_impreso_autorizado(request, pedido_id):
    try:
        pedido = Pedido.objects.get(id=pedido_id)
        if pedido.estado in Pedido.ESTADOS_SIN_COCINA or (
                pedido.estado == 'pendiente' and pedido.tipo_pago == 'mercadopago'):
            return JsonResponse({'status': 'error', 'mensaje': 'El pedido todavía no admite impresión.'}, status=409)
        if hasattr(pedido, 'checkout_online') and not cache.get(f'solo_cuenta_{pedido_id}'):
            return JsonResponse({'status': 'error', 'mensaje': 'Confirmá cada destino de la comanda online.'}, status=409)
        if getattr(settings, 'STERAK_DESKTOP_MODE', False):
            from desktop6d.models import ImpresionLocal6D
            if ImpresionLocal6D.objects.filter(tipo='pedido', referencia_id=pedido_id).exclude(comanda_b64='').exists():
                return JsonResponse({'status':'error','mensaje':'Comanda gestionada por el agente local por destino.'}, status=409)
        # Los pedidos creados por el POS de Salón se usan únicamente como
        # cola de impresión y no deben aparecer en historial/cierre de caja.
        if pedido.tipo_pago == 'ticket_salon_temporal':
            # SANMARTIN_V150_ESTADO_TICKET: estado persistente en PostgreSQL.
            # El ticket temporal NO es una venta; los reportes ya lo excluyen.
            # No se borra para permitir verificar cuándo la ticketera confirmó.
            pedido.impreso_caja = True
            pedido.save(update_fields=['impreso_caja'])
            cache.delete(f'solo_cuenta_{pedido_id}')
            return JsonResponse({'status': 'ok'})
        pedido.impreso_caja = True
        pedido.save(update_fields=['impreso_caja'])
        cache.delete(f'solo_cuenta_{pedido_id}')
        return JsonResponse({'status': 'ok'})
    except Pedido.DoesNotExist:
        return JsonResponse({'status': 'error', 'mensaje': 'Pedido no encontrado'})


@never_cache
def estado_pedido_api(request, pedido_id):
    try:
        pedido = _pedido_visible(request, pedido_id)
        return JsonResponse({
            'success': True,
            'estado': pedido.estado,
            'tipo_entrega': pedido.tipo_entrega,
            'tipo_pago': pedido.tipo_pago
        })
    except Pedido.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Pedido no encontrado'})
@never_cache
def seguimiento_pedido(request, pedido_id, retorno_mp=False):
    from entregas_r25.mp_credenciales import credenciales, credenciales_por_api
    from .checkout_online import datos_whatsapp

    pedido = _pedido_visible(request, pedido_id)
    consultar = (pedido.estado in ('pendiente', 'pago_rechazado') and pedido.tipo_pago == 'mercadopago'
                 and not pedido.archivado_ventas and bool(credenciales() or credenciales_por_api()))
    meta = getattr(pedido, 'checkout_online', None)
    whatsapp = datos_whatsapp(pedido, meta.whatsapp) if meta and pedido.estado == 'pendiente_confirmacion' else {}
    return render(request, 'pedidos/seguimiento.html', {
        'multimedia_carta': multimedia_mostrador(pedido.punto_venta),
        'pedido': pedido, 'consultar_pago_mp': consultar, 'verificar_al_volver': consultar and retorno_mp,
        'checkout_para_reintentar': bool(meta and pedido.tipo_pago == 'mercadopago' and pedido.estado == 'pendiente'),
        **whatsapp,
    })

def actualizar_configuracion(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado. Volvé a iniciar sesión en el panel.'}, status=403)

    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    # Acepta FormData normal y también JSON por si el navegador no manda bien el form.
    if request.POST:
        campo = request.POST.get('campo', '').strip()
        valor = request.POST.get('valor', '').strip()
    else:
        try:
            payload = objeto_json(request.body or b'{}')
        except ValueError:
            return JsonResponse({'status': 'error', 'mensaje': 'Datos inválidos.'}, status=400)
        campo = str(payload.get('campo', '')).strip()
        valor = str(payload.get('valor', '')).strip()

    from sterak_modules.authorization import operational_access
    access = operational_access(request)
    if ((campo in {'buffet_habilitado', 'descuento_efectivo_activo', 'descuento_efectivo_porcentaje'}
         and not access['sterak_pedidos']) or (campo == 'salon_habilitado' and not access['sterak_salon'])):
        return JsonResponse({'status': 'error', 'mensaje': 'Función no incluida en tu plan.'}, status=403)
    # El estado online se cambia SOLO desde el panel por decision manual.
    # No permitir reactivar el cierre programado mediante llamadas antiguas.
    if campo in {'cierre_automatico_activo', 'hora_cierre'}:
        return JsonResponse({'status': 'error', 'mensaje': 'El cierre automatico esta deshabilitado: los pedidos se pausan solo manualmente.'}, status=400)
    if campo == 'buffet_habilitado' and getattr(settings, 'SM_LOCAL_MODE', False):
        return JsonResponse({'status': 'error', 'mensaje': 'El estado de pedidos web se cambia solamente desde el panel de Render, no en la caja local.'}, status=409)

    config = obtener_configuracion()

    campos_booleanos = {
        'buffet_habilitado',
        'descuento_efectivo_activo',
        'mostrar_promociones',
        'mostrar_opiniones',
        'mostrar_google_reviews',
        'mostrar_bienvenida',
        'salon_habilitado',
    }

    campos_actualizados = []

    if campo in campos_booleanos:
        afirmativos = {'1', 'true', 'on', 'yes', 'si', 'sí'}
        negativos = {'0', 'false', 'off', 'no'}
        if valor.lower() not in afirmativos | negativos:
            return JsonResponse({'status': 'error', 'mensaje': 'Estado inválido.'}, status=400)
        setattr(config, campo, valor.lower() in afirmativos)
        campos_actualizados.append(campo)

    elif campo == 'descuento_efectivo_porcentaje':
        try:
            config.descuento_efectivo_porcentaje = entero(valor, minimo=0, maximo=99)
        except (TypeError, ValueError):
            return JsonResponse({'status': 'error', 'mensaje': 'Ingresá un porcentaje válido.'}, status=400)
        campos_actualizados.append(campo)

    else:
        return JsonResponse({'status': 'error', 'mensaje': 'Configuración no permitida.'}, status=400)

    # Ningun proceso automatico altera buffet_habilitado.
    config.save(update_fields=campos_actualizados)
    config.refresh_from_db()

    if campo == 'hora_cierre':
        valor_respuesta = config.hora_cierre.strftime('%H:%M') if config.hora_cierre else ''
    else:
        valor_respuesta = getattr(config, campo)

    return JsonResponse({
        'status': 'ok',
        'mensaje': 'Configuración guardada.',
        'campo': campo,
        'valor': valor_respuesta,
        'buffet_habilitado': config.buffet_habilitado,
        'descuento_efectivo_activo': config.descuento_efectivo_activo,
        'descuento_efectivo_porcentaje': config.descuento_efectivo_porcentaje,
        'cierre_automatico_activo': False,
        'hora_cierre': config.hora_cierre.strftime('%H:%M') if config.hora_cierre else '',
        'mostrar_promociones': config.mostrar_promociones,
        'mostrar_opiniones': config.mostrar_opiniones,
        'mostrar_google_reviews': config.mostrar_google_reviews,
        'mostrar_bienvenida': config.mostrar_bienvenida,
        'salon_habilitado': config.salon_habilitado,
    })




def subir_popup_bienvenida(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')

    if request.method != 'POST':
        return redirect('pedidos:panel_control')

    archivos = request.FILES.getlist('popup_bienvenida')

    if not archivos:
        messages.error(request, 'Seleccioná una o más imágenes para el popup.')
        return redirect('pedidos:panel_control')

    carpeta_popup = carpeta_popup_bienvenida()

    def slot_ocupado(slot):
        # Revisa por existencia real del archivo, no solo por la lista precargada.
        # Así, si ya existe bienvenida_popup_1.png, nunca se pisa al subir otra foto.
        for extension in POPUP_BIENVENIDA_EXTS:
            ruta_slot = os.path.join(
                carpeta_popup,
                f'bienvenida_popup_{slot}.{extension}'
            )
            if os.path.exists(ruta_slot):
                return True

        # Compatibilidad con el nombre viejo bienvenida_popup.ext.
        if slot == 1:
            for extension in POPUP_BIENVENIDA_EXTS:
                ruta_vieja = os.path.join(
                    carpeta_popup,
                    f'bienvenida_popup.{extension}'
                )
                if os.path.exists(ruta_vieja):
                    return True

        return False

    def proximo_slot_libre():
        for slot in range(1, POPUP_BIENVENIDA_MAX + 1):
            if not slot_ocupado(slot):
                return slot
        return None

    # Validamos cantidad y contenido real antes de escribir.
    if len(archivos) > POPUP_BIENVENIDA_MAX or len(archivos) > sum(not slot_ocupado(slot) for slot in range(1, POPUP_BIENVENIDA_MAX+1)):
        messages.error(request, 'No hay espacio para esa cantidad de imágenes.')
        return redirect('pedidos:panel_control')
    from .media_segura_r24 import validar_imagen
    for archivo in archivos:
        try:
            validar_imagen(archivo, archivo.name, max_bytes=5*1024*1024)
        except ValueError:
            messages.error(request, 'Imagen inválida o demasiado grande.')
            return redirect('pedidos:panel_control')
        extension = os.path.splitext(archivo.name)[1].lower().replace('.', '')

        if extension not in set(POPUP_BIENVENIDA_EXTS):
            messages.error(request, 'Usá imágenes JPG, PNG o WEBP.')
            return redirect('pedidos:panel_control')

        if archivo.size > 5 * 1024 * 1024:
            messages.error(request, 'Cada imagen no puede pesar más de 5 MB.')
            return redirect('pedidos:panel_control')

    guardadas = 0

    for archivo in archivos:
        slot = proximo_slot_libre()

        if not slot:
            messages.error(
                request,
                f'Ya tenés {POPUP_BIENVENIDA_MAX} imágenes. Eliminá una antes de subir otra.'
            )
            return redirect('pedidos:panel_control')

        extension = os.path.splitext(archivo.name)[1].lower().replace('.', '')
        nombre_final = f'bienvenida_popup_{slot}.{extension}'
        ruta_final = os.path.join(carpeta_popup, nombre_final)

        # Importante: no borramos ni reemplazamos imágenes anteriores.
        # Solo guardamos en un slot vacío.
        with open(ruta_final, 'xb') as destino:
            for chunk in archivo.chunks():
                destino.write(chunk)

        guardadas += 1

    config = obtener_configuracion()
    config.mostrar_bienvenida = True
    config.save(update_fields=['mostrar_bienvenida'])

    messages.success(
        request,
        f'{guardadas} imagen/es agregada/s al popup. Las anteriores se mantienen.'
    )
    return redirect('pedidos:panel_control')


def eliminar_popup_bienvenida(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')

    if request.method != 'POST':
        return redirect('pedidos:panel_control')

    nombre_archivo = request.POST.get('archivo', '').strip()

    if nombre_archivo:
        limpiar_popup_bienvenida_media(nombre_archivo)
        messages.success(request, 'Imagen del popup eliminada.')
    else:
        limpiar_popup_bienvenida_media()
        messages.success(request, 'Todas las imágenes del popup fueron eliminadas.')

    config = obtener_configuracion()
    config.mostrar_bienvenida = bienvenida_disponible()
    config.save(update_fields=['mostrar_bienvenida'])

    return redirect('pedidos:panel_control')


def cambiar_estado_global(request):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    config = obtener_configuracion()
    config.buffet_habilitado = not config.buffet_habilitado
    config.save()
    return redirect('pedidos:panel_control')
def ticket_mesa(request, pedido_id):
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'})
    pedido = get_object_or_404(Pedido, id=pedido_id)
    if pedido.estado in Pedido.ESTADOS_SIN_COCINA or (
            pedido.estado == 'pendiente' and pedido.tipo_pago == 'mercadopago'):
        return JsonResponse({'status': 'error', 'mensaje': 'El pedido todavía no admite impresión.'}, status=409)
    if hasattr(pedido, 'checkout_online') and not pedido.impreso_caja:
        return JsonResponse({'status': 'error', 'mensaje': 'Primero debe salir la comanda de cocina.'}, status=409)
    cache.set(f'solo_cuenta_{pedido.id}', True, timeout=120)
    pedido.impreso_caja = False
    pedido.save(update_fields=['impreso_caja'])
    return JsonResponse({'status': 'ok'})
# ==========================================================================
# MÓDULO 6: BACKUP
# ==========================================================================

@never_cache
def descargar_backup_secreto(request):
    from marca.views import autorizado
    from django.http import FileResponse
    from tempfile import TemporaryDirectory, SpooledTemporaryFile
    from pathlib import Path
    if not autorizado(request):
        raise Http404('Respaldo no disponible.')
    if request.method != 'GET':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    salida = SpooledTemporaryFile(max_size=8*1024*1024, mode='w+b')
    try:
        # Archivos temporales aislados por solicitud. No dejar respaldos
        # persistentes en el directorio de código ni servir claves fiscales.
        with TemporaryDirectory(prefix='sf-backup-') as temp:
            ruta = Path(temp) / 'backup.json'
            with ruta.open('w', encoding='utf-8') as handle:
                call_command('dumpdata', 'pedidos', indent=4, stdout=handle)
            with tarfile.open(fileobj=salida, mode='w:gz') as tar:
                tar.add(ruta, arcname='backup.json')
                media = Path(settings.MEDIA_ROOT)
                if media.is_dir():
                    tar.add(media, arcname='media', recursive=True)
        salida.seek(0)
        response = FileResponse(salida, as_attachment=True, filename='backup_buffet_completo.tar.gz',
                                content_type='application/gzip')
        response['Cache-Control'] = 'private, no-store'
        return response
    except Exception:
        salida.close()
        logging.getLogger(__name__).warning('No se pudo generar el respaldo de pedidos')
        raise Http404('Respaldo no disponible.')


# ==========================================================================
# MÓDULO 7: CIERRE DE CAJA Y ESTADÍSTICAS POR MOSTRADOR
# ==========================================================================

def api_resumen_ventas(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)

    from .ventas_jornada import resumen_cajas, ventas_registradas

    resumen = resumen_cajas()
    detalles = (DetallePedido.objects.filter(pedido__in=ventas_registradas())
                .values('pedido__punto_venta__slug', 'producto__nombre')
                .annotate(cantidad=Sum('cantidad')).order_by('-cantidad', 'producto__nombre'))
    productos = {}
    for detalle in detalles:
        slug = detalle['pedido__punto_venta__slug'] or 'menu'
        productos.setdefault(slug, []).append({
            'nombre': detalle['producto__nombre'] or 'Producto eliminado',
            'cantidad': detalle['cantidad'],
        })
    return JsonResponse({
        'status': 'ok', 'gran_total': float(resumen['total']),
        'mostradores': [{
            'nombre': caja['nombre'], 'total_ventas': float(caja['total']),
            'cantidad_pedidos': caja['cantidad'], 'efectivo': float(caja['efectivo']),
            'mercadopago': float(caja['por_medio'].get('mercadopago', 0)),
            'debito': float(caja['por_medio'].get('debito', 0)),
            'productos': productos.get(slug, []),
        } for slug, caja in resumen['cajas'].items()],
    })


from .salon_csv import leer_catalogo_salon, importar_catalogo_salon, ErrorCatalogoSalon


# SAN MARTIN - SALON POS UNIFICADO + COBRO A CUENTA + IMPRESION

def imprimir_ticket_salon(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'El módulo Salón / Mesas está desactivado.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    try:
        payload = objeto_json(request.body)
        mesa = str(entero(payload.get('mesa'), maximo=200))
        mozo = texto(payload.get('mozo') or '', 100).strip()
        items = payload.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= 250:
            raise ValueError('Ingresá entre 1 y 250 productos para imprimir.')
        total = Decimal('0.00')
        detalles = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('Producto inválido.')
            pid = entero(item.get('producto_id', 0) if item.get('producto_id') not in (None, '') else 0, minimo=0)
            codigo = texto(str(item.get('codigo') or '').strip(), 80)
            cantidad = entero(item.get('cantidad', 1), maximo=1000)
            producto = Producto.objects.filter(pk=pid).first() if pid else None
            if producto is None and codigo:
                candidatos = list(Producto.objects.filter(codigo_rapido=codigo)[:2])
                if len(candidatos) > 1:
                    raise ValueError('El código de producto es ambiguo.')
                producto = candidatos[0] if candidatos else None
            if producto is None and not pid and codigo.isascii() and codigo.isdecimal():
                producto = Producto.objects.filter(pk=entero(codigo)).first()
            if producto is None:
                raise ValueError('Un producto ya no está en el catálogo.')
            precio = Decimal(str(item.get('precio', producto.precio)))
            if (not precio.is_finite() or not 0 <= precio <= Decimal('99999999.99')
                    or precio != precio.quantize(Decimal('.01'))):
                raise ValueError('Precio de ticket inválido.')
            total += precio * cantidad
            if total > Decimal('99999999.99'):
                raise ValueError('Importe del ticket fuera de rango.')
            detalles.append((producto, cantidad, precio))

        with transaction.atomic():
            pedido = Pedido.objects.create(
                estado='preparacion', total=total,
                nombre_cliente='POS SALON PARCIAL' if payload.get('tipo') == 'cuenta_parcial' else 'POS SALON',
                tipo_entrega='mesa', numero_mesa=mesa, mozo=mozo,
                tipo_pago='ticket_salon_temporal', impreso_caja=False,
            )
            DetallePedido.objects.bulk_create([
                DetallePedido(pedido=pedido, producto=producto, cantidad=cantidad, precio_unitario=precio)
                for producto, cantidad, precio in detalles
            ])
    except (InvalidOperation, TypeError, ValueError) as error:
        return JsonResponse({'status': 'error', 'mensaje': str(error) or 'Ticket inválido.'}, status=400)
    return JsonResponse({'status': 'ok', 'ticket_id': pedido.pk, 'mensaje': 'Ticket enviado a la cola de la caja.'})




def _salon_items_pedidos_web():
    """Pedidos QR de mesa aún abiertos, en una sola consulta liviana.

    Importante: NO recortamos pedidos por fecha ni cantidad: un pedido sin
    cobrar nunca debe desaparecer del Salón por una optimización.
    """
    filas = (
        DetallePedido.objects.filter(
            pedido__tipo_entrega='mesa', pedido__tipo_pago='efectivo',
            cantidad__gt=0,
        )
        .filter(pedido__mesa_qr__isnull=True)
        .exclude(pedido__numero_mesa__isnull=True)
        .exclude(pedido__numero_mesa__exact='')
        .exclude(pedido__estado__in=(*Pedido.ESTADOS_SIN_COCINA, 'entregado'))
        .exclude(pedido__nombre_cliente__istartswith='POS SALON')
        .values(
            'id', 'pedido_id', 'pedido__numero_mesa', 'producto_id',
            'producto__codigo_rapido', 'producto__nombre',
            'precio_unitario', 'cantidad',
        )
        .order_by('pedido__fecha_creacion', 'pedido_id', 'id')
    )
    salida = []
    for fila in filas.iterator(chunk_size=500):
        mesa = str(fila['pedido__numero_mesa'] or '').strip()
        if not mesa.isdigit() or not 1 <= int(mesa) <= 200:
            continue
        pid_producto = fila['producto_id']
        salida.append({
            'mesa': str(int(mesa)), 'pedido_id': fila['pedido_id'],
            'detalle_id': fila['id'], 'producto_id': pid_producto or 0,
            'codigo': (fila['producto__codigo_rapido'] or str(pid_producto)) if pid_producto else '',
            'nombre': fila['producto__nombre'] if pid_producto else 'Producto eliminado',
            'precio': float(fila['precio_unitario']), 'cantidad': fila['cantidad'],
            'origen': 'web',
        })
    return salida


def salon_pedidos_web_api(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error', 'mensaje':'No autorizado'}, status=403)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status':'error','mensaje':'Salón desactivado'}, status=403)
    if request.method != 'GET':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    respuesta = JsonResponse({'status':'ok','items':_salon_items_pedidos_web()})
    respuesta['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return respuesta





def importar_codigos_salon(request):
    """Carga CSV solo en categoria Salon (no aparece en el menu publico)."""
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    if request.method != 'POST':
        return redirect(reverse('pedidos:panel_control') + '?tab=config#sm-herramientas-central')
    archivo = request.FILES.get('catalogo_salon_csv')
    if not archivo:
        messages.error(request, 'Seleccioná el CSV de los códigos del salón.')
        return redirect(reverse('pedidos:panel_control') + '?tab=config#sm-herramientas-central')
    try:
        if not archivo.name.lower().endswith('.csv') or archivo.size > 2 * 1024 * 1024:
            raise ValueError('Seleccioná un CSV de hasta 2 MB.')
        filas = leer_catalogo_salon(archivo.read())
        resultado = importar_catalogo_salon(filas)
        messages.success(request,
            f"Salón: {resultado['creados']} productos importados, "
            f"{resultado['existentes']} ya existentes (sin cambios) y "
            f"{resultado['inactivos']} inactivos omitidos. No se agregó nada al menú público."
        )
    except (ErrorCatalogoSalon, ValueError) as exc:
        messages.error(request, f'No se importó el CSV: {exc}')
    return redirect(reverse('pedidos:panel_control') + '?tab=config#sm-herramientas-central')





# ---------------------------------------------------------------------------
# San Martin v111: editor rápido de productos EXCLUSIVOS del salón.
# No puede modificar productos del menú web.
# ---------------------------------------------------------------------------
@never_cache
def catalogo_salon_api(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Sesión vencida.'}, status=403)
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido.'}, status=405)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'El salón está desactivado.'}, status=403)

    articulos = list(
        Producto.objects.filter(categoria__nombre='Salon')
        .values('id', 'codigo_rapido', 'nombre', 'precio', 'disponible')
    )
    articulos.sort(key=lambda a: (
        0 if str(a['codigo_rapido'] or '').isdigit() else 1,
        int(a['codigo_rapido']) if str(a['codigo_rapido'] or '').isdigit() else 0,
        str(a['codigo_rapido'] or ''),
        str(a['nombre']).casefold(),
        a['id'],
    ))
    return JsonResponse({
        'status': 'ok',
        'productos': [
            {
                'id': a['id'],
                'codigo': a['codigo_rapido'] or str(a['id']),
                'nombre': a['nombre'],
                'precio': str(a['precio']),
                'disponible': a['disponible'],
            }
            for a in articulos
        ],
    })




def editar_producto_salon(request, producto_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Sesión vencida.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido.'}, status=405)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'El salón está desactivado.'}, status=403)

    try:
        datos = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'status': 'error', 'mensaje': 'Solicitud inválida.'}, status=400)
    if not isinstance(datos, dict):
        return JsonResponse({'status': 'error', 'mensaje': 'Solicitud inválida.'}, status=400)

    codigo = str(datos.get('codigo') or '').strip()
    nombre = str(datos.get('nombre') or '').strip()
    texto_precio = str(datos.get('precio') or '').strip().replace(' ', '')
    disponible = datos.get('disponible')

    if not codigo.isascii() or not codigo.isdecimal() or not (1 <= len(codigo) <= 20) or int(codigo) <= 0:
        return JsonResponse({'status': 'error', 'mensaje': 'El código debe ser un número positivo (máximo 20 dígitos).'}, status=400)
    if not nombre or len(nombre) > 200:
        return JsonResponse({'status': 'error', 'mensaje': 'Ingresá un nombre de hasta 200 caracteres.'}, status=400)
    if not isinstance(disponible, bool):
        return JsonResponse({'status': 'error', 'mensaje': 'El estado del producto no es válido.'}, status=400)

    # Admite 3500, 3500.50, 3500,50 o 3.500,50.
    if ',' in texto_precio:
        texto_precio = texto_precio.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(?:\.\d{3})+', texto_precio):
        # Precio argentino con separador de miles: 3.500 => 3500.
        texto_precio = texto_precio.replace('.', '')
    try:
        precio = Decimal(texto_precio)
    except (InvalidOperation, ValueError):
        return JsonResponse({'status': 'error', 'mensaje': 'Ingresá un precio válido.'}, status=400)
    if not precio.is_finite() or precio < 0 or precio > Decimal('99999999.99'):
        return JsonResponse({'status': 'error', 'mensaje': 'El precio debe estar entre $0 y $99.999.999,99.'}, status=400)
    if precio.as_tuple().exponent < -2:
        return JsonResponse({'status': 'error', 'mensaje': 'El precio admite hasta dos decimales.'}, status=400)

    with transaction.atomic():
        # El filtro por categoría protege el menú público incluso con un ID manipulado.
        producto = (
            Producto.objects.select_for_update()
            .filter(pk=producto_id, categoria__nombre='Salon')
            .first()
        )
        if not producto:
            return JsonResponse({'status': 'error', 'mensaje': 'Producto del salón no encontrado.'}, status=404)

        existe = Producto.objects.filter(
            categoria__nombre='Salon', codigo_rapido=codigo,
        ).exclude(pk=producto.pk).exists()
        if existe:
            return JsonResponse({
                'status': 'error', 'mensaje': f'El código {codigo} ya lo utiliza otro producto del salón.'
            }, status=409)

        producto.codigo_rapido = codigo
        producto.nombre = nombre
        producto.precio = precio
        producto.disponible = disponible
        producto.save(update_fields=['codigo_rapido', 'nombre', 'precio', 'disponible'])

    return JsonResponse({
        'status': 'ok',
        'mensaje': f'{nombre}: cambios guardados.',
        'producto': {
            'id': producto.id,
            'codigo': codigo,
            'nombre': nombre,
            'precio': str(precio),
            'disponible': disponible,
            'es_salon': True,
        },
    })





def salon(request):
    if not request.session.get('dashboard_auth'):
        return redirect(reverse('pedidos:login_dashboard') + '?next=' + reverse('pedidos:salon'))
    config = obtener_configuracion()
    if not config.salon_habilitado:
        messages.warning(request, 'El módulo Salón / Mesas está desactivado desde Configuración.')
        return redirect('pedidos:panel_control')
    productos_bd = Producto.objects.filter(disponible=True).select_related('categoria').order_by('categoria__nombre', 'orden', 'nombre')
    productos_js = [{'id': producto.id, 'codigo': producto.codigo_rapido if producto.codigo_rapido else str(producto.id), 'nombre': producto.nombre, 'precio': float(producto.precio), 'es_salon': producto.categoria.nombre == 'Salon'} for producto in productos_bd]
    mozos_js = [{'id': mozo.id, 'nombre': mozo.nombre} for mozo in Mozo.objects.all().order_by('nombre')]
    cuentas_credito_js = [
        {
            'id': cuenta.id,
            'nombre': cuenta.nombre,
            'telefono': cuenta.telefono,
            'saldo': float(cuenta.saldo_pos or Decimal('0.00')),
        }
        for cuenta in CuentaCorriente.objects.filter(activa=True)
            .annotate(saldo_pos=Sum('movimientos__monto'))
            .order_by('nombre', 'id')
    ]
    from .salon_layout import escritorio_con_plano_central, mesas_visibles, plano_del_servidor
    plano = plano_del_servidor() if escritorio_con_plano_central() else None
    if plano is None:
        plano = DistribucionSalon.objects.filter(pk=1).values('modo', 'mesas', 'tamano_numeradas', 'tamano_nombradas').first()
    orden = mesas_visibles(plano['mesas'] if plano else {}, config.numero_mesas_visibles)
    seleccion = set(orden)
    instalador_personalizado = bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)
                                   and getattr(settings, 'DESKTOP_INSTALL_NAME', ''))
    ofrecer_vinculo = False
    if instalador_personalizado:
        from desktop6c.models import DesktopLink
        ofrecer_vinculo = not DesktopLink.objects.exists()
    return render(request, 'pedidos/salon.html', {
        'mesas': orden + [n for n in range(1, 201) if n not in seleccion],
        'cantidad_mesas_inicial': len(orden), 'mesas_visibles': seleccion,
        'plano_inicial': plano, 'productos': productos_js,
        'mozos': mozos_js, 'pedidos_web_salon': _salon_items_pedidos_web(),
        'cuentas_corrientes_pos': cuentas_credito_js,
        'fiscal_emision_activa': _fiscal_5j_lista(),
        'sm_local_mode': bool(getattr(settings, 'SM_LOCAL_MODE', False)),
        'ofrecer_vinculo': ofrecer_vinculo,
        'puede_renovar_vinculo': instalador_personalizado and not ofrecer_vinculo,
        'sf12d_web_shared': _sf12d_activo(),
        'sf12e_desktop': bool(getattr(settings, 'STERAK_DESKTOP_MODE', False)
                               and getattr(settings, 'STERAK_6F12E_PILOTO', False)),
        'sf12f_r52_desktop_ready': bool(getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False)),
    })




# ===========================================================================
# COBRO REAL DE MESAS - ENTRA AL CIERRE DE CAJA
# ===========================================================================


# Endpoint de consulta SOLO LECTURA para resolver cobros sin respuesta del navegador.
# La confirmacion se guarda en la misma transaccion que los pedidos y las ventas.
def _usa_cobro_central_desktop():
    return (getattr(settings, 'STERAK_DESKTOP_MODE', False)
            and getattr(settings, 'STERAK_6F12E_PILOTO', False)
            and (getattr(settings, 'STERAK_6F12F_R52_DESKTOP', False)
                 or not getattr(settings, 'DESKTOP_INSTALL_NAME', '')))


@never_cache
def estado_cobro_salon(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'Salón desactivado'}, status=403)
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    operacion_id = str(request.GET.get('operacion_id') or '').strip()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{12,64}', operacion_id):
        return JsonResponse({'status': 'error', 'mensaje': 'Identificador inválido'}, status=400)
    if _usa_cobro_central_desktop():
        from desktop6e.cobros_online_r52 import estado_cobro_desktop_r52
        return estado_cobro_desktop_r52(operacion_id)
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False):
        from .cobros_remotos import estado_consulta
        estado = estado_consulta(operacion_id)
        if estado is not None:
            return JsonResponse(estado)
    operacion = (OperacionCobroSalon.objects.filter(operacion_id=operacion_id)
                 .values('respuesta').first())
    if operacion and operacion['respuesta'] and operacion['respuesta'].get('status') == 'ok':
        return JsonResponse({'status': 'ok', 'confirmado': True,
                             'cobro': {**operacion['respuesta'], 'reintento': True}})
    # No encontrado y aun sin completar se reportan igual: nunca inferir que
    # el cobro NO ocurrio por una simple ausencia temporal en esta consulta.
    return JsonResponse({'status': 'ok', 'confirmado': False})


def cobrar_mesa_salon(request, *, solicitud_remota=None, version_remota=None):
    # SF_6F12F_R52_ONLINE: cobro Desktop sólo tras validar sesión y método.
    if solicitud_remota is None and not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status':'error','mensaje':'Salón desactivado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido'}, status=405)
    if _usa_cobro_central_desktop():
        from desktop6e.cobros_online_r52 import cobrar_desktop_r52
        return cobrar_desktop_r52(request)
    try:
        data = dict(solicitud_remota.datos) if solicitud_remota else objeto_json(request.body or b'{}')
        if solicitud_remota:
            data['web_shared_version'] = version_remota
        mesa = str(data.get('mesa','')).strip()
        medio = str(data.get('tipo_pago','')).lower().strip()
        mozo = str(data.get('mozo','')).strip()[:100]
        cuenta_pos_id = uuid.UUID(str(data['cuenta_pos_id'])) if data.get('cuenta_pos_id') else None
        for campo in ('parcial', 'contingencia_confirmada', 'facturar_despues', 'modo_fiscal'):
            if campo in data and type(data[campo]) is not bool:
                raise ValueError('Opción de cobro inválida.')
        parcial = data.get('parcial') is True
        contingencia = data.get('contingencia_confirmada') is True
        facturar_despues = data.get('facturar_despues') is True
        if contingencia and (solicitud_remota is not None or not _sf12d_activo()):
            raise ValueError('El cierre de contingencia se realiza desde el gestor web.')
        if facturar_despues and (not _sf12d_activo() or parcial
                                 or medio == 'cuenta_corriente'):
            raise ValueError('La factura manual requiere un cobro completo en el gestor web.')
        fiscal = bool(data.get('modo_fiscal'))
        if fiscal:
            # No aceptamos falsas facturas fiscales en el cobro normal.
            return JsonResponse({'status':'error', 'mensaje':
                'La emisión fiscal todavía está en preparación. La mesa sigue abierta. '                 'Usá * o ** para guardar un borrador NO fiscal.'}, status=409)
        items = data.get('items', [])
        mesa = str(entero(mesa, maximo=200))
        if medio not in ('efectivo', 'mercadopago', 'debito', 'cuenta_corriente'):
            raise ValueError('Elegí un medio de pago válido.')
        if not isinstance(items, list) or not 1 <= len(items) <= 200:
            raise ValueError('La comanda está vacía o tiene demasiados productos.')
        es_cuenta_corriente = medio == 'cuenta_corriente'
        cuenta_credito_id = None
        operacion_id = str(data.get('operacion_id') or '').strip()
        # Los nuevos clientes envían UUID para todos los medios de pago.
        # Compatibilidad: clientes antiguos sin UUID pueden seguir cobrando,
        # aunque no contarán con protección contra reintentos.
        if operacion_id and not re.fullmatch(r'[a-zA-Z0-9_-]{12,64}', operacion_id):
            raise ValueError('El identificador del cobro no es válido.')
        if facturar_despues:
            UUID(operacion_id)
        if es_cuenta_corriente:
            if fiscal:
                raise ValueError('El cierre fiscal no puede registrarse como cuenta corriente.')
            try:
                cuenta_credito_id = entero(data.get('cuenta_corriente_id'))
            except (TypeError, ValueError):
                raise ValueError('Elegí una persona para cargar la cuenta corriente.')
            if cuenta_credito_id <= 0 or not re.fullmatch(r'[a-zA-Z0-9_-]{12,64}', operacion_id):
                raise ValueError('Falta cliente o identificador de cobro válido.')
    except (ValueError, UnicodeDecodeError, TypeError) as exc:
        return JsonResponse({'status':'error','mensaje':str(exc)}, status=400)

    try:
        if solicitud_remota is None and _sf12d_activo():
            from .cobros_remotos import solicitar_si_necesario
            solicitud = solicitar_si_necesario(data, mesa, cuenta_pos_id, operacion_id)
            if solicitud is not None:
                return JsonResponse(solicitud)
        with transaction.atomic():
            cuenta_credito = None
            saldo_credito = None
            if es_cuenta_corriente:
                # En un reintento de red no volvemos a cobrar una deuda ya registrada.
                movimiento_previo = MovimientoCuentaCorriente.objects.filter(
                    operacion_id=operacion_id,
                ).select_related('cuenta').first()
                if movimiento_previo:
                    if movimiento_previo.cuenta_id != cuenta_credito_id:
                        raise ValueError('El identificador de cobro corresponde a otra cuenta.')
                    return JsonResponse({
                        'status': 'ok', 'reintento': True,
                        'tipo_pago': 'cuenta_corriente',
                        'cuenta_corriente_id': movimiento_previo.cuenta_id,
                        'cuenta_corriente_nombre': movimiento_previo.cuenta.nombre,
                        'cuenta_saldo': float(movimiento_previo.cuenta.saldo_actual),
                        'total': float(-movimiento_previo.monto),
                        'mensaje': 'El consumo ya estaba cargado en la cuenta corriente.',
                        'comprobante_id': (movimiento_previo.comprobante_pos.pk if hasattr(movimiento_previo, 'comprobante_pos') else None),
                    })
                cuenta_credito = CuentaCorriente.objects.select_for_update().filter(
                    pk=cuenta_credito_id, activa=True,
                ).first()
                if not cuenta_credito:
                    raise ValueError('La cuenta corriente no existe o está desactivada.')
            operacion_cobro = None
            if cuenta_pos_id and not operacion_id:
                raise ValueError('Falta el identificador del cobro.')
            if operacion_id:
                # El hash impide reutilizar un mismo identificador con otra mesa
                # u otros productos, incluso después de una reconexión.
                firma_payload = hashlib.sha256(json.dumps({
                    'mesa': mesa, 'tipo_pago': medio, 'mozo': mozo,
                    'cuenta_corriente_id': cuenta_credito_id, 'items': items,
                    **({'cuenta_pos_id': str(cuenta_pos_id), 'parcial': parcial} if cuenta_pos_id else {}),
                    **({'facturar_despues': True} if facturar_despues else {}),
                }, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
                operacion_cobro, creada = OperacionCobroSalon.objects.get_or_create(
                    operacion_id=operacion_id, defaults={
                        'mesa': mesa, 'tipo_pago': medio, 'firma': firma_payload, 'cuenta_pos_id': cuenta_pos_id,
                    })
                if not creada:
                    if operacion_cobro.firma != firma_payload:
                        raise ValueError('Este identificador de cobro pertenece a otra operación. Recargá el salón antes de reintentar.')
                    if operacion_cobro.respuesta:
                        return JsonResponse({**operacion_cobro.respuesta, 'reintento': True})
                    return JsonResponse({'status': 'error', 'mensaje':
                        'El cobro está en proceso. Consultá Ventas antes de volver a intentarlo.'}, status=409)
            # SF_6F12D_WEB_SHARED: una sola caja cobra cada version de la mesa.
            estado_compartido = None
            cobrado_compartido = None
            cierre_cruzado = None
            if _sf12d_activo():
                if solicitud_remota:
                    estado_compartido, cobrado_compartido = _sf12d_preparar(data, mesa, items, solicitud_remota=solicitud_remota)
                else:
                    estado_compartido, cobrado_compartido = _sf12d_preparar(data, mesa, items)
                cuenta_compartida = estado_compartido.datos[mesa]
                pos_id = cuenta_compartida.get('pos_id')
                if contingencia and not cuenta_compartida.get('_sf12e_device'):
                    raise ValueError('La mesa ya está bajo control web. Actualizá la cuenta.')
                if cuenta_compartida.get('_sf12e_device'):
                    from desktop6e.bidirectional_client_6f12e import _ocupadas
                    normalizada = _ocupadas({mesa: cuenta_compartida})[mesa]
                    cierre_cruzado = {
                        'device_id': normalizada['_sf12e_device'],
                        'cuenta_hash': hashlib.sha256(json.dumps(
                            normalizada, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                        ).encode('utf-8')).hexdigest(),
                        'contabilizado_en_neon': True,
                    }
                    if contingencia:
                        from .anulaciones_salon import _operador
                        cierre_cruzado.update({'contingencia_web': True, 'operador': _operador(request)})
                if pos_id and cuenta_pos_id is not None and str(cuenta_pos_id) != pos_id:
                    raise ValueError('La cuenta de la mesa cambió. Actualizá antes de cobrar.')
                if pos_id:
                    cuenta_pos_id = uuid.UUID(pos_id)
                    if operacion_cobro and operacion_cobro.cuenta_pos_id is None:
                        operacion_cobro.cuenta_pos_id = cuenta_pos_id
                        operacion_cobro.save(update_fields=['cuenta_pos_id'])
            from .anulaciones_salon import validar_cuenta_para_cobro
            validar_cuenta_para_cobro(cuenta_pos_id, operacion_remota=solicitud_remota.pk if solicitud_remota else None)
            filas_pos = []
            snapshot_items = []
            web_solicitados = {}
            for fila in items:
                if not isinstance(fila,dict):
                    raise ValueError('Hay productos inválidos.')
                detalle_id = fila.get('detalle_id')
                if detalle_id:
                    try:
                        did = entero(detalle_id)
                        pedido_id = entero(fila.get('pedido_id'))
                        cantidad = entero(fila.get('cantidad'), maximo=1000)
                    except (TypeError, ValueError):
                        raise ValueError('Datos de pedido web inválidos.')
                    if did <= 0 or pedido_id <= 0 or cantidad <= 0 or did in web_solicitados:
                        raise ValueError('Pedido web repetido o cantidad inválida.')
                    web_solicitados[did] = (pedido_id, cantidad)
                else:
                    filas_pos.append(fila)

            web_por_pedido = {}
            pedidos_web_bloqueados = {}
            if web_solicitados:
                # Bloquea primero la orden completa para evitar dobles cobros concurrentes.
                ids_pedidos = {pid for pid, cant in web_solicitados.values()}
                pedidos_web_bloqueados = {
                    p.pk: p for p in Pedido.objects.select_for_update()
                    .filter(pk__in=ids_pedidos).order_by('pk')
                }
                detalles = (DetallePedido.objects.select_for_update(of=('self',))
                    .select_related('producto')
                    .filter(pk__in=web_solicitados.keys())
                    .order_by('pedido_id','pk'))
                if detalles.count() != len(web_solicitados):
                    raise ValueError('Un producto web ya no está disponible. Actualizá el salón.')
                for d in detalles:
                    pid, cant = web_solicitados[d.pk]
                    pedido = pedidos_web_bloqueados.get(d.pedido_id)
                    if pedido is None:
                        raise ValueError('El pedido web ya no está disponible.')
                    numero = str(pedido.numero_mesa or '').strip()
                    if (pid != pedido.pk or not numero.isdigit() or str(int(numero)) != mesa
                        or pedido.tipo_entrega != 'mesa' or pedido.tipo_pago != 'efectivo'
                        or pedido.estado in (*Pedido.ESTADOS_SIN_COCINA, 'entregado')
                        or (pedido.nombre_cliente or '').upper().startswith('POS SALON')
                        or cant > d.cantidad
                        or (hasattr(pedido, 'mesa_qr') and pedido.mesa_qr.cuenta != cuenta_pos_id)):
                        raise ValueError('El pedido web fue modificado o ya se cobró. Actualizá el salón.')
                    web_por_pedido.setdefault(pid,[]).append((d,cant))

            total_cobrado = Decimal('0.00')
            cerrados = []
            pedido_pos = None
            if filas_pos:
                pedido_pos = Pedido.objects.create(
                    estado='listo', total=Decimal('0.00'),
                    nombre_cliente='POS SALON FISCAL' if fiscal else 'POS SALON',
                    tipo_entrega='mesa', numero_mesa=mesa, mozo=mozo,
                    tipo_pago=medio, punto_venta=None, impreso_caja=True,  # v150: Pagar no reimprime el control
                )
                subtotal=Decimal('0.00')
                for item in filas_pos:
                    try:
                        valor_id = item.get('producto_id')
                        producto_id = entero(0 if valor_id in (None, '') else valor_id, minimo=0)
                        codigo = texto(str(item.get('codigo') or '').strip(), 80)
                        cantidad = entero(item.get('cantidad'), maximo=1000)
                        precio = Decimal(str(item.get('precio')))
                    except (TypeError, ValueError, InvalidOperation):
                        raise ValueError('Precio o cantidad inválida.')
                    producto = Producto.objects.filter(pk=producto_id).first() if producto_id else None
                    # Productos persistidos en el navegador pueden venir de
                    # una versión vieja del catálogo. Antes de cobrar, validamos
                    # el código y evitamos asociarlos a un producto equivocado.
                    if producto and producto.codigo_rapido and codigo and str(producto.codigo_rapido) != codigo:
                        producto = None
                    if producto is None and codigo:
                        candidatos = list(Producto.objects.filter(codigo_rapido=codigo)[:2])
                        if len(candidatos) > 1:
                            raise ValueError(f'El código {codigo} está duplicado en el catálogo. Revisalo antes de cobrar.')
                        if candidatos:
                            producto = candidatos[0]
                    if producto is None and codigo.isascii() and codigo.isdecimal() and len(codigo) <= 19 and not producto_id:
                        producto = Producto.objects.filter(pk=entero(codigo)).first()
                    if not producto or not 1 <= cantidad <= 1000 or not precio.is_finite() or precio < 0:
                        nombre = str(item.get('nombre') or codigo or 'sin nombre')[:70]
                        raise ValueError(f'No se pudo identificar "{nombre}" en el catálogo actual. La mesa sigue abierta; actualizá el producto antes de cobrar.')
                    # No permitir que el navegador establezca el precio de venta.
                    if precio != producto.precio:
                        raise ValueError('El precio del catálogo cambió. Revisá la comanda antes de cobrar.')
                    if subtotal + producto.precio * cantidad > Decimal('99999999.99'):
                        raise ValueError('Importe de comanda demasiado grande.')
                    precio = producto.precio
                    DetallePedido.objects.create(pedido=pedido_pos, producto=producto,
                        cantidad=cantidad, precio_unitario=precio)
                    snapshot_items.append({
                        'cantidad': cantidad, 'nombre': producto.nombre,
                        'unitario': str(precio), 'subtotal': str(precio*cantidad),
                    })
                    subtotal += precio*cantidad
                pedido_pos.total=subtotal
                pedido_pos.save(update_fields=['total'])
                from sterak_modules.stock import register_sale
                register_sale(pedido_pos)
                total_cobrado += subtotal
                if fiscal:
                    cache.set(f'fiscal_{pedido_pos.pk}',True,timeout=300)

            for pid, tomados in web_por_pedido.items():
                pedido_web = pedidos_web_bloqueados[pid]
                all_details = list(DetallePedido.objects.filter(pedido_id=pid).order_by('pk'))
                cantidades = {d.pk: cant for d,cant in tomados}
                es_total = all(d.pk in cantidades and cantidades[d.pk]==d.cantidad for d in all_details)
                subtotal_web = sum((d.precio_unitario*cant for d,cant in tomados),Decimal('0.00'))
                for d, cant in tomados:
                    nombre_detalle = d.producto.nombre if d.producto else 'Producto eliminado'
                    opciones = [str(getattr(d, campo, '') or '') for campo in (
                        'variante_elegida', 'guarnicion_elegida', 'punto_coccion_elegido',
                        'relleno_elegido', 'salsa_elegida', 'adicional_elegido', 'hielo_elegido',
                    )]
                    detalle_extra = ', '.join(opcion for opcion in opciones if opcion)
                    snapshot_items.append({
                        'cantidad': cant,
                        'nombre': nombre_detalle + (f' ({detalle_extra})' if detalle_extra else ''),
                        'unitario': str(d.precio_unitario),
                        'subtotal': str(d.precio_unitario * cant),
                    })
                if hasattr(pedido_web, 'mesa_qr') and not es_total:
                    raise ValueError('Cobrá el pedido QR completo desde la mesa.')
                if es_total:
                    pedido_web.estado='entregado'
                    pedido_web.tipo_pago=medio
                    pedido_web.mozo=mozo
                    if es_cuenta_corriente:
                        pedido_web.impreso_caja = True
                    pedido_web.save(update_fields=['estado','tipo_pago','mozo','impreso_caja'] if es_cuenta_corriente else ['estado','tipo_pago','mozo'])
                    from sterak_modules.stock import register_sale
                    register_sale(pedido_web)
                    cerrados.append(pid)
                    if fiscal:
                        cache.set(f'fiscal_{pid}',True,timeout=300)
                else:
                    # Mantener la parte aún no cobrada en el pedido original.
                    pagado=Pedido.objects.create(
                        estado='entregado', total=subtotal_web, nombre_cliente='POS SALON PARCIAL',
                        tipo_entrega='mesa', numero_mesa=mesa, mozo=mozo,
                        tipo_pago=medio, punto_venta=pedido_web.punto_venta,
                        impreso_caja=True,  # v150: un cobro parcial no vuelve a imprimir
                    )
                    for detalle,cant in tomados:
                        DetallePedido.objects.create(
                            pedido=pagado,producto=detalle.producto,
                            cantidad=cant,precio_unitario=detalle.precio_unitario,
                            variante_elegida=detalle.variante_elegida,
                            guarnicion_elegida=detalle.guarnicion_elegida,
                            punto_coccion_elegido=detalle.punto_coccion_elegido,
                            relleno_elegido=detalle.relleno_elegido,
                            salsa_elegida=detalle.salsa_elegida,
                            adicional_elegido=detalle.adicional_elegido,
                            hielo_elegido=detalle.hielo_elegido,
                        )
                        if cant == detalle.cantidad:
                            detalle.delete()
                        else:
                            detalle.cantidad -= cant
                            detalle.save(update_fields=['cantidad'])
                    pedido_web.total = sum((d.precio_unitario*d.cantidad for d in pedido_web.items.all()),Decimal('0.00'))
                    pedido_web.save(update_fields=['total'])
                    from sterak_modules.stock import register_sale
                    register_sale(pagado)
                    cerrados.append(pagado.pk)
                    if fiscal:
                        cache.set(f'fiscal_{pagado.pk}',True,timeout=300)
                total_cobrado += subtotal_web

            if not filas_pos and not web_por_pedido:
                raise ValueError('No hay productos para cobrar.')

            if es_cuenta_corriente:
                if total_cobrado <= 0:
                    raise ValueError('El consumo debe tener un importe mayor a cero.')
                saldo_anterior = CuentaCorriente.objects.filter(pk=cuenta_credito.pk).aggregate(
                    saldo=Sum('movimientos__monto'),
                )['saldo'] or Decimal('0.00')
                movimiento_credito = MovimientoCuentaCorriente.objects.create(
                    cuenta=cuenta_credito,
                    tipo='consumo',
                    descripcion=f'Consumo Salón POS · Mesa {mesa}',
                    monto=-total_cobrado,
                    operacion_id=operacion_id,
                )
                saldo_credito = saldo_anterior - total_cobrado
                comprobante_credito = ComprobanteCuentaCorriente.objects.create(
                    cuenta=cuenta_credito, movimiento=movimiento_credito,
                    tipo='consumo', cliente_nombre=cuenta_credito.nombre,
                    mesa=mesa, mozo=mozo, items=snapshot_items,
                    total=total_cobrado, saldo_anterior=saldo_anterior,
                    saldo_posterior=saldo_credito,
                )

            # El descuento de la mesa y la venta se confirman atomicos.
            version_cobro_compartido = None
            if estado_compartido is not None:
                version_cobro_compartido = _sf12d_confirmar(
                    estado_compartido, mesa, cobrado_compartido)
            respuesta = {
                'status': 'ok',
                'pedido_id': pedido_pos.pk if pedido_pos else (cerrados[0] if cerrados else None),
                'pedidos_web_cerrados': cerrados,
                'total': float(total_cobrado),
                'tipo_pago': medio,
                'modo_fiscal': fiscal,
                'parcial': parcial,
                'mensaje': 'Consumo cargado en cuenta corriente.' if es_cuenta_corriente else 'Cobro registrado y mesa actualizada.',
            }
            if facturar_despues:
                if not pedido_pos or web_por_pedido:
                    raise ValueError('La emisión manual requiere una venta POS completa.')
                lineas_fiscales = [
                    {'producto_id': str(d.producto_id), 'codigo': str(d.producto.codigo_rapido or ''),
                     'nombre': d.producto.nombre, 'cantidad': d.cantidad, 'precio': str(d.precio_unitario),
                     'subtotal': str(d.precio_unitario*d.cantidad), 'detalle_id': str(d.pk), 'pedido_id': str(pedido_pos.pk)}
                    for d in DetallePedido.objects.filter(pedido=pedido_pos).select_related('producto').order_by('pk')
                ]
                if not lineas_fiscales or len(lineas_fiscales) > 150:
                    raise ValueError('La venta supera el límite de renglones para facturar.')
                borrador = BorradorFiscal.objects.create(
                    operacion_id=UUID(operacion_id), mesa=mesa, mozo=mozo,
                    items=lineas_fiscales, total_estimado=total_cobrado)
                respuesta['borrador_id'] = borrador.pk
            if version_cobro_compartido is not None:
                respuesta['web_shared_version'] = version_cobro_compartido
            if cierre_cruzado:
                respuesta.update(cierre_cruzado)
            if es_cuenta_corriente:
                respuesta.update({
                    'cuenta_corriente_id': cuenta_credito.pk,
                    'cuenta_corriente_nombre': cuenta_credito.nombre,
                    'cuenta_saldo': float(saldo_credito),
                    'comprobante_id': comprobante_credito.pk,
                })
            if operacion_cobro is not None:
                operacion_cobro.respuesta = respuesta
                operacion_cobro.save(update_fields=['respuesta'])

    except _Sf12dConflicto as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc)}, status=409)
    except ValueError as exc:
        return JsonResponse({'status':'error','mensaje':str(exc)},status=400)
    except Exception:
        ref_error = uuid.uuid4().hex[:8].upper()
        logging.getLogger(__name__).exception('Error al cerrar mesa POS ref=%s', ref_error)
        return JsonResponse({'status':'error','mensaje':
            'No se pudo cerrar la mesa. No borres sus productos. Revisá Render Logs con el código ' + ref_error,
            'error_ref': ref_error}, status=500)
    return JsonResponse(respuesta)






# ===========================================================================
# STERAKFOOD V105 - COMPROBANTES DE DEUDA NO FISCALES
# ===========================================================================

def _token_ticketera_valido(request):
    # Si se configura en Render y en la PC, protege datos personales del ticket.
    token = os.environ.get('TICKETERA_PRINT_TOKEN', '').strip()
    if not token:
        return False  # el token es obligatorio para leer datos personales de la cola
    recibido = request.headers.get('X-Ticketera-Token', '')
    return secrets.compare_digest(token.encode('utf-8'), recibido.encode('utf-8'))


def _resumen_ticket_comprobante(comprobante, id_cola):
    return {
        'id': id_cola,
        'comprobante_id': comprobante.pk,
        'tipo': comprobante.tipo,
        'cliente': comprobante.cliente_nombre,
        'mesa': comprobante.mesa,
        'mozo': comprobante.mozo,
        'fecha': localtime(comprobante.fecha).strftime('%d/%m/%Y %H:%M'),
        'items': comprobante.items,
        'total': str(comprobante.total),
        'saldo_anterior': str(comprobante.saldo_anterior),
        'saldo_posterior': str(comprobante.saldo_posterior),
    }


def imprimir_comprobante_cuenta(request, comprobante_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Sesión vencida.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido.'}, status=405)
    comprobante = get_object_or_404(ComprobanteCuentaCorriente, pk=comprobante_id)
    trabajo = ImpresionComprobanteCuenta.objects.create(comprobante=comprobante)
    return JsonResponse({
        'status': 'ok', 'cola_id': trabajo.pk,
        'mensaje': 'Comprobante enviado a la cola de la ticketera de caja.',
    })


def imprimir_estado_cuenta(request, cuenta_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'Sesión vencida.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido.'}, status=405)
    cuenta = get_object_or_404(CuentaCorriente, pk=cuenta_id)
    with transaction.atomic():
        saldo = CuentaCorriente.objects.filter(pk=cuenta_id).aggregate(
            saldo=Sum('movimientos__monto')
        )['saldo'] or Decimal('0.00')
        ultimos = list(cuenta.movimientos.order_by('-fecha', '-pk')[:8])
        items = [{
            'cantidad': 1,
            'nombre': m.descripcion or m.get_tipo_display(),
            'unitario': str(m.monto), 'subtotal': str(m.monto),
        } for m in reversed(ultimos)]
        comprobante = ComprobanteCuentaCorriente.objects.create(
            cuenta=cuenta, tipo='estado', cliente_nombre=cuenta.nombre,
            items=items, total=Decimal('0.00'),
            saldo_anterior=saldo, saldo_posterior=saldo,
        )
        trabajo = ImpresionComprobanteCuenta.objects.create(comprobante=comprobante)
    return JsonResponse({
        'status': 'ok', 'cola_id': trabajo.pk,
        'mensaje': 'Estado de cuenta enviado a la ticketera.',
    })


def api_tickets_cuenta_pendientes(request):
    if not _token_ticketera_valido(request):
        return JsonResponse({'status': 'error', 'mensaje': 'Token de ticketera inválido'}, status=403)
    pendientes = (ImpresionComprobanteCuenta.objects
        .filter(impreso=False)
        .select_related('comprobante')
        .order_by('pk')[:30])
    return JsonResponse({'status': 'ok', 'tickets': [
        _resumen_ticket_comprobante(job.comprobante, job.pk)
        for job in pendientes
    ]})


@csrf_exempt
def api_ticket_cuenta_impreso(request, trabajo_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    if not _token_ticketera_valido(request):
        return JsonResponse({'status': 'error', 'mensaje': 'Token de ticketera inválido'}, status=403)
    actualizado = (ImpresionComprobanteCuenta.objects
        .filter(pk=trabajo_id, impreso=False)
        .update(impreso=True, fecha_impreso=timezone.now()))
    return JsonResponse({'status': 'ok' if actualizado else 'error'})


# Componentes de Salon POS restaurados de la version pre-offline.
# pedidos_del_panel
def pedidos_del_panel():
    """Pedidos web/mostrador. Las operaciones del POS no son pedidos online.

    El POS registra sus cobros en Pedido para conservar las ventas y el cierre de
    caja. Ocultarlos del panel NO debe borrarlos ni excluirlos de esos reportes.
    Se usan las marcas ya existentes, sin migrar ni modificar datos historicos.
    """
    return (
        Pedido.objects
        .filter(Q(archivado_ventas=False) | Q(estado='listo')
                | Q(tipo_entrega='para_llevar', estado__in=['pendiente', 'preparacion']))
        .exclude(tipo_pago='ticket_salon_temporal')
        .exclude(tipo_entrega='mesa', nombre_cliente__istartswith='POS SALON')
    )



# _es_ajax_cuentas
def _es_ajax_cuentas(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest'



# _acceso_cuentas
def _acceso_cuentas(request):
    if request.session.get('dashboard_auth'):
        return None
    if _es_ajax_cuentas(request):
        return JsonResponse({'status': 'error', 'mensaje': 'La sesión venció. Iniciá sesión nuevamente.'}, status=403)
    return redirect('pedidos:login_dashboard')



# _error_cuentas
def _error_cuentas(request, mensaje, cuenta_id=None):
    if _es_ajax_cuentas(request):
        return JsonResponse({'status': 'error', 'mensaje': mensaje}, status=400)
    messages.error(request, mensaje)
    return _redirect_tab_cuentas(cuenta_id)



# _ok_cuentas
def _ok_cuentas(request, mensaje, cuenta_id=None, eliminado=False):
    if not _es_ajax_cuentas(request):
        messages.success(request, mensaje)
        return _redirect_tab_cuentas(None if eliminado else cuenta_id)
    cuentas, total_deuda, total_favor = _preparar_cuentas_corrientes()
    cuenta = next((c for c in cuentas if c.pk == cuenta_id), None) if not eliminado else None
    return JsonResponse({
        'status': 'ok',
        'mensaje': mensaje,
        'cuenta_id': cuenta_id,
        'eliminada': eliminado,
        'html': render_to_string('pedidos/_cuenta_tarjeta.html', {'cuenta': cuenta}, request=request) if cuenta else '',
        'total_deuda': str(total_deuda),
        'total_favor': str(total_favor),
        'total_cuentas': len(cuentas),
    })



# saldar_cuenta_corriente
def saldar_cuenta_corriente(request, cuenta_id):
    """Registra el pago exacto del saldo deudor; no elimina el historial.

    La operación afecta solo a la cuenta corriente. No crea una venta ni un
    movimiento de caja, porque estos cobros todavía no comparten una caja única.
    """
    sin_acceso = _acceso_cuentas(request)
    if sin_acceso is not None:
        return sin_acceso
    if request.method != 'POST':
        return _error_cuentas(request, 'Usá el botón Saldar deuda.', cuenta_id)

    with transaction.atomic():
        cuenta = get_object_or_404(CuentaCorriente.objects.select_for_update(), pk=cuenta_id)
        saldo = (MovimientoCuentaCorriente.objects
                 .filter(cuenta=cuenta).aggregate(total=Sum('monto'))['total'] or Decimal('0.00'))
        if saldo >= 0:
            return _error_cuentas(request, 'Esta cuenta ya está al día o tiene saldo a favor.', cuenta_id)
        monto = -saldo
        MovimientoCuentaCorriente.objects.create(
            cuenta=cuenta, tipo='pago', monto=monto,
            descripcion='Pago total de deuda registrado desde Cuentas',
        )
    importe = f'{monto:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return _ok_cuentas(request, f'Deuda de {cuenta.nombre} saldada por ${importe}.', cuenta.id)



# reiniciar_historial_ventas
def reiniciar_historial_ventas(request):
    from .cierre_sincronizado_r192 import cierre_operativo
    return cierre_operativo(request)



# salon_resumen_ventas_api
def salon_resumen_ventas_api(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    hoy = timezone.localdate()
    # Los tickets de control no son ventas. Solo pedidos finalizados del día.
    # Un pedido de cliente aún en preparación no se toma como cobrado.
    from .anulaciones_salon import resumen as resumen_anulaciones
    from .ventas_jornada import control_ventas_y_facturas, resumen_cajas, ventas_registradas
    pedidos = ventas_registradas(hoy)
    total = pedidos.aggregate(importe=Sum('total'))['importe'] or Decimal('0.00')
    salon = (pedidos.filter(tipo_entrega='mesa')
             .aggregate(importe=Sum('total'))['importe'] or Decimal('0.00'))
    cajas = resumen_cajas(hoy, incluir_archivadas=True)
    control = control_ventas_y_facturas(hoy, total_ventas=cajas['total'])
    return JsonResponse({
        'status': 'ok',
        'fecha': hoy.isoformat(),
        'total_ventas': float(control['total_ventas']),
        'total_registrado': float(total),
        'total_salon': float(salon),
        'cantidad_cobradas': sum(m['cantidad'] for m in cajas['medios'] if m['tipo_pago'] in ('efectivo', 'debito', 'mercadopago')),
        'medios_pago': {m['tipo_pago']: float(m['total']) for m in cajas['medios']},
        'anuladas': resumen_anulaciones(hoy),
        'total_para_llevar': float(pedidos.filter(tipo_entrega='para_llevar').aggregate(importe=Sum('total'))['importe'] or Decimal('0.00')),
        'total_facturado_fiscal': float(control['facturado_arca']),
        'cantidad_facturas_fiscales': control['cantidad_facturas_arca'],
        'facturacion_fiscal_disponible': os.environ.get('ARCA_FISCAL_ENABLED')=='1',
        'nota_fiscal': 'Total ventas incluye las ventas registradas del día, incluso las archivadas por un cierre. '
                       'Facturado en ARCA suma los comprobantes de producción autorizados con fecha de hoy.',
    })



# _cuit_valido
def _cuit_valido(cuit):
    if not re.fullmatch(r'\d{11}', cuit):
        return False
    pesos = (5,4,3,2,7,6,5,4,3,2)
    resto = 11 - (sum(int(n) * peso for n, peso in zip(cuit[:10], pesos)) % 11)
    return (0 if resto == 11 else 9 if resto == 10 else resto) == int(cuit[10])



# fiscal_preparacion
def fiscal_preparacion(request):
    from marca.views import autorizado
    if not autorizado(request):
        return redirect('marca:acceso')
    config, _ = ConfiguracionFiscal.objects.get_or_create(pk=1)
    if request.method == 'POST':
        razon = (request.POST.get('razon_social') or '').strip()[:180]
        cuit = (request.POST.get('cuit') or '').replace('-', '').replace(' ', '')
        condicion = (request.POST.get('condicion_iva') or '').strip()
        domicilio = (request.POST.get('domicilio_fiscal') or '').strip()[:220]
        pv = (request.POST.get('punto_venta_referencia') or '').strip()
        if cuit and not _cuit_valido(cuit):
            messages.error(request, 'El CUIT ingresado no pasa la validación de dígito verificador.')
        elif condicion not in dict(ConfiguracionFiscal.CONDICIONES_IVA):
            messages.error(request, 'Condición de IVA inválida.')
        elif pv and (not pv.isdigit() or not (1 <= int(pv) <= 99999)):
            messages.error(request, 'El punto de venta de referencia debe ser un número entre 1 y 99999.')
        else:
            config.razon_social = razon
            config.cuit = cuit
            config.condicion_iva = condicion
            config.domicilio_fiscal = domicilio
            config.punto_venta_referencia = int(pv) if pv else None
            config.save()
            messages.success(request, 'Datos guardados. NO habilitan la facturación electrónica.')
            return redirect('pedidos:fiscal_preparacion')
    borradores = BorradorFiscal.objects.order_by('-fecha_creacion')[:30]
    return render(request, 'pedidos/fiscal_preparacion.html', {
        'config_fiscal': config,
        'condiciones_iva': ConfiguracionFiscal.CONDICIONES_IVA,
        'borradores_fiscales': borradores,
    })



# fiscal_guardar_borrador
def fiscal_guardar_borrador(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status':'error','mensaje':'No autorizado.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status':'error','mensaje':'Método no permitido.'}, status=405)
    if not obtener_configuracion().salon_habilitado:
        return JsonResponse({'status':'error','mensaje':'El Salón está desactivado.'}, status=403)
    try:
        if len(request.body) > 100_000:
            raise ValueError('El borrador es demasiado grande.')
        data = objeto_json(request.body)
        identificador = UUID(str(data.get('operacion_id') or ''))
        mesa = str(data.get('mesa') or '').strip()
        if not mesa.isdigit() or not (1 <= int(mesa) <= 200):
            raise ValueError('Mesa inválida.')
        mesa = str(int(mesa))
        items = data.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= 150:
            raise ValueError('Ingresá entre 1 y 150 renglones de productos.')
        guardados = []
        total = Decimal('0.00')
        for item in items:
            if not isinstance(item, dict):
                raise ValueError('Renglón inválido.')
            cantidad = entero(item.get('cantidad'), maximo=1000)
            precio = Decimal(str(item.get('precio')))
            if (not 1 <= cantidad <= 1000 or not precio.is_finite()
                    or precio < 0 or precio > Decimal('9999999.99')
                    or precio != precio.quantize(Decimal('0.01'))):
                raise ValueError('Importe o cantidad fuera de rango.')
            codigo = str(item.get('codigo') or '')[:30]
            nombre = str(item.get('nombre') or '').strip()[:200]
            if not nombre or not (str(item.get('producto_id') or '').isdigit() or codigo):
                raise ValueError('Producto incompleto.')
            subtotal = precio * cantidad
            total += subtotal
            guardados.append({'producto_id': str(item.get('producto_id') or '')[:20],
                'codigo': codigo, 'nombre': nombre, 'cantidad': cantidad,
                'precio': str(precio), 'subtotal': str(subtotal),
                'pedido_id': str(item.get('pedido_id') or '')[:20],
                'detalle_id': str(item.get('detalle_id') or '')[:20]})
        if not Decimal('0.00') < total < Decimal('1000000000.00'):
            raise ValueError('Total estimado inválido.')
        mozo = str(data.get('mozo') or '')[:100]
        # La operación se identifica por UUID: reintentos no crean nuevos borradores.
        with transaction.atomic():
            if _sf12d_activo():
                from desktop6e.models import WebSharedSalon
                from .anulaciones_salon import _items, _huella, _verificar_cobros
                from .anulaciones_remotas import validar_cierre_pendiente
                estado = WebSharedSalon.objects.select_for_update().get(pk=1)
                actual = estado.datos.get(mesa)
                if (not actual or actual.get('pos_id') != str(data.get('cuenta_pos_id') or '')
                        or _huella(_items(actual['items'])) != _huella(_items(items))):
                    raise ValueError('La cuenta cambió o se cerró. Revisá el historial de cobros.')
                cuenta_id = UUID(actual['pos_id'])
                _verificar_cobros(cuenta_id, mesa, actual)
                validar_cierre_pendiente(cuenta_id)
            borrador, creado = BorradorFiscal.objects.get_or_create(
                operacion_id=identificador,
                defaults={'mesa': mesa,'mozo': mozo,'items': guardados,'total_estimado': total})
            if not creado and (borrador.mesa != mesa or borrador.items != guardados):
                raise ValueError('El identificador ya corresponde a otro borrador. Refrescá la mesa.')
    except (ValueError, TypeError, ArithmeticError, OverflowError, InvalidOperation, UnicodeDecodeError, json.JSONDecodeError) as error:
        return JsonResponse({'status':'error','mensaje':str(error)}, status=400)
    return JsonResponse({'status':'ok', 'borrador_id':borrador.pk,
        'mensaje':'Borrador guardado. NO es factura, NO tiene CAE y NO cerró la mesa.',
        'reintento':not creado})



# fiscal_probar_conexion_arca
def fiscal_probar_conexion_arca(request):
    from marca.views import autorizado
    if not autorizado(request):
        return JsonResponse({'status': 'error', 'mensaje': 'Solo propietario.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido.'}, status=405)
    from .arca_homologacion import ArcaDiagnosticoError, fedummy_homologacion
    try:
        resultado = fedummy_homologacion()
    except ArcaDiagnosticoError as exc:
        return JsonResponse({'status': 'error', 'mensaje': str(exc), 'entorno': 'HOMOLOGACION'}, status=502)
    return JsonResponse({'status': 'ok' if resultado['disponible'] else 'aviso',
                         'entorno': 'HOMOLOGACION',
                         'estados': resultado['estados'],
                         'mensaje': 'Prueba de conectividad completada. Sin autenticación y SIN facturas.',
                         'autenticado': False, 'comprobante_emitido': False})



# respaldo_mesas_local_api
# STERAKFOOD_6F8_RESPALDO_SQLITE
# CAS atómico sin pérdida de comandas: reintentos solo cuando SQLite indica busy/locked.
def respaldo_mesas_local_api(request):
    from django.db.utils import OperationalError as _SQLiteOperationalError
    import time as _time
    import logging as _logging
    _log = _logging.getLogger(__name__)
    if not getattr(settings, 'SM_LOCAL_MODE', False):
        raise Http404
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    # El guardado de mesas NUNCA responde "ok" si SQLite no confirmó la escritura.
    # No se reintentan conflictos de versión (409): requieren recargar la ventana.
    def _bloqueada(exc):
        mensaje = str(exc).lower()
        return 'locked' in mensaje or 'busy' in mensaje or 'ocupada' in mensaje

    if request.method == 'GET':
        for intento in range(3):
            try:
                registro = RespaldoMesasLocal.objects.filter(pk=1).first()
                # SF_6F12E_PILOTO_LOCAL_STATUS
                problema = None
                if getattr(settings, 'STERAK_6F12E_PILOTO', False):
                    from desktop6e.models import Desktop6f12SyncCheckpoint
                    problema = Desktop6f12SyncCheckpoint.objects.filter(pk=1).first()
                return JsonResponse({'status': 'ok', 'version': registro.version if registro else 0,
                                     'cuentas': registro.datos if registro else {},
                                     'sync_conflict': bool(problema and problema.conflict),
                                     'sync_error': problema.last_error if problema and problema.conflict else ''})
            except _SQLiteOperationalError as exc:
                if not _bloqueada(exc):
                    _log.exception('Respaldo de mesas GET: error de base')
                    return JsonResponse({'status': 'error', 'mensaje': 'Error local al leer mesas'}, status=500)
                if intento < 2:
                    _time.sleep(.3 * (intento + 1))
                    continue
                _log.warning('Respaldo de mesas GET: SQLite ocupada tras reintentos')
                return JsonResponse({'status':'error','mensaje':'SQLite ocupada; reintentá en unos segundos',
                                     'reintentable':True},status=503)
        raise RuntimeError('GET de respaldo sin resultado')

    if len(request.body) > 800_000:
        return JsonResponse({'status':'error','mensaje':'Respaldo excesivo'},status=413)
    try:
        from desktop6e.web_shared_salon_6f12d import _validar_cuentas
        payload = objeto_json(request.body)
        cuentas = _validar_cuentas(payload['cuentas'])
        version = payload['version']
        if type(version) is not int or not 0 <= version < 2**63 - 1:
            raise ValueError()
    except (ValueError,KeyError,TypeError,UnicodeError):
        return JsonResponse({'status':'error','mensaje':'Estado de mesas inválido'},status=400)

    for intento in range(3):
        try:
            with transaction.atomic():
                from .anulaciones_remotas import validar_cambio_cuentas
                respaldo, _ = RespaldoMesasLocal.objects.select_for_update().get_or_create(pk=1)
                try:
                    validar_cambio_cuentas(respaldo.datos, cuentas)
                except ValueError as exc:
                    return JsonResponse({'status': 'conflicto', 'mensaje': str(exc)}, status=409)
                actualizados=RespaldoMesasLocal.objects.filter(pk=1,version=version).update(
                    datos=cuentas,version=F('version')+1,modificado=timezone.now()
                )
            if actualizados!=1:
                return JsonResponse({'status':'conflicto',
                                     'mensaje':'Otra ventana actualizó las mesas. Recargá para evitar sobrescribir.'},
                                    status=409)
            return JsonResponse({'status':'ok','version':version+1})
        except _SQLiteOperationalError as exc:
            if not _bloqueada(exc):
                _log.exception('Respaldo de mesas POST: error local de SQLite')
                return JsonResponse({'status':'error','mensaje':'Error al guardar mesas en SQLite'},status=500)
            if intento<2:
                _time.sleep(.35*(intento+1))
                continue
            _log.warning('Respaldo de mesas POST: SQLite ocupada tras reintentos')
            return JsonResponse({'status':'error','mensaje':'Base local ocupada; se reintentará el guardado',
                                 'reintentable':True},status=503)
        except Exception:
            _log.exception('Respaldo de mesas POST: fallo inesperado')
            return JsonResponse({'status':'error','mensaje':'Fallo de guardado local: revisar consola Desktop'},status=500)
    raise RuntimeError('POST de respaldo sin resultado')


# estado_ticket_salon
def estado_ticket_salon(request):
    """Estado de tickets temporales confirmados por la ticketera de Windows.

    Solo muestra tickets del salón; no devuelve datos de clientes ni ventas.
    """
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'GET':
        return JsonResponse({'status': 'error', 'mensaje': 'Metodo no permitido'}, status=405)
    raw = str(request.GET.get('ids', ''))
    partes = raw.split(',')
    if len(partes) > 100 or any(not p.isdigit() for p in partes if p):
        return JsonResponse({'status': 'error', 'mensaje': 'IDs invalidos'}, status=400)
    ids = [int(p) for p in partes if p.isdigit() and 0 < int(p) < 2**63]
    filas = Pedido.objects.filter(pk__in=ids, tipo_pago='ticket_salon_temporal').values('id', 'impreso_caja')
    return JsonResponse({'status': 'ok', 'estados': {
        str(fila['id']): 'impreso' if fila['impreso_caja'] else 'pendiente' for fila in filas
    }})




@never_cache
def carta_pos(request):
    """Vista local de consulta; no altera carrito, mesas ni pedidos."""
    if not getattr(settings, 'STERAK_DESKTOP_MODE', False) or not request.session.get('dashboard_auth'):
        return HttpResponse('Acceso no autorizado.', status=403)
    if request.method != 'GET':
        return HttpResponse(status=405, headers={'Allow': 'GET'})
    return inicio(request, carta_preview=True)
