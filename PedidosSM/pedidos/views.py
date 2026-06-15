import json
import requests
import urllib.parse
import mercadopago
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from .models import Producto, Pedido, DetallePedido, PuntoVenta, Categoria

from .whatsapp import (
    notificar_nuevo_pedido,
    notificar_pago_procesado,
    notificar_pedido_listo,
    notificar_pedido_cancelado
)

def bienvenida(request):
    puestos = PuntoVenta.objects.filter(abierto=True)
    return render(request, 'pedidos/bienvenida.html', {'puestos': puestos})

def inicio(request):
    puestos = PuntoVenta.objects.all()
    puesto_slug = request.GET.get('puesto')
    if not puesto_slug: return redirect('pedidos:bienvenida')
    puesto_activo = get_object_or_404(PuntoVenta, slug=puesto_slug)
    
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

def obtener_carrito_seguro(request):
    carrito = request.session.get('carrito', {})
    if any(not isinstance(data, dict) for data in carrito.values()):
        carrito = {}
        request.session['carrito'] = carrito
        request.session.modified = True
    return carrito

def agregar_al_carrito(request, producto_id):
    producto = get_object_or_404(Producto, id=producto_id)
    variante = request.GET.get('variante', '')
    guarnicion = request.GET.get('guarnicion', '')
    punto = request.GET.get('punto', '')
    relleno = request.GET.get('relleno', '')
    salsa = request.GET.get('salsa', '')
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
            
            # 🔥 Lógica para calcular precio base + extra de salsa
            precio_base = float(prod.precio)
            extra_salsa = 0
            salsa_texto = data.get('salsa', '')
            
            # Buscamos el precio entre (+ y )
            if "(+" in salsa_texto and ")" in salsa_texto:
                try:
                    # Extrae el número, ej: "Bolognesa (+4000)" -> 4000
                    extra_salsa = float(salsa_texto.split('(+')[1].split(')')[0])
                except:
                    extra_salsa = 0
            
            precio_final = precio_base + extra_salsa
            sub = precio_final * data['cantidad']
            total_general += sub
            
            # Armamos el nombre para mostrar
            nombre_completo = prod.nombre
            opciones = []
            if data.get('variante'): opciones.append(data['variante'])
            if data.get('guarnicion'): opciones.append(data['guarnicion'])
            if data.get('punto'): opciones.append(f"Punto: {data['punto']}")
            if data.get('relleno'): opciones.append(f"Relleno: {data['relleno']}")
            if data.get('salsa'): opciones.append(f"Salsa: {data['salsa']}")

            if opciones:
                nombre_completo += f" ({' + '.join(opciones)})"

            items.append({
                'llave': llave,
                'nombre': nombre_completo,
                'precio': precio_final,  # Enviamos el precio unitario con la salsa sumada
                'cantidad': data['cantidad'],
                'subtotal': float(sub)
            })
        except Producto.DoesNotExist: 
            continue
            
    return JsonResponse({'items': items, 'total_general': float(total_general)})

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

def procesar_pedido(request):
    print(f"\n🚀 --- INTENTO DE PEDIDO RECIBIDO ---")

    carrito = obtener_carrito_seguro(request)
    if not carrito:
        return JsonResponse({'status': 'error', 'mensaje': 'El carrito está vacío'})

    nombre = request.POST.get('nombre_cliente', request.GET.get('nombre_cliente', ''))
    telefono = request.POST.get('telefono_cliente', request.GET.get('telefono_cliente', ''))
    pago = request.POST.get('tipo_pago', request.GET.get('tipo_pago', 'mercadopago'))
    
    tipo_entrega = request.POST.get('tipo_entrega', request.GET.get('tipo_entrega', 'mostrador'))
    numero_mesa = request.POST.get('numero_mesa', request.GET.get('numero_mesa', ''))

    puesto_slug = request.session.get('puesto_carrito')
    punto_venta = PuntoVenta.objects.filter(slug=puesto_slug).first() if puesto_slug else None

    estado_inicial = 'pendiente' if pago == 'mercadopago' else 'preparacion'

    pedido = Pedido.objects.create(
        estado=estado_inicial,
        total=0,
        nombre_cliente=nombre,
        telefono_cliente=telefono,
        tipo_entrega=tipo_entrega,
        numero_mesa=numero_mesa,
        tipo_pago=pago,
        punto_venta=punto_venta
    )
    
    total_pedido = 0
    
    for llave, data in carrito.items():
        prod = get_object_or_404(Producto, id=int(data['producto_id']))
        
        # 🔥 CÁLCULO DE PRECIO EXTRA DE SALSA
        precio_extra = 0
        salsa_elegida = data.get('salsa', '')
        if "(+" in salsa_elegida and ")" in salsa_elegida:
            try:
                precio_extra = float(salsa_elegida.split('(+')[1].split(')')[0])
            except:
                precio_extra = 0
        
        precio_final_item = float(prod.precio) + precio_extra
        total_pedido += precio_final_item * data['cantidad']
        
        DetallePedido.objects.create(
            pedido=pedido, 
            producto=prod, 
            cantidad=data['cantidad'],
            precio_unitario=precio_final_item, 
            variante_elegida=data.get('variante', ''),
            guarnicion_elegida=data.get('guarnicion', ''), 
            punto_coccion_elegido=data.get('punto', ''),
            relleno_elegido=data.get('relleno', ''),
            salsa_elegida=salsa_elegida
        )
    
    pedido.total = total_pedido
    pedido.save()

    if pago != 'mercadopago':
        try:
            enviado = notificar_nuevo_pedido(pedido.id)
        except Exception as e:
            print(f"❌ Falló el código de envío de WhatsApp: {e}")

    request.session['carrito'] = {}
    request.session.modified = True

    mp_id = None
    if pago == 'mercadopago':
        try:
            token_mp = "APP_USR-1866316426912501-060902-b1cd9c1e30a9838926aaa25fb4b561e1-3449683431"
            sdk = mercadopago.SDK(token_mp)
            
            host = request.get_host()
            url_exito = f"https://{host}/exito/{pedido.id}/"
            url_fallo = f"https://{host}/"
            url_webhook = f"https://{host}/webhook-mp/"
            
            preference_data = {
                "items": [{"title": f"Pedido #{pedido.id}", "quantity": 1, "unit_price": float(pedido.total)}],
                "back_urls": {
                    "success": url_exito,
                    "failure": url_fallo,
                    "pending": url_fallo,
                },
                "auto_return": "approved",
                "external_reference": str(pedido.id),
                "notification_url": url_webhook
            }
            res = sdk.preference().create(preference_data)
            mp_id = res.get("response", {}).get("id")
        except Exception as e:
            print(f"❌ Error Crítico MP: {e}")
    
    return JsonResponse({
        'status': 'ok',
        'pedido_id': pedido.id,
        'mp_id': mp_id
    })

@csrf_exempt
def webhook_mercadopago(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            
            if data.get("action") == "payment.created" or data.get("type") == "payment":
                payment_id = data.get("data", {}).get("id")
                
                token_mp = "APP_USR-1866316426912501-060902-b1cd9c1e30a9838926aaa25fb4b561e1-3449683431"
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
                        
                        notificar_pago_procesado(pedido.id)
                        
            return JsonResponse({"status": "ok"}, status=200)
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)
            
    return JsonResponse({"error": "Método no permitido"}, status=405)


def pago_exitoso(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    if pedido.estado == 'pendiente':
        pedido.estado = 'preparacion'
        pedido.save()
            
    telefono_buffet = "5491178246455"
    nombre_limpio = pedido.nombre_cliente.split(" (Nota:")[0] if pedido.nombre_cliente else "Cliente"
    
    mensaje = f"Hola, soy {nombre_limpio}. Acabo de pagar por Mercado Pago mi pedido #{pedido.id}. ¡Quedo a la espera de que me avisen cuando esté listo!"
    
    mensaje_codificado = urllib.parse.quote(mensaje)
    url_wa = f"https://wa.me/{telefono_buffet}?text={mensaje_codificado}"
    
    return redirect(url_wa)

def login_dashboard(request):
    if request.session.get('dashboard_auth'):
        return redirect('pedidos:panel_control')

    if request.method == 'POST':
        pin = request.POST.get('pin')
        if pin == '5968':
            request.session['dashboard_auth'] = True
            return redirect('pedidos:panel_control')
        else:
            messages.error(request, "PIN incorrecto. Acceso denegado.")
            
    return render(request, 'pedidos/login_dashboard.html')

def panel_control(request):
    if not request.session.get('dashboard_auth'):
        return redirect('pedidos:login_dashboard')

    pedidos = Pedido.objects.all().order_by('-fecha_creacion')
    productos = Producto.objects.all().order_by('categoria__nombre', 'nombre')
    puestos = PuntoVenta.objects.all()

    filtro_categoria = request.GET.get('categoria')
    filtro_puesto = request.GET.get('puesto')
    if filtro_categoria: productos = productos.filter(categoria__id=filtro_categoria)
    if filtro_puesto: productos = productos.filter(puntos_venta__id=filtro_puesto)

    return render(request, 'pedidos/panel.html', {
        'pedidos': pedidos, 'productos': productos, 'puestos': puestos,
        'categorias': Categoria.objects.all(), 'filtro_categoria': filtro_categoria, 'filtro_puesto': filtro_puesto,
    })

def agregar_producto(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre')
        precio = request.POST.get('precio')
        categoria_id = request.POST.get('categoria')
        puestos_ids = request.POST.getlist('puestos')

        categoria = Categoria.objects.get(id=categoria_id)
        nuevo_prod = Producto.objects.create(nombre=nombre, precio=precio, categoria=categoria)
        nuevo_prod.puntos_venta.set(puestos_ids)
        return redirect('pedidos:panel_control')

def eliminar_producto(request, producto_id):
    get_object_or_404(Producto, id=producto_id).delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')

def editar_precio(request, producto_id):
    if request.method == 'POST':
        producto = get_object_or_404(Producto, id=producto_id)
        producto.precio = request.POST.get('precio')
        producto.save()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok'})
    return redirect('pedidos:panel_control')

def cambiar_estado_puesto(request, puesto_id):
    puesto = get_object_or_404(PuntoVenta, id=puesto_id)
    puesto.abierto = not puesto.abierto
    puesto.save()
    return JsonResponse({'esta_abierto': puesto.abierto})

def cambiar_disponibilidad(request, producto_id):
    producto = get_object_or_404(Producto, id=producto_id)
    producto.disponible = not producto.disponible
    producto.save()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest': return JsonResponse({'status': 'ok', 'disponible': producto.disponible})
    return redirect('pedidos:panel_control')

def eliminar_pedido(request, pedido_id):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.delete()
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
    if request.method == 'POST':
        producto = get_object_or_404(Producto, id=producto_id)
        producto.puntos_venta.set(request.POST.getlist('puestos'))
    return redirect('pedidos:panel_control')

def cambiar_estado_pedido(request, pedido_id, nuevo_estado):
    pedido = get_object_or_404(Pedido, id=pedido_id)
    pedido.estado = nuevo_estado
    pedido.save()

    try:
        if pedido.telefono_cliente:
            if nuevo_estado == 'preparacion':
                notificar_nuevo_pedido(pedido.id)
            elif nuevo_estado == 'listo':
                notificar_pedido_listo(pedido.id)
            elif nuevo_estado == 'cancelado':
                notificar_pedido_cancelado(pedido.id)
    except Exception as e:
        print(f"❌ Error al notificar cambio de estado: {e}")

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'status': 'ok', 'estado': nuevo_estado})
    return redirect('pedidos:panel_control')

def eliminar_todo_historial(request):
    Pedido.objects.all().delete()
    return redirect('pedidos:panel_control')

def api_pedidos_pendientes(request):
    pedidos_nuevos = Pedido.objects.filter(estado__in=['preparacion', 'listo'], impreso_caja=False)
    
    data = []
    for p in pedidos_nuevos:
        opciones_items = []
        for item in p.items.all():
            detalle_texto = item.producto.nombre
            ops = []
            if item.variante_elegida: ops.append(item.variante_elegida)
            if item.guarnicion_elegida: ops.append(item.guarnicion_elegida)
            if item.punto_coccion_elegido: ops.append(f"Punto: {item.punto_coccion_elegido}")
            if item.relleno_elegido: ops.append(f"Relleno: {item.relleno_elegido}")
            if item.salsa_elegida: ops.append(f"Salsa: {item.salsa_elegida}") # AGREGADO
            
            if ops: detalle_texto += f" ({' | '.join(ops)})"
                
            opciones_items.append({
                'nombre': detalle_texto,
                'cantidad': item.cantidad
            })

        data.append({
            'id': p.id,
            'cliente': p.nombre_cliente or "Sin Nombre",
            'entrega': p.tipo_entrega.upper() if p.tipo_entrega else "MOSTRADOR",
            'mesa': p.numero_mesa if p.numero_mesa else '-',
            'pago': p.tipo_pago.upper() if p.tipo_pago else "EFECTIVO",
            'items': opciones_items
        })
    
    return JsonResponse({'status': 'ok', 'pedidos': data})

@csrf_exempt
def api_marcar_impreso(request, pedido_id):
    if request.method == 'POST':
        try:
            pedido = Pedido.objects.get(id=pedido_id)
            pedido.impreso_caja = True
            pedido.save()
            return JsonResponse({'status': 'ok'})
        except Pedido.DoesNotExist:
            return JsonResponse({'status': 'error', 'mensaje': 'Pedido no encontrado'})
    return JsonResponse({'status': 'error', 'mensaje': 'Método no permitido'})