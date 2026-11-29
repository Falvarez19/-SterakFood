"""Pruebas 6F12F R4.2: los tickets no alteran ninguna operación."""
from decimal import Decimal

from django.test import SimpleTestCase, TestCase, override_settings
from pedidos.models import Categoria, Producto, Pedido, DetallePedido
from desktop6e.historial_ticket_r42 import _validar_remoto, _ticket_neon


class ValidacionRemota(SimpleTestCase):
    def test_respuesta_rechazada_si_ticket_distinto(self):
        data = {'status': 'ok', 'schema': 1, 'origen': 'neon',
                'ticket': {'id': 33, 'fecha': '29/11/2026 10:00', 'mesa': '5',
                           'total': '10.00', 'estado': 'Cobrado', 'items': []}}
        with self.assertRaises(ValueError):
            _validar_remoto(data, 34)

    def test_detalle_vacio_valido(self):
        data = {'status': 'ok', 'schema': 1, 'origen': 'neon',
                'ticket': {'id': 33, 'fecha': '29/11/2026 10:00', 'mesa': '5',
                           'total': '10.00', 'estado': 'Cobrado', 'items': []}}
        self.assertIs(_validar_remoto(data, 33), data)


@override_settings(STERAK_DESKTOP_MODE=False)
class TicketCentral(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Categoria.objects.create(nombre='Test ticket')
        product = Producto.objects.create(categoria=cat, nombre='Hamburguesa', precio=Decimal('9500.00'))
        cls.venta = Pedido.objects.create(estado='listo', tipo_entrega='mesa', numero_mesa='98',
            nombre_cliente='POS SALON', mozo='Graciela', tipo_pago='efectivo',
            total=Decimal('21000.00'))
        DetallePedido.objects.create(pedido=cls.venta, producto=product, cantidad=2,
                                    precio_unitario=Decimal('10500.00'))
        cls.otra = Pedido.objects.create(estado='listo', tipo_entrega='mesa', numero_mesa='8',
            nombre_cliente='CLIENTE WEB', tipo_pago='efectivo', total=Decimal('1.00'))

    def test_importe_original_no_precio_actual(self):
        resultado = _ticket_neon(self.venta.pk)
        self.assertEqual(resultado['ticket']['items'][0]['precio_unitario'], '10500.00')
        self.assertEqual(resultado['ticket']['items'][0]['subtotal'], '21000.00')
        self.assertEqual(resultado['ticket']['mesa'], '98')

    def test_no_muestra_otros_pedidos(self):
        self.assertIsNone(_ticket_neon(self.otra.pk))

    def test_oculta_archivados(self):
        Pedido.objects.filter(pk=self.venta.pk).update(archivado_ventas=True)
        self.assertIsNone(_ticket_neon(self.venta.pk))

    def test_no_modifica_datos(self):
        antes = Pedido.objects.count()
        _ticket_neon(self.venta.pk)
        self.assertEqual(Pedido.objects.count(), antes)
        self.assertEqual(Pedido.objects.get(pk=self.venta.pk).total, Decimal('21000.00'))
