from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import TestCase, override_settings
from django.urls import reverse

from .foto_encoder_r174 import encode_webp, UnsupportedPhoto
from .fotos_r174 import get_variant

def sample():
    f = BytesIO()
    Image.new('RGB', (1200, 900), (190, 90, 40)).save(f, 'JPEG', quality=95)
    return f.getvalue()

class FotosR174Tests(TestCase):
    def test_dimensiones_y_original(self):
        raw = sample()
        for size in (320, 800):
            with Image.open(BytesIO(encode_webp(raw, size))) as im:
                self.assertEqual(im.format, 'WEBP')
                self.assertEqual(im.size, (size, size * 3 // 4))
        with Image.open(BytesIO(raw)) as im:
            self.assertEqual(im.size, (1200, 900))

    def test_no_amplia_ni_pierde_transparencia(self):
        f = BytesIO()
        Image.new('RGBA', (50, 40), (1, 2, 3, 0)).save(f, 'PNG')
        with Image.open(BytesIO(encode_webp(f.getvalue(), 320))) as im:
            self.assertEqual(im.size, (50, 40))
            self.assertEqual(im.convert('RGBA').getpixel((0, 0))[3], 0)

    def test_gif_animado_se_conserva(self):
        f = BytesIO()
        Image.new('RGB', (20, 20), 'red').save(f, 'GIF', save_all=True,
            append_images=[Image.new('RGB', (20, 20), 'blue')], duration=100, loop=0)
        with self.assertRaises(UnsupportedPhoto):
            encode_webp(f.getvalue(), 320)

    @patch('pedidos.fotos_r174._neon', return_value=False)
    def test_desktop_cache_y_http(self, _):
        with TemporaryDirectory() as tmp, override_settings(
            MEDIA_ROOT=str(Path(tmp) / 'media'),
            STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                      'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}},
            ALLOWED_HOSTS=['testserver', 'localhost']):
            raw = sample()
            name = default_storage.save('productos_img/cafe.jpg', ContentFile(raw))
            data, key, created = get_variant(name, 320)
            self.assertTrue(created)
            self.assertEqual(get_variant(name, 320), (data, key, False))
            with default_storage.open(name, 'rb') as f:
                self.assertEqual(f.read(), raw)
            url = reverse('pedidos:foto_optimizada_r174', kwargs={'size':320, 'path':name})
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'image/webp')
            # La respuesta 304 debe evitar leer el binario o regenerar WebP.
            with patch('pedidos.fotos_r174.get_variant', side_effect=AssertionError('No leer variante para 304')):
                self.assertEqual(self.client.get(url, HTTP_IF_NONE_MATCH=response['ETag']).status_code, 304)
            head = self.client.head(url)
            self.assertEqual(head['Content-Length'], str(len(data)))
            self.assertEqual(head.content, b'')
            self.assertEqual(self.client.get(url.replace('/320/', '/999/')).status_code, 404)
            self.assertEqual(self.client.get('/catalogo/foto/320/secret.key').status_code, 404)
