# SISTEMA SM: vistas, carrito, dashboard, impresión y APIs
from decimal import Decimal, InvalidOperation
from datetime import datetime
import json
import re
import requests
import urllib.parse
import mercadopago
import os
import tarfile
from django.db import connection, transaction
from django.db.models import Q, Sum
from django.conf import settings
from django.core.management import call_command
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponse, Http404
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache
from django.utils.timezone import localtime
from django.utils import timezone
from django.core.cache import cache
from .forms import ProductoForm
from .models import Producto, Pedido, DetallePedido, PuntoVenta, Categoria, Configuracion, OpinionCliente, Mozo
from django.core.exceptions import PermissionDenied
from django.contrib.staticfiles import finders

# ==========================================================================
# CONFIGURACIÓN GLOBAL DEL SISTEMA
# ==========================================================================

def obtener_configuracion():
    config, _ = Configuracion.objects.get_or_create(id=1)
    return config


def descuento_efectivo_vigente(config):
    return bool(getattr(config, 'descuento_efectivo_activo', False))


def cierre_automatico_en_curso(config):
    if not getattr(config, 'cierre_automatico_activo', False) or not getattr(config, 'hora_cierre', None):
        return False
    return timezone.localtime(timezone.now()).time().replace(tzinfo=None) >= config.hora_cierre


def pedidos_online_habilitados(config):
    if cierre_automatico_en_curso(config):
        if config.buffet_habilitado:
            config.buffet_habilitado = False
            config.save(update_fields=['buffet_habilitado'])
        return False
    return config.buffet_habilitado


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
    config = obtener_configuracion()
    buffet_habilitado = pedidos_online_habilitados(config)
    puestos = PuntoVenta.objects.filter(abierto=True)
    return render(request, 'pedidos/bienvenida.html', {
        'puestos': puestos,
        'buffet_habilitado': buffet_habilitado
    })
@never_cache
def inicio(request):
    config = obtener_configuracion()
    buffet_habilitado = pedidos_online_habilitados(config)
    descuento_activo = descuento_efectivo_vigente(config)
    # ==========================================================
    # MOSTRADOR ACTUAL
    # ==========================================================
    puesto_slug = (
        request.GET.get('puesto')
        or
        request.session.get('puesto_carrito')
    )
    if puesto_slug:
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
        if (
            request.session.get(
                'puesto_carrito'
            )
            !=
            puesto_activo.slug
        ):
            request.session[
                'carrito'
            ] = {}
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
    promociones = (
        productos.filter(en_promocion=True).order_by('orden', 'nombre')
        if getattr(config, 'mostrar_promociones', True)
        else Producto.objects.none()
    )
    # ==========================================================
    # RENDER
    # ==========================================================
    return render(
        request,
        'pedidos/inicio.html',
        {
            'puesto_activo':
                puesto_activo,
            'productos':
                productos,
            'promociones':
                promociones,
            'buffet_habilitado':
                buffet_habilitado,
            'descuento_activo':
                descuento_activo,
            'mozos':
                Mozo.objects.all().order_by('nombre'),
            'descuento_porcentaje': getattr(config, 'descuento_efectivo_porcentaje', 10),
            'mostrar_promociones': getattr(config, 'mostrar_promociones', True),
            'mostrar_opiniones': getattr(config, 'mostrar_opiniones', True),
            'mostrar_google_reviews': getattr(config, 'mostrar_google_reviews', True),
            'welcome_modal_enabled': getattr(config, 'mostrar_bienvenida', False) and bienvenida_disponible(),
            'bienvenida_popup_url': bienvenida_popup_url(),
            'bienvenida_popup_urls': bienvenida_popup_urls(),
            'salon_habilitado': getattr(config, 'salon_habilitado', True),
            'cierre_automatico_en_curso': cierre_automatico_en_curso(config),
            'google_review_url': getattr(settings, 'GOOGLE_REVIEW_URL', ''),
        }
    )
# ==========================================================================
# MÓDULO 2: LÓGICA INTERNA DEL CARRITO DE COMPRAS (SESIONES)
# ==========================================================================

def obtener_carrito_seguro(request):
    carrito = request.session.get('carrito', {})
    if any(not isinstance(data, dict) for data in carrito.values()):
        carrito = {}
        request.session['carrito'] = carrito
        request.session.modified = True
    return carrito
def agregar_al_carrito(request, producto_id):
    config = Configuracion.objects.first()
    if config and not config.buffet_habilitado:
        return JsonResponse({'status': 'error', 'mensaje': 'Los pedidos están desactivados temporalmente.'})
    producto = get_object_or_404(Producto, id=producto_id)
    variante = request.GET.get('variante', '')
    guarnicion = request.GET.get('guarnicion', '')
    punto = request.GET.get('punto', '')
    relleno = request.GET.get('relleno', '')
    salsa = request.GET.get('salsa', '')
    adicional = request.GET.get('adicional', '')
    hielo = request.GET.get('hielo', '')
    puesto_actual = request.GET.get('puesto')
    carrito = obtener_carrito_seguro(request)
    puestos_producto = producto.puntos_venta.values_list('slug', flat=True)
    if puesto_actual and puesto_actual not in puestos_producto:
        carrito = {}
    llave_str = str(producto_id)
    if variante: llave_str += f"_{variante}"
    if guarnicion: llave_str += f"_{guarnicion}"
    if punto: llave_str += f"_{punto}"
    if relleno: llave_str += f"_{relleno}"
    if salsa: llave_str += f"_{salsa}"
    if adicional: llave_str += f"_{adicional}"
    if hielo: llave_str += f"_{hielo}"
    if llave_str in carrito:
        carrito[llave_str]['cantidad'] += 1
    else:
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
    request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values())
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def ver_carrito(request):
    carrito = obtener_carrito_seguro(request)
    items = []
    total_general = 0
    for llave, data in carrito.items():
        try:
            prod = Producto.objects.get(id=int(data['producto_id']))
            precio_base = float(prod.precio)
            total_extras = 0
            opciones_elegidas = ['variante', 'guarnicion', 'punto', 'relleno', 'salsa', 'adicional', 'hielo']
            for clave in opciones_elegidas:
                texto_opcion = data.get(clave, '')
                if texto_opcion:
                    if "(+" in texto_opcion:
                        precios_pos = re.findall(r'\(\+(\d+(?:\.\d+)?)\)', texto_opcion)
                        for p in precios_pos:
                            total_extras += float(p)
                    if "(-" in texto_opcion:
                        precios_neg = re.findall(r'\(\-(\d+(?:\.\d+)?)\)', texto_opcion)
                        for n in precios_neg:
                            total_extras -= float(n)
            precio_final = precio_base + total_extras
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
                'precio': float(precio_final),
                'cantidad': data['cantidad'],
                'subtotal': float(sub)
            })
        except Producto.DoesNotExist:
            pass
    return JsonResponse({'items': items, 'total_general': total_general})
def sumar_carrito(request, llave):
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        carrito[llave]['cantidad'] += 1
        request.session['carrito'] = carrito
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def restar_del_carrito(request, llave):
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        if carrito[llave]['cantidad'] > 1:
            carrito[llave]['cantidad'] -= 1
        else:
            del carrito[llave]
        request.session['carrito'] = carrito
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def eliminar_del_carrito(request, llave):
    carrito = obtener_carrito_seguro(request)
    if llave in carrito:
        del carrito[llave]
        request.session['carrito'] = carrito
        request.session.modified = True
    total_items = sum(item['cantidad'] for item in carrito.values()) if carrito else 0
    return JsonResponse({'status': 'ok', 'total_items': total_items})
def limpiar_carrito(request):
    if 'carrito' in request.session:
        del request.session['carrito']
        request.session.modified = True
    return JsonResponse({'status': 'ok', 'mensaje': 'Carrito vaciado'})
# ==========================================================================
# MÓDULO 3: CHECKOUT, BASE DE DATOS Y PAGOS
# ==========================================================================

def procesar_pedido(request):
    config = obtener_configuracion()
    if not pedidos_online_habilitados(config):
        return JsonResponse({'status': 'error', 'mensaje': 'Los pedidos por el celular estan desactivados por alta demanda.'})
    carrito = obtener_carrito_seguro(request)
    if not carrito: return JsonResponse({'status': 'error', 'mensaje': 'El carrito está vacío'})
    nombre = request.POST.get('nombre_cliente', '')
    telefono = request.POST.get('telefono_cliente', '')
    pago = request.POST.get('tipo_pago', 'mercadopago')
    tipo_entrega = request.POST.get('tipo_entrega', 'mostrador')
    numero_mesa = request.POST.get('numero_mesa', '')
    puesto_slug = request.session.get('puesto_carrito')
    punto_venta = PuntoVenta.objects.filter(slug=puesto_slug).first() if puesto_slug else None
    estado_inicial = 'pendiente'
    pedido = Pedido.objects.create(
        estado=estado_inicial, total=0, nombre_cliente=nombre, telefono_cliente=telefono,
        tipo_entrega=tipo_entrega, numero_mesa=numero_mesa, tipo_pago=pago, punto_venta=punto_venta
    )
    total_pedido = 0
    for llave, data in carrito.items():
        prod = get_object_or_404(Producto, id=int(data['producto_id']))
        total_extras = 0
        opciones_elegidas = ['variante', 'guarnicion', 'punto', 'relleno', 'salsa', 'adicional', 'hielo']
        for clave in opciones_elegidas:
            texto_opcion = data.get(clave, '')
            if texto_opcion:
                if "(+" in texto_opcion:
                    precios_pos = re.findall(r'\(\+(\d+(?:\.\d+)?)\)', texto_opcion)
                    for p in precios_pos:
                        total_extras += float(p)
                if "(-" in texto_opcion:
                    precios_neg = re.findall(r'\(\-(\d+(?:\.\d+)?)\)', texto_opcion)
                    for n in precios_neg:
                        total_extras -= float(n)
        precio_final_item = float(prod.precio) + total_extras
        total_pedido += precio_final_item * data['cantidad']
        DetallePedido.objects.create(
            pedido=pedido, producto=prod, cantidad=data['cantidad'], precio_unitario=precio_final_item,
            variante_elegida=data.get('variante', ''), guarnicion_elegida=data.get('guarnicion', ''),
            punto_coccion_elegido=data.get('punto', ''), relleno_elegido=data.get('relleno', ''),
            salsa_elegida=data.get('salsa', ''), adicional_elegido=data.get('adicional', ''),
            hielo_elegido=data.get('hielo', '')
        )
    # Descuento en efectivo configurable desde el panel.
    if pago == 'efectivo' and descuento_efectivo_vigente(config):
        porcentaje = float(getattr(config, 'descuento_efectivo_porcentaje', 10) or 0)
        total_pedido = float(total_pedido) * (1 - (porcentaje / 100))
    pedido.total = total_pedido
    pedido.save()
    request.session['carrito'] = {}
    request.session.modified = True
    mp_id = None
    nave_url = None
    if pago == 'mercadopago':
        try:
            sdk = mercadopago.SDK("APP_USR-6960919339468616-063018-a622f42c2ad724c453ba21e3cc173332-133199326")
            host = request.get_host()
            preference_data = {
                "items": [{"title": f"Pedido #{pedido.id}", "quantity": 1, "unit_price": float(pedido.total)}],
                "back_urls": {
                    "success": f"https://{host}/exito/{pedido.id}/",
                    "failure": f"https://{host}/",
                    "pending": f"https://{host}/exito/{pedido.id}/"
                },
                "auto_return": "approved", "external_reference": str(pedido.id),
                "notification_url": f"https://{host}/webhook-mp/"
            }
            res = sdk.preference().create(preference_data)
            mp_id = res.get("response", {}).get("id")
        except Exception as e: print(f"Error MP: {e}")
    elif pago == 'nave':
        try:
            host = request.get_host()
            TOKEN_NAVE = "TU_TOKEN_SECRETO_DE_NAVE_ACA"
            headers = {
                "Authorization": f"Bearer {TOKEN_NAVE}",
                "Content-Type": "application/json"
            }
            payload = {
                "external_reference": str(pedido.id),
                "title": f"Buffet SM - Pedido #{pedido.id}",
                "total_amount": float(pedido.total),
                "currency": "ARS",
                "webhook_url": f"https://{host}/webhook-nave/",
                "success_url": f"https://{host}/exito-nave/{pedido.id}/"
            }
            url_api_nave = "https://api.nave.mobi/v1/checkout"
            res_nave = requests.post(url_api_nave, json=payload, headers=headers, timeout=10)
            if res_nave.status_code in [200, 201]:
                datos_nave = res_nave.json()
                nave_url = datos_nave.get("checkout_url")
            else:
                print(f"Error en API Nave: {res_nave.text}")
        except Exception as e:
            print(f"Error de conexión con Nave: {e}")
    return JsonResponse({
        'status': 'ok',
        'pedido_id': pedido.id,
        'mp_id': mp_id,
        'nave_url': nave_url
    })
@csrf_exempt
def webhook_mercadopago(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            if data.get("action") == "payment.created" or data.get("type") == "payment":
                payment_id = data.get("data", {}).get("id")
                token_mp = "APP_USR-6960919339468616-063018-a622f42c2ad724c453ba21e3cc173332-133199326"
                headers = {"Authorization": f"Bearer {token_mp}"}
                mp_response = requests.get(f"https://api.mercadopago.com/v1/payments/{payment_id}", headers=headers)
                pago_info = mp_response.json()
                if pago_info.get("status") == "approved":
                    pedido_id = pago_info.get("external_reference")
                    pedido = Pedido.objects.get(id=pedido_id)
                    if pedido.estado == 'pendiente':
                        pedido.estado = 'preparacion'
                        pedido.mercado_pago_id = str(payment_id)
                        pedido.save()
            return JsonResponse({"status": "ok"}, status=200)
        except Exception as e: return JsonResponse({"error": str(e)}, status=500)
    return JsonResponse({"error": "Método no permitido"}, status=405)
def pago_exitoso(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    return render(request, 'pedidos/seguimiento.html', {'pedido': pedido})
@csrf_exempt
def webhook_nave(request):
    if request.method == 'POST':
        return JsonResponse({"status": "ok"}, status=200)
    return JsonResponse({"error": "Método no permitido"}, status=405)
def pago_exitoso_nave(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    return render(request, 'pedidos/seguimiento.html', {'pedido': pedido})
# ==========================================================================
# MÓDULO 4: PANEL DE CONTROL DE ADMINISTRACIÓN
# ==========================================================================

def login_dashboard(request):
    if request.session.get('dashboard_auth'): return redirect('pedidos:panel_control')
    if request.method == 'POST':
        if request.POST.get('pin') == '5968':
            request.session['dashboard_auth'] = True
            request.session.set_expiry(0)
            return redirect('pedidos:panel_control')
        else: messages.error(request, "PIN incorrecto. Acceso denegado.")
    return render(request, 'pedidos/login_dashboard.html')
def panel_control(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    Categoria.objects.get_or_create(nombre='Salon')
    config = obtener_configuracion()
    # Mantiene el filtro original de pagos online pendientes y además oculta
    # los trabajos temporales usados únicamente para imprimir desde Salón.
    pedidos = (
        Pedido.objects
        .exclude(tipo_pago='ticket_salon_temporal')
        .exclude(
            Q(tipo_pago__in=['mercadopago', 'nave'])
            & Q(estado='pendiente')
        )
        .order_by('-fecha_creacion')
    )
    productos = Producto.objects.all().order_by('categoria__nombre', 'orden', 'nombre')
    filtro_categoria = request.GET.get('categoria')
    filtro_puesto = request.GET.get('puesto')
    if filtro_categoria:
        productos = productos.filter(categoria__id=filtro_categoria)
    if filtro_puesto:
        productos = productos.filter(puntos_venta__id=filtro_puesto)

    opiniones = OpinionCliente.objects.all().order_by('-fecha_creacion')
    opiniones_no_leidas = opiniones.filter(leida=False).count()

    hoy = timezone.localdate()
    pedidos_hoy = (
        Pedido.objects
        .filter(fecha_creacion__date=hoy)
        .exclude(tipo_pago='ticket_salon_temporal')
    )

    ventas_hoy_total = (
        pedidos_hoy
        .exclude(estado='cancelado')
        .aggregate(total=Sum('total'))
        .get('total')
        or 0
    )

    pedidos_pendientes_count = pedidos.filter(estado='pendiente').count()
    pedidos_preparacion_count = pedidos.filter(estado='preparacion').count()
    pedidos_listos_count = pedidos.filter(estado='listo').count()
    productos_activos_count = Producto.objects.filter(disponible=True).count()
    productos_pausados_count = Producto.objects.filter(disponible=False).count()

    return render(request, 'pedidos/panel.html', {
        'pedidos': pedidos,
        'productos': productos,
        'puestos': PuntoVenta.objects.all(),
        'categorias': Categoria.objects.all(),
        'filtro_categoria': filtro_categoria,
        'filtro_puesto': filtro_puesto,
        'buffet_habilitado': config.buffet_habilitado,
        'opiniones': opiniones,
        'opiniones_no_leidas': opiniones_no_leidas,
        'mozos': Mozo.objects.all().order_by('nombre'),
        'configuracion': config,
        'salon_habilitado': getattr(config, 'salon_habilitado', True),
        'welcome_image_available': bienvenida_disponible(),
        'welcome_image_url': bienvenida_popup_url(),
        'welcome_images': bienvenida_popup_urls(),
        'ventas_hoy_total': ventas_hoy_total,
        'pedidos_pendientes_count': pedidos_pendientes_count,
        'pedidos_preparacion_count': pedidos_preparacion_count,
        'pedidos_listos_count': pedidos_listos_count,
        'productos_activos_count': productos_activos_count,
        'productos_pausados_count': productos_pausados_count,
    })
def agregar_producto(request):
    # La categoría Salon siempre debe existir para los productos internos del POS.
    Categoria.objects.get_or_create(nombre='Salon')

    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES)

        if form.is_valid():
            form.save()
            messages.success(
                request,
                'Producto guardado. Podés cargar otro sin salir de esta pantalla.'
            )

            # Después de guardar vuelve al mismo formulario vacío.
            # Esto agiliza la carga de varios productos seguidos.
            return redirect('pedidos:agregar_producto')
    else:
        form = ProductoForm()

    return render(request, 'pedidos/formulario_producto.html', {
        'form': form,
        'accion': 'Agregar Nuevo Producto'
    })
def editar_producto(request, producto_id):
    Categoria.objects.get_or_create(nombre='Salon')
    producto = get_object_or_404(Producto, id=producto_id)
    if request.method == 'POST':
        form = ProductoForm(request.POST, request.FILES, instance=producto)
        if form.is_valid():
            form.save()
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'status': 'ok'})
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
    get_object_or_404(Producto, id=producto_id).delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')
def editar_precio(request, producto_id):
    if request.method == 'POST':
        prod = get_object_or_404(Producto, id=producto_id)
        precio_limpio = request.POST.get('precio', '').replace(',', '.')
        prod.precio = precio_limpio
        prod.save()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')
def cambiar_estado_puesto(request, puesto_id):
    puesto = get_object_or_404(PuntoVenta, id=puesto_id)
    puesto.abierto = not puesto.abierto
    puesto.save()
    return JsonResponse({'esta_abierto': puesto.abierto})
def cambiar_disponibilidad(request, producto_id):
    prod = get_object_or_404(Producto, id=producto_id)
    prod.disponible = not prod.disponible
    prod.save()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok', 'disponible': prod.disponible})
    return redirect('pedidos:panel_control')
def eliminar_pedido(request, pedido_id):
    get_object_or_404(Pedido, id=pedido_id).delete()
    return redirect('pedidos:panel_control')
def eliminar_item_pedido(request, item_id):
    item = get_object_or_404(DetallePedido, id=item_id)
    pedido = item.pedido
    item.delete()
    nuevo_total = sum((i.cantidad * i.precio_unitario) for i in pedido.items.all())
    if nuevo_total == 0: pedido.delete()
    else:
        pedido.total = nuevo_total
        pedido.save()
    return redirect('pedidos:panel_control')
def actualizar_producto_puestos(request, producto_id):
    if request.method == 'POST': get_object_or_404(Producto, id=producto_id).puntos_venta.set(request.POST.getlist('puestos'))
    return redirect('pedidos:panel_control')
def cambiar_estado_pedido(request, pedido_id, nuevo_estado):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.estado = nuevo_estado
    if nuevo_estado == 'preparacion':
        pedido.impreso_caja = False
        cache.delete(f'solo_cuenta_{pedido.id}')
    pedido.save()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok', 'estado': nuevo_estado})
    return redirect('pedidos:panel_control')
def eliminar_todo_historial(request):
    Pedido.objects.all().delete()
    try:
        with connection.cursor() as cursor:
            if connection.vendor == 'sqlite':
                cursor.execute("DELETE FROM sqlite_sequence WHERE name='pedidos_pedido';")
            elif connection.vendor == 'postgresql':
                cursor.execute("ALTER SEQUENCE pedidos_pedido_id_seq RESTART WITH 1;")
            elif connection.vendor == 'mysql':
                cursor.execute("ALTER TABLE pedidos_pedido AUTO_INCREMENT = 1;")
    except Exception as e:
        print("Aviso: No se pudo reiniciar el contador de IDs:", e)
    return redirect('pedidos:panel_control')

# ==========================================================================
# MOZOS / PERSONAL DE SALÓN
# ==========================================================================

def agregar_mozo(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    nombre = request.POST.get('nombre', '').strip()
    if len(nombre) < 2:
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

def api_pedidos_pendientes(request):
    pedidos_nuevos = Pedido.objects.filter(
        Q(estado__in=['preparacion', 'listo']) | Q(estado='pendiente', tipo_pago='efectivo'),
        impreso_caja=False
    )
    data = []
    for p in pedidos_nuevos:
        items_cocina = []
        items_barra = []
        items_caja = []
        for item in p.items.all():
            detalle_texto = item.producto.nombre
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
            item_data = {'nombre': detalle_texto + texto_opciones, 'cantidad': item.cantidad}
            cat_nombre = item.producto.categoria.nombre.lower() if item.producto and item.producto.categoria else ""
            if "bebida" in cat_nombre or "cafe" in cat_nombre or "café" in cat_nombre or "cafeteria" in cat_nombre:
                items_barra.append(item_data)
            else:
                items_cocina.append(item_data)
        hora_pedido = localtime(p.fecha_creacion).strftime('%H:%M')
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
            'hora': hora_pedido,
            'cliente': nombre_final,
            'entrega': p.tipo_entrega.upper() if p.tipo_entrega else "MOSTRADOR",
            'mesa': p.numero_mesa if p.numero_mesa else '-',
            'pago': p.tipo_pago.upper() if p.tipo_pago else "EFECTIVO",
            'total': f"${p.total:.2f}",
            'imprimir_ticket_cobro': imprimir_cobro,
            'items_caja': items_caja,
            'items_cocina': items_cocina,
            'items_barra': items_barra
        })
    return JsonResponse({'status': 'ok', 'pedidos': data})
@csrf_exempt
def api_marcar_impreso(request, pedido_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'})
    try:
        pedido = Pedido.objects.get(id=pedido_id)
        # Los pedidos creados por el POS de Salón se usan únicamente como
        # cola de impresión y no deben aparecer en historial/cierre de caja.
        if pedido.tipo_pago == 'ticket_salon_temporal':
            cache.delete(f'solo_cuenta_{pedido_id}')
            pedido.delete()
            return JsonResponse({'status': 'ok'})
        pedido.impreso_caja = True
        pedido.save()
        cache.delete(f'solo_cuenta_{pedido_id}')
        return JsonResponse({'status': 'ok'})
    except Pedido.DoesNotExist:
        return JsonResponse({'status': 'error', 'mensaje': 'Pedido no encontrado'})
def estado_pedido_api(request, pedido_id):
    try:
        pedido = Pedido.objects.get(id=pedido_id)
        return JsonResponse({
            'success': True,
            'estado': pedido.estado,
            'tipo_entrega': pedido.tipo_entrega,
            'tipo_pago': pedido.tipo_pago
        })
    except Pedido.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Pedido no encontrado'})
def seguimiento_pedido(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    return render(request, 'pedidos/seguimiento.html', {'pedido': pedido})

@csrf_exempt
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
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except (json.JSONDecodeError, UnicodeDecodeError):
            payload = {}
        campo = str(payload.get('campo', '')).strip()
        valor = str(payload.get('valor', '')).strip()

    config = obtener_configuracion()

    campos_booleanos = {
        'buffet_habilitado',
        'descuento_efectivo_activo',
        'cierre_automatico_activo',
        'mostrar_promociones',
        'mostrar_opiniones',
        'mostrar_google_reviews',
        'mostrar_bienvenida',
        'salon_habilitado',
    }

    campos_actualizados = []

    if campo in campos_booleanos:
        setattr(config, campo, valor.lower() in {'1', 'true', 'on', 'yes', 'si', 'sí'})
        campos_actualizados.append(campo)

    elif campo == 'descuento_efectivo_porcentaje':
        try:
            config.descuento_efectivo_porcentaje = max(0, min(int(valor), 100))
        except (TypeError, ValueError):
            return JsonResponse({'status': 'error', 'mensaje': 'Ingresá un porcentaje válido.'}, status=400)
        campos_actualizados.append(campo)

    elif campo == 'hora_cierre':
        try:
            config.hora_cierre = datetime.strptime(valor, '%H:%M').time()
        except (TypeError, ValueError):
            return JsonResponse({'status': 'error', 'mensaje': 'Ingresá una hora válida.'}, status=400)
        campos_actualizados.append(campo)

    else:
        return JsonResponse({'status': 'error', 'mensaje': 'Configuración no permitida.'}, status=400)

    # Si el cierre automático está prendido y ya pasó la hora, pausa pedidos.
    if cierre_automatico_en_curso(config) and config.buffet_habilitado:
        config.buffet_habilitado = False
        if 'buffet_habilitado' not in campos_actualizados:
            campos_actualizados.append('buffet_habilitado')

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
        'cierre_automatico_activo': config.cierre_automatico_activo,
        'hora_cierre': config.hora_cierre.strftime('%H:%M') if config.hora_cierre else '',
        'mostrar_promociones': config.mostrar_promociones,
        'mostrar_opiniones': config.mostrar_opiniones,
        'mostrar_google_reviews': config.mostrar_google_reviews,
        'mostrar_bienvenida': config.mostrar_bienvenida,
        'salon_habilitado': config.salon_habilitado,
    })


@csrf_exempt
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

    # Validamos todo antes de guardar para no dejar cargas a medias.
    for archivo in archivos:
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
        with open(ruta_final, 'wb+') as destino:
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


@csrf_exempt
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
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    config = obtener_configuracion()
    config.buffet_habilitado = not config.buffet_habilitado
    config.save()
    return redirect('pedidos:panel_control')
def ticket_mesa(request, pedido_id):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'})
    pedido = get_object_or_404(Pedido, id=pedido_id)
    cache.set(f'solo_cuenta_{pedido.id}', True, timeout=120)
    pedido.impreso_caja = False
    pedido.save()
    return JsonResponse({'status': 'ok'})
# ==========================================================================
# MÓDULO 6: BACKUP
# ==========================================================================

def descargar_backup_secreto(request):
    if not request.session.get('dashboard_auth'):
        raise Http404("No estás autorizado para descargar el respaldo.")
    base_dir = settings.BASE_DIR
    json_path = os.path.join(base_dir, 'backup_automatico.json')
    tar_path = os.path.join(base_dir, 'backup_completo.tar.gz')
    try:
        with open(json_path, 'w', encoding='utf-8') as f:
            call_command('dumpdata', 'pedidos', indent=4, stdout=f)
        with tarfile.open(tar_path, "w:gz") as tar:
            if os.path.exists(os.path.join(base_dir, 'media')):
                tar.add(os.path.join(base_dir, 'media'), arcname='media')
            if os.path.exists(json_path):
                tar.add(json_path, arcname='backup.json')
        if os.path.exists(tar_path):
            with open(tar_path, 'rb') as fh:
                response = HttpResponse(fh.read(), content_type="application/x-tar")
                response['Content-Disposition'] = 'attachment; filename=backup_buffet_completo.tar.gz'
                return response
    except Exception as e:
        print(f"Error generando backup: {e}")
    raise Http404("Hubo un error al generar el archivo de respaldo.")
# ==========================================================================
# MÓDULO 7: CIERRE DE CAJA Y ESTADÍSTICAS POR MOSTRADOR
# ==========================================================================

def api_resumen_ventas(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'})

    # Solo entran ventas reales. Los tickets temporales usados para imprimir
    # una cuenta del salón siguen quedando afuera del cierre.
    pedidos_validos = (
        Pedido.objects
        .exclude(estado='cancelado')
        .exclude(tipo_pago='ticket_salon_temporal')
        .exclude(
            Q(tipo_pago__in=['mercadopago', 'nave'])
            & Q(estado='pendiente')
        )
    )

    datos_mostradores = []
    gran_total = Decimal('0.00')

    def agregar_bloque(nombre, pedidos_queryset):
        nonlocal gran_total
        if not pedidos_queryset.exists():
            return

        total_ventas = sum((pedido.total for pedido in pedidos_queryset), Decimal('0.00'))
        gran_total += total_ventas
        detalles = DetallePedido.objects.filter(pedido__in=pedidos_queryset).select_related('producto')
        productos_vendidos = {}

        for detalle in detalles:
            nombre_producto = detalle.producto.nombre if detalle.producto else 'Producto eliminado'
            productos_vendidos[nombre_producto] = productos_vendidos.get(nombre_producto, 0) + detalle.cantidad

        productos_ordenados = sorted(productos_vendidos.items(), key=lambda item: item[1], reverse=True)

        datos_mostradores.append({
            'nombre': nombre,
            'total_ventas': float(total_ventas),
            'cantidad_pedidos': pedidos_queryset.count(),
            'efectivo': float(sum(
                (pedido.total for pedido in pedidos_queryset if pedido.tipo_pago == 'efectivo'),
                Decimal('0.00')
            )),
            'mercadopago': float(sum(
                (pedido.total for pedido in pedidos_queryset if pedido.tipo_pago == 'mercadopago'),
                Decimal('0.00')
            )),
            'debito': float(sum(
                (pedido.total for pedido in pedidos_queryset if pedido.tipo_pago == 'debito'),
                Decimal('0.00')
            )),
            'productos': [
                {'nombre': nombre_producto, 'cantidad': cantidad}
                for nombre_producto, cantidad in productos_ordenados
            ]
        })

    for puesto in PuntoVenta.objects.all():
        agregar_bloque(puesto.nombre, pedidos_validos.filter(punto_venta=puesto))

    # Las ventas del POS de mesas aparecen separadas en el cierre principal.
    pedidos_salon = pedidos_validos.filter(
        punto_venta__isnull=True,
        tipo_entrega='mesa'
    )
    agregar_bloque('Salón / Mesas', pedidos_salon)

    pedidos_generales = (
        pedidos_validos
        .filter(punto_venta__isnull=True)
        .exclude(tipo_entrega='mesa')
    )
    agregar_bloque('General / Sin Asignar', pedidos_generales)

    return JsonResponse({
        'status': 'ok',
        'gran_total': float(gran_total),
        'mostradores': datos_mostradores
    })

# ===========================================================================
# MÓDULO 8: POS DE SALÓN
# ===========================================================================

def salon(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')
    if not getattr(obtener_configuracion(), 'salon_habilitado', True):
        messages.error(request, 'El módulo Salón / Mesas está desactivado.')
        return redirect('pedidos:panel_control')

    productos_bd = (
        Producto.objects
        .filter(disponible=True)
        .select_related('categoria')
        .order_by('categoria__nombre', 'orden', 'nombre')
    )

    productos_js = [
        {
            'id': producto.id,
            'codigo': producto.codigo_rapido if producto.codigo_rapido else str(producto.id),
            'nombre': producto.nombre,
            'precio': float(producto.precio),
        }
        for producto in productos_bd
    ]

    mozos_js = [
        {
            'id': mozo.id,
            'nombre': mozo.nombre,
        }
        for mozo in Mozo.objects.all().order_by('nombre')
    ]


    pedidos_web_qs = (
        Pedido.objects
        .filter(
            tipo_entrega='mesa',
            tipo_pago='efectivo',
        )
        .exclude(numero_mesa__isnull=True)
        .exclude(numero_mesa__exact='')
        .exclude(estado__in=['cancelado', 'entregado'])
        .exclude(tipo_pago='ticket_salon_temporal')
        .exclude(nombre_cliente__istartswith='POS SALON')
        .prefetch_related('items__producto')
        .order_by('numero_mesa', 'fecha_creacion', 'id')
    )

    pedidos_web_salon_js = []

    for pedido in pedidos_web_qs:
        for detalle in pedido.items.all():
            producto = detalle.producto
            codigo = ''
            nombre = 'Producto eliminado'
            producto_id = 0

            if producto:
                producto_id = producto.id
                codigo = producto.codigo_rapido if producto.codigo_rapido else str(producto.id)
                nombre = producto.nombre

            pedidos_web_salon_js.append({
                'mesa': str(pedido.numero_mesa or '').strip(),
                'pedido_id': pedido.id,
                'detalle_id': detalle.id,
                'producto_id': producto_id,
                'codigo': codigo,
                'nombre': nombre,
                'precio': float(detalle.precio_unitario or 0),
                'cantidad': int(detalle.cantidad or 1),
                'origen': 'web',
            })

    return render(request, 'pedidos/salon.html', {
        'mesas': range(1, 101),
        'productos': productos_js,
        'mozos': mozos_js,
        'pedidos_web_salon': pedidos_web_salon_js,
    })


def imprimir_ticket_salon(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'status': 'error', 'mensaje': 'JSON inválido'}, status=400)
    mesa = str(payload.get('mesa', '')).strip()
    mozo = str(payload.get('mozo', '')).strip()
    items = payload.get('items', [])
    if not mesa:
        return JsonResponse({'status': 'error', 'mensaje': 'Falta el número de mesa'}, status=400)
    if not isinstance(items, list) or not items:
        return JsonResponse({'status': 'error', 'mensaje': 'No hay productos para imprimir'}, status=400)
    pedido = Pedido.objects.create(
        estado='preparacion',
        total=Decimal('0.00'),
        nombre_cliente='POS SALON',
        tipo_entrega='mesa',
        numero_mesa=mesa,
        mozo=mozo[:100],
        tipo_pago='ticket_salon_temporal',
        impreso_caja=False,
    )
    total_calculado = Decimal('0.00')
    detalles_creados = 0
    try:
        for item in items:
            if not isinstance(item, dict):
                continue
            producto = None
            producto_id = item.get('producto_id')
            codigo = str(item.get('codigo', '')).strip()
            if producto_id:
                try:
                    producto = Producto.objects.filter(id=int(producto_id)).first()
                except (TypeError, ValueError):
                    producto = None
            if producto is None and codigo:
                producto = Producto.objects.filter(codigo_rapido=codigo).first()
            if producto is None and codigo.isdigit():
                producto = Producto.objects.filter(id=int(codigo)).first()
            if producto is None:
                continue
            try:
                cantidad = int(item.get('cantidad', 1))
            except (TypeError, ValueError):
                cantidad = 1
            if cantidad < 1:
                cantidad = 1
            try:
                precio = Decimal(str(item.get('precio', producto.precio)))
            except (InvalidOperation, TypeError, ValueError):
                precio = Decimal(str(producto.precio))
            if precio < 0:
                precio = Decimal('0.00')
            DetallePedido.objects.create(
                pedido=pedido,
                producto=producto,
                cantidad=cantidad,
                precio_unitario=precio,
            )
            total_calculado += precio * cantidad
            detalles_creados += 1
        if detalles_creados == 0:
            pedido.delete()
            return JsonResponse({
                'status': 'error',
                'mensaje': 'No se pudo relacionar ningún producto con la base de datos.',
            }, status=400)
        pedido.total = total_calculado
        pedido.save(update_fields=['total'])
        return JsonResponse({
            'status': 'ok',
            'ticket_id': pedido.id,
            'mensaje': 'Ticket enviado a la cola de la caja.',
        })
    except Exception as error:
        pedido.delete()
        return JsonResponse({
            'status': 'error',
            'mensaje': 'Error preparando el ticket: ' + str(error),
        }, status=500)

# ===========================================================================
# COBRO REAL DE MESAS - ENTRA AL CIERRE DE CAJA
# ===========================================================================

def cobrar_mesa_salon(request):
    if not request.session.get('dashboard_auth'):
        return JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'status': 'error', 'mensaje': 'JSON inválido'}, status=400)

    mesa = str(payload.get('mesa', '')).strip()
    mozo = str(payload.get('mozo', '')).strip()
    tipo_pago = str(payload.get('tipo_pago', '')).strip().lower()
    modo_fiscal = bool(payload.get('modo_fiscal'))
    items = payload.get('items', [])
    medios_validos = {'efectivo', 'mercadopago', 'debito'}

    if not mesa:
        return JsonResponse({'status': 'error', 'mensaje': 'Falta el número de mesa'}, status=400)
    if tipo_pago not in medios_validos:
        return JsonResponse({'status': 'error', 'mensaje': 'Elegí un medio de pago válido.'}, status=400)
    if not isinstance(items, list) or not items:
        return JsonResponse({'status': 'error', 'mensaje': 'No hay productos para cobrar'}, status=400)

    try:
        with transaction.atomic():
            items_pos = []
            web_pedido_ids = set()
            web_detalles_por_id = {}

            for item in items:
                if not isinstance(item, dict):
                    continue

                pedido_id = item.get('pedido_id')
                detalle_id = item.get('detalle_id')

                try:
                    pedido_id_int = int(pedido_id) if pedido_id else 0
                except (TypeError, ValueError):
                    pedido_id_int = 0

                try:
                    detalle_id_int = int(detalle_id) if detalle_id else 0
                except (TypeError, ValueError):
                    detalle_id_int = 0

                if pedido_id_int > 0:
                    web_pedido_ids.add(pedido_id_int)
                    if detalle_id_int > 0:
                        web_detalles_por_id[detalle_id_int] = item
                    continue

                items_pos.append(item)

            pedido_pos = None
            total_pos = Decimal('0.00')
            detalles_creados = 0

            if items_pos:
                pedido_pos = Pedido.objects.create(
                    estado='listo',
                    total=Decimal('0.00'),
                    nombre_cliente='POS SALON FISCAL' if modo_fiscal else 'POS SALON',
                    tipo_entrega='mesa',
                    numero_mesa=mesa[:10],
                    mozo=mozo[:100],
                    tipo_pago=tipo_pago,
                    punto_venta=None,
                    impreso_caja=False,
                )

                for item in items_pos:
                    if not isinstance(item, dict):
                        continue

                    producto = None
                    producto_id = item.get('producto_id')
                    codigo = str(item.get('codigo', '')).strip()

                    if producto_id:
                        try:
                            producto = Producto.objects.filter(id=int(producto_id)).first()
                        except (TypeError, ValueError):
                            producto = None
                    if producto is None and codigo:
                        producto = Producto.objects.filter(codigo_rapido=codigo).first()
                    if producto is None and codigo.isdigit():
                        producto = Producto.objects.filter(id=int(codigo)).first()
                    if producto is None:
                        continue

                    try:
                        cantidad = int(item.get('cantidad', 1))
                    except (TypeError, ValueError):
                        cantidad = 1
                    if cantidad < 1:
                        cantidad = 1

                    try:
                        precio = Decimal(str(item.get('precio', producto.precio)))
                    except (InvalidOperation, TypeError, ValueError):
                        precio = Decimal(str(producto.precio))
                    if precio < 0:
                        precio = Decimal('0.00')

                    DetallePedido.objects.create(
                        pedido=pedido_pos,
                        producto=producto,
                        cantidad=cantidad,
                        precio_unitario=precio,
                    )
                    total_pos += precio * cantidad
                    detalles_creados += 1

                if detalles_creados == 0:
                    pedido_pos.delete()
                    pedido_pos = None
                else:
                    pedido_pos.total = total_pos
                    pedido_pos.save(update_fields=['total'])
                    cache.set(f'solo_cuenta_{pedido_pos.id}', True, timeout=300)

            total_web = Decimal('0.00')
            pedidos_web_cerrados = []

            if web_pedido_ids:
                detalles_web = (
                    DetallePedido.objects
                    .select_for_update()
                    .select_related('pedido', 'producto')
                    .filter(
                        pedido_id__in=web_pedido_ids,
                        pedido__tipo_entrega='mesa',
                    )
                )

                for detalle in detalles_web:
                    datos_item = web_detalles_por_id.get(detalle.id)

                    if datos_item:
                        try:
                            cantidad = int(datos_item.get('cantidad', detalle.cantidad))
                        except (TypeError, ValueError):
                            cantidad = detalle.cantidad or 1
                        if cantidad < 1:
                            cantidad = 1

                        try:
                            precio = Decimal(str(datos_item.get('precio', detalle.precio_unitario)))
                        except (InvalidOperation, TypeError, ValueError):
                            precio = detalle.precio_unitario or Decimal('0.00')
                        if precio < 0:
                            precio = Decimal('0.00')

                        detalle.cantidad = cantidad
                        detalle.precio_unitario = precio
                        detalle.save(update_fields=['cantidad', 'precio_unitario'])

                pedidos_web = (
                    Pedido.objects
                    .select_for_update()
                    .filter(
                        id__in=web_pedido_ids,
                        tipo_entrega='mesa',
                    )
                    .exclude(estado__in=['cancelado', 'entregado'])
                )

                for pedido_web in pedidos_web:
                    total_pedido = Decimal('0.00')

                    for detalle in pedido_web.items.all():
                        total_pedido += Decimal(str(detalle.precio_unitario or 0)) * int(detalle.cantidad or 1)

                    pedido_web.total = total_pedido
                    pedido_web.estado = 'entregado'
                    pedido_web.tipo_pago = tipo_pago
                    pedido_web.mozo = mozo[:100]
                    pedido_web.save(update_fields=['total', 'estado', 'tipo_pago', 'mozo'])

                    total_web += total_pedido
                    pedidos_web_cerrados.append(pedido_web.id)

            if not pedido_pos and not pedidos_web_cerrados:
                return JsonResponse({'status': 'error', 'mensaje': 'No se pudo registrar ningún producto.'}, status=400)

            total_general = total_pos + total_web

    except ValueError as error:
        return JsonResponse({'status': 'error', 'mensaje': str(error)}, status=400)
    except Exception as error:
        return JsonResponse({
            'status': 'error',
            'mensaje': 'Error registrando el cobro: ' + str(error),
        }, status=500)

    return JsonResponse({
        'status': 'ok',
        'pedido_id': pedido_pos.id if pedido_pos else (pedidos_web_cerrados[0] if pedidos_web_cerrados else None),
        'pedidos_web_cerrados': pedidos_web_cerrados,
        'total': float(total_general),
        'tipo_pago': tipo_pago,
        'mensaje': 'Mesa cerrada desde Salón POS.',
    })
