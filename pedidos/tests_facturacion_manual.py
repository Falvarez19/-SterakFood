import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4
from xml.etree import ElementTree as ET

from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6c.security import token_hash
from desktop6e.models import Desktop6eInbox

from .arca_wsfe import ArcaIncierto, URLS, consultar
from .facturacion_manual import central
from .models import Categoria, Configuracion, DetallePedido, FacturaFiscal, Pedido, Producto


@override_settings(STERAK_6F12E_PILOTO=False, STERAK_DESKTOP_MODE=False)
class FacturacionManualTests(TestCase):
    def setUp(self):
        s = self.client.session
        s['dashboard_auth'] = True
        s.save()
        Configuracion.objects.create(pk=1, salon_habilitado=True)
        self.salon = Categoria.objects.create(nombre='Salon')
        self.cocina = Categoria.objects.create(nombre='Cocina')
        self.confirmacion = {'confirmacion': 'FACTURAR_CON_ASTERISCO'}
        self.runtime = (SimpleNamespace(cuit='20123456786', punto_venta=7, entorno='homologacion', pk=1),
                        SimpleNamespace(pk=1, condicion_iva='monotributo'))

    def ruta(self, accion, clave='pos'):
        return reverse('pedidos:facturacion_manual', args=[accion, clave])

    def postear(self, ruta, datos=None):
        return self.client.post(ruta, data=json.dumps(datos or {}), content_type='application/json')

    def salon_cobrado(self, medio, importe):
        producto = Producto.objects.create(nombre=f'Salon {importe}', categoria=self.salon, precio=importe)
        respuesta = self.postear(reverse('pedidos:cobrar_mesa_salon'), {
            'mesa': '12', 'tipo_pago': medio, 'modo_fiscal': False, 'operacion_id': str(uuid4()),
            'items': [{'producto_id': producto.pk, 'cantidad': 1, 'precio': importe}],
        })
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return respuesta.json()['pedido_id']

    def retiro_cobrado(self, medio, importe):
        producto = Producto.objects.create(nombre=f'Retiro {importe}', categoria=self.cocina, precio=importe)
        ruta = reverse('pedidos:pedidos_para_llevar')
        respuesta = self.postear(ruta, {'solicitud_id': str(uuid4()), 'pago': medio,
                                      'items': [{'producto_id': producto.pk, 'cantidad': 1}]})
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        return respuesta.json()['pedido_id']

    def caja(self):
        return self.client.get(reverse('pedidos:api_resumen_ventas')).json()['gran_total']

    def respuesta_arca(self, url, accion, solicitud):
        self.assertEqual(url, URLS['homologacion'][1])
        self.assertTrue(accion.endswith('FECAESolicitar'))
        self.assertEqual(solicitud.find('.//{*}ImpTotal').text, '8000.00')
        return ET.fromstring(
            '<R><FECAEDetResponse><Resultado>A</Resultado><CAE>70000000000001</CAE>'
            '<CAEFchVto>20261220</CAEFchVto><CbteDesde>31</CbteDesde></FECAEDetResponse></R>')

    def test_cuatro_ventas_solo_emite_la_elegida_y_reimprime_el_mismo_cae(self):
        with patch('pedidos.fiscal_integral_5j._soap_post', side_effect=self.respuesta_arca) as wsfe:
            debito = self.salon_cobrado('debito', 12000)
            qr = self.retiro_cobrado('mercadopago', 8000)
            otro = self.salon_cobrado('mercadopago', 5000)
            efectivo = self.retiro_cobrado('efectivo', 10000)
            self.assertEqual(self.caja(), 35000)
            self.assertFalse(FacturaFiscal.objects.exists())
            self.assertEqual({v['clave'] for v in self.client.get(self.ruta('listar')).json()['ventas']},
                             {f'p-{debito}', f'p-{qr}', f'p-{otro}'})
            historial = self.client.get(self.ruta('listar'), {'vista': 'historial'}).json()['ventas']
            self.assertIn(f'p-{efectivo}', {v['clave'] for v in historial})
            self.client.get(self.ruta('detalle', f'p-{qr}'))
            wsfe.assert_not_called()
            with (patch('pedidos.fiscal_integral_5j._runtime_validado', return_value=self.runtime),
                  patch('pedidos.fiscal_integral_5j._get_token', return_value=('qa', 'qa', '20123456786')),
                  patch('pedidos.fiscal_integral_5j.ultimo_autorizado', return_value=30),
                  patch('pedidos.fiscal_integral_5j.ConfiguracionFiscal.objects.select_for_update') as bloqueo):
                primero = self.postear(self.ruta('emitir', f'p-{qr}'), {**self.confirmacion, 'total': 1})
                self.assertEqual(primero.status_code, 200, primero.content)
                segundo = self.postear(self.ruta('emitir', f'p-{qr}'), self.confirmacion)
                self.assertEqual(primero.json(), segundo.json())
                bloqueo.assert_called()
            factura = FacturaFiscal.objects.get()
            self.assertEqual((factura.origen_pedido_id, factura.total, factura.entorno),
                             (qr, Decimal('8000'), 'homologacion'))
            self.assertEqual(self.caja(), 35000)
            self.assertEqual({v['clave'] for v in self.client.get(self.ruta('listar')).json()['ventas']},
                             {f'p-{debito}', f'p-{otro}'})
            for _ in range(2):
                self.assertContains(self.client.get(self.ruta('comprobante', factura.pk)), '70000000000001')
            self.assertContains(self.client.get(reverse('pedidos:fiscal_historial_5j')), 'Reimprimir')
            wsfe.assert_called_once()

    def test_respuesta_perdida_solo_consulta_el_numero_reservado(self):
        venta = self.retiro_cobrado('mercadopago', 8000)
        with (patch('pedidos.fiscal_integral_5j._runtime_validado', return_value=self.runtime),
              patch('pedidos.fiscal_integral_5j.ConfiguracionFiscal.objects.select_for_update'),
              patch('pedidos.fiscal_integral_5j._get_token', return_value=('qa', 'qa', '20123456786')),
              patch('pedidos.fiscal_integral_5j.ultimo_autorizado', return_value=30),
              patch('pedidos.fiscal_integral_5j._soap_post', side_effect=ArcaIncierto('Respuesta perdida')) as emitir):
            url = self.ruta('emitir', f'p-{venta}')
            self.assertEqual(self.postear(url, self.confirmacion).status_code, 409)
            factura = FacturaFiscal.objects.get()
            self.assertEqual(self.postear(url, self.confirmacion).status_code, 409)
            datos = {'fecha': factura.fecha_comprobante, 'total': '8000', 'cae': '70000000000001',
                     'vencimiento': '20261220', 'doc_tipo': '99', 'doc_nro': '0'}
            with patch('pedidos.fiscal_integral_5j.consultar', return_value=datos) as consulta:
                recuperada = self.postear(self.ruta('recuperar', factura.pk))
                self.assertEqual(recuperada.status_code, 200, recuperada.content)
                consulta.assert_called_once_with(7, 11, 31, exigir_respuesta=True)
            self.assertEqual(self.postear(url, self.confirmacion).json()['id'], factura.pk)
            emitir.assert_called_once()
        self.assertEqual(self.caja(), 8000)

    def test_reintento_manual_usa_la_misma_solicitud_despues_de_consultar(self):
        venta = self.retiro_cobrado('mercadopago', 8000)
        with (patch('pedidos.fiscal_integral_5j._runtime_validado', return_value=self.runtime),
              patch('pedidos.fiscal_integral_5j.ConfiguracionFiscal.objects.select_for_update'),
              patch('pedidos.fiscal_integral_5j._get_token', return_value=('qa', 'qa', '20123456786')),
              patch('pedidos.fiscal_integral_5j.ultimo_autorizado', return_value=30),
              patch('pedidos.fiscal_integral_5j.consultar', return_value=None) as consulta,
              patch('pedidos.fiscal_integral_5j._soap_post',
                    side_effect=[ArcaIncierto('Respuesta perdida'), self.respuesta_arca(
                        URLS['homologacion'][1], 'FECAESolicitar', ET.fromstring('<x><ImpTotal>8000.00</ImpTotal></x>'))]) as emitir):
            url = self.ruta('emitir', f'p-{venta}')
            self.assertEqual(self.postear(url, self.confirmacion).status_code, 409)
            factura = FacturaFiscal.objects.get()
            reintento = {**self.confirmacion, 'reintento': True}
            self.assertEqual(self.postear(url, reintento).status_code, 409)
            self.assertEqual(self.postear(self.ruta('recuperar', factura.pk)).json()['estado'], 'pendiente')
            emitir.assert_called_once()
            self.assertEqual(self.postear(url, reintento).json()['id'], factura.pk)
            self.assertEqual([c.args for c in consulta.call_args_list], [(7, 11, 31), (7, 11, 31)])
            self.assertEqual(emitir.call_count, 2)
            original, repetida = [ET.tostring(c.args[2]) for c in emitir.call_args_list]
            self.assertEqual(original, repetida)
            self.assertEqual(FacturaFiscal.objects.count(), 1)
        self.assertEqual(self.caja(), 8000)

    def test_qr_de_carta_sin_pago_no_aparece_y_webhook_repetido_no_emite(self):
        pedido = Pedido.objects.create(tipo_entrega='mostrador', estado='pendiente', tipo_pago='mercadopago',
                                       total=5000)
        producto = Producto.objects.create(nombre='Menu QA', categoria=self.cocina, precio=5000)
        DetallePedido.objects.create(pedido=pedido, producto=producto, cantidad=1, precio_unitario=5000)
        self.assertEqual(self.client.get(self.ruta('listar')).json()['ventas'], [])
        pago = Mock(status_code=200, content=b'{}')
        pago.__enter__ = Mock(return_value=pago)
        pago.__exit__ = Mock(return_value=False)
        pago.json.return_value = {
            'id': 123, 'status': 'approved', 'external_reference': str(pedido.pk),
            'transaction_amount': 5000, 'currency_id': 'ARS', 'collector_id': '321', 'live_mode': True,
        }
        credenciales = SimpleNamespace(webhook='qa', access='qa', collector='321')
        with (patch('entregas_r25.mp_credenciales.credenciales', return_value=credenciales),
              patch('pedidos.pagos_seguros_r23._firma_valida', return_value=True),
              patch('pedidos.pagos_seguros_r23.requests.get', return_value=pago),
              patch('pedidos.fiscal_integral_5j._soap_post') as wsfe):
            for _ in range(2):
                self.assertEqual(self.postear(reverse('pedidos:webhook_mercadopago'), {
                    'type': 'payment', 'data': {'id': '123'},
                }).status_code, 200)
            wsfe.assert_not_called()
        self.assertEqual(len(self.client.get(self.ruta('listar')).json()['ventas']), 1)
        self.assertFalse(FacturaFiscal.objects.exists())

    def test_terminal_vinculada_ve_cobro_local_y_caja_web_sin_anexar_otra_venta(self):
        web = WebInstallation.objects.create(pk=1)
        equipo = uuid4()
        secreto = 'a' * 48
        token = DesktopAccessToken.objects.create(label='Caja QA', token_hash=token_hash(secreto))
        DesktopRegisteredDevice.objects.create(token=token, device_uid=equipo, installation_id=web.instance_id,
                                               label='Caja QA')
        solicitud = str(uuid4())
        parametros = {'installation_id': web.instance_id, 'device_id': equipo, 'origen': 'pedido:42'}
        Desktop6eInbox.objects.create(**parametros, event_id=uuid4(), tipo='pedido.para_llevar', payload={
            'solicitud_id': solicitud, 'items': [{'nombre': 'Limonada', 'cantidad': 1, 'unitario': '8000.00'}],
        })
        cobro = Desktop6eInbox.objects.create(**parametros, event_id=uuid4(), tipo='cobro.para_llevar', payload={
            'solicitud_id': solicitud, 'pedido_local_id': 42, 'medio': 'mercadopago', 'total': '8000.00',
            'fecha_cobro': timezone.now().isoformat(),
        })
        cabeceras = {'Authorization': 'Bearer ' + secreto, 'X-Sterak-Device': str(equipo),
                     'X-Sterak-Installation': str(web.instance_id)}
        solicitud = RequestFactory().get('/detalle', headers=cabeceras)
        datos = central(solicitud, 'detalle', f'e-{cobro.event_id}')
        self.assertEqual(datos.status_code, 200, datos.content)
        self.assertIn(b'Limonada', datos.content)
        self.assertEqual(Pedido.objects.count(), 0)

    def test_solo_post_manual_y_venta_cobrada(self):
        self.assertEqual(self.client.get(self.ruta('emitir', 'p-1')).status_code, 405)
        self.assertEqual(self.postear(self.ruta('emitir', 'p-1')).status_code, 409)
        with (patch('pedidos.fiscal_integral_5j._runtime_validado', return_value=self.runtime),
              patch('pedidos.fiscal_integral_5j.ConfiguracionFiscal.objects.select_for_update'),
              patch('pedidos.fiscal_integral_5j._soap_post') as wsfe):
            self.assertEqual(self.postear(self.ruta('emitir', 'p-1'), self.confirmacion).status_code, 409)
            wsfe.assert_not_called()
        self.assertFalse(FacturaFiscal.objects.exists())

    def test_cierre_no_emite_y_conserva_la_venta_en_historial_fiscal(self):
        venta = self.salon_cobrado('debito', 12000)
        with patch('pedidos.fiscal_integral_5j._soap_post') as wsfe:
            ruta = reverse('pedidos:reiniciar_historial_ventas')
            res = self.postear(ruta, {'confirmacion': 'REINICIAR', 'operacion_id': str(uuid4())})
            self.assertEqual(res.status_code, 200, res.content)
            self.assertTrue(Pedido.objects.get(pk=venta).archivado_ventas)
            self.assertEqual(self.caja(), 0)
            self.assertIn(f'p-{venta}', {v['clave'] for v in self.client.get(self.ruta('listar')).json()['ventas']})
            self.assertFalse(FacturaFiscal.objects.exists())
            wsfe.assert_not_called()


class ConsultaARCATests(TestCase):
    def test_solo_ausencia_explicita_permite_evaluar_un_reintento(self):
        with (patch('pedidos.arca_wsfe._environment', return_value='homologacion'),
              patch('pedidos.arca_wsfe._get_token', return_value=('qa', 'qa', '20123456786')),
              patch('pedidos.arca_wsfe._soap_post') as soap):
            soap.return_value = ET.fromstring('<R><Errors><Err><Code>602</Code></Err></Errors></R>')
            self.assertIsNone(consultar(7, 11, 31, exigir_respuesta=True))
            for xml in ('<R/>', '<R><Errors><Err><Code>500</Code></Err></Errors></R>'):
                soap.return_value = ET.fromstring(xml)
                with self.assertRaises(ArcaIncierto):
                    consultar(7, 11, 31, exigir_respuesta=True)
