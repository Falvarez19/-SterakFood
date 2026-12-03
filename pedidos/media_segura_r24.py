"""Validación y entrega de imágenes; nunca sirve otros archivos de MEDIA_ROOT."""
from pathlib import Path, PurePosixPath
from PIL import Image
from django.conf import settings
from django.http import FileResponse, Http404
from django.views.decorators.http import require_safe

FORMATS = {'.jpg': ('JPEG', 'image/jpeg'), '.jpeg': ('JPEG', 'image/jpeg'),
           '.png': ('PNG', 'image/png'), '.webp': ('WEBP', 'image/webp'),
           '.gif': ('GIF', 'image/gif')}


def validar_imagen(archivo, nombre, max_bytes=8*1024*1024, max_pixels=16_000_000):
    formato = FORMATS.get(Path(nombre).suffix.lower())
    if formato is None:
        raise ValueError('Extensión de imagen no permitida.')
    try:
        archivo.seek(0, 2)
        if not 0 < archivo.tell() <= max_bytes:
            raise ValueError('Tamaño de imagen fuera del límite.')
        archivo.seek(0)
        with Image.open(archivo) as im:
            if im.format != formato[0] or im.width * im.height > max_pixels:
                raise ValueError('Formato real o dimensiones de imagen inválidos.')
            frames = getattr(im, 'n_frames', 1)
            if frames > 120 or im.width * im.height * frames > 90_000_000:
                raise ValueError('Animación demasiado grande.')
            im.verify()
        return formato[1]
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError('Imagen inválida.') from exc
    finally:
        archivo.seek(0)


def ruta_publica_local(path):
    # Solo directorios públicos; no permitir rutas absolutas, traversal,
    # archivos ocultos, certificados ni respaldos aunque estén en MEDIA_ROOT.
    rel = PurePosixPath(path)
    if (not rel.parts or rel.is_absolute() or '\\' in path or '\x00' in path
            or ':' in path or any(ord(c) < 32 for c in path)
            or len(path) > 480 or any(p.startswith('.') for p in rel.parts)
            or rel.parts[0] not in ('productos_img', 'popup')
            or len(rel.parts) < 2 or rel.suffix.lower() not in FORMATS):
        raise Http404('Imagen no disponible')
    try:
        root = Path(settings.MEDIA_ROOT).resolve()
        allowed = root / rel.parts[0]
        candidate = root.joinpath(*rel.parts)
        target = candidate.resolve()
        # Rechaza enlaces que cambian el destino, incluso dentro de MEDIA_ROOT.
        if target != candidate or not target.is_relative_to(allowed) or not target.is_file():
            raise Http404('Imagen no disponible')
    except (OSError, RuntimeError, ValueError) as exc:
        raise Http404('Imagen no disponible') from exc
    return target


@require_safe
def media_imagen(request, path):
    target = ruta_publica_local(path)
    try:
        handle = target.open('rb')
    except OSError as exc:
        raise Http404('Imagen no disponible') from exc
    try:
        # No confiar solo en el sufijo de archivos antiguos o copiados.
        # Mantener el techo de 15 MiB del catalogo Neon para la lectura.
        mime = validar_imagen(handle, target.name, max_bytes=15*1024*1024)
    except (ValueError, OSError, SyntaxError) as exc:
        handle.close()
        raise Http404('Imagen no disponible') from exc
    except Exception:
        handle.close()
        raise
    response = FileResponse(handle, content_type=mime)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    response['Cache-Control'] = 'public, max-age=3600'
    return response
