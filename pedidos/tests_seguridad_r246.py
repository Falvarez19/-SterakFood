"""R24.6A: pruebas de autorización, IDOR y CSRF; sólo bases de pruebas.
Instalar en pedidos/tests_seguridad_r246.py y ejecutar con manage.py test.
"""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from pedidos.models import Pedido


@override_settings(STERAK_6F12E_PILOTO=False, STERAK_6F12F_R52_DESKTOP=False)
class SeguridadR246Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        guard = patch('requests.sessions.Session.request', side_effect=AssertionError('R24.6: red externa no permitida'))
        guard.start()
        self.addCleanup(guard.stop)
        self.a = Pedido.objects.create(estado='preparacion', tipo_entrega='para_llevar',
            nombre_cliente='Cliente de prueba A', tipo_pago='efectivo', total=100)
        self.b = Pedido.objects.create(estado='preparacion', tipo_entrega='para_llevar',
            nombre_cliente='Cliente de prueba B', tipo_pago='efectivo', total=200)

    def sesion(self, client, **values):
        session = client.session
        session.update(values)
        session.save()
        return client

    def test_cliente_anonimo_no_lee_pedido_ajeno(self):
        for route in ('api_estado_pedido', 'seguimiento_pedido', 'pago_exitoso', 'pago_exitoso_nave'):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse('pedidos:'+route, args=[self.a.pk])).status_code, 404)

    def test_idor_dos_clientes_separados(self):
        a = self.sesion(Client(), pedidos_propios_r23=[self.a.pk])
        b = self.sesion(Client(), pedidos_propios_r23=[self.b.pk])
        for client, own, other in ((a, self.a, self.b), (b, self.b, self.a)):
            self.assertEqual(client.get(reverse('pedidos:api_estado_pedido', args=[own.pk])).status_code, 200)
            for route in ('api_estado_pedido', 'seguimiento_pedido', 'pago_exitoso', 'pago_exitoso_nave'):
                with self.subTest(route=route, pedido=other.pk):
                    self.assertEqual(client.get(reverse('pedidos:'+route, args=[other.pk])).status_code, 404)

    def test_anonimo_no_puede_modificar_operaciones(self):
        for route, args in (
            ('editar_precio', [1]), ('eliminar_producto', [1]),
            ('editar_producto_salon', [1]), ('cobrar_mesa_salon', []),
            ('reiniciar_historial_ventas', []), ('eliminar_todo_historial', []),
            ('actualizar_configuracion', []),
        ):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse('pedidos:'+route, args=args), {}).status_code, 403)
        self.assertEqual(Pedido.objects.count(), 2)
        self.a.refresh_from_db()
        self.assertFalse(self.a.archivado_ventas)

    def test_anonimo_no_lee_historial_operativo(self):
        for route, args in (('salon_resumen_ventas_api', []), ('historial_ventas_6f12f', []),
                            ('historial_ticket_r42', [self.a.pk])):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse('pedidos:'+route, args=args)).status_code, 403)

    def test_pin_operativo_no_autoriza_respaldo(self):
        c = self.sesion(Client(), dashboard_auth=True)
        self.assertEqual(c.get(reverse('pedidos:descargar_backup')).status_code, 404)

    def test_pin_operativo_no_autoriza_boveda_ni_arca(self):
        c = self.sesion(Client(), dashboard_auth=True)
        for route in ('arca_cargar_certificado_5a','arca_verificar_5a','arca_activar_5a',
                      'arca_desactivar_5a','arca_comprobar_boveda_5b'):
            with self.subTest(route=route):
                self.assertEqual(c.post(reverse('marca:'+route), {}).status_code, 403)

    def test_usuario_django_sin_superusuario_no_autoriza_fiscal(self):
        user = get_user_model().objects.create_user(username='r246-operador', password=None, is_staff=True)
        c = Client()
        c.force_login(user)
        self.sesion(c, dashboard_auth=True)
        self.assertEqual(c.get(reverse('pedidos:descargar_backup')).status_code, 404)
        self.assertEqual(c.post(reverse('marca:arca_activar_5a'), {}).status_code, 403)

    def test_pin_no_permite_mutaciones_sin_csrf(self):
        c = self.sesion(Client(enforce_csrf_checks=True), dashboard_auth=True)
        for route, args in (('editar_precio', [1]), ('eliminar_producto', [1]),
                            ('cobrar_mesa_salon', []), ('reiniciar_historial_ventas', [])):
            with self.subTest(route=route):
                self.assertEqual(c.post(reverse('pedidos:'+route, args=args), {}).status_code, 403)

    def test_get_no_modifica_con_pin(self):
        c = self.sesion(Client(), dashboard_auth=True)
        for route, args in (('editar_precio', [1]), ('eliminar_producto', [1]),
                            ('reiniciar_historial_ventas', []), ('eliminar_todo_historial', [])):
            with self.subTest(route=route):
                self.assertEqual(c.get(reverse('pedidos:'+route, args=args)).status_code, 405)
        self.assertEqual(Pedido.objects.count(), 2)
        self.a.refresh_from_db()
        self.assertFalse(self.a.archivado_ventas)

    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_api_equipo_sin_credenciales_rechazada(self):
        for route, args in (('catalog', []), ('image', ['producto', 1]),
                            ('historial_ventas_6f12f', []), ('historial_ticket_r42', [self.a.pk])):
            with self.subTest(route=route):
                r = self.client.get(reverse('desktop6c:'+route, args=args))
                self.assertIn(r.status_code, (401, 403))
