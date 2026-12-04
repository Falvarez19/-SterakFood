"""Derived images only. Original files, product references and sync stay unchanged."""
import hashlib
import logging
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.core.cache.backends.locmem import LocMemCache
from django.core.files.storage import default_storage
from django.http import Http404, HttpResponse, HttpResponseNotModified, HttpResponseRedirect
from django.urls import reverse
from django.utils.http import parse_etags
from django.views.decorators.http import require_http_methods

from sf_neon_media.storage import validar_nombre
from .foto_encoder_r174 import MAX_BYTES, SIZES, UnsupportedPhoto, encode_webp
from .media_segura_r24 import ruta_publica_local

log = logging.getLogger(__name__)
PREFIX = 'productos_img/_sf174/'
VERSION = 'r174-v1'
# Cache de derivados, independiente del rate limit y de las sesiones.
# Máximo teórico: 64 x 160 KiB = 10 MiB de imágenes por proceso.
_VARIANT_CACHE = LocMemCache('sf-r26-public-variants', {
    'TIMEOUT': 600, 'OPTIONS': {'MAX_ENTRIES': 64},
})


def source_name(name):
    name = str(name)
    if '\\' in name or name.startswith(PREFIX):
        raise SuspiciousFileOperation('Ruta no admitida.')
    return validar_nombre(name)

def foto_url(image, size=320):
    if not image:
        return ''
    try:
        name = source_name(image.name)
    except (ValueError, SuspiciousFileOperation):
        return image.url
    return reverse('pedidos:foto_optimizada_r174', kwargs={'size': size, 'path': name})

def _neon():
    return 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS

def _source_info(name):
    if _neon():
        from sf_neon_media.models import StoredMedia
        row = StoredMedia.objects.filter(pk=name).values('sha256', 'size_bytes').first()
        if row is None:
            raise FileNotFoundError(name)
        return row['sha256'], row['size_bytes']
    # Desktop uses FileSystemStorage in its own local profile.
    ruta_publica_local(name)
    size = default_storage.size(name)
    stamp = default_storage.get_modified_time(name).isoformat()
    return stamp, size

def _key(name, revision, length, size):
    return hashlib.sha256(f'{VERSION}|{name}|{revision}|{length}|{size}'.encode('utf-8')).hexdigest()

def _read_original(name):
    if _neon():
        source = default_storage.open(name, 'rb')
    else:
        source = ruta_publica_local(name).open('rb')
    with source:
        data = source.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise UnsupportedPhoto('Imagen demasiado grande o vacía.')
    return data

def _local_cache():
    return Path(settings.MEDIA_ROOT).resolve().parent / 'catalogo_cache_r174'

def _variant_exists(key):
    if _neon():
        from sf_neon_media.models import StoredMedia
        return StoredMedia.objects.filter(pk=PREFIX + key + '.webp').exists()
    return (_local_cache() / (key + '.webp')).is_file()


def get_variant(name, size, source_info=None):
    name = source_name(name)
    if size not in SIZES:
        raise UnsupportedPhoto('Resolución no admitida.')
    revision, length = source_info or _source_info(name)
    if length > MAX_BYTES or length <= 0:
        raise UnsupportedPhoto('Imagen demasiado grande o vacía.')
    key = _key(name, revision, length, size)
    if _neon():
        from sf_neon_media.models import StoredMedia
        derived = PREFIX + key + '.webp'
        existing = StoredMedia.objects.filter(pk=derived).values_list('payload', flat=True).first()
        if existing is not None:
            return bytes(existing), key, False
        raw = _read_original(name)
        if hashlib.sha256(raw).hexdigest() != revision:
            raise UnsupportedPhoto('Imagen cambió durante la lectura.')
        data = encode_webp(raw, size)
        row, created = StoredMedia.objects.get_or_create(name=derived, defaults={
            'payload': data, 'content_type': 'image/webp', 'size_bytes': len(data),
            'sha256': hashlib.sha256(data).hexdigest(),
        })
        return bytes(row.payload), key, created
    folder = _local_cache()
    path = folder / (key + '.webp')
    if path.is_file():
        return path.read_bytes(), key, False
    raw = _read_original(name)
    if _source_info(name) != (revision, length):
        raise UnsupportedPhoto('Imagen cambió durante la lectura.')
    data = encode_webp(raw, size)
    folder.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(dir=folder, suffix='.tmp', delete=False) as output:
            temp = Path(output.name)
            output.write(data)
        os.replace(temp, path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
    return data, key, True

def warm_photo(image):
    """Best effort after upload; the normal product save remains authoritative."""
    if image:
        for size in SIZES:
            try:
                get_variant(image.name, size)
            except Exception:
                log.warning('R17.4: no se generó una variante de catálogo (%s px).', size)

@require_http_methods(['GET', 'HEAD'])
def foto_optimizada(request, size, path):
    if size not in SIZES:
        raise Http404
    try:
        name = source_name(path)
    except (ValueError, SuspiciousFileOperation):
        raise Http404 from None
    try:
        info = _source_info(name)
        key = _key(name, info[0], info[1], size)
        etag = '"' + key + '"'
        incoming = parse_etags(request.headers.get('If-None-Match', ''))
        cached = _VARIANT_CACHE.get(key) if _neon() else None
        if ('*' in incoming or any(tag.removeprefix('W/') == etag for tag in incoming)) and (cached is not None or _variant_exists(key)):
            response = HttpResponseNotModified()
            response['ETag'] = etag
            response['Cache-Control'] = 'public, max-age=3600'
            response['X-Content-Type-Options'] = 'nosniff'
            return response
        if cached is not None:
            data = cached
        else:
            data, key, _ = get_variant(name, size, source_info=info)
            if _neon() and len(data) <= 160 * 1024:
                _VARIANT_CACHE.set(key, data)
    except (FileNotFoundError, Http404):
        raise Http404 from None
    except Exception:
        # Unsupported, corrupt or temporarily unavailable derivative: preserve
        # the existing public original URL and do not cache a failed conversion.
        log.warning('R17.4: se entrega foto original en lugar de variante.')
        response = HttpResponseRedirect(default_storage.url(name))
        response['Cache-Control'] = 'no-store'
        return response
    etag = '"' + key + '"'
    incoming = parse_etags(request.headers.get('If-None-Match', ''))
    if '*' in incoming or any(tag.removeprefix('W/') == etag for tag in incoming):
        response = HttpResponseNotModified()
    else:
        response = HttpResponse(b'' if request.method == 'HEAD' else data, content_type='image/webp')
        response['Content-Length'] = str(len(data))
    response['ETag'] = etag
    response['Cache-Control'] = 'public, max-age=3600'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
