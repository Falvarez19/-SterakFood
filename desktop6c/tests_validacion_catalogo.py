"""Pruebas que el desarrollador puede ejecutar luego de instalar Django."""
from django.test import SimpleTestCase
from .sync import _validate


class CatalogValidationTests(SimpleTestCase):
    def sample(self):
        return {
            'schema': 1,
            'installation_id': '11111111-1111-4111-8111-111111111111',
            'categorias': [{'id': 3, 'nombre': 'Bebidas'}],
            'puestos': [{'id': 1, 'nombre': 'Barra', 'slug': 'barra', 'telefono': '111', 'abierto': True}],
            'productos': [{
                'id': 17, 'categoria_id': 3, 'puestos': [1], 'nombre': 'Agua',
                'codigo': '001', 'descripcion': '', 'precio': '2000.00',
                'disponible': True, 'promocion': False, 'orden': 1,
                'foto_revision': '', 'variantes': '', 'guarniciones': '',
                'puntos_coccion': '', 'rellenos': '', 'salsas': '',
                'adicionales': '', 'opcion_hielo': '',
            }],
        }

    def test_valid_snapshot(self):
        self.assertTrue(_validate(self.sample()))

    def test_reject_duplicate_product_id(self):
        data = self.sample()
        data['productos'].append(dict(data['productos'][0]))
        with self.assertRaises(ValueError):
            _validate(data)

    def test_reject_invalid_price(self):
        data = self.sample()
        data['productos'][0]['precio'] = '-1'
        with self.assertRaises(ValueError):
            _validate(data)

    def test_reject_cross_category(self):
        data = self.sample()
        data['productos'][0]['categoria_id'] = 999
        with self.assertRaises(ValueError):
            _validate(data)


from django.test import TestCase, RequestFactory, override_settings
from unittest.mock import patch, PropertyMock
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.core.cache import cache


@override_settings(STERAK_DESKTOP_MODE=False)
class CatalogoTransferenciaTests(TestCase):
    def setUp(self):
        from desktop6c.models import WebInstallation
        from marca.models import MarcaNegocio
        self.web = WebInstallation.objects.create(pk=1)
        self.brand = MarcaNegocio.objects.create(pk=1, logo_png=b'imagen-test')
        self.rf = RequestFactory()
        cache.clear()
        self.addCleanup(cache.clear)

    def test_hashes_no_releen_binarios_si_marca_no_cambio(self):
        import json
        from desktop6c.api import catalog
        with patch('desktop6c.api._authenticate', return_value=True):
            primera = json.loads(catalog(self.rf.get('/')).content)
            with CaptureQueriesContext(connection) as queries:
                segunda = json.loads(catalog(self.rf.get('/')).content)
            self.assertEqual(primera['marca']['binarios'], segunda['marca']['binarios'])
            self.assertFalse(any('"logo_png"' in q['sql'] for q in queries))
            self.brand.logo_png = b'otra-imagen'
            self.brand.save()
            tercera = json.loads(catalog(self.rf.get('/')).content)
            self.assertNotEqual(primera['marca']['binarios'], tercera['marca']['binarios'])

    def test_foto_grande_usa_variante_sin_reenviar_original(self):
        from pedidos.models import Categoria, Producto
        from desktop6c.api import asset
        p = Producto.objects.create(nombre='Foto grande', categoria=Categoria.objects.create(nombre='Fotos'),
                                    precio='100.00', imagen='productos_img/prueba.jpg')
        with patch('desktop6c.api._authenticate', return_value=True), \
             patch('django.db.models.fields.files.FieldFile.size', new_callable=PropertyMock, return_value=4*1024*1024), \
             patch('pedidos.fotos_r174.get_variant', return_value=(b'webp-simulado', 'clave', False)) as variante:
            response = asset(self.rf.get('/'), 'producto', p.pk)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'image/webp')
        variante.assert_called_once_with('productos_img/prueba.jpg', 800)


@override_settings(STERAK_DESKTOP_MODE=True, DESKTOP_INSTALL_NAME='Buffet Club San Martín')
class CatalogoInstaladorTests(TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from uuid import uuid4
        from .models import DesktopLink
        from .security import encrypt_token

        directorio = TemporaryDirectory()
        self.addCleanup(directorio.cleanup)
        configuracion = self.settings(DATA_DIR=Path(directorio.name))
        configuracion.enable()
        self.addCleanup(configuracion.disable)
        self.link = DesktopLink.objects.create(server_url='https://buffetclubsm.com.ar',
                                               web_instance_id=uuid4(),
                                               token_ciphertext=encrypt_token('t' * 40))

    @patch('desktop6c.sync.fetch_snapshot')
    def test_descarga_y_actualiza_catalogo_de_ambas_cajas_con_el_vinculo(self, descargar):
        from pedidos.models import Producto
        from .sync import run_sync

        snapshot = CatalogValidationTests.sample(self)
        snapshot['installation_id'] = str(self.link.web_instance_id)
        snapshot['puestos'][0].update(nombre='Buffet', slug='menu')
        snapshot['puestos'].append({'id': 2, 'nombre': 'Foodtruck', 'slug': 'foodtruck',
                                    'abierto': True, 'telefono': ''})
        snapshot['productos'][0]['puestos'] = [1, 2]
        descargar.return_value = snapshot
        self.assertTrue(run_sync())
        self.assertEqual(set(Producto.objects.get().puntos_venta.values_list('slug', flat=True)),
                         {'menu', 'foodtruck'})
        snapshot['productos'][0]['precio'] = '2400.00'
        self.assertTrue(run_sync())
        self.assertEqual(Producto.objects.get().precio, 2400)

    @patch('desktop6c.sync.fetch_snapshot')
    def test_respeta_catalogo_pausado_o_con_productos_locales_sin_mapeo(self, descargar):
        from catalogo_r25.models import Control
        from pedidos.models import Categoria, Producto
        from .sync import run_sync

        Control.objects.create(pk=1, enabled=False, installation=self.link.web_instance_id)
        self.assertFalse(run_sync())
        Control.objects.all().delete()
        Producto.objects.create(nombre='Solo local', categoria=Categoria.objects.create(nombre='Ensayo'), precio=50)
        self.assertFalse(run_sync())
        descargar.assert_not_called()
