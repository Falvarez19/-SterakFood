"""Panel seguro para impresoras y consulta remota de la ticketera Windows.
No imprime desde Render: la PC del negocio sigue conectándose a la impresora local.
"""
import hashlib
import ipaddress
import json
import secrets
from datetime import timedelta

from django.http import JsonResponse, FileResponse, HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from pathlib import Path

from .models import ConfiguracionImpresorasPOS


def _config():
    cfg, _ = ConfiguracionImpresorasPOS.objects.get_or_create(pk=1)
    return cfg


def _resultado(cfg):
    return {
        'caja_windows': cfg.caja_windows,
        'ip_cocina': cfg.ip_cocina,
        'ip_barra': cfg.ip_barra,
        'ancho_ticket': cfg.ancho_ticket,
        'vinculada': bool(cfg.token_hash),
        'ultima_conexion': cfg.ultima_conexion.isoformat() if cfg.ultima_conexion else None,
    }


def _admin(request):
    from .seguridad_pos import autorizado
    return autorizado(request, 'propietario', 'administrador')


def _panel(request):
    return bool(request.session.get('dashboard_auth'))


@require_GET
def impresoras_obtener(request):
    if not _panel(request):
        return JsonResponse({'status':'error','mensaje':'Ingresá al panel.'}, status=403)
    return JsonResponse({'status':'ok', 'configuracion':_resultado(_config())})


@require_POST
def impresoras_guardar(request):
    if not _admin(request):
        return JsonResponse({'status':'error','mensaje':'No autorizado'}, status=403)
    try:
        data = json.loads(request.body.decode('utf-8'))
        caja = str(data.get('caja_windows', '')).strip()
        cocina = str(data.get('ip_cocina', '')).strip()
        barra = str(data.get('ip_barra', '')).strip()
        ancho = int(data.get('ancho_ticket',32))
        if not (1 <= len(caja) <= 120) or any(ord(c) < 32 for c in caja):
            raise ValueError('Escribí un nombre de impresora válido para Windows.')
        # Una IP local por sector, jamás URLs ni nombres de host arbitrarios.
        for ip in (cocina, barra):
            direccion = ipaddress.ip_address(ip)
            if direccion.version != 4 or not (direccion.is_private or direccion.is_link_local):
                raise ValueError('Usá una IP privada de la red local (por ejemplo 192.168.x.x).')
        if ancho not in (32, 42, 48):
            raise ValueError('Elegí un ancho de 32, 42 o 48 caracteres.')
    except (ValueError, TypeError, KeyError) as exc:
        return JsonResponse({'status':'error','mensaje':str(exc)},status=400)
    cfg = _config()
    cfg.caja_windows, cfg.ip_cocina, cfg.ip_barra = caja, cocina, barra
    cfg.ancho_ticket = ancho
    cfg.save(update_fields=['caja_windows','ip_cocina','ip_barra','ancho_ticket','actualizado'])
    return JsonResponse({'status':'ok','mensaje':'Configuración guardada','configuracion':_resultado(cfg)})


@require_POST
def impresoras_vincular(request):
    if not _admin(request):
        return JsonResponse({'status':'error','mensaje':'No autorizado'},status=403)
    # Rotar la clave invalida la vinculación anterior (intencional).
    token = secrets.token_urlsafe(36)
    cfg = _config()
    cfg.token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
    cfg.ultima_conexion = None
    cfg.save(update_fields=['token_hash','ultima_conexion','actualizado'])
    return JsonResponse({
        'status':'ok',
        'nombre_archivo':'VINCULAR_IMPRESORA_SAN_MARTIN.json',
        'archivo': {'servidor': request.build_absolute_uri('/').rstrip('/'), 'token':token},
        'mensaje':'Descargá el archivo y colocalo dentro de datos_locales en la PC del negocio. No lo subas a GitHub ni lo compartas.',
    })


@require_GET
def ticketera_configuracion_api(request):
    cfg = _config()
    token = request.headers.get('X-Config-Impresora-Token','')
    if not cfg.token_hash or len(token) < 32:
        return JsonResponse({'status':'error','mensaje':'Sin vinculación'},status=403)
    recibido = hashlib.sha256(token.encode('utf-8')).hexdigest()
    if not secrets.compare_digest(recibido,cfg.token_hash):
        return JsonResponse({'status':'error','mensaje':'Clave inválida'}, status=403)
    ahora = timezone.now()
    if not cfg.ultima_conexion or ahora-cfg.ultima_conexion > timedelta(minutes=1):
        cfg.ultima_conexion = ahora
        cfg.save(update_fields=['ultima_conexion'])
    return JsonResponse({'status':'ok','configuracion':_resultado(cfg)})


# AGENTE WEB INDEPENDIENTE - no modifica los endpoints antiguos del POS.
def _agente_web_autorizado(request):
    cfg = _config()
    token = request.headers.get('X-Config-Impresora-Token', '')
    if not cfg.token_hash or len(token) < 32:
        return False
    return secrets.compare_digest(hashlib.sha256(token.encode('utf-8')).hexdigest(), cfg.token_hash)


@require_GET
def agente_web_pendientes(request):
    if not _agente_web_autorizado(request):
        return JsonResponse({'status':'error','mensaje':'PC no vinculada'},status=403)
    from .views import api_pedidos_pendientes
    return api_pedidos_pendientes(request)


@csrf_exempt
@require_POST
def agente_web_confirmar(request, pedido_id):
    if not _agente_web_autorizado(request):
        return JsonResponse({'status':'error','mensaje':'PC no vinculada'},status=403)
    from .views import api_marcar_impreso
    return api_marcar_impreso(request, pedido_id)




def _url_agente_publicada():
    """URL HTTPS opcional del instalador independiente. No obtiene ni ejecuta la URL."""
    import os
    from urllib.parse import urlsplit
    url = (os.environ.get('SM_WEB_PRINT_AGENT_INSTALLER_URL') or '').strip()
    if not url or len(url) > 2048 or any(ch.isspace() for ch in url):
        return ''
    try:
        parsed = urlsplit(url)
        if (parsed.scheme.lower() != 'https' or not parsed.hostname
                or parsed.username or parsed.password
                or parsed.port not in (None, 443)):
            return ''
    except ValueError:
        return ''
    return url

@require_GET
def agente_web_descargar(request):
    if not _admin(request):
        return HttpResponse('Acceso al panel requerido.',status=403)
    url_externa = _url_agente_publicada()
    if url_externa:
        from django.http import HttpResponseRedirect
        response = HttpResponseRedirect(url_externa)
        response['Cache-Control'] = 'private, no-store'
        return response
    ruta = Path(settings.BASE_DIR) / 'pedidos' / 'static' / 'descargas' / 'AgenteImpresionWeb-Setup.exe'
    if not ruta.is_file():
        return HttpResponse('Todavía no se publicó el instalador Windows. Primero compilalo con el kit de creación y subilo al proyecto.',status=404,content_type='text/plain; charset=utf-8')
    respuesta = FileResponse(ruta.open('rb'),as_attachment=True,filename=ruta.name,content_type='application/octet-stream')
    respuesta['Cache-Control'] = 'private, no-store'
    respuesta['X-Content-Type-Options'] = 'nosniff'
    return respuesta


@csrf_exempt
@require_POST
def agente_web_estado_sector(request):
    """Reporte de envío de un sector. NO asume salida física del papel.
    No imprime, no modifica el pedido y no reenvía a sectores confirmados.
    """
    if not _agente_web_autorizado(request):
        return JsonResponse({'status':'error','mensaje':'PC no vinculada'},status=403)
    try:
        body=json.loads(request.body.decode('utf-8'))
        pedido_id=int(body.get('pedido_id'))
        sector=str(body.get('sector') or '')
        estado=str(body.get('estado') or '')
        detalle=str(body.get('detalle') or '').strip()[:240]
        if pedido_id<=0 or sector not in ('cocina','barra','caja') or estado not in ('ok','error'):
            raise ValueError('Datos inválidos')
    except (ValueError,TypeError,UnicodeDecodeError,KeyError):
        return JsonResponse({'status':'error','mensaje':'Datos inválidos'},status=400)
    from django.db import transaction
    from .models import Pedido, EstadoImpresionSector
    if not Pedido.objects.filter(pk=pedido_id).exists():
        return JsonResponse({'status':'error','mensaje':'Pedido inexistente'},status=404)
    with transaction.atomic():
        obj, creado = EstadoImpresionSector.objects.select_for_update().get_or_create(
            pedido_id=pedido_id, sector=sector,
            defaults={'estado':estado,'detalle':detalle,'intentos':1})
        if not creado:
            # No degradar un sector enviado a un nuevo error por un ACK tardío.
            if obj.estado=='ok' and estado=='error':
                return JsonResponse({'status':'ok','mensaje':'Sector ya registrado como enviado'})
            obj.estado=estado
            obj.detalle=detalle
            obj.intentos+=1
            obj.save(update_fields=['estado','detalle','intentos','actualizado'])
    return JsonResponse({'status':'ok'})


@require_GET
def impresoras_estado_sectores(request):
    if not _panel(request):
        return JsonResponse({'status':'error','mensaje':'Acceso requerido'},status=403)
    from .models import EstadoImpresionSector
    qs=EstadoImpresionSector.objects.select_related('pedido').order_by('-actualizado')[:35]
    registros=[{
        'pedido':item.pedido_id,
        'sector':item.sector,
        'estado':item.estado,
        'detalle':item.detalle if item.estado=='error' else '',
        'intentos':item.intentos,
        'actualizado':timezone.localtime(item.actualizado).strftime('%d/%m %H:%M'),
    } for item in qs]
    return JsonResponse({'status':'ok','sectores':registros})
