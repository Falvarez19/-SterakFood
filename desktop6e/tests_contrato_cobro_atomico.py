"""Pruebas 6F.12F R2. Django crea base de TEST, no toca SQLite del negocio."""
from decimal import Decimal
from uuid import uuid4
from django.test import SimpleTestCase, TestCase

from desktop6e.cobros_6f12f import _validar_solicitud, _lineas_mesa, _cobrar, RechazoCobro


def solicitud(installation, device, operation=None, total='3500.00', version=4):
    return {
        'schema': 1, 'installation_id': str(installation), 'device_id': str(device),
        'operacion_id': str(operation or uuid4()), 'mesa': '7', 'expected_version': version,
        'tipo_pago': 'efectivo', 'total_esperado': total,
    }


class Contrato(SimpleTestCase):
    def setUp(self):
        self.i, self.d = uuid4(), uuid4()

    def test_estructura_valida(self):
        got = _validar_solicitud(solicitud(self.i, self.d))
        self.assertEqual(got[3], '7')
        self.assertEqual(got[6], Decimal('3500.00'))

    def test_cuenta_corriente_r2_no_activada(self):
        p = solicitud(self.i, self.d)
        p['tipo_pago'] = 'cuenta_corriente'
        with self.assertRaises(RechazoCobro):
            _validar_solicitud(p)

    def test_rechaza_bool_version(self):
        p = solicitud(self.i, self.d)
        p['expected_version'] = True
        with self.assertRaises(RechazoCobro):
            _validar_solicitud(p)

    def test_no_acepta_importes_float(self):
        p = solicitud(self.i, self.d)
        p['total_esperado'] = 3500.00
        with self.assertRaises(RechazoCobro):
            _validar_solicitud(p)

    def test_rechaza_origen_qr(self):
        with self.assertRaises(RechazoCobro):
            _lineas_mesa({'items': [{'producto_id': 2, 'cantidad': 1,
                                      'precio': 12, 'origen': 'web'}]})

    def test_cuentas_invalidas(self):
        for invalid in ({'items': []}, {'items': [{'producto_id': 2, 'cantidad': -1,
                                                   'precio': 100}]}, {'items': [{'producto_id': 1,
                                                   'cantidad': True, 'precio': 100}]}):
            with self.subTest(invalid=invalid), self.assertRaises(RechazoCobro):
                _lineas_mesa(invalid)


class EscrituraAtomica(TestCase):
    """Valida lógica en DB aislada; concurrencia real requiere prueba PostgreSQL."""

    def setUp(self):
        from pedidos.models import Categoria, Producto, OperacionCobroSalon
        from desktop6e.models import WebSharedSalon
        self.i, self.d = uuid4(), uuid4()
        cat = Categoria.objects.create(nombre='Pruebas 6F12F')
        prod = Producto.objects.create(categoria=cat, nombre='Producto prueba',
                                       codigo_rapido='777', precio=Decimal('3500.00'))
        self.pid = prod.pk
        self.mesa = WebSharedSalon.objects.create(pk=1, version=4, datos={
            '7': {'_sf12e_device': str(self.d), 'mozo_nombre': 'Mozo prueba',
                  'items': [{'producto_id': self.pid, 'codigo': '777',
                             'nombre': 'Producto prueba', 'cantidad': 1,
                             'precio': 3500.0}], 'total': 3500.0}})

    def test_un_cobro_un_pedido_reintento_y_cierre(self):
        from pedidos.models import Pedido, DetallePedido, OperacionCobroSalon
        from desktop6e.models import WebSharedSalon
        p = solicitud(self.i, self.d)
        a = _cobrar(p, self.i, self.d)
        b = _cobrar(p, self.i, self.d)
        self.assertEqual(a['pedido_id'], b['pedido_id'])
        self.assertTrue(b['reintento'])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(DetallePedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        estado = WebSharedSalon.objects.get(pk=1)
        self.assertNotIn('7', estado.datos)
        self.assertEqual(estado.version, 5)

    def test_mismo_uuid_con_otro_importe_rechaza(self):
        from pedidos.models import Pedido
        p = solicitud(self.i, self.d)
        _cobrar(p, self.i, self.d)
        p['total_esperado'] = '3501.00'
        with self.assertRaises(RechazoCobro):
            _cobrar(p, self.i, self.d)
        self.assertEqual(Pedido.objects.count(), 1)

    def test_segundo_cobro_misma_mesa_se_rechaza(self):
        from pedidos.models import Pedido
        _cobrar(solicitud(self.i, self.d), self.i, self.d)
        with self.assertRaises(RechazoCobro):
            _cobrar(solicitud(self.i, self.d), self.i, self.d)
        self.assertEqual(Pedido.objects.count(), 1)

    def test_total_incorrecto_no_cierra_mesa(self):
        from pedidos.models import Pedido, OperacionCobroSalon
        from desktop6e.models import WebSharedSalon
        with self.assertRaises(RechazoCobro):
            _cobrar(solicitud(self.i, self.d, total='3499.00'), self.i, self.d)
        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(OperacionCobroSalon.objects.count(), 0)
        self.assertIn('7', WebSharedSalon.objects.get(pk=1).datos)

    def test_otro_equipo_no_puede_cobrar(self):
        from pedidos.models import Pedido
        otro = uuid4()
        with self.assertRaises(RechazoCobro):
            _cobrar(solicitud(self.i, otro), self.i, otro)
        self.assertEqual(Pedido.objects.count(), 0)
