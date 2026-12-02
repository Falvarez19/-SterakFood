"""Pruebas aisladas; nunca operan sobre ventas reales ni Internet."""
from decimal import Decimal
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from desktop6e.historial_ventas_6f12f import _ventas_neon, _validar_remoto
from pedidos.models import Pedido


class Validador(SimpleTestCase):
    def test_rechaza_resultados_inventados(self):
        for obj in ({}, {'status': 'ok', 'ventas': []},
                    {'status': 'ok', 'schema': 1, 'origen': 'neon',
                     'ventas': [{'id': 'falso'}], 'total_cobrado_hoy': '1'}):
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                _validar_remoto(obj)

    def test_acepta_respuesta_vacia_valida(self):
        obj = {'status': 'ok', 'schema': 1, 'origen': 'neon',
               'ventas': [], 'total_cobrado_hoy': '0.00'}
        self.assertIs(_validar_remoto(obj), obj)


@override_settings(STERAK_DESKTOP_MODE=False)
class Historial(TestCase):
    def setUp(self):
        def pedido(nombre, medio, monto, **kwargs):
            return Pedido.objects.create(
                estado='listo', tipo_entrega='mesa', numero_mesa=kwargs.get('mesa', '4'),
                nombre_cliente=nombre, tipo_pago=medio,
                total=Decimal(monto), archivado_ventas=kwargs.get('archivado', False),
            )
        self.cash = pedido('POS SALON', 'efectivo', '21000.00')
        pedido('POS SALON PARCIAL', 'debito', '4000.00', mesa='5')
        pedido('POS SALON', 'cuenta_corriente', '2000.00', mesa='6')
        pedido('POS SALON', 'efectivo', '1000.00', archivado=True)
        pedido('CLIENTE WEB', 'efectivo', '3000.00')
        pedido('POS SALON', 'ticket_salon_temporal', '5000.00')

    def test_listado_solo_pos_confirmado_sin_duplicar(self):
        data = _ventas_neon()
        self.assertEqual(data['origen'], 'neon')
        self.assertEqual(Decimal(data['total_cobrado_hoy']), Decimal('25000.00'))
        self.assertEqual(Decimal(data['total_a_cuenta_hoy']), Decimal('2000.00'))
        self.assertEqual(len(data['ventas']), 3)
        self.assertEqual(sum(x['total'] == '21000.00' for x in data['ventas']), 1)
        self.assertTrue(any(x['id'] == self.cash.pk for x in data['ventas']))
        self.assertEqual(Pedido.objects.count(), 6)

    def test_sesion_requerida(self):
        resp = self.client.get('/salon/api/historial-ventas-6f12f/')
        self.assertEqual(resp.status_code, 403)

    @patch('desktop6e.historial_ventas_6f12f.connection')
    def test_web_con_sesion_responde_y_solo_lectura(self, proxy_connection):
        proxy_connection.vendor = 'postgresql'
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        resp = self.client.get('/salon/api/historial-ventas-6f12f/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Decimal(resp.json()['total_cobrado_hoy']), Decimal('25000.00'))
        self.assertEqual(Pedido.objects.count(), 6)

    def test_post_no_permitido(self):
        response = self.client.post('/salon/api/historial-ventas-6f12f/', {})
        self.assertEqual(response.status_code, 405)
