"""Operaciones autenticadas de vista previa, exportación y entrega al operador."""
from datetime import datetime
from hashlib import sha256
import hmac
import json
import logging

from django.conf import settings
from django.contrib import messages
from django.core import signing
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from marca.context_processors import datos_marca
from marca.models import MarcaNegocio
from marca.views import autorizado
from desktop6e.models import Desktop6eInbox
from .comprobantes_digitales import (
    CERO, LIMITE_RENGLONES, ErrorComprobante, cuenta_mesa, crear_pdf, crear_png,
    enlace_whatsapp, estado_cuenta, fecha_local, importe, numero_whatsapp, periodo,
)
from .contingencia import AVISO, AVISO_REMOTO, contexto_contingencia, copias_cuentas, copias_mesas
from .models import (
    ComprobanteDigitalAccion, CuentaCorriente, WhatsAppAjustes,
)
from .whatsapp_forms import WhatsAppForm, NUMEROS

DEFAULTS = {'region': 'AR', 'formato': 'texto', 'escudo': 'principal', 'frecuentes': [],
            'contacto_carta': 'whatsapp', 'telefono_negocio': '',
            'bienvenida': '', 'agradecimiento': '¡Gracias por tu visita!'}
SALT = 'sterak.comprobante.accion'


def ajustes():
    fila = WhatsAppAjustes.objects.filter(pk=1).values_list('datos', flat=True).first()
    return {**DEFAULTS, **(fila or {})}


def puede_emitir(request):
    return request.session.get('dashboard_auth') is True or autorizado(request)


@never_cache
@xframe_options_sameorigin
@require_http_methods(['GET', 'POST'])
def configurar(request):
    if not autorizado(request):
        return redirect('marca:acceso')
    datos = ajustes()
    initial = {**datos, 'frecuentes': '\n'.join(f"{r['nombre']} | {r['numero']}" for r in datos['frecuentes'])}
    from sterak_modules.authorization import operational_access
    pedidos = operational_access(request)['sterak_pedidos']
    data = request.POST if request.method == 'POST' else None
    if data is not None and not pedidos:
        # La edición de contacto conserva la configuración de comprobantes.
        data = {**initial, 'contacto_carta': data.get('contacto_carta'), 'telefono_negocio': data.get('telefono_negocio')}
    form = WhatsAppForm(data, initial=initial)
    if request.method == 'POST' and form.is_valid():
        valores = form.cleaned_data
        if not valores['contacto_carta']:
            valores['contacto_carta'] = datos['contacto_carta']
        WhatsAppAjustes.objects.update_or_create(pk=1, defaults={'datos': valores})
        messages.success(request, 'Configuración guardada.')
        return redirect('pedidos:whatsapp_configurar')
    historial = ComprobanteDigitalAccion.objects.all()[:30] if pedidos else ()
    return render(request, 'pedidos/whatsapp_configurar.html', {'form': form, 'historial': historial})


@never_cache
@require_GET
def contingencia(request):
    if not puede_emitir(request):
        return redirect('pedidos:login_dashboard')
    return render(request, 'pedidos/contingencia.html', contexto_contingencia())


@never_cache
@require_GET
def destinatarios(request):
    if not puede_emitir(request):
        return JsonResponse({'error': 'Acceso al POS requerido.'}, status=403)
    config = ajustes()
    guardados = [{'nombre': nombre, 'numero': config[campo]} for campo, nombre in NUMEROS.items() if config.get(campo)]
    clientes = CuentaCorriente.objects.filter(activa=True).exclude(telefono='').order_by('nombre')
    if q := request.GET.get('q', '').strip()[:80]:
        clientes = clientes.filter(nombre__icontains=q)
    return JsonResponse({'formato': config['formato'], 'frecuentes': [*guardados, *config['frecuentes']],
                         'clientes': list(clientes.values('nombre', 'telefono')[:100])})


def _movimientos_cuenta(cuenta, datos, modo):
    qs = cuenta.movimientos.all()
    saldo = qs.aggregate(total=Sum('monto'))['total'] or CERO
    anterior = None
    if modo == 'periodo':
        inicio, final = periodo(datos.get('desde'), datos.get('hasta'))
        anterior = qs.filter(fecha__date__lt=inicio).aggregate(total=Sum('monto'))['total'] or CERO
        qs = qs.filter(fecha__date__range=(inicio, final))
        saldo = anterior + (qs.aggregate(total=Sum('monto'))['total'] or CERO)
    if modo == 'saldo':
        return (), saldo, anterior
    movimientos = list(qs.order_by('fecha','pk').values('fecha', 'tipo', 'monto', 'descripcion')[:LIMITE_RENGLONES + 1])
    if len(movimientos) > LIMITE_RENGLONES:
        raise ErrorComprobante('La cuenta tiene muchos movimientos. Seleccioná un período más corto.')
    return movimientos, saldo, anterior


def _cuenta_remota(datos, modo):
    evento = copias_cuentas().filter(event_id=datos.get('ref')).first()
    if not evento:
        raise ErrorComprobante('La copia de la cuenta ya no está disponible.')
    cuenta = evento.payload
    clave = cuenta['local_id']
    if not cuenta.get('activa'):
        raise ErrorComprobante('La cuenta está inactiva en el último registro recibido.')
    filtros = dict(installation_id=evento.installation_id, device_id=evento.device_id)
    actual = copias_cuentas().filter(device_id=evento.device_id, payload__local_id=clave).order_by('-received_at').first()
    if not actual or actual.event_id != evento.event_id:
        raise ErrorComprobante('Se recibió otra versión de la cuenta. Actualizá Contingencia antes de seguir.')
    eventos = list(Desktop6eInbox.objects.filter(
        **filtros, tipo='cuenta.movimiento', payload__cuenta_local_id=clave
    ).order_by('received_at').values_list('payload',flat=True)[:2001])
    if len(eventos) > 2000:
        raise ErrorComprobante('Esta copia supera el límite de consulta de contingencia.')
    movimientos = [{'fecha': row['fecha'], 'tipo':row['tipo_movimiento'],
                    'monto':importe(row['monto_firmado']), 'descripcion':row['descripcion']} for row in eventos]
    movimientos.sort(key=lambda row: row['fecha'])
    saldo = sum((row['monto'] for row in movimientos), CERO)
    anterior = None
    if modo == 'periodo':
        inicio, final = periodo(datos.get('desde'), datos.get('hasta'))
        def fecha(row):
            marca_tiempo = datetime.fromisoformat(row['fecha'])
            return timezone.localdate(marca_tiempo) if timezone.is_aware(marca_tiempo) else marca_tiempo.date()
        anterior = sum((row['monto'] for row in movimientos if fecha(row) < inicio), CERO)
        movimientos = [row for row in movimientos if inicio <= fecha(row) <= final]
        saldo = anterior + sum((row['monto'] for row in movimientos), CERO)
    if modo != 'saldo' and len(movimientos) > LIMITE_RENGLONES:
        raise ErrorComprobante('Seleccioná un período más corto.')
    return cuenta['nombre'], cuenta.get('telefono', ''), movimientos, saldo, anterior


def _recibo(datos, config, emitido):
    origen = datos.get('origen')
    nombre = datos_marca()['nombre']
    agradecimiento = config['agradecimiento']
    saludo = config['bienvenida']
    if origen in ('mesa', 'copia_mesa'):
        numero = str(datos.get('ref', ''))
        cuenta = datos.get('mesa')
        etiqueta = datos.get('etiqueta')
        aviso = ''
        if origen == 'copia_mesa':
            copia = next((c for c in copias_mesas() if c[0] == datos.get('fuente')), None)
            if not copia:
                raise ErrorComprobante('No hay un respaldo de esa mesa.')
            cuenta = copia[2].get(numero)
            aviso = f'{AVISO} Respaldo del {fecha_local(copia[3])}.'
        from .views import descuento_efectivo_vigente, obtener_configuracion

        opciones = obtener_configuracion()
        beneficio = opciones.descuento_efectivo_porcentaje if descuento_efectivo_vigente(opciones) else None
        retorno = cuenta_mesa(numero, etiqueta, cuenta, nombre, agradecimiento,
                             aviso=aviso, saludo=saludo, emitido=emitido, beneficio=beneficio)
        return retorno, '', str(numero)[:60]
    modo = datos.get('detalle', 'detalle')
    if modo not in ('saldo', 'detalle', 'periodo'):
        raise ErrorComprobante('Elegí un tipo de resumen válido.')
    pago = None
    aviso = ''
    if origen == 'copia_cuenta':
        cliente, telefono, movimientos, saldo, anterior = _cuenta_remota(datos, modo)
        aviso = AVISO_REMOTO
    elif origen in ('cuenta', 'pago'):
        cuenta = CuentaCorriente.objects.filter(activa=True,pk=datos.get('ref')).first()
        if not cuenta:
            raise ErrorComprobante('La cuenta ya no está disponible.')
        cliente, telefono = cuenta.nombre, cuenta.telefono
        if origen == 'pago':
            pago = cuenta.movimientos.filter(pk=datos.get('movimiento'), tipo__in=('pago', 'favor')).values(
                'fecha','tipo','monto','descripcion').first()
            if pago is None:
                raise ErrorComprobante('Ese pago no corresponde a la cuenta o no está registrado.')
            movimientos, saldo, anterior = (), CERO, None
        else:
            movimientos, saldo, anterior = _movimientos_cuenta(cuenta, datos, modo)
            if datos.get('contingencia') is True:
                aviso = AVISO
    else:
        raise ErrorComprobante('Origen del comprobante inválido.')
    retorno = estado_cuenta(cliente, movimientos, nombre, agradecimiento, modo=modo,
                            desde=datos.get('desde'), hasta=datos.get('hasta'), pago=pago,
                            saldo=saldo, anterior=anterior, aviso=aviso, saludo=saludo, emitido=emitido)
    return retorno, telefono, str(datos.get('ref'))[:60]


def _audit(request, origen, referencia, formato, estado, destinatario=''):
    actor = request.user.get_username() if request.user.is_authenticated else 'PIN POS'
    secreto = settings.SECRET_KEY.encode()
    hash_numero = hmac.new(secreto, destinatario.encode(), sha256).hexdigest()[:20] if destinatario else ''
    return ComprobanteDigitalAccion.objects.create(
        actor=actor[:150], origen=str(origen)[:20], referencia=str(referencia)[:60],
        formato=formato, estado=estado, destinatario_hash=hash_numero,
    )


def _sesion(request):
    return salted_hmac(SALT, request.session.session_key or '').hexdigest()


def _comunicar(request, datos):
    token = signing.loads(datos.get('audit', ''), salt=SALT, max_age=900)
    if token.get('sesion') != _sesion(request):
        return JsonResponse({'error':'Acción inválida.'}, status=400)
    with transaction.atomic():
        fila = ComprobanteDigitalAccion.objects.select_for_update().filter(pk=token['id']).first()
        acciones = {'enlace_abierto': 'enlace_preparado', 'selector_completado': 'archivo_generado'}
        estado = datos.get('estado')
        if fila and estado in acciones and fila.estado == acciones[estado]:
            fila.estado = estado
            fila.save(update_fields=['estado'])
    return JsonResponse({'ok': True})


@never_cache
@require_POST
def comprobante(request):
    if not puede_emitir(request):
        return JsonResponse({'error': 'Acceso al POS requerido.'}, status=403)
    if len(request.body) > 150_000:
        return JsonResponse({'error': 'La cuenta supera el tamaño disponible.'}, status=413)
    try:
        datos = json.loads(request.body)
        if not isinstance(datos, dict):
            raise ErrorComprobante('Solicitud inválida.')
        accion = datos.get('accion', 'vista')
        if accion == 'audit':
            return _comunicar(request, datos)
        config = ajustes()
        vinculo = SALT + '.vista'
        preview = ({} if accion == 'vista' else
                   signing.loads(datos.get('vista', ''), salt=vinculo, max_age=600))
        emitido = preview.get('emitido') or timezone.now().isoformat()
        recibo, telefono, referencia = _recibo(datos, config, emitido)
        texto = recibo.texto()
        digest = sha256(texto.encode()).hexdigest()
        identidad = _sesion(request)
        if accion == 'vista':
            vista = signing.dumps({'emitido': emitido, 'digest': digest, 'sesion': identidad}, salt=vinculo)
            return JsonResponse({'texto': texto, 'telefono': telefono, 'aviso': recibo.aviso, 'vista': vista})
        if preview.get('sesion') != identidad or not hmac.compare_digest(preview.get('digest', ''), digest):
            return JsonResponse({'error': 'La cuenta cambió. Volvé a revisar la vista previa.'}, status=409)
        if recibo.aviso and datos.get('confirmar') is not True:
            return JsonResponse({'error': 'Confirmá que revisaste la fecha de los datos.'}, status=409)
        origen = datos['origen']
        if accion == 'enlace':
            numero = numero_whatsapp(datos.get('telefono'), config['region'])
            archivo = datos.get('formato') == 'pdf'
            url = enlace_whatsapp(numero, '' if archivo else texto)
            evento = _audit(request, origen, referencia, 'pdf' if archivo else 'texto', 'enlace_preparado', numero)
            return JsonResponse({'url': url, 'audit': signing.dumps({'id': evento.pk, 'sesion':_sesion(request)}, salt=SALT)})
        if accion not in ('pdf', 'png'):
            raise ErrorComprobante('Elegí un formato válido.')
        campo = 'logo_claro_png' if config['escudo'] == 'claro' else 'logo_png'
        marca = MarcaNegocio.objects.filter(pk=1).values(campo, 'logo_png').first() or {}
        logo = marca.get(campo) or marca.get('logo_png')
        try:
            contenido = crear_pdf(recibo, logo) if accion == 'pdf' else crear_png(recibo, logo)
        except ErrorComprobante:
            raise
        except Exception:
            logging.getLogger(__name__).exception('Error generando el comprobante digital')
            _audit(request, origen, referencia, accion, 'error')
            return JsonResponse({'error': 'No pudimos generar el archivo. Podés copiar el resumen.'}, status=500)
        evento = _audit(request, origen, referencia, accion, 'archivo_generado')
        respuesta = HttpResponse(contenido, content_type='application/pdf' if accion == 'pdf' else 'image/png')
        nombre = 'comprobante'
        if accion == 'pdf':
            nombre = f'ticket-mesa-{referencia}' if origen in ('mesa', 'copia_mesa') else (
                'comprobante-pago' if origen == 'pago' else 'estado-de-cuenta')
        respuesta['Content-Disposition'] = f'attachment; filename="{nombre}.{accion}"'
        respuesta['X-Comprobante-Accion'] = signing.dumps({'id': evento.pk, 'sesion':_sesion(request)}, salt=SALT)
        return respuesta
    except signing.SignatureExpired:
        return JsonResponse({'error': 'La vista previa venció. Volvé a revisarla.'}, status=409)
    except (ErrorComprobante, TypeError, ValueError, KeyError, AttributeError, signing.BadSignature) as exc:
        error = str(exc) if isinstance(exc, ErrorComprobante) else 'La solicitud, la referencia o el período son inválidos.'
        return JsonResponse({'error': error}, status=400)
