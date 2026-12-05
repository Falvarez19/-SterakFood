"""Pruebas R17.5A sin hardware ni conexiones externas."""
from types import SimpleNamespace
from unittest import SkipTest
from unittest.mock import patch
from django.apps import apps
from django.test import SimpleTestCase, TestCase, RequestFactory, override_settings

if not apps.is_installed('desktop6d'):
    raise SkipTest('Requiere SisPedidos.settings_desktop.')

from .impresoras_r175a import validar, prueba_bytes, administrar_adicionales
from .models import ImpresoraAdicional, ImpresionLocal6D
from pedidos.models import ConfiguracionImpresorasPOS


class ValidacionImpresoras(SimpleTestCase):
    def test_usb(self):
        datos=validar(dict(nombre='Café',modo='windows',cola_windows='EPSON',ancho='58'))
        self.assertEqual(datos['cola_windows'],'EPSON')
        self.assertIsNone(datos['ip'])
    def test_red(self):
        datos=validar(dict(nombre='Parrilla',modo='tcp',ip='192.168.1.15',ancho='80'))
        self.assertEqual(datos['ip'],'192.168.1.15')
    def test_red_publica_y_loopback(self):
        for ip in ('8.8.8.8','127.0.0.1','::1'):
            with self.assertRaises(ValueError):
                validar(dict(nombre='A',modo='tcp',ip=ip))
    def test_papel_invalido(self):
        with self.assertRaises(ValueError):
            validar(dict(nombre='A',modo='windows',cola_windows='USB',ancho=70))
    def test_prueba_papel(self):
        for ancho,columnas in ((58,32),(80,40)):
            imp=SimpleNamespace(nombre='Café',ancho=ancho)
            ticket=prueba_bytes(imp)
            self.assertIn(b'-'*columnas+b'\n',ticket)
            self.assertIn(b'PRUEBA NO FISCAL',ticket)


@override_settings(STERAK_DESKTOP_MODE=True)
class InventarioImpresoras(TestCase):
    def setUp(self):
        self.factory=RequestFactory()
        self.cfg=ConfiguracionImpresorasPOS.objects.create(pk=1)
        self.session={'dashboard_auth':True}
    def post(self, data, propietario=True):
        req=self.factory.post('/dashboard/impresoras/adicionales/',data=data)
        req.user=SimpleNamespace(is_authenticated=True,is_active=True,is_superuser=propietario)
        req.session=self.session
        with patch('desktop6d.impresoras_r175a.messages'):
            return administrar_adicionales(req)
    def crear(self):
        return self.post(dict(accion='guardar',nombre='Cafeteria',modo='windows',cola_windows='EPSON',ancho=80))
    def test_crear_editar_quitar_sin_tocar_rutas(self):
        self.assertEqual(self.crear().status_code,302)
        imp=ImpresoraAdicional.objects.get()
        self.post(dict(accion='guardar',id=imp.pk,nombre='Barista',modo='tcp',ip='192.168.1.9',ancho=58))
        imp.refresh_from_db()
        self.assertEqual(imp.nombre,'Barista')
        self.post(dict(accion='eliminar',id=imp.pk))
        self.assertTrue(ImpresoraAdicional.objects.filter(pk=imp.pk).exists())
        self.post(dict(accion='eliminar',id=imp.pk,confirmar='si'))
        self.assertFalse(ImpresoraAdicional.objects.exists())
        self.cfg.refresh_from_db()
        self.assertEqual(self.cfg.caja_windows,'FACTURA_PYTHON')
        self.assertEqual(ImpresionLocal6D.objects.count(),0)
    def test_no_duplicar_nombre(self):
        self.crear()
        self.crear()
        self.assertEqual(ImpresoraAdicional.objects.count(),1)
    def test_solo_propietario(self):
        self.assertEqual(self.post({'accion':'guardar'},False).status_code,403)
    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_render_no_administra_ni_imprime(self):
        self.assertEqual(self.crear().status_code,403)
    @patch('desktop6d.printing._send_windows')
    def test_prueba_guardada_y_antidoble_click(self, enviar):
        self.crear()
        imp=ImpresoraAdicional.objects.get()
        data=dict(accion='probar',id=imp.pk,confirmar='si',cola_windows='OTRA')
        self.post(data)
        self.post(data)
        self.assertEqual(enviar.call_count,1)
        self.assertEqual(enviar.call_args.args[0],'EPSON')
        self.assertEqual(ImpresionLocal6D.objects.count(),0)
