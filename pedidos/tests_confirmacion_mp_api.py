from unittest.mock import patch

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from entregas_r25.mp_credenciales import credenciales, credenciales_checkout
from pedidos.models import Categoria, Configuracion, Pedido, Producto, PuntoVenta
from pedidos.pagos_seguros_r23 import referencia_checkout


@override_settings(STERAK_DESKTOP_MODE=False)
@patch.dict('os.environ', {
    'MP_ACCESS_TOKEN': 'token-ficticio',
    'MP_WEBHOOK_SECRET': '',
    'MP_COLLECTOR_ID': '456',
    'SF_MP_USE_VAULT': '0',
    'SF_MP_PAUSE_CHECKOUT': '0',
    'SF_MP_CONFIRMACION_POR_API': '1',
})
class ConfirmacionMercadoPagoApiTests(TestCase):
    def setUp(self):
        self.pedido = Pedido.objects.create(estado='pendiente', tipo_pago='mercadopago', total='1000.00')
        cache.delete(f'mp-confirmacion-api:{self.pedido.pk}')
        sesion = self.client.session
        sesion['pedidos_propios_r23'] = [self.pedido.pk]
        sesion.save()
        self.confirmar = reverse('pedidos:confirmar_pago_mercadopago', args=[self.pedido.pk])

    def datos_pago(self, **cambios):
        return {
            'id': 123, 'status': 'approved', 'external_reference': referencia_checkout(self.pedido),
            'transaction_amount': '1000.00', 'currency_id': 'ARS', 'collector_id': 456, 'live_mode': True,
            **cambios,
        }

    def test_retorno_y_confirmacion_idempotente_de_un_pago_aprobado(self):
        self.assertTrue(credenciales_checkout().por_api)
        self.assertIsNone(credenciales())
        retorno = self.client.get(reverse('pedidos:pago_exitoso', args=[self.pedido.pk]))
        self.assertContains(retorno, 'id="confirmar-pago-al-volver"')
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, 'pendiente')
        pago = self.datos_pago()
        busqueda = {'results': [pago], 'paging': {'total': 1}}
        with patch('pedidos.pagos_seguros_r23._consultar_mp', side_effect=[busqueda, pago]) as consulta:
            self.assertEqual(self.client.post(self.confirmar).status_code, 302)
            self.assertEqual(self.client.post(self.confirmar).status_code, 302)
            self.assertEqual(consulta.call_count, 2)
            self.assertEqual(consulta.call_args_list[0].kwargs['params']['external_reference'],
                             referencia_checkout(self.pedido))
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, 'preparacion')
        self.assertEqual(self.pedido.mercado_pago_id, '123')

    def test_consulta_es_post_y_exige_la_sesion_del_pedido(self):
        with patch('pedidos.pagos_seguros_r23._consultar_mp') as consulta:
            self.assertEqual(self.client.get(self.confirmar).status_code, 405)
            self.assertEqual(Client().post(self.confirmar).status_code, 404)
            self.client.handler.enforce_csrf_checks = True
            self.assertEqual(self.client.post(self.confirmar).status_code, 403)
            consulta.assert_not_called()

    def test_pago_de_importe_distinto_sigue_pendiente(self):
        pago = self.datos_pago(transaction_amount='900.00')
        with patch('pedidos.pagos_seguros_r23._consultar_mp',
                   side_effect=[{'results': [pago], 'paging': {'total': 1}}, pago]):
            self.client.post(self.confirmar)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, 'pendiente')
        self.assertIsNone(self.pedido.mercado_pago_id)

    def test_foodtruck_puede_confirmar_sin_que_el_cliente_regrese(self):
        puesto = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        self.pedido.punto_venta = puesto
        self.pedido.save(update_fields=['punto_venta'])
        caja = Client()
        sesion = caja.session
        sesion['dashboard_auth'] = True
        sesion.save()
        tablero = reverse('pedidos:caja_foodtruck')
        pagina = caja.get(tablero)
        self.assertContains(pagina, 'Verificar pago')
        self.assertNotContains(pagina, reverse('pedidos:cambiar_estado_pedido', args=[self.pedido.pk, 'preparacion']))
        pago = self.datos_pago()
        with patch('pedidos.pagos_seguros_r23._consultar_mp',
                   side_effect=[{'results': [pago], 'paging': {'total': 1}}, pago]):
            respuesta = caja.post(self.confirmar, {'origen': 'foodtruck'})
        self.assertRedirects(respuesta, tablero)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, 'preparacion')

    def test_cancelar_saca_el_pedido_de_activos_y_cierra_su_enlace(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        panel = reverse('pedidos:panel_control')
        fragmento = {'fragmento': 'pedidos'}
        cancelar = reverse('pedidos:cambiar_estado_pedido', args=[self.pedido.pk, 'cancelado'])
        self.assertContains(self.client.get(panel, fragmento), cancelar)
        self.assertEqual(Client().get(panel, fragmento).status_code, 302)
        sin_pagos = {'results': [], 'paging': {'total': 0}}
        preferencia = '456-12345678-1234-1234-1234-123456789abc'
        busqueda = {'elements': [{'id': preferencia, 'collector_id': 456}], 'total': 1}

        def consultar(ruta, token, **kwargs):
            if ruta == '/v1/payments/search':
                return sin_pagos
            if ruta == '/checkout/preferences/search':
                return busqueda
            self.assertEqual(ruta, '/checkout/preferences/' + preferencia)
            self.assertTrue(kwargs['escritura'])
            return kwargs['json']

        with patch('pedidos.pagos_seguros_r23._consultar_mp', side_effect=consultar) as consulta:
            resultado = self.client.post(cancelar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertEqual(resultado.status_code, 200, resultado.content)
            self.assertEqual(consulta.call_count, 4)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, 'cancelado')
        self.assertNotContains(self.client.get(panel, fragmento), f'id="pedido-{self.pedido.pk}"')
        self.assertContains(self.client.get(panel, {**fragmento, 'cerrados': '1'}), f'id="pedido-{self.pedido.pk}"')

    def test_cancelacion_no_descarta_un_pago_en_curso_o_aprobado(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        cancelar = reverse('pedidos:cambiar_estado_pedido', args=[self.pedido.pk, 'cancelado'])
        for estado in ('pending', 'in_process', 'approved'):
            with self.subTest(estado=estado):
                busqueda = {'results': [self.datos_pago(status=estado)], 'paging': {'total': 1}}
                with patch('pedidos.pagos_seguros_r23._consultar_mp', return_value=busqueda) as consulta:
                    resultado = self.client.post(cancelar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
                    self.assertContains(resultado, 'cobro en curso o aprobado', status_code=409)
                    consulta.assert_called_once()
                self.pedido.refresh_from_db()
                self.assertEqual(self.pedido.estado, 'pendiente')

    def test_checkout_crea_la_referencia_que_usara_la_consulta(self):
        categoria = Categoria.objects.create(nombre='Comidas de ensayo')
        producto = Producto.objects.create(categoria=categoria, nombre='Tostado', precio='1000.00')
        Configuracion.objects.create(pk=1, buffet_habilitado=True)
        sesion = self.client.session
        sesion['carrito'] = {'item': {'producto_id': producto.pk, 'cantidad': 1}}
        sesion.save()
        with patch('pedidos.pagos_seguros_r23.mercadopago.SDK') as sdk:
            crear = sdk.return_value.preference.return_value.create
            crear.return_value = {'response': {'id': 'preferencia-simulada'}}
            respuesta = self.client.post(reverse('pedidos:procesar_pedido'),
                                         {'tipo_pago': 'mercadopago', 'tipo_entrega': 'mostrador'})
        self.assertEqual(respuesta.json()['mp_id'], 'preferencia-simulada')
        pedido = Pedido.objects.get(pk=respuesta.json()['pedido_id'])
        self.assertEqual(crear.call_args.args[0]['external_reference'], referencia_checkout(pedido))
        self.assertNotIn('notification_url', crear.call_args.args[0])
