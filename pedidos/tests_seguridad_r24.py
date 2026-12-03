"""R24: regresión de seguridad, sin red ni datos del comercio."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image
from django.core.cache import cache
from django.test import TestCase, SimpleTestCase, override_settings, Client
from django.urls import reverse
from pedidos.media_segura_r24 import validar_imagen, media_imagen
from django.test import RequestFactory
from django.http import Http404


class MediaR24Tests(SimpleTestCase):
    def imagen(self):
        raw = BytesIO()
        Image.new('RGB', (16, 16), 'white').save(raw, format='PNG')
        raw.seek(0)
        return raw

    def test_mime_real_y_extension(self):
        self.assertEqual(validar_imagen(self.imagen(), 'producto.png'), 'image/png')
        with self.assertRaises(ValueError):
            validar_imagen(self.imagen(), 'producto.jpg')
        with self.assertRaises(ValueError):
            validar_imagen(BytesIO(b'<html>fake</html>'), 'producto.png')

    def test_limites_archivo(self):
        with self.assertRaises(ValueError):
            validar_imagen(self.imagen(), 'producto.png', max_bytes=1)
        with self.assertRaises(ValueError):
            validar_imagen(self.imagen(), 'producto.png', max_pixels=10)

    def test_media_solo_directorios_publicos(self):
        with TemporaryDirectory() as temp, override_settings(MEDIA_ROOT=temp):
            root = Path(temp)
            (root/'productos_img').mkdir()
            (root/'productos_img'/'ok.png').write_bytes(self.imagen().getvalue())
            (root/'privado.key').write_text('dato de prueba')
            (root/'productos_img'/'mal.html').write_text('<html>prueba</html>')
            req = RequestFactory().get('/media/')
            for path in ('privado.key','productos_img/../privado.key','productos_img/mal.html','productos_img/../privado.png','otro/ok.png'):
                with self.subTest(path=path), self.assertRaises(Http404):
                    media_imagen(req,path)
            respuesta = media_imagen(req,'productos_img/ok.png')
            try:
                self.assertEqual(respuesta.status_code,200)
                self.assertEqual(respuesta['Content-Type'],'image/png')
                self.assertEqual(respuesta['X-Content-Type-Options'],'nosniff')
            finally:
                respuesta.close()


    def test_r245_rechaza_archivo_disfrazado(self):
        with TemporaryDirectory() as temp, override_settings(MEDIA_ROOT=temp):
            root = Path(temp)
            (root / 'productos_img').mkdir()
            (root / 'productos_img' / 'falso.png').write_bytes(b'dato de prueba')
            with self.assertRaises(Http404):
                media_imagen(RequestFactory().get('/media/'), 'productos_img/falso.png')

    def test_r245_rechaza_enlace_a_archivo_privado(self):
        from pedidos.fotos_r174 import _read_original
        with TemporaryDirectory() as temp, override_settings(MEDIA_ROOT=temp):
            root = Path(temp)
            (root / 'productos_img').mkdir()
            private = root / 'privado.png'
            private.write_bytes(self.imagen().getvalue())
            try:
                (root / 'productos_img' / 'enlace.png').symlink_to(private)
            except (OSError, NotImplementedError):
                self.skipTest('El sistema no permite crear enlaces simbolicos.')
            name = 'productos_img/enlace.png'
            with self.assertRaises(Http404):
                media_imagen(RequestFactory().get('/media/'), name)
            with patch('pedidos.fotos_r174._neon', return_value=False):
                with self.assertRaises(Http404):
                    _read_original(name)


class SeguridadR24Tests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_respuesta_privada_no_cache(self):
        r = self.client.get(reverse('pedidos:login_dashboard'))
        self.assertEqual(r['Cache-Control'],'private, no-store')

    def test_opiniones_limitadas_por_origen(self):
        url = reverse('pedidos:enviar_opinion')
        # Sin datos válidos: no crear opiniones durante el ensayo.
        for _ in range(30):
            self.assertEqual(Client().post(url,{},REMOTE_ADDR='192.0.2.21').status_code,400)
        r = Client().post(url,{},REMOTE_ADDR='192.0.2.21',HTTP_X_FORWARDED_FOR='198.51.100.2')
        self.assertEqual(r.status_code,429)

    @patch('pedidos.seguridad_r20.LimiteAccesoMiddleware.LIMIT',1)
    def test_login_local_limitado(self):
        url = reverse('desktop6c:pair')
        Client().post(url,{},REMOTE_ADDR='192.0.2.22')
        self.assertEqual(Client().post(url,{},REMOTE_ADDR='192.0.2.22').status_code,429)
