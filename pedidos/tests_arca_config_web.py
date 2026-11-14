"""Pruebas del asistente web (no se conecta con ARCA)."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import PerfilARCAWeb


class ConfiguracionArcaWebTests(TestCase):
    def setUp(self):
        self.url = reverse('pedidos:arca_configurar_web')
        self.admin = get_user_model().objects.create_superuser('admin-fiscal-test', 'test@example.com', 'ClaveTestMuyLarga2026!')
        self.no_admin = get_user_model().objects.create_user('caja-fiscal-test', 'caja@example.com', 'ClaveTestMuyLarga2026!')

    def test_sin_login_va_al_acceso_de_administrador(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/admin/login/', respuesta.url)

    def test_empleado_no_puede_entrar(self):
        self.client.force_login(self.no_admin)
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_administrador_puede_abrir_pero_no_emitir(self):
        self.client.force_login(self.admin)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'NO emite facturas')

    def test_no_guardar_sin_revalidar_contrasena(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, {'accion':'guardar_datos', 'cuit':'20123456786', 'punto_venta':'5'})
        self.assertFalse(PerfilARCAWeb.objects.exists())
