from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6e.cobros_6f12f import RechazoCobro, _cobrar
from desktop6e.models import Desktop6f12ManagedDevice, WebSharedSalon
from pedidos.models import Categoria, Configuracion, FacturaFiscal, OperacionCobroSalon, Pedido, Producto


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

