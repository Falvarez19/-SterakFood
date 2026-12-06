"""R3 - pruebas aisladas. No se envían pagos ni POST a Render."""
from unittest.mock import patch
from uuid import uuid4
from django.test import SimpleTestCase, TestCase, override_settings
from desktop6e.preflight_cobro_6f12f import (
    PreflightNoListo, _mesa, _snapshot_mesa, revisar_mesa)


class ContratoPreflight(SimpleTestCase):
    def test_mesa_valida(self):
        self.assertEqual(_mesa(7), '7')
        self.assertEqual(_mesa('200'), '200')

    def test_mesas_invalidas(self):
        for mesa in ('', '0', '201', '07', 'a', '-1', '1.0', ' 7 ', True):
            with self.subTest(mesa=mesa), self.assertRaises(PreflightNoListo):
                _mesa(mesa)

    def test_proyeccion_equivalente_sin_id_dispositivo(self):
        local = {'items': [{'producto_id': 2, 'codigo': '777', 'nombre': 'Café',
                            'precio': 3500.0, 'cantidad': 1}], 'mozo_nombre': 'Ana'}
        remote = {'items': [{'producto_id': 8, 'codigo': '777', 'nombre': 'Café',
                             'precio': 3500.0, 'cantidad': 1}], 'mozo_nombre': 'Ana',
                  '_sf12e_device': str(uuid4())}
        self.assertEqual(_snapshot_mesa('7', local, {2: 8}),
                         _snapshot_mesa('7', remote))

    def test_rechaza_productos_no_mapeados(self):
        with self.assertRaises(PreflightNoListo):
            _snapshot_mesa('7', {'items': [{'producto_id': 22, 'nombre': 'X',
                                            'precio': 10, 'cantidad': 1}]}, {2: 8})


@override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True)
class ComprobacionSinEscrituras(TestCase):
    def setUp(self):
        from desktop6c.models import DesktopLink, RemoteObjectMap
        from desktop6e.models import Desktop6eDevice, Desktop6f12SyncCheckpoint
        from pedidos.models import RespaldoMesasLocal
        self.install = uuid4()
        self.device = Desktop6eDevice.objects.create(pk=1)
        self.device_id = str(self.device.uid)
        DesktopLink.objects.create(
            server_url='https://sterakfood-igel.onrender.com',
            web_instance_id=self.install, token_ciphertext='placeholder')
        RemoteObjectMap.objects.create(kind='producto', local_id=2, remote_id=8)
        self.local = {'items': [{'producto_id': 2, 'codigo': '777', 'nombre': 'Café',
                                  'precio': 3500.0, 'cantidad': 1}], 'mozo_nombre': 'Ana'}
        self.remote = {'items': [{'producto_id': 8, 'codigo': '777', 'nombre': 'Café',
                                   'precio': 3500.0, 'cantidad': 1}], 'mozo_nombre': 'Ana',
                       '_sf12e_device': self.device_id}
        self.row = RespaldoMesasLocal.objects.create(pk=1, version=2, datos={'7': self.local})
        self.point = Desktop6f12SyncCheckpoint.objects.create(
            pk=1, inicializado=True, conflict=False, local_version=2, remote_version=4)

    def _respuestas(self, *, enabled=False, version=4, mesa=None):
        status = {'status': 'ok', 'schema': 1, 'installation_id': str(self.install),
                  'device_id': self.device_id, 'postgresql': True,
                  'cobros_habilitados': enabled}
        remote = {'status': 'ok', 'installation_id': str(self.install),
                  'version': version, 'cuentas': {'7': mesa if mesa is not None else self.remote}}
        return [status, remote]

    def _run_with(self, respuestas):
        # La prueba conserva la transacción de Django al simular el proceso Desktop.
        with patch('desktop6e.preflight_cobro_6f12f.clean_server_url',
                   return_value='https://sterakfood-igel.onrender.com'), \
             patch('desktop6e.preflight_cobro_6f12f.decrypt_token', return_value='x' * 40), \
             patch('desktop6e.preflight_cobro_6f12f.close_old_connections'), \
             patch('desktop6e.preflight_cobro_6f12f._consultar_json', side_effect=respuestas) as call:
            resultado = revisar_mesa('7')
            self.assertEqual(call.call_count, len(respuestas))
            return resultado

    def test_apto_sin_crear_venta_ni_actualizar_sqlite(self):
        from pedidos.models import Pedido, OperacionCobroSalon, RespaldoMesasLocal
        result = self._run_with(self._respuestas())
        self.assertEqual(result['total'], '3500.00')
        self.assertFalse(result['cobros_habilitados'])
        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(OperacionCobroSalon.objects.count(), 0)
        self.assertEqual(RespaldoMesasLocal.objects.get(pk=1).version, 2)

    def test_servidor_habilitado_se_bloquea(self):
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas(enabled=True))

    def test_cambio_version_neon_se_bloquea(self):
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas(version=5))

    def test_mesa_ajena_se_bloquea(self):
        remoto = dict(self.remote, _sf12e_device=str(uuid4()))
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas(mesa=remoto))

    def test_diferencia_productos_se_bloquea(self):
        remoto = dict(self.remote, items=[dict(self.remote['items'][0], cantidad=2)])
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas(mesa=remoto))

    def test_venta_local_pendiente_se_bloquea(self):
        self.row.version = 3
        self.row.save(update_fields=['version'])
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas())

    def test_conflicto_de_sync_bloquea(self):
        self.point.conflict = True
        self.point.save(update_fields=['conflict'])
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas())

    @override_settings(STERAK_6F12E_PILOTO=False)
    def test_piloto_desactivado_bloquea(self):
        with self.assertRaises(PreflightNoListo):
            self._run_with(self._respuestas())
