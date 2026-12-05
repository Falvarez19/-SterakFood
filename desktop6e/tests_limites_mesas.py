"""R5.4: límites de 1..200 mesas. Sin POST reales, ventas ni Neon."""
import json
from unittest.mock import patch
from uuid import uuid4

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from desktop6e.bidirectional_client_6f12e import _ocupadas
from desktop6e.cobros_6f12f import _validar_solicitud, _piloto_r53, RechazoCobro
from desktop6e.cobros_online_r52 import _datos_pago, CobroR52Bloqueado
from desktop6e.mesas_6f12 import _validar_mesitas
from desktop6e.mesas_sender_6f12 import _resumen_cuentas
from desktop6e.preflight_cobro_6f12f import _mesa, PreflightNoListo
from desktop6e.web_shared_salon_6f12d import _validar_cuentas


def _cuenta_local():
    return {'mozo_nombre': 'Mozo prueba', 'items': [
        {'producto_id': 1, 'codigo': 'P1', 'nombre': 'Producto', 'precio': 1200.0, 'cantidad': 1}]}


class LimitesMesas200(SimpleTestCase):
    def test_proyeccion_sync_200_y_rechazo_201(self):
        datos = {str(n): _cuenta_local() for n in range(1, 201)}
        self.assertEqual(len(_ocupadas(datos)), 200)
        datos['201'] = _cuenta_local()
        with self.assertRaises(ValueError): _ocupadas(datos)

    def test_backups_web_200_y_rechazo_201(self):
        datos = {str(n): {'items': []} for n in range(1, 201)}
        self.assertEqual(len(_validar_cuentas(datos)), 200)
        datos['201'] = {'items': []}
        with self.assertRaises(ValueError): _validar_cuentas(datos)

    def test_espejo_legado_200_y_rechazo_201(self):
        datos = {str(n): {'mozo': 'A', 'items': [
            {'nombre': 'Agua', 'cantidad': 1, 'precio': '100.00'}]} for n in range(1,201)}
        self.assertEqual(len(_validar_mesitas(datos)), 200)
        datos['201'] = {'mozo': 'A', 'items': [{'nombre': 'Agua', 'cantidad': 1, 'precio': '100.00'}]}
        with self.assertRaises(ValueError): _validar_mesitas(datos)

    def test_envio_desktop_200_y_rechazo_201(self):
        datos = {str(n): _cuenta_local() for n in range(1,201)}
        self.assertEqual(len(_resumen_cuentas(datos)), 200)
        datos['201'] = _cuenta_local()
        with self.assertRaises(ValueError): _resumen_cuentas(datos)

    def test_preflight_mesa_200_y_201(self):
        self.assertEqual(_mesa('100'), '100')
        self.assertEqual(_mesa('200'), '200')
        with self.assertRaises(PreflightNoListo): _mesa('201')
        with self.assertRaises(PreflightNoListo): _mesa('0200')

    def test_receptor_cobro_200_y_rechazo_201(self):
        payload = {
            'schema': 1, 'installation_id': str(uuid4()), 'device_id': str(uuid4()),
            'operacion_id': str(uuid4()), 'mesa': '200', 'expected_version': 1,
            'tipo_pago': 'efectivo', 'total_esperado': '1200.00',
        }
        self.assertEqual(_validar_solicitud(payload)[3], '200')
        payload['mesa'] = '201'
        with self.assertRaises(RechazoCobro): _validar_solicitud(payload)

    def test_cliente_cobro_200_y_rechazo_201(self):
        payload = {
            'mesa': '200', 'operacion_id': str(uuid4()), 'tipo_pago': 'efectivo',
            'modo_fiscal': False, 'cuenta_corriente_id': None,
            'items': [{'producto_id': 1, 'codigo': 'P1', 'nombre': 'Producto',
                       'precio': 1200.0, 'cantidad': 1}],
        }
        factory = RequestFactory()
        def request():
            return factory.post('/salon/cobrar-mesa/', data=json.dumps(payload), content_type='application/json')
        self.assertEqual(_datos_pago(request())[1], '200')
        payload['mesa'] = '201'
        with self.assertRaises(CobroR52Bloqueado): _datos_pago(request())

    @override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO='ba87c282-db35-451b-a0df-a9e54ca50fec',
                       STERAK_6F12F_R53_PILOTO_MESA='200')
    def test_guardas_r53_permiten_numero_200_sin_activar_cobros(self):
        self.assertEqual(_piloto_r53()[1], '200')

    @override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO='ba87c282-db35-451b-a0df-a9e54ca50fec',
                       STERAK_6F12F_R53_PILOTO_MESA='201')
    def test_guardas_r53_rechazan_201(self):
        self.assertIsNone(_piloto_r53())


class ConfiguracionMesas200(TestCase):
    def setUp(self):
        from pedidos.models import Configuracion
        self.config = Configuracion.objects.get_or_create(pk=1)[0]
        self.factory = RequestFactory()

    def _guardar(self, numero):
        from pedidos.configuracion_operativa import guardar_mesas_visibles
        req = self.factory.post('/dashboard/configuracion-operativa/mesas/',
            data=json.dumps({'numero_mesas_visibles':numero}), content_type='application/json')
        req.session = {'dashboard_auth': True}
        return guardar_mesas_visibles(req)

    def test_permite_1_y_200_y_rechaza_0_y_201(self):
        from pedidos.models import Configuracion
        self.assertEqual(self._guardar(200).status_code, 200)
        self.assertEqual(Configuracion.objects.get(pk=1).numero_mesas_visibles, 200)
        self.assertEqual(self._guardar(201).status_code, 400)
        self.assertEqual(Configuracion.objects.get(pk=1).numero_mesas_visibles, 200)
        self.assertEqual(self._guardar(0).status_code, 400)
        self.assertEqual(self._guardar(1).status_code, 200)
        self.assertEqual(Configuracion.objects.get(pk=1).numero_mesas_visibles, 1)

    def test_cambiar_visibles_no_borra_comandas(self):
        from pedidos.models import RespaldoMesasLocal
        RespaldoMesasLocal.objects.create(pk=1, version=5,
              datos={'200': _cuenta_local()})
        self.assertEqual(self._guardar(10).status_code, 200)
        same = RespaldoMesasLocal.objects.get(pk=1)
        self.assertEqual(same.version, 5)
        self.assertIn('200', same.datos)

    def test_salon_renderiza_cantidad_seleccionada(self):
        from pedidos.models import Configuracion
        from pedidos.views import salon
        Configuracion.objects.filter(pk=1).update(numero_mesas_visibles=200)
        req = self.factory.get('/salon/')
        req.session = {'dashboard_auth': True}
        with patch('pedidos.views.render', return_value=HttpResponse('ok')) as render, \
             patch('pedidos.views._salon_items_pedidos_web', return_value=[]), \
             patch('pedidos.views._fiscal_5j_lista', return_value=False):
            resp=salon(req)
        self.assertEqual(resp.status_code, 200)
        ctx=render.call_args.args[2]
        self.assertEqual(len(ctx['mesas']), 200)
        self.assertEqual(ctx['mesas'][-1], 200)
