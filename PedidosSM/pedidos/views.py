import json
import re  # Necesario para extraer múltiples precios de una misma opción
import requests
import urllib.parse
import mercadopago
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.utils.timezone import localtime  # Para obtener la hora exacta en Argentina
from .models import Producto, Pedido, DetallePedido, PuntoVenta, Categoria
from .whatsapp import notificar_nuevo_pedido, notificar_pago_procesado, notificar_pedido_listo, notificar_pedido_cancelado

# ==========================================================================
# MÓDULO 1: VISTAS DEL CLIENTE (MENÚ PÚBLICO)
# ==========================================================================

def bienvenida(request):
    """Muestra la pantalla inicial para elegir a qué mostrador comprarle."""
    puestos = PuntoVenta.objects.filter(abierto=True)
    return render(request, 'pedidos/bienvenida.html', {'puestos': puestos})

def inicio(request):
    """Carga el menú de productos filtrado por el mostrador seleccionado."""
    puestos = PuntoVenta.objects.all()
    puesto_slug = request.GET.get('puesto')
    
    # Si entra sin puesto, lo devolvemos a la pantalla de bienvenida
    if not puesto_slug: 
        return redirect('pedidos:bienvenida')
    
    puesto_activo = get_object_or_404(PuntoVenta, slug=puesto_slug)
    
    # Lógica de seguridad: Si el cliente cambia de puesto (ej: de Kiosco a Parrilla), 
    # le vaciamos el carrito para no mezclar pedidos.
    puesto_carrito = request.session.get('puesto_carrito')
    if puesto_carrito and puesto_carrito != puesto_slug:
        request.session['carrito'] = {}
        request.session['puesto_carrito'] = puesto_slug
        request.session.modified = True
        messages.warning(request, f"Iniciamos pedido nuevo en {puesto_activo.nombre}")
    elif not puesto_carrito:
        request.session['puesto_carrito'] = puesto_slug
        request.session.modified = True

    productos = Producto.objects.filter(disponible=True, puntos_venta=puesto_activo).order_by('categoria__nombre')
    return render(request, 'pedidos/inicio.html', {'puestos': puestos, 'puesto_activo': puesto_activo, 'productos': productos})


# ==========================================================================
# MÓDULO 2: LÓGICA INTERNA DEL CARRITO DE COMPRAS (SESIONES)
# ==========================================================================

def obtener_carrito_seguro(request):
    """Extrae el carrito de la sesión. Si está corrupto, devuelve uno vacío."""
    carrito = request.session.get('carrito', {})
    if any(not isinstance(data, dict) for data in carrito.values()):
        carrito = {}
        request.session['carrito'] = carrito
        request.session.modified = True
    return carrito

def agregar_al_carrito(request, producto_id):
    """Recibe los datos del frontend y arma el producto en la memoria temporal."""
    producto = get_object_or_404(Producto, id=producto_id)
    
    # Rescatamos las opciones elegidas por URL
    variante = request.GET.get('variante', '')
    guarnicion = request.GET.get('guarnicion', '')
    punto = request.GET.get('punto', '')
    relleno = request.GET.get('relleno', '')
    salsa = request.GET.get('salsa', '')
    adicional = request.GET.get('adicional', '')
    hielo = request.GET.get('hielo', '')
    puesto_actual = request.GET.get('puesto')
    
    carrito = obtener_carrito_seguro(request)
    
    # Previene que agreguen productos hackeando la URL si el puesto no lo vende
    puestos_producto = producto.puntos_venta.values_list('slug', flat=True)
    if puesto_actual and puesto_actual not in puestos_producto:
        carrito = {} 

    # Generamos una "llave" única agrupando el ID y todas sus opciones elegidas.
    # Así, si pide dos "Fideos con Fileto", se suman en un solo renglón (Cantidad: 2)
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
    """Le envía al frontend el detalle del carrito con los precios matemáticos ya calculados."""
    carrito = obtener_carrito_seguro(request)
    items = []
    total_general = 0
    
    for llave, data in carrito.items():
        try:
            prod = Producto.objects.get(id=int(data['producto_id']))
            precio_base = float(prod.precio)
            total_extras = 0
            
            # 🔥 MOTOR MATEMÁTICO: Busca todos los "(+1500)" y los suma al precio base.
            opciones_elegidas = ['variante', 'guarnicion', 'punto', 'relleno', 'salsa', 'adicional', 'hielo']
            for clave in opciones_elegidas:
                texto_opcion = data.get(clave, '')
                if texto_opcion and "(+" in texto_opcion:
                    # Usamos Expresiones Regulares para encontrar TODOS los números entre paréntesis
                    precios = re.findall(r'\(\+(\d+(?:\.\d+)?)\)', texto_opcion)
                    for p in precios:
                        total_extras += float(p)
            
            precio_final = precio_base + total_extras
            sub = precio_final * data['cantidad']
            total_general += sub
            
            # Formateo del nombre para que en el ticket salga "Milanesa (Papas Fritas + Limón)"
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

# Controles rápidos de sumar, restar, quitar y vaciar del frontend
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
# MÓDULO 3: CHECKOUT, BASE DE DATOS Y MERCADO PAGO
# ==========================================================================

def procesar_pedido(request):
    """Convierte la sesión del carrito en un Pedido real grabado en la Base de Datos."""
    carrito = obtener_carrito_seguro(request)
    if not carrito: return JsonResponse({'status': 'error', 'mensaje': 'El carrito está vacío'})

    nombre = request.POST.get('nombre_cliente', '')
    telefono = request.POST.get('telefono_cliente', '')
    pago = request.POST.get('tipo_pago', 'mercadopago')
    tipo_entrega = request.POST.get('tipo_entrega', 'mostrador')
    numero_mesa = request.POST.get('numero_mesa', '')
    puesto_slug = request.session.get('puesto_carrito')
    punto_venta = PuntoVenta.objects.filter(slug=puesto_slug).first() if puesto_slug else None

    estado_inicial = 'pendiente' if pago == 'mercadopago' else 'preparacion'

    # Creamos la Cabecera del Pedido
    pedido = Pedido.objects.create(
        estado=estado_inicial, total=0, nombre_cliente=nombre, telefono_cliente=telefono,
        tipo_entrega=tipo_entrega, numero_mesa=numero_mesa, tipo_pago=pago, punto_venta=punto_venta
    )
    
    total_pedido = 0
    
    # Creamos cada ítem usando la misma lógica matemática para asegurar que no falte ni un centavo
    for llave, data in carrito.items():
        prod = get_object_or_404(Producto, id=int(data['producto_id']))
        
        total_extras = 0
        opciones_elegidas = ['variante', 'guarnicion', 'punto', 'relleno', 'salsa', 'adicional', 'hielo']
        for clave in opciones_elegidas:
            texto_opcion = data.get(clave, '')
            if texto_opcion and "(+" in texto_opcion:
                precios = re.findall(r'\(\+(\d+(?:\.\d+)?)\)', texto_opcion)
                for p in precios:
                    total_extras += float(p)
        
        precio_final_item = float(prod.precio) + total_extras
        total_pedido += precio_final_item * data['cantidad']
        
        # Grabado del detalle
        DetallePedido.objects.create(
            pedido=pedido, producto=prod, cantidad=data['cantidad'], precio_unitario=precio_final_item, 
            variante_elegida=data.get('variante', ''), guarnicion_elegida=data.get('guarnicion', ''), 
            punto_coccion_elegido=data.get('punto', ''), relleno_elegido=data.get('relleno', ''),
            salsa_elegida=data.get('salsa', ''), adicional_elegido=data.get('adicional', ''),
            hielo_elegido=data.get('hielo', '')
        )
    
    pedido.total = total_pedido
    pedido.save()

    # Si es efectivo, avisamos por WP. Si es MP, esperamos la confirmación del Webhook.
    if pago != 'mercadopago':
        try: notificar_nuevo_pedido(pedido.id)
        except Exception as e: print(f"Falló WhatsApp: {e}")

    # Borramos la sesión para dejarlo listo para un nuevo cliente
    request.session['carrito'] = {}
    request.session.modified = True

    # Generación de la preferencia de cobro en Mercado Pago
    mp_id = None
    if pago == 'mercadopago':
        try:
            sdk = mercadopago.SDK("APP_USR-1866316426912501-060902-b1cd9c1e30a9838926aaa25fb4b561e1-3449683431")
            host = request.get_host()
            preference_data = {
                "items": [{"title": f"Pedido #{pedido.id}", "quantity": 1, "unit_price": float(pedido.total)}],
                "back_urls": { "success": f"https://{host}/exito/{pedido.id}/", "failure": f"https://{host}/", "pending": f"https://{host}/" },
                "auto_return": "approved", "external_reference": str(pedido.id),
                "notification_url": f"https://{host}/webhook-mp/"
            }
            res = sdk.preference().create(preference_data)
            mp_id = res.get("response", {}).get("id")
        except Exception as e: print(f"Error MP: {e}")
    
    return JsonResponse({'status': 'ok', 'pedido_id': pedido.id, 'mp_id': mp_id})

@csrf_exempt
def webhook_mercadopago(request):
    """Callback silencioso. Mercado Pago nos llama acá para avisar que el pago entró."""
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            if data.get("action") == "payment.created" or data.get("type") == "payment":
                payment_id = data.get("data", {}).get("id")
                token_mp = "APP_USR-1866316426912501-060902-b1cd9c1e30a9838926aaa25fb4b561e1-3449683431"
                headers = {"Authorization": f"Bearer {token_mp}"}
                mp_response = requests.get(f"https://api.mercadopago.com/v1/payments/{payment_id}", headers=headers)
                pago_info = mp_response.json()
                
                # Si está aprobado, lo pasamos a cocina y disparamos WhatsApp
                if pago_info.get("status") == "approved":
                    pedido_id = pago_info.get("external_reference")
                    pedido = Pedido.objects.get(id=pedido_id)
                    if pedido.estado == 'pendiente':
                        pedido.estado = 'preparacion'
                        pedido.mercado_pago_id = str(payment_id)
                        pedido.save()
                        notificar_pago_procesado(pedido.id)
            return JsonResponse({"status": "ok"}, status=200)
        except Exception as e: return JsonResponse({"error": str(e)}, status=500)
    return JsonResponse({"error": "Método no permitido"}, status=405)

def pago_exitoso(request, pedido_id):
    """A donde el navegador vuelve luego de pagar."""
    pedido = get_object_or_404(Pedido, id=pedido_id)
    if pedido.estado == 'pendiente':
        pedido.estado = 'preparacion'
        pedido.save()
    telefono_buffet = "5491178246455"
    nombre_limpio = pedido.nombre_cliente.split(" (Nota:")[0] if pedido.nombre_cliente else "Cliente"
    mensaje = f"Hola, soy {nombre_limpio}. Acabo de pagar por Mercado Pago mi pedido #{pedido.id}. ¡Quedo a la espera de que me avisen cuando esté listo!"
    return redirect(f"https://wa.me/{telefono_buffet}?text={urllib.parse.quote(mensaje)}")


# ==========================================================================
# MÓDULO 4: PANEL DE CONTROL DE ADMINISTRACIÓN
# ==========================================================================

def login_dashboard(request):
    if request.session.get('dashboard_auth'): return redirect('pedidos:panel_control')
    if request.method == 'POST':
        if request.POST.get('pin') == '5968':
            request.session['dashboard_auth'] = True
            return redirect('pedidos:panel_control')
        else: messages.error(request, "PIN incorrecto. Acceso denegado.")
    return render(request, 'pedidos/login_dashboard.html')

def panel_control(request):
    if not request.session.get('dashboard_auth'): return redirect('pedidos:login_dashboard')
    pedidos = Pedido.objects.all().order_by('-fecha_creacion')
    productos = Producto.objects.all().order_by('categoria__nombre', 'nombre')
    
    filtro_categoria = request.GET.get('categoria')
    filtro_puesto = request.GET.get('puesto')
    if filtro_categoria: productos = productos.filter(categoria__id=filtro_categoria)
    if filtro_puesto: productos = productos.filter(puntos_venta__id=filtro_puesto)

    return render(request, 'pedidos/panel.html', {
        'pedidos': pedidos, 'productos': productos, 'puestos': PuntoVenta.objects.all(),
        'categorias': Categoria.objects.all(), 'filtro_categoria': filtro_categoria, 'filtro_puesto': filtro_puesto,
    })

# --- CRUD de Productos y Modificaciones Rápidas ---
def agregar_producto(request):
    if request.method == 'POST':
        cat = Categoria.objects.get(id=request.POST.get('categoria'))
        prod = Producto.objects.create(nombre=request.POST.get('nombre'), precio=request.POST.get('precio'), categoria=cat)
        prod.puntos_venta.set(request.POST.getlist('puestos'))
    return redirect('pedidos:panel_control')

def eliminar_producto(request, producto_id):
    get_object_or_404(Producto, id=producto_id).delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')

def editar_precio(request, producto_id):
    if request.method == 'POST':
        prod = get_object_or_404(Producto, id=producto_id)
        prod.precio = request.POST.get('precio')
        prod.save()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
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
    pedido.save()
    try:
        # Enviar WP automático al cliente cuando se le marca "¡Listo!" o similar.
        if pedido.telefono_cliente:
            if nuevo_estado == 'preparacion': notificar_nuevo_pedido(pedido.id)
            elif nuevo_estado == 'listo': notificar_pedido_listo(pedido.id)
            elif nuevo_estado == 'cancelado': notificar_pedido_cancelado(pedido.id)
    except Exception as e: print(f"Error WhatsApp: {e}")
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok', 'estado': nuevo_estado})
    return redirect('pedidos:panel_control')

def eliminar_todo_historial(request):
    Pedido.objects.all().delete()
    return redirect('pedidos:panel_control')


# ==========================================================================
# MÓDULO 5: API PARA LA TICKETERA LOCAL (IMPRESORA)
# ==========================================================================

def api_pedidos_pendientes(request):
    """Devuelve los pedidos aprobados que aún no se imprimieron.
       Separa Bebidas/Cafetería de la Comida, e inyecta la hora exacta."""
    
    pedidos_nuevos = Pedido.objects.filter(estado__in=['preparacion', 'listo'], impreso_caja=False)
    data = []
    
    for p in pedidos_nuevos:
        items_cocina = []
        items_barra = []
        
        for item in p.items.all():
            detalle_texto = item.producto.nombre
            ops = []
            
            # Recolectamos extras seleccionados
            if getattr(item, 'variante_elegida', None): ops.append(item.variante_elegida)
            if getattr(item, 'guarnicion_elegida', None): ops.append(item.guarnicion_elegida)
            if getattr(item, 'punto_coccion_elegido', None): ops.append(f"Punto: {item.punto_coccion_elegido}")
            if getattr(item, 'relleno_elegido', None): ops.append(f"Relleno: {item.relleno_elegido}")
            if getattr(item, 'salsa_elegida', None): ops.append(f"Salsa: {item.salsa_elegida}")
            if getattr(item, 'adicional_elegido', None): ops.append(f"Extra: {item.adicional_elegido}")
            if getattr(item, 'hielo_elegido', None): ops.append(f"Hielo: {item.hielo_elegido}")
            
            if ops: detalle_texto += f" ({' | '.join(ops)})"
            
            item_data = {'nombre': detalle_texto, 'cantidad': item.cantidad}
            
            # 🔥 LÓGICA DE SEPARACIÓN PARA LA IMPRESORA TÉRMICA
            # Si la categoría contiene estas palabras clave, se manda al Bar.
            cat_nombre = item.producto.categoria.nombre.lower() if item.producto.categoria else ""
            if "bebida" in cat_nombre or "cafe" in cat_nombre or "café" in cat_nombre or "cafeteria" in cat_nombre:
                items_barra.append(item_data)
            else:
                items_cocina.append(item_data)

        # 🔥 Capturamos la hora exacta en zona horaria local (-03:00 Argentina)
        hora_pedido = localtime(p.fecha_creacion).strftime('%H:%M')

        data.append({
            'id': p.id,
            'hora': hora_pedido,
            'cliente': p.nombre_cliente or "Sin Nombre",
            'entrega': p.tipo_entrega.upper() if p.tipo_entrega else "MOSTRADOR",
            'mesa': p.numero_mesa if p.numero_mesa else '-',
            'pago': p.tipo_pago.upper() if p.tipo_pago else "EFECTIVO",
            'items_cocina': items_cocina,
            'items_barra': items_barra
        })
    
    return JsonResponse({'status': 'ok', 'pedidos': data})

@csrf_exempt
def api_marcar_impreso(request, pedido_id):
    """El script de Python de la impresora llama acá cuando termina el papel para no volver a imprimirlo."""
    if request.method == 'POST':
        try:
            pedido = Pedido.objects.get(id=pedido_id)
            pedido.impreso_caja = True
            pedido.save()
            return JsonResponse({'status': 'ok'})
        except Pedido.DoesNotExist: return JsonResponse({'status': 'error', 'mensaje': 'Pedido no encontrado'})
    return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'})
