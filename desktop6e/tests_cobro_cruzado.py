from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6e.cobros_6f12f import RechazoCobro, _cobrar
from desktop6e.models import Desktop6f12ManagedDevice, SolicitudAnulacionSalon, WebSharedSalon
from pedidos.models import BorradorFiscal, Categoria, Configuracion, FacturaFiscal, OperacionCobroSalon, Pedido, Producto


@override_settings(
    STERAK_DESKTOP_MODE=False, STERAK_6F12E_PILOTO=True, STERAK_COBRO_CRUZADO_WEB=True,
    STERAK_6F12F_COBROS_SERVIDOR=True, STERAK_6F12F_COBROS_DIRECTOS=True,
)
class CobroCruzadoTests(TestCase):
    def setUp(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        Configuracion.objects.create(pk=1, salon_habilitado=True)
        instalacion = WebInstallation.objects.create(pk=1)
        self.instalacion = instalacion.instance_id
        self.equipo = uuid4()
        token = DesktopAccessToken.objects.create(label='Salón', token_hash='a' * 64)
        self.registro = DesktopRegisteredDevice.objects.create(
            device_uid=self.equipo, installation_id=self.instalacion, token=token, label=token.label,
        )
        self.terminal = Desktop6f12ManagedDevice.objects.create(
            device_id=self.equipo, installation_id=self.instalacion, token_label=token.label,
            activated=True, cobro_central_verificado=timezone.now(),
        )
        categoria = Categoria.objects.create(nombre='Salón')
        producto = Producto.objects.create(nombre='Café', precio=3000, categoria=categoria, codigo_rapido='33')
        item = {'producto_id': producto.pk, 'codigo': '33', 'nombre': 'Café', 'precio': 3000, 'cantidad': 2}
        self.cuenta = {
            '_sf12e_device': str(self.equipo), 'pos_id': str(uuid4()),
            'items': [item], 'mozo_nombre': 'Ana',
        }
        WebSharedSalon.objects.create(pk=1, version=4, datos={'14': self.cuenta})
        self.payload = {
            'mesa': '14', 'tipo_pago': 'efectivo', 'items': [item], 'operacion_id': str(uuid4()),
            'web_shared_version': 4, 'cuenta_pos_id': self.cuenta['pos_id'], 'parcial': False,
        }

    def cobrar(self, **cambios):
        with patch('pedidos.views._sf12d_activo', return_value=True):
            return self.client.post(reverse('pedidos:cobrar_mesa_salon'), {
                **self.payload, **cambios,
            }, content_type='application/json')

    def test_cobro_web_una_vez_y_desktop_no_puede_volver_a_cobrar(self):
        primera = self.cobrar()
        self.assertEqual(primera.status_code, 200, primera.content)
        datos = primera.json()
        self.assertEqual(datos['total'], 6000)
        self.assertEqual(datos['device_id'], str(self.equipo))
        self.assertEqual(len(datos['cuenta_hash']), 64)
        self.assertEqual(datos['web_shared_version'], 5)
        self.assertTrue(self.cobrar().json()['reintento'])
        self.assertEqual(self.cobrar(operacion_id=str(uuid4())).status_code, 409)
        solicitud_desktop = (
            self.instalacion, self.equipo, uuid4(), '14', 4, 'efectivo', Decimal('6000'), 'firma-de-prueba',
        )
        with patch('desktop6e.cobros_6f12f._validar_solicitud', return_value=solicitud_desktop):
            with self.assertRaises(RechazoCobro):
                _cobrar({}, self.instalacion, self.equipo)
        control = WebSharedSalon.objects.get(pk=1)
        self.assertEqual(control.datos['14']['items'], [])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertFalse(FacturaFiscal.objects.exists())

    def test_bloquea_pago_parcial_y_equipo_sin_cobro_central_vigente(self):
        parcial = [{**self.cuenta['items'][0], 'cantidad': 1}]
        self.assertEqual(self.cobrar(items=parcial).status_code, 409)
        self.terminal.cobro_central_verificado = timezone.now() - timedelta(minutes=2)
        self.terminal.save(update_fields=['cobro_central_verificado'])
        self.assertEqual(self.cobrar().status_code, 409)
        self.assertFalse(Pedido.objects.exists())
        self.assertEqual(WebSharedSalon.objects.get(pk=1).version, 4)

    def test_bloquea_equipo_revocado(self):
        self.registro.revoked_at = timezone.now()
        self.registro.save(update_fields=['revoked_at'])
        self.assertEqual(self.cobrar().status_code, 409)
        self.assertFalse(Pedido.objects.exists())


    def test_contingencia_cobro_y_borrador_manual_una_sola_vez(self):
        from pedidos.anulaciones_remotas import huella_cuenta, validar_cambio_cuentas
        from desktop6e.historial_ventas_6f12f import _ventas_neon
        self.terminal.last_seen_at = timezone.now()-timedelta(minutes=3)
        self.terminal.cobro_central_verificado = self.terminal.last_seen_at
        self.terminal.save(update_fields=['last_seen_at', 'cobro_central_verificado'])
        solicitud = SolicitudAnulacionSalon.objects.create(
            cuenta_id=self.cuenta['pos_id'], mesa='14', device_id=self.equipo,
            installation_id=self.instalacion, cuenta_hash=huella_cuenta('14', self.cuenta),
            caja='Salón', operador='POS', vence=timezone.now()+timedelta(hours=1))
        respuesta = self.cobrar(contingencia_confirmada=True, facturar_despues=True)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        datos = respuesta.json()
        self.assertTrue(datos['contingencia_web'])
        self.assertEqual(datos['total'], 6000)
        self.assertEqual(datos['cuenta_hash'], solicitud.cuenta_hash)
        self.assertEqual(WebSharedSalon.objects.get(pk=1).datos['14']['items'], [])
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, 'retirada')
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertEqual(BorradorFiscal.objects.count(), 1)
        self.assertFalse(FacturaFiscal.objects.exists())
        self.assertEqual(BorradorFiscal.objects.get().total_estimado, 6000)
        self.assertEqual(_ventas_neon()['ventas'][0]['borrador_id'], datos['borrador_id'])
        segunda = self.cobrar(contingencia_confirmada=True, facturar_despues=True)
        self.assertTrue(segunda.json()['reintento'])
        self.assertEqual(segunda.json()['borrador_id'], datos['borrador_id'])
        self.assertEqual(Pedido.objects.count(), 1)
        with self.assertRaisesMessage(ValueError, 'ya fue cobrada'):
            validar_cambio_cuentas({}, {'14': self.cuenta})

    def test_no_contingencia_si_cuenta_tiene_cobro_parcial(self):
        self.terminal.last_seen_at = timezone.now()-timedelta(minutes=3)
        self.terminal.cobro_central_verificado = self.terminal.last_seen_at
        self.terminal.save(update_fields=['last_seen_at', 'cobro_central_verificado'])
        registro = WebSharedSalon.objects.get(pk=1)
        registro.datos['14']['pos_cobro_parcial'] = True
        registro.save(update_fields=['datos'])
        respuesta = self.cobrar(contingencia_confirmada=True)
        self.assertNotEqual(respuesta.status_code, 200)
        self.assertFalse(Pedido.objects.exists())
        self.assertTrue(WebSharedSalon.objects.get(pk=1).datos['14']['items'])

    def test_mesa_web_se_edita_y_cobra_desde_desktop(self):
        from desktop6e.bidirectional_client_6f12e import _merge, _ocupadas
        web = {'14': {k: v for k, v in self.cuenta.items() if k != '_sf12e_device'}}
        base = _ocupadas(web)
        local = _merge({}, {}, base, str(self.equipo))
        self.assertEqual(local['14']['pos_id'], self.cuenta['pos_id'])
        item = {**local['14']['items'][0], 'cantidad': 3}
        local = _ocupadas({'14': {**local['14'], 'items': [item]}})
        central = _merge(base, local, base, str(self.equipo))
        self.assertEqual(central['14']['pos_id'], self.cuenta['pos_id'])
        self.assertEqual(central['14']['_sf12e_device'], str(self.equipo))
        estado = WebSharedSalon.objects.get(pk=1)
        estado.datos = central
        estado.version = 5
        estado.save(update_fields=['datos','version'])
        solicitud_desktop = (self.instalacion, self.equipo, uuid4(), '14', 5, 'efectivo', Decimal('9000'), 'firma-edicion-web')
        with patch('desktop6e.cobros_6f12f._validar_solicitud', return_value=solicitud_desktop):
            respuesta = _cobrar({}, self.instalacion, self.equipo)
            self.assertTrue(_cobrar({}, self.instalacion, self.equipo)['reintento'])
        self.assertEqual(Decimal(respuesta['total']), Decimal('9000'))
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(WebSharedSalon.objects.get(pk=1).datos, {})
        self.assertEqual(OperacionCobroSalon.objects.get().cuenta_pos_id.hex, UUID(self.cuenta['pos_id']).hex)

    def test_factura_manual_del_cobro_autorizada_una_sola_vez_en_homologacion_simulada(self):
        from types import SimpleNamespace
        from pedidos.models import ConfiguracionFiscal
        self.terminal.last_seen_at = timezone.now()-timedelta(minutes=3)
        self.terminal.cobro_central_verificado = self.terminal.last_seen_at
        self.terminal.save(update_fields=['last_seen_at', 'cobro_central_verificado'])
        datos = self.cobrar(contingencia_confirmada=True, facturar_despues=True).json()
        fiscal = ConfiguracionFiscal.objects.create(pk=1, cuit='20123456786', condicion_iva='ri',
                                                     punto_venta_referencia=3)
        runtime = SimpleNamespace(cuit=fiscal.cuit, entorno='homologacion', punto_venta=3)
        payload = {'borrador_id': datos['borrador_id'], 'confirmacion': 'FACTURAR_CON_ASTERISCO',
                   'condicion_receptor': 'consumidor_final', 'iva_21_confirmado': True}
        with patch('pedidos.fiscal_integral_5j._runtime_validado', return_value=(runtime, fiscal)), \
             patch('pedidos.fiscal_integral_5j.ultimo_autorizado', return_value=0), \
             patch('pedidos.fiscal_integral_5j._get_token', return_value=('test', 'test', runtime.cuit)), \
             patch('pedidos.fiscal_integral_5j._soap_post') as soap, \
             patch('pedidos.fiscal_integral_5j.interpretar', return_value=('12345678901234', '20261231')):
            url = reverse('pedidos:fiscal_emitir_manual')
            primera = self.client.post(url, payload, content_type='application/json')
            self.assertEqual(primera.status_code, 200, primera.content)
            segunda = self.client.post(url, payload, content_type='application/json')
            self.assertEqual(segunda.status_code, 200, segunda.content)
            self.assertEqual(soap.call_count, 1)
        factura = FacturaFiscal.objects.get()
        self.assertEqual(factura.origen, 'salon')
        self.assertEqual(factura.origen_pedido_id, datos['pedido_id'])
        self.assertEqual(factura.total, 6000)
        self.assertEqual(factura.estado, 'autorizada')
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertEqual(WebSharedSalon.objects.get(pk=1).datos['14']['items'], [])
