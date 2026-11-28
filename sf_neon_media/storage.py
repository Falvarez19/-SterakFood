"""Storage para ImageField del catálogo en PostgreSQL (no para certificados)."""
import hashlib
import io
import mimetypes
from pathlib import PurePosixPath
from urllib.parse import quote

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible

MAX_FOTO_BYTES = 15 * 1024 * 1024
EXTENSIONES = {'.jpeg', '.jpg', '.png', '.gif', '.webp'}


def validar_nombre(name):
    name = str(name).replace('\\', '/')
    ruta = PurePosixPath(name)
    if (not name or len(name) > 480 or name.startswith('/') or
            '..' in ruta.parts or '\x00' in name or '\x0a' in name or '\x0d' in name or
            not name.startswith('productos_img/') or ruta.suffix.lower() not in EXTENSIONES):
        raise SuspiciousFileOperation('Nombre de imagen no permitido en Neon.')
    return name


@deconstructible
class NeonCatalogStorage(Storage):
    def _save(self, name, content):
        from .models import StoredMedia
        name = validar_nombre(name)
        bloque = io.BytesIO()
        for chunk in content.chunks(chunk_size=1024 * 1024):
            bloque.write(chunk)
            if bloque.tell() > MAX_FOTO_BYTES:
                raise ValueError('La imagen supera el máximo de 15 MB por archivo.')
        raw = bloque.getvalue()
        if not raw:
            raise ValueError('La imagen está vacía.')
        mime = mimetypes.guess_type(name)[0] or 'application/octet-stream'
        if mime not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
            raise SuspiciousFileOperation('Formato de imagen no permitido.')
        # .save() usa get_available_name(): no debe reemplazarse una imagen anterior.
        # create() protege contra sobrescribir un registro concurrente.
        StoredMedia.objects.create(name=name, payload=raw, content_type=mime,
            size_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        return name

    def _open(self, name, mode='rb'):
        from .models import StoredMedia
        name = validar_nombre(name)
        row = StoredMedia.objects.only('payload').get(pk=name)
        return ContentFile(bytes(row.payload), name=name)

    def exists(self, name):
        from .models import StoredMedia
        return StoredMedia.objects.filter(pk=validar_nombre(name)).exists()

    def size(self, name):
        from .models import StoredMedia
        return StoredMedia.objects.values_list('size_bytes', flat=True).get(pk=validar_nombre(name))

    def delete(self, name):
        from .models import StoredMedia
        if name:
            StoredMedia.objects.filter(pk=validar_nombre(name)).delete()

    def url(self, name):
        return '/media/' + quote(validar_nombre(name), safe='/')
