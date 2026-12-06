"""API de SOLO LECTURA: web -> Desktop. Requiere token por instalación."""
import hashlib
import json
import mimetypes
from django.conf import settings
from django.core.cache import cache
from django.apps import apps
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from marca.models import MarcaNegocio
from pedidos.models import Producto, Categoria, PuntoVenta, Configuracion
from .models import DesktopAccessToken, WebInstallation
from .security import TOKEN_RE, token_hash


def _authenticate(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False):
        return None
    value = request.headers.get('Authorization', '')
    if not value.startswith('Bearer '):
        return None
    raw = value[7:]
    if not TOKEN_RE.fullmatch(raw):
        return None
    row = DesktopAccessToken.objects.filter(token_hash=token_hash(raw), active=True).first()
    if row:
        DesktopAccessToken.objects.filter(pk=row.pk).update(last_used_at=timezone.now())
    return row


def _denied():
    response = JsonResponse({'error': 'Sin autorización.'}, status=401)
    response['WWW-Authenticate'] = 'Bearer'
    response['Cache-Control'] = 'no-store'
    return response


@never_cache
@require_GET
def catalog(request):
    if not _authenticate(request):
        return _denied()
    web, _ = WebInstallation.objects.get_or_create(pk=1)
    items = []
    productos = list(Producto.objects.select_related('categoria').prefetch_related('puntos_venta').all())
    # Consultar metadatos de fotos juntos, sin traer payloads binarios desde Neon.
    tamanos = None
    if apps.is_installed('sf_neon_media'):
        from sf_neon_media.models import StoredMedia
        nombres = {p.imagen.name for p in productos if p.imagen and p.imagen.name}
        tamanos = dict(StoredMedia.objects.filter(pk__in=nombres).values_list('name', 'size_bytes'))
    for p in productos:
        media = ''
        if p.imagen and p.imagen.name:
            try:
                tamano = tamanos.get(p.imagen.name) if tamanos is not None else p.imagen.size
                media = p.imagen.name + (':' + str(tamano) if tamano is not None else '')
            except (OSError, ValueError):
                media = p.imagen.name
        items.append({
            'id': p.pk, 'categoria_id': p.categoria_id,
            'puestos': [x.pk for x in p.puntos_venta.all()],
            'nombre': p.nombre, 'codigo': p.codigo_rapido or '',
            'descripcion': p.descripcion or '', 'precio': str(p.precio),
            'disponible': p.disponible, 'promocion': p.en_promocion,
            'orden': p.orden, 'foto_revision': media,
            **{k: (getattr(p, k) or '') for k in (
                'variantes','guarniciones','puntos_coccion','rellenos','salsas',
                'adicionales','opcion_hielo')},
        })
    visual_fields = (
        'nombre','nombre_corto','subtitulo','color_principal','color_secundario',
        'color_acento','colores_personalizados','menu_fuente','menu_titulo_px',
            'tema_sistema','tema_publico','tema_unificado',  # R17.5C.1
        'menu_producto_px','menu_descripcion_px','menu_precio_px',
        'menu_color_fondo','menu_color_boton','menu_portada_mime',
        'menu_mostrar_portada','menu_oscurecer','menu_tarjetas_iguales',
        'menu_sombra_tarjetas','menu_borde_px','menu_boton_estilo','menu_mostrar_fotos',
        'menu_diseno','menu_animaciones','menu_paleta_diseno',  # R25A_MENU_DISENO
        'menu_formas_auto','menu_forma_foto','apariencia_ui',  # R25B4: safe visual fields
    )
    binary_fields = ('logo_png','logo_claro_png','menu_fondo_archivo','menu_portada_archivo')
    brand = MarcaNegocio.objects.filter(pk=1).only(*visual_fields, 'actualizado').first()
    brand_data = {f: getattr(brand, f) for f in visual_fields} if brand else {}
    # Old Desktop clients ignore the new flag. Send the effective public
    # palette as before, plus the stored independent preference for new clients.
    if brand:
        brand_data['tema_publico_preferido'] = brand.tema_publico
        if brand.tema_unificado:
            brand_data['tema_publico'] = brand.tema_sistema
    # Cache únicamente de hashes; nunca almacenar claves ni imágenes en la cache del catálogo.
    # Se invalida al guardar la marca y tiene una duración acotada por seguridad.
    cache_key = 'sf:catalogo:marca:hashes:v1:' + str(web.instance_id) + ':' + brand.actualizado.isoformat() if brand else None
    hashes = cache.get(cache_key) if cache_key else None
    if hashes is None:
        raw = MarcaNegocio.objects.filter(pk=1).values(*binary_fields).first() if brand else None
        hashes = {f: hashlib.sha256(bytes(raw[f])).hexdigest() if raw and raw[f] else '' for f in binary_fields}
        if cache_key:
            cache.set(cache_key, hashes, timeout=300)
    brand_data['binarios'] = hashes
    config = Configuracion.objects.filter(pk=1).first()
    response = JsonResponse({
        'schema': 1, 'installation_id': str(web.instance_id),
        'marca': brand_data,
        'mesas_visibles': config.numero_mesas_visibles if config else 100,
        'salon_habilitado': config.salon_habilitado if config else True,
        'puestos': list(PuntoVenta.objects.all().values('id','nombre','slug','telefono','abierto')),
        'categorias': list(Categoria.objects.all().values('id','nombre')),
        'productos': items,
    }, json_dumps_params={'ensure_ascii': False})
    response['Cache-Control'] = 'no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@never_cache
@require_GET
def asset(request, kind, remote_id=0):
    if not _authenticate(request):
        return _denied()
    if kind == 'producto':
        p = Producto.objects.filter(pk=remote_id).first()
        if not p or not p.imagen:
            return HttpResponse(status=404)
        try:
            if p.imagen.size > 3 * 1024 * 1024:
                # Evitar reenviar originales pesados a cada PC. Usar la variante existente
                # (o generarla una vez), sin modificar el original ni el producto.
                from pedidos.fotos_r174 import get_variant
                data, _, _ = get_variant(p.imagen.name, 800)
                mime = 'image/webp'
            else:
                with p.imagen.open('rb') as f:
                    data = f.read(3 * 1024 * 1024 + 1)
                mime = mimetypes.guess_type(p.imagen.name)[0] or 'application/octet-stream'
        except (OSError, ValueError):
            return HttpResponse(status=404)
        if len(data) > 3 * 1024 * 1024:
            return HttpResponse(status=413)
    else:
        if kind not in ('logo_png','logo_claro_png','menu_fondo_archivo','menu_portada_archivo'):
            return HttpResponse(status=404)
        row = MarcaNegocio.objects.filter(pk=1).only(kind, 'menu_portada_mime').first()
        data = bytes(getattr(row, kind) or b'') if row else b''
        if not data:
            return HttpResponse(status=404)
        mime = 'image/gif' if kind == 'menu_portada_archivo' and row.menu_portada_mime == 'image/gif' else ('image/png' if kind.startswith('logo') else 'image/webp')
    response = HttpResponse(data, content_type=mime)
    response['Cache-Control'] = 'no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
