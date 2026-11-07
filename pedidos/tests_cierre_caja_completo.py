"""Regresiones de cierre de caja - ejecutar solamente en base de pruebas.

No se eliminan pedidos originales, comprobantes fiscales ni movimientos de clientes.
"""
import json
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from pedidos.models import Pedido, CuentaCorriente, MovimientoCuentaCorriente, CorteHistorialVentas


class CierreCajaCompletoTests(TestCase):
    def setUp(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.url = reverse('pedidos:reiniciar_historial_ventas')

    def cerrar(self, texto='CERRAR'):
        return self.client.post(self.url, data=json.dumps({'confirmacion':texto}),
                                content_type='application/json')

    def test_no_permite_get_ni_confirmacion_equivocada(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.cerrar('REINICIAR').status_code, 400)

    def test_cierre_limpia_todas_las_formas_de_cobro_sin_borrar_registros(self):
        medios = ['efectivo','debito','mercadopago','cuenta_corriente']
        pedidos = [Pedido.objects.create(estado='listo', tipo_entrega='mesa',
                    tipo_pago=medio, total=Decimal('1500.00')) for medio in medios]
        antes = self.client.get(reverse('pedidos:api_resumen_ventas')).json()
        self.assertEqual(antes['gran_total'], 6000.0)
        r = self.cerrar()
        self.assertEqual(r.status_code,200, r.content)
        self.assertEqual(r.json()['cantidad_archivada'], 4)
        self.assertEqual(r.json()['total_archivado'], '6000.00')
        self.assertEqual(Pedido.objects.count(), 4)
        for p in pedidos:
            p.refresh_from_db()
            self.assertTrue(p.archivado_ventas)
            self.assertIsNotNone(p.corte_ventas_id)
        despues = self.client.get(reverse('pedidos:api_resumen_ventas')).json()
        self.assertEqual(despues['gran_total'], 0.0)
        self.assertEqual(CorteHistorialVentas.objects.count(), 1)
        repetido = self.cerrar()
        self.assertTrue(repetido.json()['sin_cambios'])
        self.assertEqual(CorteHistorialVentas.objects.count(), 1)

    def test_cuentas_y_movimientos_se_conservan(self):
        cuenta = CuentaCorriente.objects.create(nombre='CLIENTE DE PRUEBA')
        movimiento = MovimientoCuentaCorriente.objects.create(
            cuenta=cuenta, tipo='consumo', monto=Decimal('-3400.00'))
        Pedido.objects.create(estado='entregado', tipo_pago='efectivo', total=Decimal('900'))
        self.assertEqual(self.cerrar().status_code,200)
        self.assertTrue(CuentaCorriente.objects.filter(pk=cuenta.pk).exists())
        self.assertEqual(MovimientoCuentaCorriente.objects.get(pk=movimiento.pk).monto,
                         Decimal('-3400.00'))

    def test_cancelados_se_archivan_sin_importar_monto_y_pendientes_se_conservan(self):
        cancelado = Pedido.objects.create(estado='cancelado', total=Decimal('50'), tipo_pago='efectivo')
        pendiente = Pedido.objects.create(estado='pendiente', total=Decimal('500'), tipo_pago='efectivo')
        control = Pedido.objects.create(estado='preparacion', total=Decimal('0'),
                                       tipo_pago='ticket_salon_temporal')
        no_cobrado = Pedido.objects.create(estado='preparacion', total=Decimal('300'),
                                          tipo_entrega='para_llevar', tipo_pago='pendiente_para_llevar')
        r = self.cerrar()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['cantidad_archivada'], 1)
        cancelado.refresh_from_db(); pendiente.refresh_from_db()
        control.refresh_from_db(); no_cobrado.refresh_from_db()
        self.assertTrue(cancelado.archivado_ventas)
        self.assertFalse(pendiente.archivado_ventas)
        self.assertFalse(control.archivado_ventas)
        self.assertFalse(no_cobrado.archivado_ventas)

    def test_para_llevar_cobrado_en_preparacion_no_se_pierde_de_cocina(self):
        pedido = Pedido.objects.create(estado='preparacion', total=Decimal('1400'),
                        tipo_entrega='para_llevar', tipo_pago='debito')
        self.assertEqual(self.client.get(reverse('pedidos:api_resumen_ventas')).json()['gran_total'],1400.0)
        self.assertEqual(self.cerrar().status_code,200)
        pedido.refresh_from_db()
        self.assertTrue(pedido.archivado_ventas)
        # Sigue disponible como pedido operativo en el panel hasta que este listo.
        from pedidos.views import pedidos_del_panel
        self.assertTrue(pedidos_del_panel().filter(pk=pedido.pk).exists())

    def test_para_llevar_entregado_sale_del_historial_operativo(self):
        import uuid
        from pedidos.models import PedidoParaLlevar
        p = Pedido.objects.create(estado='entregado', tipo_entrega='para_llevar',
                                  tipo_pago='mercadopago', total=Decimal('2400'))
        PedidoParaLlevar.objects.create(pedido=p, solicitud_id=uuid.uuid4())
        self.assertEqual(self.cerrar().status_code, 200)
        r = self.client.get(reverse('pedidos:pedidos_para_llevar'))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(any(x['id']==p.id for x in r.json()['pedidos']))
