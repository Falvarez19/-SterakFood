"""Recepción segura de operaciones del POS local en Render. No modifica QR/ARCA."""
import hmac
import json
import os
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.db import transaction, IntegrityError
from django.db.models import Sum
from django.http import Http404, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from .models import (EventoSyncPOS, Producto, Pedido, DetallePedido, Categoria,
                     Mozo, CuentaCorriente, MovimientoCuentaCorriente,
                     ComprobanteCuentaCorriente)

def _dinero(valor):
    try:
        v=Decimal(str(valor))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Importe inválido')
    if not v.is_finite() or v < 0 or v > Decimal('99999999.99') or v.as_tuple().exponent < -2:
        raise ValueError('Importe fuera de rango')
    return v

def _error(mensaje, status=400):
    result=JsonResponse({'status':'error','mensaje':mensaje},status=status)
    result['Cache-Control']='no-store'
    return result

@csrf_exempt
@require_POST
def recibir_evento_pos(request):
    if getattr(settings,'SM_LOCAL_MODE', False):
        raise Http404
    esperado=os.environ.get('SM_POS_PUSH_TOKEN','')
    recibido=request.headers.get('X-SM-POS-TOKEN','')
    if len(esperado)<32 or not hmac.compare_digest(esperado,recibido):
        return _error('No autorizado',403)
    if len(request.body)>900000:
        return _error('Datos demasiado grandes',413)
    try:
        datos=json.loads(request.body.decode('utf-8'))
        op=uuid.UUID(str(datos['id']))
        tipo=str(datos['tipo'])
        payload=datos['payload']
        if not isinstance(payload,dict) or tipo not in ('venta','producto','mesas'):
            raise ValueError()
    except (ValueError,TypeError,KeyError,UnicodeDecodeError):
        return _error('Evento no válido')
    if tipo != 'mesas' and len(request.body)>120000:
        return _error('Evento demasiado grande',413)
    try:
        with transaction.atomic():
            # Condición única a nivel SQL: transacciones concurrentes no duplican ventas.
            previo=EventoSyncPOS.objects.select_for_update().filter(pk=op).first()
            if previo:
                if previo.tipo!=tipo or previo.payload!=payload:
                    return _error('ID de evento reutilizado con contenido distinto',409)
                return JsonResponse({'status':'ok','id':str(op),'repetido':True})

            if tipo=='mesas':
                # Espejo SOLO LECTURA: el dueño ve mesas activas desde Render;
                # nunca se restauran o cobran mesas usando este evento remoto.
                version=payload.get('version')
                cuentas=payload.get('cuentas')
                if type(version) is not int or version <= 0 or not isinstance(cuentas,dict):
                    raise ValueError('Snapshot de mesas inválido')
                if len(cuentas)>100 or any(
                    not str(m).isdigit() or not 1<=int(m)<=100 or
                    not isinstance(c,dict) or not isinstance(c.get('items'),list) or
                    len(c['items'])>250 for m,c in cuentas.items()):
                    raise ValueError('Estructura de mesas inválida')
                # No permitir mensajes de tamaño indefinido ni estructuras exageradas.
                if len(json.dumps(payload,ensure_ascii=False))>850000:
                    return _error('Snapshot demasiado grande',413)
            elif tipo=='producto':
                producto_id=int(payload['producto_id'])
                antes=payload['antes']; despues=payload['despues']
                if not isinstance(antes,dict) or not isinstance(despues,dict):
                    raise ValueError('Producto inválido')
                campos=('nombre','codigo_rapido','precio','disponible')
                if set(antes)!=set(campos) or set(despues)!=set(campos):
                    raise ValueError('Campos de producto inválidos')
                producto=Producto.objects.select_for_update().filter(pk=producto_id).first()
                if not producto:
                    return _error('El producto local no existe en Render. Resolver manualmente.',409)
                def serializar(obj):
                    return {'nombre':obj.nombre,'codigo_rapido':obj.codigo_rapido,
                            'precio':str(obj.precio),'disponible':obj.disponible}
                actual=serializar(producto)
                if len(str(despues['nombre']))>200 or not isinstance(despues['disponible'],bool):
                    raise ValueError('Producto inválido')
                nuevo_precio=_dinero(despues['precio'])
                if actual!=antes and actual!=despues:
                    return _error('Conflicto: el producto cambió en Render. No se sobrescribió.',409)
                if actual!=despues:
                    producto.nombre=str(despues['nombre'])
                    producto.codigo_rapido=despues['codigo_rapido']
                    producto.precio=nuevo_precio
                    producto.disponible=despues['disponible']
                    producto.save(update_fields=list(campos))
            else:
                mesa=str(payload['mesa']); medio=str(payload['tipo_pago'])
                if not mesa.isdecimal() or int(mesa) not in range(1,101):
                    raise ValueError('Mesa inválida')
                if medio not in ('efectivo','debito','mercadopago','cuenta_corriente'):
                    raise ValueError('Medio de pago inválido')
                cuenta_credito = None
                if medio == 'cuenta_corriente':
                    cuenta_id=int(payload.get('cuenta_corriente_id') or 0)
                    cuenta_credito=CuentaCorriente.objects.select_for_update().filter(pk=cuenta_id,activa=True).first()
                    if cuenta_credito is None:
                        return _error('La cuenta corriente ya no existe o está desactivada en Render',409)
                rows=payload['items']
                if not isinstance(rows,list) or not 1<=len(rows)<=120:
                    raise ValueError('Items inválidos')
                total=_dinero(payload['total'])
                subtotal=Decimal('0')
                detalles=[]
                for row in rows:
                    pid=int(row['producto_id']); cant=int(row['cantidad'])
                    if not 1<=cant<=500:
                        raise ValueError('Cantidad inválida')
                    prod=Producto.objects.filter(pk=pid).first()
                    # El precio y nombre del cobro son los que se guardaron
                    # EN LA PC en el momento del pago. Si después hubo un cambio
                    # de catálogo, registrar la venta sin perder el importe;
                    # el payload original conserva nombres para auditoría.
                    nombre_snapshot=str(row['nombre'])[:200]
                    if not nombre_snapshot:
                        raise ValueError('Nombre de ítem vacío')
                    unit=_dinero(row['precio'])
                    subtotal+=unit*cant
                    prod_ref = prod if prod and prod.nombre == nombre_snapshot else None
                    detalles.append((prod_ref,cant,unit))
                if subtotal!=total:
                    raise ValueError('Total de venta inconsistente')
                fecha=parse_datetime(str(payload['fecha']))
                ahora=timezone.now()
                if not fecha or timezone.is_naive(fecha) or not ahora-timedelta(days=365) <=fecha<=ahora+timedelta(days=1):
                    raise ValueError('Fecha de la venta inválida')
                venta=Pedido.objects.create(
                    estado='listo', total=total, nombre_cliente='POS SALON',
                    tipo_entrega='mesa', numero_mesa=mesa,
                    mozo=str(payload.get('mozo',''))[:100], tipo_pago=medio,
                    punto_venta=None, impreso_caja=True
                )
                # Fecha efectiva de cobro local, no la del momento de reconexión.
                Pedido.objects.filter(pk=venta.pk).update(fecha_creacion=fecha)
                for prod,cant,unit in detalles:
                    DetallePedido.objects.create(pedido=venta,producto=prod,
                                                 cantidad=cant,precio_unitario=unit)
                if cuenta_credito is not None:
                    # Mismo COMMIT que la venta y el evento recibido. Reintentos
                    # con el mismo UUID quedan deduplicados por EventoSyncPOS.
                    saldo_anterior=CuentaCorriente.objects.filter(pk=cuenta_credito.pk).aggregate(
                        saldo=Sum('movimientos__monto'))['saldo'] or Decimal('0.00')
                    movimiento=MovimientoCuentaCorriente.objects.create(
                        cuenta=cuenta_credito, tipo='consumo',
                        descripcion=f'Consumo Salón POS · Mesa {mesa} (sincronizado)',
                        monto=-total, operacion_id=str(op).replace('-',''))
                    ComprobanteCuentaCorriente.objects.create(
                        cuenta=cuenta_credito, movimiento=movimiento, tipo='consumo',
                        cliente_nombre=cuenta_credito.nombre, mesa=mesa,
                        mozo=str(payload.get('mozo',''))[:100],
                        items=[{
                            'cantidad':cant,
                            'nombre': str(row['nombre'])[:200],
                            'unitario':str(unit), 'subtotal':str(unit*cant),
                        } for row, (_,cant,unit) in zip(rows,detalles)],
                        total=total, saldo_anterior=saldo_anterior,
                        saldo_posterior=saldo_anterior-total)
            EventoSyncPOS.objects.create(id=op,tipo=tipo,payload=payload,enviado=True,
                                         enviado_en=timezone.now())
    except IntegrityError:
        # Dos reintentos concurrentes con el mismo UUID: una venta hace COMMIT;
        # el otro reintento NO crea una segunda y confirma sólo si coincide.
        previo=EventoSyncPOS.objects.filter(pk=op).first()
        if previo and previo.tipo==tipo and previo.payload==payload:
            return JsonResponse({'status':'ok','id':str(op),'repetido':True})
        return _error('Colisión de identificador u operación no confirmada',409)
    except (KeyError,TypeError,ValueError,InvalidOperation,OverflowError) as exc:
        return _error(str(exc)[:200],400)
    result=JsonResponse({'status':'ok','id':str(op),'repetido':False})
    result['Cache-Control']='no-store'
    return result


@require_GET
def mesas_pos_en_render(request):
    """Tablero remoto de mesas informado por LA PC local (lectura solamente)."""
    if not request.session.get('dashboard_auth'):
        return _error('No autorizado', 403)
    if getattr(settings,'SM_LOCAL_MODE', False):
        return _error('Disponible en Render', 404)
    ultimo=EventoSyncPOS.objects.filter(tipo='mesas',enviado=True).order_by('-creado','-id').first()
    if ultimo is None:
        return JsonResponse({'status':'ok','mesas':[],'actualizado':None,
                             'mensaje':'La PC todavía no sincronizó sus mesas.'})
    cuentas=ultimo.payload.get('cuentas') or {}
    resultado=[]
    for mesa,cuenta in cuentas.items():
        if not isinstance(cuenta,dict): continue
        items=cuenta.get('items') or []
        if not items: continue
        total=Decimal('0')
        for item in items:
            if not isinstance(item,dict): continue
            try:
                qty=Decimal(str(item.get('cantidad',0)))
                price=Decimal(str(item.get('precio',0)))
                if qty>0 and price>=0: total+=qty*price
            except (InvalidOperation,TypeError,ValueError):pass
        resultado.append({'mesa':str(mesa),'productos':len(items),'total':str(total),
                          'mozo':str(cuenta.get('mozo_nombre') or '')[:100]})
    resp=JsonResponse({'status':'ok','mesas':resultado,'actualizado':ultimo.creado.isoformat(),
                       'version':ultimo.payload.get('version'),
                       'mensaje':'Reflejo del último estado enviado por la PC; podría estar desactualizado.'})
    resp['Cache-Control']='no-store'
    return resp


@require_GET
def catalogo_pos_render(request):
    """Lee catálogo desde la nube. Token de sync; no expone datos de clientes."""
    if getattr(settings,'SM_LOCAL_MODE',False):
        raise Http404
    esperado=os.environ.get('SM_POS_PUSH_TOKEN','')
    recibido=request.headers.get('X-SM-POS-TOKEN','')
    if len(esperado)<32 or not hmac.compare_digest(esperado,recibido):
        return _error('No autorizado',403)
    productos=list(Producto.objects.all().values('id','categoria_id','nombre','codigo_rapido',
                                                   'precio','disponible'))
    for fila in productos: fila['precio']=str(fila['precio'])
    categorias=list(Categoria.objects.all().values('id','nombre'))
    mozos=list(Mozo.objects.all().values('id','nombre'))
    # Solo IDs y nombres de cuentas habilitadas: necesarios para el fiado
    # offline. Protegidos por la misma clave privada SM_POS_PUSH_TOKEN.
    cuentas=list(CuentaCorriente.objects.filter(activa=True).values('id','nombre'))
    resp=JsonResponse({'status':'ok','productos':productos,'categorias':categorias,
                       'mozos':mozos,'cuentas_corrientes':cuentas})
    resp['Cache-Control']='no-store'
    return resp
