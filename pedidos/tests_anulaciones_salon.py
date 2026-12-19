from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import OperacionCobroSalon, AnulacionSalon, BorradorFiscal, Categoria, Configuracion, FacturaFiscal, Pedido, Producto, RespaldoMesasLocal
from desktop6e.models import Desktop6eOutbox


@override_settings(STERAK_6F12E_PILOTO=False, STERAK_WEB_MESAS_COMPARTIDAS=False,
                   SM_LOCAL_MODE=False, STERAK_DESKTOP_MODE=False)
class AnulacionesSalonTests(TestCase):
    def setUp(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        Configuracion.objects.create(salon_habilitado=True)
        p = Producto.objects.create(nombre='Menu de prueba', precio=15000,
                                     categoria=Categoria.objects.create(nombre='Salon'))
        self.item = {'nombre': p.nombre, 'producto_id': p.pk, 'cantidad': 1, 'precio': 15000}

    def comprar(self, cuenta_id, mesa='2', parcial=False, item=None):
        return self.client.post(reverse('pedidos:cobrar_mesa_salon'), {
            'mesa': mesa, 'operacion_id': str(uuid4()), 'tipo_pago': 'efectivo',
            'cuenta_pos_id': cuenta_id, 'parcial': parcial, 'items': [item or self.item],
        }, content_type='application/json')

    def anular(self, cuenta_id, mesa='2', version=0, confirmar=True):
        return self.client.post(reverse('pedidos:anular_cuenta_salon'), {
            'mesa': mesa, 'cuenta_id': cuenta_id, 'confirmar': confirmar,
            'version': version, 'items': [self.item],
        }, content_type='application/json')

    def resumen(self):
        return self.client.get(reverse('pedidos:salon_resumen_ventas_api')).json()

    def test_imprime_anula_sin_ingresos_y_cobra_otra_mesa(self):
        cuenta_id = str(uuid4())
        for _ in range(2):
            ticket = self.client.post(reverse('pedidos:imprimir_ticket_salon'), {
                'tipo': 'cuenta_mesa', 'mesa': '2', 'items': [self.item],
            }, content_type='application/json')
            self.assertEqual(ticket.status_code, 200)
            Pedido.objects.filter(pk=ticket.json()['ticket_id']).update(impreso_caja=True)
        tickets = Pedido.objects.filter(tipo_pago='ticket_salon_temporal', impreso_caja=True)
        self.assertEqual(tickets.count(), 2)
        self.assertEqual(self.resumen()['anuladas']['cantidad'], 0)
        self.assertEqual(self.resumen()['total_registrado'], 0)
        self.assertEqual(self.anular(cuenta_id, confirmar=False).status_code, 409)
        primera = self.anular(cuenta_id)
        self.assertEqual(primera.status_code, 200, primera.content)
        self.assertEqual(self.anular(cuenta_id).json(), primera.json())
        self.assertEqual(AnulacionSalon.objects.count(), 1)
        self.assertEqual(tickets.count(), 2)
        self.assertEqual(self.resumen()['total_registrado'], 0)
        self.assertEqual(self.resumen()['cantidad_facturas_fiscales'], 0)
        self.assertEqual(self.comprar(cuenta_id).status_code, 400)
        self.assertEqual(self.comprar(str(uuid4()), '3', item={**self.item, 'cantidad': 2}).status_code, 200)
        resumen = self.resumen()
        self.assertEqual(resumen['total_registrado'], 30000)
        self.assertEqual(resumen['medios_pago'], {'efectivo': 30000})
        self.assertEqual(resumen['cantidad_cobradas'], 1)
        self.assertEqual(float(resumen['anuladas']['importe']), 15000)
        consulta = self.client.get(reverse('pedidos:anulaciones_salon')).json()['anuladas']
        self.assertEqual(consulta, [primera.json()['anulacion']])
        self.assertFalse(FacturaFiscal.objects.exists())
        self.assertEqual(self.client.post(reverse('pedidos:reiniciar_historial_ventas'), {
            'confirmacion':'REINICIAR', 'operacion_id': str(uuid4()),
        }, content_type='application/json').status_code, 200)
        self.assertEqual(self.resumen()['anuladas']['cantidad'], 1)
        self.assertTrue(AnulacionSalon.objects.filter(pk=cuenta_id).exists())

    def test_panel_muestra_anuladas_de_hoy_debajo_de_las_ventas(self):
        anterior = self.anular(str(uuid4()), mesa='1')
        self.assertEqual(anterior.status_code, 200)
        AnulacionSalon.objects.filter(pk=anterior.json()['anulacion']['cuenta_id']).update(
            fecha=timezone.now() - timedelta(days=1)
        )
        self.assertEqual(self.anular(str(uuid4())).status_code, 200)
        self.assertEqual(self.comprar(str(uuid4()), '3', item={**self.item, 'cantidad': 2}).status_code, 200)

        panel = self.client.get(reverse('pedidos:panel_control'))
        self.assertContains(panel, 'Anulado Salón · 1 cuenta')
        self.assertEqual(panel.context['ventas_hoy_total'], Decimal('30000'))
        self.assertEqual(panel.context['anulado_salon_hoy']['cantidad'], 1)
        self.assertEqual(Decimal(panel.context['anulado_salon_hoy']['importe']), Decimal('15000'))
        self.assertEqual(panel.context['anulado_salon_hoy'], self.resumen()['anuladas'])

    def test_referencias_sin_registro_no_impiden_anular(self):
        cuenta = str(uuid4())
        respuesta = self.client.post(reverse('pedidos:anular_cuenta_salon'), {
            'mesa': '2', 'cuenta_id': cuenta, 'confirmar': True, 'version': 0,
            'items': [self.item], 'cobro_pendiente_id': uuid4().hex,
            'borrador_pendiente_id': str(uuid4()),
        }, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(AnulacionSalon.objects.filter(pk=cuenta).count(), 1)
        self.assertFalse(OperacionCobroSalon.objects.exists())
        self.assertFalse(FacturaFiscal.objects.exists())

    def test_referencia_legacy_a_cobro_real_conserva_la_cuenta(self):
        op = uuid4().hex
        OperacionCobroSalon.objects.create(operacion_id=op, mesa='2', tipo_pago='efectivo',
            firma='prueba', respuesta={'status': 'ok', 'total': 15000})
        respuesta = self.client.post(reverse('pedidos:anular_cuenta_salon'), {
            'mesa': '2', 'cuenta_id': str(uuid4()), 'confirmar': True, 'version': 0,
            'items': [self.item], 'cobro_pendiente_id': op,
        }, content_type='application/json')
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn('cobro anterior registrado', respuesta.json()['mensaje'])
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertTrue(OperacionCobroSalon.objects.filter(pk=op).exists())

    def test_borrador_real_y_factura_incierta_tienen_mensajes_especificos(self):
        op = uuid4()
        borrador = BorradorFiscal.objects.create(operacion_id=op, mesa='2', total_estimado=15000)
        datos = {'mesa': '2', 'cuenta_id': str(uuid4()), 'confirmar': True,
                 'version': 0, 'items': [self.item], 'borrador_pendiente_id': str(op)}
        url = reverse('pedidos:anular_cuenta_salon')
        respuesta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn('borrador fiscal guardado', respuesta.json()['mensaje'])
        FacturaFiscal.objects.create(borrador=borrador, estado='incierto', entorno='homologacion',
            cuit_emisor='20123456786', punto_venta=1, total=15000)
        respuesta = self.client.post(url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn('solicitud fiscal anterior', respuesta.json()['mensaje'])
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertEqual(FacturaFiscal.objects.count(), 1)

    def test_cuenta_con_cobro_no_se_anula(self):
        for parcial in (True, False):
            cuenta_id = str(uuid4())
            self.assertEqual(self.comprar(cuenta_id, parcial=parcial).status_code, 200)
            respuesta = self.anular(cuenta_id)
            self.assertEqual(respuesta.status_code, 409)
            self.assertIn('cobro total o parcial', respuesta.json()['mensaje'])
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertEqual(self.resumen()['total_registrado'], 30000)

    def test_solicitud_fiscal_pendiente_sin_cae_bloquea_anulacion(self):
        borrador = BorradorFiscal.objects.create(operacion_id=uuid4(), mesa='2', total_estimado=15000)
        factura = FacturaFiscal.objects.create(
            borrador=borrador, estado='pendiente', entorno='homologacion',
            cuit_emisor='00000000000', punto_venta=1, total=15000,
        )
        respuesta = self.anular(str(uuid4()))
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn('solicitud fiscal', respuesta.json()['mensaje'])
        self.assertFalse(AnulacionSalon.objects.exists())
        factura.refresh_from_db()
        self.assertEqual((factura.estado, factura.cae), ('pendiente', ''))

    @override_settings(SM_LOCAL_MODE=True, STERAK_DESKTOP_MODE=True)
    def test_desktop_persiste_la_anulacion_el_cierre_y_el_evento_en_sqlite(self):
        uid = str(uuid4())
        respaldo = RespaldoMesasLocal.objects.create(pk=1, version=4,
               datos={'2': {'pos_id': uid, 'items': [self.item]}})
        self.assertEqual(self.anular(uid, version=3).status_code, 409)
        self.assertEqual(self.anular(uid, version=4).status_code, 200)
        respaldo.refresh_from_db()
        self.assertEqual((respaldo.datos, respaldo.version), ({}, 5))
        self.assertEqual(self.anular(uid, version=4).status_code, 200)
        self.assertEqual(Desktop6eOutbox.objects.filter(tipo='anulacion.salon', origen=f'cuenta:{uid}').count(), 1)
