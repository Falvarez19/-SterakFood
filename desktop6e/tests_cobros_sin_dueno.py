"""SterakFood R7: tests aislados, sin ventas ni tráfico al servidor real."""
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, TestCase, override_settings
from desktop6e.cobros_6f12f import (
    _mesa_cobrable_por_dispositivo, _cobrar, RechazoCobro,
)
from desktop6e.tests_contrato_cobro_atomico import solicitud


class PropiedadMesa(SimpleTestCase):
    def test_solo_equipo_propietario_en_modo_anterior(self):
        equipo = str(uuid4())
        otro = str(uuid4())
        self.assertTrue(_mesa_cobrable_por_dispositivo({'_sf12e_device': equipo}, equipo))
        self.assertFalse(_mesa_cobrable_por_dispositivo({'_sf12e_device': otro}, equipo))
        self.assertFalse(_mesa_cobrable_por_dispositivo({}, equipo))

    def test_mesa_sin_titular_solo_en_modo_directo(self):
        equipo = str(uuid4())
        otro = str(uuid4())
        self.assertTrue(_mesa_cobrable_por_dispositivo({}, equipo, admitir_sin_dueno=True))
        self.assertTrue(_mesa_cobrable_por_dispositivo({'_sf12e_device': ''}, equipo, admitir_sin_dueno=True))
        self.assertFalse(_mesa_cobrable_por_dispositivo({'_sf12e_device': otro}, equipo, admitir_sin_dueno=True))
        self.assertFalse(_mesa_cobrable_por_dispositivo(None, equipo, admitir_sin_dueno=True))
        self.assertFalse(_mesa_cobrable_por_dispositivo({'_sf12e_device': 'invalido'}, equipo, admitir_sin_dueno=True))


class CobroAtomicoMesaSinDueno(TestCase):
    def setUp(self):
        from pedidos.models import Categoria, Producto
        from desktop6e.models import WebSharedSalon
        self.instalacion, self.equipo = uuid4(), uuid4()
        cat = Categoria.objects.create(nombre='Prueba R7')
        producto = Producto.objects.create(categoria=cat, nombre='Prueba R7',
                                          codigo_rapido='750', precio=Decimal('33500.00'))
        self.datos = {'8': {'mozo_nombre': 'Mozo',
                  'items': [{'producto_id': producto.pk, 'codigo': '750',
                             'nombre': 'Prueba R7', 'cantidad': 1, 'precio': 33500.0}],
                  'total': 33500.0}}
        self.shared = WebSharedSalon.objects.create(pk=1, version=91, datos=self.datos)
        self.pedido = solicitud(self.instalacion, self.equipo, total='33500.00', version=91)
        self.pedido['mesa'] = '8'

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=True)
    @patch('desktop6e.cobros_6f12f._disponible_r53', return_value=True)
    def test_cobro_unico_cierra_mesa_y_reintento_no_duplica(self, _):
        from pedidos.models import Pedido, OperacionCobroSalon
        from desktop6e.models import WebSharedSalon
        primero = _cobrar(self.pedido, self.instalacion, self.equipo)
        reintento = _cobrar(self.pedido, self.instalacion, self.equipo)
        self.assertTrue(primero['contabilizado_en_neon'])
        self.assertEqual(primero['pedido_id'], reintento['pedido_id'])
        self.assertTrue(reintento['reintento'])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertNotIn('8', WebSharedSalon.objects.get(pk=1).datos)

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=False)
    def test_modo_anterior_no_cobra_mesa_sin_dueno(self):
        from pedidos.models import Pedido
        with self.assertRaises(RechazoCobro):
            _cobrar(self.pedido, self.instalacion, self.equipo)
        self.assertEqual(Pedido.objects.count(), 0)

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=True)
    @patch('desktop6e.cobros_6f12f._disponible_r53', return_value=True)
    def test_otro_dueno_siempre_bloqueado(self, _):
        from pedidos.models import Pedido
        self.shared.datos = {'8': {**self.datos['8'], '_sf12e_device': str(uuid4())}}
        self.shared.save(update_fields=['datos'])
        with self.assertRaises(RechazoCobro):
            _cobrar(self.pedido, self.instalacion, self.equipo)
        self.assertEqual(Pedido.objects.count(), 0)

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=True)
    @patch('desktop6e.cobros_6f12f._disponible_r53', return_value=True)
    def test_version_desactualizada_no_cobra(self, _):
        from pedidos.models import Pedido
        self.pedido['expected_version'] = 90
        with self.assertRaises(RechazoCobro):
            _cobrar(self.pedido, self.instalacion, self.equipo)
        self.assertEqual(Pedido.objects.count(), 0)
