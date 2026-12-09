from datetime import timedelta
from unittest.mock import patch
from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pedidos.models import Pedido, CorteHistorialVentas
from pedidos.historial_semanal_r16 import rango, candidatos

@override_settings(STERAK_DESKTOP_MODE=False, SM_LOCAL_MODE=False, ALLOWED_HOSTS=['testserver'])
class CorteSemanalR16(TestCase):
    def setUp(self):
        self.url = reverse('pedidos:corte_semanal_r16')
        self.owner = get_user_model().objects.create_superuser(username='r16test', email='r16@example.invalid', password='test-only-123')
        def venta(**kwargs):
            return Pedido.objects.create(**dict(dict(tipo_entrega='mesa', nombre_cliente='POS SALON', estado='listo', tipo_pago='efectivo', total=100),**kwargs))
        self.venta=venta(); self.fiado=venta(tipo_pago='cuenta_corriente'); self.pendiente=venta(estado='pendiente'); self.qr=venta(nombre_cliente='QR'); self.vieja=venta()
        Pedido.objects.filter(pk=self.vieja.pk).update(fecha_creacion=timezone.now()-timedelta(days=8))
    def test_solo_propietario(self):
        self.assertEqual(self.client.post(self.url, {'confirmacion':'ARCHIVAR'}).status_code,403)
    @patch('pedidos.historial_semanal_r16.connection')
    def test_archivo_no_borrado(self, c):
        c.vendor='postgresql'; self.client.force_login(self.owner)
        r=self.client.get(self.url); self.assertEqual(r.status_code,200); self.assertEqual(r.context['cantidad'],2)
        self.assertContains(r, '<button class="sui-button sui-button--primary" type="submit" name="confirmacion" value="ARCHIVAR">¿Seguro?</button>', html=True)
        self.assertNotContains(r, '<input name="confirmacion"')
        self.assertEqual(self.client.post(self.url,{'confirmacion':'ARCHIVAR','plan':r.context['plan']}).status_code,200)
        self.assertEqual(Pedido.objects.count(),5)
        self.assertEqual(set(Pedido.objects.filter(archivado_ventas=True).values_list('pk',flat=True)),{self.venta.pk,self.fiado.pk})
        self.assertEqual(CorteHistorialVentas.objects.count(),1)
        self.assertEqual(self.client.post(self.url,{'confirmacion':'ARCHIVAR','plan':r.context['plan']}).status_code,400)
    @patch('pedidos.historial_semanal_r16.connection')
    def test_no_cambia_con_token_invalido(self,c):
        c.vendor='postgresql'; self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.url,{'confirmacion':'ARCHIVAR','plan':'falso'}).status_code,400)
        self.assertFalse(Pedido.objects.filter(archivado_ventas=True).exists())
    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_desktop_no_archiva(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.url,{'confirmacion':'ARCHIVAR'}).status_code,403)

from django.test import SimpleTestCase
from django.template.loader import get_template
from django.contrib.staticfiles import finders

class PlantillasR16(SimpleTestCase):
    def test_plantillas_activas(self):
        names = ('pedidos/inicio.html','pedidos/bienvenida.html','pedidos/base.html','pedidos/panel.html','pedidos/salon.html','pedidos/cuentas_ventana.html','pedidos/impresoras_unificadas.html','pedidos/corte_semanal_r16.html','marca/configurar.html','desktop6c/local_panel.html','desktop6e/local.html')
        if apps.is_installed('desktop6d'):
            names += ('desktop6d/panel.html', 'desktop6d/impresoras.html')
        for name in names:
            with self.subTest(name=name):
                self.assertIsNotNone(get_template(name))
    def test_estaticos_fuente(self):
        names = ('css/sterakfood.css', 'script/sterakfood.js', 'desktop6c/desktop.css')
        if apps.is_installed('desktop6d'):
            names += ('desktop6d/operaciones.css',)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(finders.find(name))
