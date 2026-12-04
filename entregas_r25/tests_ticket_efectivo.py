"""Regresión de la opción informativa de efectivo, sin pagos reales ni impresoras."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import Mock
from types import SimpleNamespace
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from catalogo_r25 import data as D
from entregas_r25.models import AjustesTicketEfectivo, PreferenciasPago
from entregas_r25.pagos import descuento_ticket_activo
from ticket_80mm_r8 import preparar_lineas, ticket_desktop_80mm, ticket_web_80mm


class TicketEfectivoFormatoTests(SimpleTestCase):
    def test_dos_totales_y_redondeo(self):
        lineas = preparar_lineas('1', '', [], Decimal('15555.55'),
                                  momento=datetime(2026, 12, 3, 19),
                                  oferta_efectivo=True)
        texto = '\n'.join(line for _, line in lineas)
        self.assertIn('$15.555,55', texto)
        self.assertIn('-$1.555,56', texto)
        self.assertIn('$13.999,99', texto)
        self.assertIn('TOTAL SI PAGA EFECTIVO', texto)
        self.assertTrue(all(len(line) <= 40 for _, line in lineas))

    def test_desactivado_no_ofrece_descuento(self):
        texto = '\n'.join(line for _, line in preparar_lineas('1', '', [], 20000))
        self.assertNotIn('DESC. 10%', texto)
        self.assertIn('$20.000', texto)

    def test_ticket_web_no_descuenta_comprobante_pagado(self):
        printer = Mock()
        ticket_web_80mm(printer, {'total':'$9000.00','pago':'EFECTIVO','oferta_efectivo':False})
        texto = ''.join(c.args[0] for c in printer.text.call_args_list)
        self.assertNotIn('DESC. 10%', texto)
        self.assertIn('$9.000', texto)

    def test_ticket_web_muestra_oferta_en_control_temporal(self):
        printer = Mock()
        ticket_web_80mm(printer, {'total':'$20000.00','pago':'TICKET_SALON_TEMPORAL','oferta_efectivo':True})
        texto = ''.join(c.args[0] for c in printer.text.call_args_list)
        self.assertIn('TOTAL SI PAGA EFECTIVO', texto)
        self.assertIn('$18.000', texto)


class TicketEfectivoConfigTests(TestCase):
    def test_propietario_configura_sin_afectar_protocolo_pagos(self):
        u = get_user_model().objects.create_superuser(username='owner_ticket_test', password=None)
        self.client.force_login(u)
        url = reverse('pedidos:r25_pagos_configurar')+'?sf_modal=1'
        self.assertFalse(descuento_ticket_activo())
        response = self.client.get(url)
        self.assertContains(response, 'name="descuento_ticket_efectivo"')
        self.assertEqual(response['X-Frame-Options'], 'SAMEORIGIN')
        response = self.client.post(url, {'formulario':'r25g4','mercadopago':'1','efectivo':'1',
                                          'ticket_configurado':'1','descuento_ticket_efectivo':'1'})
        self.assertRedirects(response,url,fetch_redirect_response=False)
        self.assertTrue(descuento_ticket_activo())
        self.assertEqual(set(D.read('pagos',1)), {'mercadopago','efectivo','mostrar_modo'})
        self.assertEqual(D.read('ticket_efectivo',1), {'activo':True})
        # Una edición por cliente anterior no puede apagar la opción nueva.
        self.client.post(url, {'formulario':'r25g4','mercadopago':'1','efectivo':'1'})
        self.assertTrue(descuento_ticket_activo())
        self.client.post(url, {'formulario':'r25g4','mercadopago':'1','efectivo':'1','ticket_configurado':'1'})
        self.assertFalse(descuento_ticket_activo())

    def test_sync_tipo_independiente_y_booleano_estricto(self):
        antes = D.read('pagos',1)
        D.apply('ticket_efectivo',1,{'activo':True},local=True)
        self.assertTrue(descuento_ticket_activo())
        self.assertEqual(D.read('pagos',1),antes)
        with self.assertRaises(ValueError):
            D.validate('ticket_efectivo',{'activo':'1'})

    def test_pin_no_autoriza(self):
        s = self.client.session
        s['dashboard_auth'] = True
        s.save()
        r = self.client.post(reverse('pedidos:r25_pagos_configurar'),
                             {'formulario':'r25g4','ticket_configurado':'1','descuento_ticket_efectivo':'1'})
        self.assertEqual(r.status_code,403)
        self.assertFalse(descuento_ticket_activo())

    def test_desktop_solo_en_control_temporal(self):
        AjustesTicketEfectivo.objects.filter(pk=1).update(activo=True)
        items = Mock()
        items.select_related.return_value.all.return_value = []
        p = SimpleNamespace(tipo_entrega='mesa', tipo_pago='ticket_salon_temporal',
                            numero_mesa='1', total=Decimal('20000'), items=items)
        self.assertIn(b'TOTAL SI PAGA EFECTIVO',ticket_desktop_80mm(p))
        p.tipo_pago='efectivo'
        self.assertNotIn(b'DESC. 10%',ticket_desktop_80mm(p))
