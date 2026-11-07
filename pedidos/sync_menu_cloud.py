"""API de solo lectura para Render: catálogo Buffet hacia Windows.

Instalar este módulo y una ruta en el repositorio WEB (no contiene escrituras).
Necesita SM_CATALOGO_SYNC_TOKEN en variables de entorno de Render.
"""
import hmac
import os
import unicodedata

from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.views.decorators.cache import never_cache
from django.db.models import Q
from django.utils import timezone
from django.conf import settings
from .models import Producto, PuntoVenta


def _normalizar(cadena):
    value = unicodedata.normalize('NFKD', str(cadena or ''))
    return ''.join(c.lower() for c in value if c.isalnum() and not unicodedata.combining(c))


def elegir_buffet():
    """Nunca elegir Foodtruck ni un puesto arbitrario por defecto."""
    puntos = list(PuntoVenta.objects.all().order_by('pk'))
    elegido = (os.environ.get('MENU_SYNC_BUFFET_SLUG') or
               os.environ.get('PARA_LLEVAR_PUESTO_SLUG') or '').strip()
    if elegido:
        for p in puntos:
            if p.slug.casefold() == elegido.casefold() and 'foodtruck' not in _normalizar(p.slug + p.nombre):
                return p
        return None
    buffet = [p for p in puntos if 'foodtruck' not in _normalizar(p.slug + p.nombre)
              and 'buffet' in _normalizar(p.slug + p.nombre)]
    if len(buffet) == 1:
        return buffet[0]
    # No adivinar si la base tiene varios candidatos.
    return None


@never_cache
@require_GET
def catalogo_buffet_para_escritorio(request):
    if getattr(settings, 'SM_LOCAL_MODE', False):
        return JsonResponse({'error': 'Disponible solo en Render.'}, status=404)
    esperado = (os.environ.get('SM_CATALOGO_SYNC_TOKEN') or '').strip()
    if len(esperado) < 32:
        return JsonResponse({'error': 'Sincronización no habilitada en Render.'}, status=503)
    header = request.headers.get('Authorization', '')
    recibido = header[7:].strip() if header.startswith('Bearer ') else ''
    if not recibido or not hmac.compare_digest(esperado, recibido):
        return JsonResponse({'error': 'Clave de sincronización incorrecta.'}, status=401)
    principal = elegir_buffet()
    if not principal:
        return JsonResponse({'error': 'No se pudo identificar el mostrador Buffet. Configurá MENU_SYNC_BUFFET_SLUG.'}, status=409)
    productos = Producto.objects.filter(
        Q(puntos_venta=principal) |
        Q(categoria__nombre__iexact='Salon', puntos_venta__isnull=True)
    ).distinct()
    productos = productos.select_related('categoria').order_by('categoria__nombre', 'orden', 'pk')
    lista = []
    for p in productos:
        # Si no hay puestos, tampoco ofrecer productos exclusivos de Foodtruck por nombre.
        if 'foodtruck' in _normalizar(p.categoria.nombre):
            continue
        lista.append({
            'id': p.pk, 'nombre': p.nombre, 'codigo': p.codigo_rapido or '',
            'descripcion': p.descripcion or '', 'precio': str(p.precio),
            'categoria': p.categoria.nombre, 'disponible': p.disponible,
            'orden': p.orden, 'en_promocion': p.en_promocion,
            'variantes': p.variantes or '', 'guarniciones': p.guarniciones or '',
            'puntos_coccion': p.puntos_coccion or '', 'rellenos': p.rellenos or '',
            'salsas': p.salsas or '', 'adicionales': p.adicionales or '',
            'opcion_hielo': p.opcion_hielo or '',
            'alcance': 'salon' if p.categoria.nombre.casefold() == 'salon' else 'buffet',
        })
    return JsonResponse({
        'version': 1, 'generado': timezone.now().isoformat(),
        'puesto': {'slug': principal.slug if principal else '',
                   'nombre': principal.nombre if principal else 'Buffet'},
        'productos': lista,
    })
