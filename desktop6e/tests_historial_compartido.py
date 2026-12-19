"""Pruebas aisladas; nunca operan sobre ventas reales ni Internet."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from desktop6e.historial_ventas_6f12f import _ventas_neon, _validar_remoto
from pedidos.models import AnulacionSalon, BorradorFiscal, FacturaFiscal, Pedido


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


    def test_resumen_periodo_usa_comprobantes_autorizados_y_anulaciones(self):
        hoy = timezone.localdate()
        ayer = hoy - timedelta(days=1)
        for hora, importe in ((timezone.now(), '14500.00'), (timezone.now() - timedelta(days=1), '3000.00')):
            AnulacionSalon.objects.create(cuenta_id=uuid4(), mesa='50', total=Decimal(importe),
                items=[], fecha=hora, turno='prueba', operador='POS', mozo='Andrea')
        for numero, importe, fecha, entorno, estado, cae, origen in (
            (1, '8000.00', hoy, 'produccion', 'autorizada', '12345678901234', 'salon'),
            (2, '7000.00', hoy, 'homologacion', 'autorizada', '12345678901234', 'salon'),
            (3, '6000.00', hoy, 'produccion', 'rechazada', '12345678901234', 'salon'),
            (4, '1000.00', hoy, 'produccion', 'autorizada', '', 'salon'),
            (5, '9000.00', hoy, 'produccion', 'autorizada', '12345678901234', 'para_llevar'),
            (6, '3500.00', ayer, 'produccion', 'autorizada', '12345678901234', 'salon'),
        ):
            borrador = BorradorFiscal.objects.create(operacion_id=uuid4(), mesa='50', total_estimado=importe)
            FacturaFiscal.objects.create(borrador=borrador, estado=estado, entorno=entorno, cuit_emisor='20123456786',
                punto_venta=1, numero=numero, fecha_comprobante=fecha.strftime('%Y%m%d'),
                cae=cae, total=importe, origen=origen)
        # El resumen no depende del límite de 60 filas.
        Pedido.objects.bulk_create([
            Pedido(estado='listo', nombre_cliente='POS SALON', tipo_entrega='mesa',
                   tipo_pago='efectivo', total=10) for _ in range(61)
        ])
        data = _ventas_neon(hoy)
        resumen = data['resumen_periodo']
        self.assertEqual(len(data['ventas']), 60)
        self.assertEqual(Decimal(resumen['cobrado']), Decimal('25610'))
        self.assertEqual(Decimal(resumen['facturado']), Decimal('8000'))
        self.assertEqual(resumen['cantidad_facturas'], 1)
        self.assertEqual(resumen['anuladas']['cantidad'], 1)
        self.assertEqual(Decimal(resumen['anuladas']['importe']), Decimal('14500'))
        self.assertEqual(len(data['anulaciones']), 1)
        self.assertEqual(data['anulaciones'][0]['mesa'], '50')
        anterior = _ventas_neon(ayer)['resumen_periodo']
        self.assertEqual(Decimal(anterior['facturado']), Decimal('3500'))
        self.assertEqual(Decimal(anterior['anuladas']['importe']), Decimal('3000'))
        completo = _ventas_neon(todas=True)['resumen_periodo']
        self.assertEqual(Decimal(completo['facturado']), Decimal('11500'))
        self.assertEqual(completo['anuladas']['cantidad'], 2)

    @patch('desktop6e.historial_ventas_6f12f.connection')
    def test_fecha_y_paginacion(self, proxy_connection):
        proxy_connection.vendor = 'postgresql'
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        for _ in range(21):
            AnulacionSalon.objects.create(cuenta_id=uuid4(), mesa='50', total=1000,
                items=[], fecha=timezone.now(), turno='prueba', operador='POS')
        url = '/salon/api/historial-ventas-6f12f/'
        first = self.client.get(url, {'fecha': 'hoy'}).json()
        self.assertEqual(first['resumen_periodo']['anuladas']['cantidad'], 21)
        self.assertEqual(len(first['anulaciones']), 20)
        self.assertTrue(first['hay_mas_anuladas'])
        second = self.client.get(url, {'fecha': 'hoy', 'pagina_anuladas': 2}).json()
        self.assertEqual(len(second['anulaciones']), 1)
        self.assertFalse(second['hay_mas_anuladas'])
        self.assertEqual(self.client.get(url, {'fecha': '2026-02-30'}).status_code, 400)
        self.assertEqual(self.client.get(url, {'pagina_anuladas': '0'}).status_code, 400)

    @override_settings(STERAK_DESKTOP_MODE=True)
    @patch('desktop6e.historial_ventas_6f12f._remoto_desktop')
    def test_desktop_consulta_el_periodo_remoto(self, remoto):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        remoto.return_value = {'status': 'ok', 'ventas': []}
        response = self.client.get('/salon/api/historial-ventas-6f12f/',
                                   {'fecha': '2026-12-07', 'pagina_anuladas': 2})
        self.assertEqual(response.status_code, 200)
        remoto.assert_called_once_with({'fecha': '2026-12-07', 'pagina_anuladas': 2})
