"""R5.2: pruebas deterministas en test DB y mocks. JAMÁS envían POST a Neon."""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4
import json

from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.http import JsonResponse

from desktop6e.cobros_online_r52 import (
    PreflightNoListo,
    _datos_pago, _identificador, _filas, _validar_ack,
    CobroR52Bloqueado, cobrar_desktop_r52,
)


@override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True)
class Contrato(SimpleTestCase):
    def setUp(self):
        self.op = str(uuid4())
        self.data = {
            'mesa': '7', 'tipo_pago': 'efectivo', 'operacion_id': self.op.replace('-', ''),
            'mozo': 'dar', 'modo_fiscal': False, 'cuenta_corriente_id': None,
            'items': [{'producto_id': 2, 'codigo': '777', 'nombre': 'Café',
                       'cantidad': 1, 'precio': 3500.0, 'origen': '',
                       'detalle_id': 0, 'pedido_id': 0}],
            'web_shared_version': None,
        }
        self.factory = RequestFactory()

    def request(self, payload=None):
        return self.factory.post('/salon/cobrar-mesa/',
                                 data=json.dumps(self.data if payload is None else payload),
                                 content_type='application/json')

    def ack(self):
        return {
            'status': 'ok', 'contabilizado_en_neon': True, 'operacion_id': self.op,
            'mesa': '7', 'tipo_pago': 'efectivo', 'total': '3500.00',
            'pedido_id': 99, 'web_shared_version': 8,
        }

    def test_acepta_uuid_antiguo_sin_guiones(self):
        parsed = _datos_pago(self.request())
        self.assertEqual(parsed[3], self.op)
        self.assertEqual(_identificador(self.op), self.op)

    def test_no_acepta_parcial_cuentas_fiscal_qr(self):
        for key, val in [('tipo_pago', 'cuenta_corriente'),
                         ('modo_fiscal', True), ('cuenta_corriente_id', 3)]:
            with self.subTest(key=key):
                data = dict(self.data, **{key: val})
                with self.assertRaises(CobroR52Bloqueado):
                    _datos_pago(self.request(data))
        fila = dict(self.data['items'][0], detalle_id=22)
        with self.assertRaises(CobroR52Bloqueado):
            _filas([fila])
        fila = dict(self.data['items'][0], cantidad=0)
        with self.assertRaises(CobroR52Bloqueado):
            _filas([fila])

    @override_settings(STERAK_6F12F_R52_DESKTOP=False)
    def test_desactivado_por_defecto_sin_red(self):
        with patch('desktop6e.cobros_online_r52.requests.post') as post, \
             patch('desktop6e.cobros_online_r52.requests.get') as get:
            r = cobrar_desktop_r52(self.request())
            self.assertEqual(r.status_code, 409)
            post.assert_not_called()
            get.assert_not_called()

    @override_settings(STERAK_6F12F_R52_DESKTOP=True)
    def test_reintento_confirmado_devuelve_mismo_pedido_sin_post(self):
        link = SimpleNamespace(web_instance_id=uuid4())
        dev = SimpleNamespace(uid=uuid4())
        with patch('desktop6e.cobros_online_r52._conexion', return_value=('https://server.example', link, dev, {})), \
             patch('desktop6e.cobros_online_r52._estado', return_value={'status': 'ok', 'confirmado': True, 'cobro': self.ack()}), \
             patch('desktop6e.cobros_online_r52.revisar_mesa') as preflight, \
             patch('desktop6e.cobros_online_r52.requests.post') as post:
            response = cobrar_desktop_r52(self.request())
            self.assertEqual(response.status_code, 200)
            obj = json.loads(response.content)
            self.assertEqual(obj['pedido_id'], 99)
            self.assertEqual(obj['caja_origen'], 'neon')
            post.assert_not_called()
            preflight.assert_not_called()

    def test_acuse_falso_no_permite_liberar_mesa(self):
        ack = self.ack()
        for key, value in [('operacion_id', str(uuid4())), ('total', '2500.00'),
                           ('tipo_pago', 'debito'), ('contabilizado_en_neon', False)]:
            with self.subTest(key=key), self.assertRaises(CobroR52Bloqueado):
                _validar_ack({**ack, key: value}, self.op, '7', 'efectivo', Decimal('3500.00'))

    @override_settings(STERAK_6F12F_R52_DESKTOP=True)
    def test_post_solo_con_mesa_conciliada_y_ack_exacto(self):
        link = SimpleNamespace(web_instance_id=uuid4())
        dev = SimpleNamespace(uid=uuid4())
        local = SimpleNamespace(version=2, datos={'7': {'items': self.data['items']}})
        remote = MagicMock()
        remote.status_code = 200
        remote.content = b'{"status":"ok"}'
        remote.json.return_value = self.ack()
        fake = MagicMock()
        fake.__enter__.return_value = remote
        with patch('desktop6e.cobros_online_r52._conexion', return_value=('https://server.example', link, dev, {})), \
             patch('desktop6e.cobros_online_r52._estado', return_value={'status': 'ok', 'confirmado': False}), \
             patch('desktop6e.cobros_online_r52.revisar_mesa', return_value={
                 'total': '3500.00', 'version_sqlite': 2, 'version_neon': 7}), \
             patch('desktop6e.cobros_online_r52.RespaldoMesasLocal.objects.filter') as obj, \
             patch('desktop6e.cobros_online_r52.requests.post', return_value=fake) as post:
            obj.return_value.first.return_value = local
            response = cobrar_desktop_r52(self.request())
            self.assertEqual(response.status_code, 200)
            self.assertEqual(post.call_count, 1)
            self.assertEqual(post.call_args.kwargs['json']['expected_version'], 7)
            self.assertEqual(post.call_args.kwargs['json']['operacion_id'], self.op)
            self.assertTrue(json.loads(response.content)['cobro_desktop_r52'])

    @override_settings(STERAK_6F12F_R52_DESKTOP=True)
    def test_preflight_fallido_bloquea_post(self):
        link = SimpleNamespace(web_instance_id=uuid4())
        dev = SimpleNamespace(uid=uuid4())
        with patch('desktop6e.cobros_online_r52._conexion', return_value=('https://server.example', link, dev, {})), \
             patch('desktop6e.cobros_online_r52._estado', return_value={'status': 'ok', 'confirmado': False}), \
             patch('desktop6e.cobros_online_r52.revisar_mesa', side_effect=PreflightNoListo('Versiones distintas')), \
             patch('desktop6e.cobros_online_r52.requests.post') as post:
            response = cobrar_desktop_r52(self.request())
            self.assertEqual(response.status_code, 409)
            post.assert_not_called()


@override_settings(STERAK_DESKTOP_MODE=False)
class EstadoRemoto(TestCase):
    def test_consulta_requiere_identidad_y_no_hace_cobros(self):
        from django.test import RequestFactory
        from desktop6e.estado_cobro_servidor_r52 import estado_cobro_desktop_api_r52
        req = RequestFactory().get('/desktop/api/v1/cobros-6f12f/estado/' + str(uuid4()) + '/')
        # El decorador @never_cache exige un HttpResponse real. Un SimpleNamespace
        # tiene status_code pero carece de has_header(), y hacía fallar el test.
        with patch('desktop6e.estado_cobro_servidor_r52._authenticate', return_value=None), \
             patch('desktop6e.estado_cobro_servidor_r52._denied',
                   return_value=JsonResponse({'status': 'error', 'mensaje': 'No autorizado'}, status=403)):
            respuesta = estado_cobro_desktop_api_r52(req, uuid4())
        self.assertEqual(respuesta.status_code, 403)
        self.assertIn('Cache-Control', respuesta)  # @never_cache debe funcionar

    def test_consulta_acuse_de_base_test_sin_escrituras(self):
        from pedidos.models import OperacionCobroSalon
        from desktop6e.estado_cobro_servidor_r52 import estado_cobro_desktop_api_r52
        op = uuid4()
        ack = {'status': 'ok', 'operacion_id': str(op), 'mesa': '7',
               'tipo_pago': 'efectivo', 'total': '3500.00',
               'contabilizado_en_neon': True, 'pedido_id': 15, 'web_shared_version': 8}
        OperacionCobroSalon.objects.create(operacion_id=str(op), mesa='7', tipo_pago='efectivo',
                                           firma='test', respuesta=ack)
        req = RequestFactory().get('/desktop/api/v1/cobros-6f12f/estado/' + str(op) + '/')
        with patch('desktop6e.estado_cobro_servidor_r52._authenticate', return_value=object()), \
             patch('desktop6e.estado_cobro_servidor_r52._identidad'), \
             patch('desktop6e.estado_cobro_servidor_r52.connection') as db:
            db.vendor = 'postgresql'
            result = estado_cobro_desktop_api_r52(req, op)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(json.loads(result.content)['cobro']['pedido_id'], 15)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
