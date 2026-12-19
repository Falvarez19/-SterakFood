from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6c.security import token_hash
from desktop6e.models import Desktop6f12ManagedDevice, SolicitudCobroSalon, WebSharedSalon
from .anulaciones_remotas import huella_cuenta
from .cobros_remotos import procesar_en_desktop, validar_snapshot, validar_cierre
from .models import AnulacionSalon, Categoria, Configuracion, CuentaCorriente, FacturaFiscal, OperacionCobroSalon, Pedido, Producto, RespaldoMesasLocal


@override_settings(STERAK_DESKTOP_MODE=False, STERAK_6F12E_PILOTO=True,
                   STERAK_COBRO_CRUZADO_WEB=True, STERAK_6F12F_COBROS_SERVIDOR=True,
                   STERAK_6F12F_COBROS_DIRECTOS=True)
class CobroRemotoTests(TestCase):
    def setUp(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        Configuracion.objects.create(pk=1, salon_habilitado=True)
        self.ins = WebInstallation.objects.create(pk=1).instance_id
        self.equipo = uuid4()
        self.raw = 'prueba-' + 'x' * 40
        token = DesktopAccessToken.objects.create(label='Caja Salón', token_hash=token_hash(self.raw))
        DesktopRegisteredDevice.objects.create(device_uid=self.equipo, installation_id=self.ins,
                                               token=token, label=token.label)
        Desktop6f12ManagedDevice.objects.create(device_id=self.equipo, installation_id=self.ins,
                      token_label=token.label, activated=True, last_seen_at=timezone.now())
        producto = Producto.objects.create(categoria=Categoria.objects.create(nombre='Salón'),
                                           nombre='Café', precio=3500, codigo_rapido='3')
        self.items = [{'producto_id': producto.pk, 'nombre': producto.nombre, 'cantidad': 2,
                       'precio': 3500, 'codigo': '3'}]
        self.cuenta_id = str(uuid4())
        self.cuenta = {'pos_id': self.cuenta_id, '_sf12e_device': str(self.equipo),
                       'items': self.items, 'mozo_nombre': 'Andrea'}
        self.shared = WebSharedSalon.objects.create(pk=1, version=4, datos={'50': self.cuenta})
        self.op = uuid4().hex
        self.payload = {'mesa': '50', 'tipo_pago': 'efectivo', 'mozo': 'Andrea',
                        'items': self.items, 'operacion_id': self.op,
                        'cuenta_pos_id': self.cuenta_id, 'web_shared_version': 4, 'parcial': False}

    def pagar(self):
        with patch('pedidos.views._sf12d_activo', return_value=True):
            return self.client.post(reverse('pedidos:cobrar_mesa_salon'), self.payload, content_type='application/json')

    def mensaje(self, accion, **kwargs):
        with patch('pedidos.cobros_remotos.activo', return_value=True), patch('pedidos.views._sf12d_activo', return_value=True):
            return self.client.post(reverse('pedidos:solicitud_cobro_remoto', args=[self.op]),
                {'accion': accion, **kwargs}, content_type='application/json',
                HTTP_AUTHORIZATION='Bearer ' + self.raw, HTTP_X_STERAK_DEVICE=str(self.equipo),
                HTTP_X_STERAK_INSTALLATION=str(self.ins))

    def test_web_cobra_desde_caja_local_solo_tras_confirmacion(self):
        respuesta = self.pagar()
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['status'], 'pendiente')
        self.assertEqual(self.pagar().json()['operacion_id'], self.op)
        self.assertFalse(Pedido.objects.exists())
        with self.assertRaisesMessage(ValueError, 'confirmando un cobro'):
            validar_snapshot(self.shared.datos, {})
        with self.assertRaisesMessage(ValueError, 'cobro en confirmación'):
            validar_cierre(self.cuenta_id)
        self.assertEqual(self.mensaje('tomar').json()['status'], 'procesando')
        self.assertFalse(Pedido.objects.exists())
        hash_cuenta = huella_cuenta('50', self.cuenta)
        confirmada = self.mensaje('confirmar', cuenta_hash=hash_cuenta)
        self.assertEqual(confirmada.status_code, 200, confirmada.content)
        self.assertEqual(confirmada.json()['status'], 'ok', confirmada.content)
        self.assertTrue(confirmada.json()['cobro_remoto'])
        self.assertEqual(self.mensaje('confirmar', cuenta_hash=hash_cuenta).json(), confirmada.json())
        self.assertEqual(self.pagar().json(), confirmada.json())
        estado = self.client.get(reverse('pedidos:estado_cobro_salon'), {'operacion_id': self.op}).json()
        self.assertTrue(estado['confirmado'])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(Pedido.objects.get().total, Decimal('7000'))
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertFalse(FacturaFiscal.objects.exists())
        self.assertFalse(AnulacionSalon.objects.exists())
        self.shared.refresh_from_db()
        self.assertFalse(self.shared.datos.get('50', {}).get('items'))

    def test_cuenta_corriente_cruzada_se_registra_una_vez(self):
        cliente = CuentaCorriente.objects.create(nombre='Cliente de prueba')
        self.payload.update(tipo_pago='cuenta_corriente', cuenta_corriente_id=cliente.pk)
        self.assertEqual(self.pagar().json()['status'], 'pendiente')
        self.assertEqual(self.mensaje('tomar').json()['status'], 'procesando')
        digest = huella_cuenta('50', self.cuenta)
        confirmada = self.mensaje('confirmar', cuenta_hash=digest)
        self.assertEqual(confirmada.json()['status'], 'ok', confirmada.content)
        self.assertEqual(self.mensaje('confirmar', cuenta_hash=digest).json(), confirmada.json())
        self.assertEqual(cliente.movimientos.count(), 1)
        self.assertEqual(cliente.saldo_actual, Decimal('-7000'))
        self.assertEqual(Pedido.objects.filter(tipo_pago='cuenta_corriente').count(), 1)
        self.assertFalse(FacturaFiscal.objects.exists())

    def test_desconectada_y_rechazo_sin_cobro(self):
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now()-timedelta(minutes=5))
        self.assertEqual(self.pagar().status_code, 409)
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now())
        self.assertEqual(self.pagar().json()['status'], 'pendiente')
        self.assertEqual(self.mensaje('tomar').json()['status'], 'procesando')
        self.assertEqual(self.mensaje('rechazar', motivo='Cuenta modificada localmente').json()['status'], 'rechazada')
        self.assertFalse(Pedido.objects.exists())
        self.assertFalse(OperacionCobroSalon.objects.exists())
        self.shared.refresh_from_db()
        self.assertEqual(self.shared.datos['50']['pos_id'], self.cuenta_id)

    @override_settings(STERAK_DESKTOP_MODE=True, SM_LOCAL_MODE=True)
    def test_reserva_local_y_confirmacion_reintentable(self):
        registro = RespaldoMesasLocal.objects.create(pk=1, version=4, datos={'50': self.cuenta})
        digest = huella_cuenta('50', self.cuenta)
        pendiente = {'id': self.op, 'mesa': '50', 'cuenta_id': self.cuenta_id, 'cuenta_hash': digest}
        mapa = {self.items[0]['producto_id']: self.items[0]['producto_id']}
        def respuesta(data):
            mock = MagicMock()
            mock.__enter__.return_value.status_code = 200
            mock.__enter__.return_value.json.return_value = data
            return mock
        with patch('pedidos.cobros_remotos.requests.post', side_effect=[
                respuesta({'status': 'procesando'}), ValueError('respuesta perdida')]):
            with self.assertRaisesMessage(ValueError, 'respuesta perdida'):
                procesar_en_desktop('https://example.test', self.raw, {}, [pendiente], mapa, str(self.equipo), str(self.ins))
        reserva = SolicitudCobroSalon.objects.get(pk=self.op)
        self.assertEqual(reserva.estado, 'procesando')
        registro.refresh_from_db()
        self.assertTrue(registro.datos['50']['items'])
        with self.assertRaisesMessage(ValueError, 'cobro en confirmación'):
            validar_cierre(self.cuenta_id)
        with patch('pedidos.cobros_remotos.requests.post', return_value=respuesta({
                'status': 'ok', 'contabilizado_en_neon': True, 'cuenta_hash': digest})):
            self.assertTrue(procesar_en_desktop('https://example.test', self.raw, {}, [], mapa, str(self.equipo), str(self.ins)))
        registro.refresh_from_db()
        reserva.refresh_from_db()
        self.assertEqual(registro.datos, {})
        self.assertEqual(reserva.estado, 'confirmada')
        self.assertFalse(Pedido.objects.exists())
        with self.assertRaisesMessage(ValueError, 'ya fue cobrada'):
            validar_snapshot({}, {'50': self.cuenta})
