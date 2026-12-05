"""R17.4: pure image encoder. Never writes or changes an original."""
from io import BytesIO
from PIL import Image, ImageOps

SIZES = (320, 800)
MAX_BYTES = 15 * 1024 * 1024
MAX_PIXELS = 24_000_000

class UnsupportedPhoto(ValueError):
    pass

def encode_webp(raw, size):
    if size not in SIZES or not raw or len(raw) > MAX_BYTES:
        raise UnsupportedPhoto('Tamaño de imagen no admitido.')
    with Image.open(BytesIO(raw)) as source:
        if source.format not in ('JPEG', 'PNG', 'WEBP', 'GIF'):
            raise UnsupportedPhoto('Formato de imagen no admitido.')
        if source.width * source.height > MAX_PIXELS or getattr(source, 'is_animated', False):
            raise UnsupportedPhoto('Imagen demasiado grande o animada; conservar original.')
        # EXIF orientation must be respected before computing the thumbnail.
        image = ImageOps.exif_transpose(source)
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        image = image.convert('RGBA' if ('A' in image.getbands() or 'transparency' in image.info) else 'RGB')
        target = 45 * 1024 if size == 320 else 150 * 1024
        qualities = (80, 72, 64) if size == 320 else (84, 76, 68)
        for quality in qualities:
            result = BytesIO()
            image.save(result, 'WEBP', quality=quality, method=4)
            data = result.getvalue()
            if len(data) <= target:
                break
        return data
