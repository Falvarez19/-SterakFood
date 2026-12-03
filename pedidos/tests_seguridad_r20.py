"""Pruebas de seguridad sin servicios externos ni datos reales."""
from unittest.mock import patch
from django.core.cache import cache
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from pedidos.models import Pedido


class SeguridadR20Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.pedido = Pedido.objects.create(estado='preparacion', tipo_entrega='para_llevar',
            nombre_cliente='Prueba', tipo_pago='efectivo', total=100)
        self.cola = reverse('pedidos:api_pedidos_pendientes')
        self.ack = reverse('pedidos:api_marcar_impreso', args=[self.pedido.pk])

    def tearDown(self):
        cache.clear()

    def test_anonimo_no_lee_cola_ni_confirma_impresion(self):
        self.assertEqual(self.client.get(self.cola).status_code, 403)
        self.assertEqual(self.client.post(self.ack).status_code, 403)
        self.pedido.refresh_from_db()
        self.assertFalse(self.pedido.impreso_caja)

    @patch.dict('os.environ', {'TICKETERA_PRINT_TOKEN': 'test-token-no-real-1234567890123456'})
    def test_agente_token_autorizado(self):
        cabeceras = {'HTTP_X_TICKETERA_TOKEN': 'test-token-no-real-1234567890123456'}
        cliente = Client(enforce_csrf_checks=True)
        self.assertEqual(cliente.get(self.cola, **cabeceras).status_code, 200)
        self.assertEqual(cliente.post(self.ack, **cabeceras).status_code, 200)
        self.pedido.refresh_from_db()
        self.assertTrue(self.pedido.impreso_caja)

    def test_sesion_sin_csrf_no_confirma_ni_modifica_config(self):
        cliente = Client(enforce_csrf_checks=True)
        sesion = cliente.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.assertEqual(cliente.get(self.cola).status_code, 200)
        self.assertEqual(cliente.post(self.ack).status_code, 403)
        self.assertEqual(cliente.post(reverse('pedidos:actualizar_configuracion'), {'campo':'salon_habilitado','valor':'false'}).status_code, 403)
        self.assertEqual(cliente.post(reverse('pedidos:eliminar_popup_bienvenida')).status_code, 403)
        self.pedido.refresh_from_db()
        self.assertFalse(self.pedido.impreso_caja)

    @override_settings(PANEL_PIN='prueba-pin-no-real')
    @patch('pedidos.seguridad_r20.LimiteAccesoMiddleware.LIMIT', 2)
    def test_limita_pin_aun_con_sesion_nueva(self):
        url = reverse('pedidos:login_dashboard')
        for _ in range(2):
            self.assertEqual(Client().post(url, {'pin':'incorrecto'}, REMOTE_ADDR='192.0.2.9').status_code, 200)
        self.assertEqual(Client().post(url, {'pin':'incorrecto'}, REMOTE_ADDR='192.0.2.9', HTTP_X_FORWARDED_FOR='198.51.100.8').status_code, 429)

    @override_settings(PANEL_PIN='prueba-pin-no-real')
    def test_pin_unicode_no_genera_error(self):
        r = self.client.post(reverse('pedidos:login_dashboard'), {'pin':'é'})
        self.assertEqual(r.status_code, 200)
