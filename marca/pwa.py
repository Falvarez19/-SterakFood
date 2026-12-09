"""Manifest e iconos compartidos por la carta pública y SM Gestión."""
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_safe
from PIL import Image, UnidentifiedImageError

from .context_processors import datos_marca
from .models import MarcaNegocio


def nombre_gestion():
    return settings.SM_GESTION_NOMBRE


@require_safe
def publico(request):
    return manifest()


@require_safe
def worker(request):
    respuesta = render(request, 'sw.js', {'gestion_nombre': nombre_gestion()}, content_type='text/javascript')
    respuesta['Cache-Control'] = 'no-cache'
    return respuesta


def manifest(privado=False):
    marca = datos_marca()
    inicio = reverse('gestion:inicio') if privado else '/'
    nombre = nombre_gestion() if privado else marca['nombre']
    return JsonResponse({
        'id': inicio,
        'name': nombre,
        'short_name': nombre if privado else marca['nombre_corto'],
        'start_url': inicio,
        'scope': inicio,
        'display': 'standalone',
        'background_color': '#151c23',
        'theme_color': marca['color_principal'],
        'lang': 'es-AR',
        'icons': [
            {'src': reverse('marca:icono_pwa', args=[medida, tipo]),
             'sizes': f'{medida}x{medida}', 'type': 'image/png', 'purpose': tipo}
            for medida in (192, 512)
            for tipo in ('any', 'maskable')
        ],
    }, content_type='application/manifest+json', headers={'Cache-Control': 'no-cache'})


@require_safe
def icono(request, medida, tipo):
    if medida not in (180, 192, 512) or tipo not in ('any', 'maskable'):
        raise Http404
    respaldo = Path(settings.BASE_DIR) / 'pedidos/static/img/logo.png'
    logo = MarcaNegocio.objects.filter(pk=1).values_list('logo_png', flat=True).first()
    try:
        with Image.open(BytesIO(logo) if logo else respaldo) as original:
            escudo = original.convert('RGBA')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        with Image.open(respaldo) as original:
            escudo = original.convert('RGBA')
    escudo = escudo.crop(escudo.getbbox() or (0, 0, escudo.width, escudo.height))
    escala = .54 if tipo == 'maskable' else .84
    escudo.thumbnail((int(medida * escala),) * 2, Image.Resampling.LANCZOS)
    icono = Image.new('RGBA', (medida, medida), '#151c23' if tipo == 'maskable' else (0, 0, 0, 0))
    icono.alpha_composite(escudo, ((medida - escudo.width) // 2, (medida - escudo.height) // 2))
    salida = BytesIO()
    icono.save(salida, format='PNG', optimize=True)
    return HttpResponse(salida.getvalue(), content_type='image/png',
                        headers={'Cache-Control': 'public, max-age=300'})
