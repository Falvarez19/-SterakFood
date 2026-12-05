"""R5.3C: el codigo rapido vacio de Neon admite SOLO fallback numerico
con nombre verificado. Pruebas aisladas: nunca se conectan a Neon real."""
from decimal import Decimal
from uuid import uuid4

from django.test import TestCase

from desktop6e.cobros_6f12f import _cobrar, RechazoCobro
from desktop6e.models import WebSharedSalon
from pedidos.models import Categoria, DetallePedido, OperacionCobroSalon, Pedido, Producto


class FallbackCodigoNeonR53C(TestCase):
    def setUp(self):
        self.instalacion = uuid4()
        self.equipo = uuid4()
        categoria = Categoria.objects.create(nombre='Pruebas codigo fallback R53C')
        # Simula mapa local 11 -> Neon 194. No depende del PK local.
        self.producto = Producto.objects.create(
            pk=194, categoria=categoria, nombre='BIFE DE CHORIZO GUARNICION',
            codigo_rapido=None, precio=Decimal('30000.00'))
        self.mesa = WebSharedSalon.objects.create(pk=1, version=48, datos={
            '99': {'_sf12e_device': str(self.equipo), 'mozo_nombre': 'dar',
                   'items': [{'producto_id': 194, 'codigo': '11',
                              'nombre': 'BIFE DE CHORIZO GUARNICION',
                              'cantidad': 1, 'precio': 30000.0}], 'total': 30000.0}
        })

    def pago(self, operacion=None):
        return {
            'schema': 1, 'installation_id': str(self.instalacion),
            'device_id': str(self.equipo), 'operacion_id': str(operacion or uuid4()),
            'mesa': '99', 'expected_version': 48, 'tipo_pago': 'efectivo',
            'total_esperado': '30000.00',
        }

    def test_codigo_numerico_fallback_aceptado_y_una_sola_venta(self):
        op = self.pago()
        a = _cobrar(op, self.instalacion, self.equipo)
        b = _cobrar(op, self.instalacion, self.equipo)
        self.assertEqual(a['pedido_id'], b['pedido_id'])
        self.assertTrue(b['reintento'])
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(DetallePedido.objects.count(), 1)
        self.assertEqual(OperacionCobroSalon.objects.count(), 1)
        self.assertEqual(Pedido.objects.get().total, Decimal('30000.00'))
        self.assertEqual(WebSharedSalon.objects.get(pk=1).datos, {})

    def test_codigo_de_texto_no_autorizado_si_neon_no_tiene_codigo(self):
        datos = self.mesa.datos
        datos['99']['items'][0]['codigo'] = 'CODIGO-ERRONEO'
        self.mesa.datos = datos
        self.mesa.save(update_fields=['datos'])
        self._confirmar_rechazo_sin_ventas()

    def test_nombre_distinto_no_acepta_fallback(self):
        datos = self.mesa.datos
        datos['99']['items'][0]['nombre'] = 'OTRO PRODUCTO'
        self.mesa.datos = datos
        self.mesa.save(update_fields=['datos'])
        self._confirmar_rechazo_sin_ventas()

    def test_si_neon_tiene_codigo_exige_coincidencia(self):
        self.producto.codigo_rapido = 'ABC123'
        self.producto.save(update_fields=['codigo_rapido'])
        self._confirmar_rechazo_sin_ventas()

    def test_producto_remoto_inexistente_bloquea_venta(self):
        datos = self.mesa.datos
        datos['99']['items'][0]['producto_id'] = 99999
        self.mesa.datos = datos
        self.mesa.save(update_fields=['datos'])
        self._confirmar_rechazo_sin_ventas()

    def _confirmar_rechazo_sin_ventas(self):
        with self.assertRaisesRegex(RechazoCobro, 'Catálogo desactualizado'):
            _cobrar(self.pago(), self.instalacion, self.equipo)
        self.assertEqual(Pedido.objects.count(), 0)
        self.assertEqual(DetallePedido.objects.count(), 0)
        self.assertEqual(OperacionCobroSalon.objects.count(), 0)
        self.assertIn('99', WebSharedSalon.objects.get(pk=1).datos)
