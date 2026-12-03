"""Entrega pública SOLO de imágenes del catálogo (nunca certificados ni secretos)."""
from django.http import Http404, HttpResponse
from django.core.exceptions import SuspiciousFileOperation
from django.views.decorators.http import require_http_methods
from django.views.decorators.cache import cache_control
from .models import StoredMedia
from .storage import validar_nombre
from pathlib import PurePosixPath
from pedidos.media_segura_r24 import FORMATS


@require_http_methods(['GET', 'HEAD'])
@cache_control(public=True, max_age=3600)
def serve_catalogo(request, path):
    try:
        name = validar_nombre(path)
        archivo = StoredMedia.objects.get(pk=name)
    except (StoredMedia.DoesNotExist, ValueError, TypeError, SuspiciousFileOperation) as exc:
        # No divulgar rutas internas ni tipos de error: incluso una ruta malformada es 404.
        raise Http404('Imagen no encontrada') from exc
    formato = FORMATS.get(PurePosixPath(name).suffix.lower())
    if formato is None or archivo.content_type != formato[1]:
        raise Http404('Imagen no encontrada')
    cuerpo = b'' if request.method == 'HEAD' else bytes(archivo.payload)
    response = HttpResponse(cuerpo, content_type=formato[1])
    response['Content-Length'] = str(archivo.size_bytes)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
