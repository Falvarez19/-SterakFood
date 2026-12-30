import json
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core import signing
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import WebInstallation
from desktop6e.models import Desktop6eInbox, Desktop6f12MesaMirror, WebSharedSalon
from marca.models import MarcaNegocio
from .comprobantes_digitales import ErrorComprobante, numero_whatsapp
from .models import (
    ComprobanteDigitalAccion, CuentaCorriente, MovimientoCuentaCorriente, Pedido, WhatsAppAjustes,
)
from .whatsapp_views import SALT


class ComprobantesDigitalesTests(TestCase):
    def setUp(self):
        self.url = reverse('pedidos:whatsapp_comprobante')
        MarcaNegocio.objects.update_or_create(pk=1, defaults={'nombre': 'Buffet Club San Martín'})
        self.cuenta = CuentaCorriente.objects.create(nombre='Cliente de prueba', telefono='+5491123456789')
        self.consumo = self.cuenta.movimientos.create(tipo='consumo', descripcion='Almuerzo', monto='-12000')
        self.pago = self.cuenta.movimientos.create(tipo='pago', descripcion='Transferencia', monto='2000')
        self.mesa = {'origen':'mesa','ref':'7','mesa':{'mozo_nombre':'Tina',
                     'items':[{'nombre':'Milanesa','cantidad':2,'precio':'4500.00'}],
                     'pagos_digitales':[{'monto':1500,'medio':'efectivo'}]}}

    def pin(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()

    def api(self, **data):
        if data.get('accion') in ('pdf', 'png', 'enlace') and 'vista' not in data:
            data['vista'] = self.api(**{**data, 'accion':'vista'}).json().get('vista')
        return self.client.post(self.url, json.dumps(data), content_type='application/json')

    def test_acceso_y_csrf(self):
        self.assertEqual(self.api(**self.mesa).status_code, 403)
        self.assertEqual(self.client.get(reverse('pedidos:whatsapp_destinatarios')).status_code, 403)
        self.assertEqual(self.client.get(reverse('pedidos:contingencia')).status_code, 302)
        self.pin()
        strict = Client(enforce_csrf_checks=True)
        strict.cookies.update(self.client.cookies)
        self.assertEqual(strict.post(self.url, json.dumps(self.mesa), content_type='application/json').status_code, 403)
        self.assertEqual(self.client.get(reverse('pedidos:whatsapp_configurar')).status_code, 302)

    def test_preview_mesa_parcial_no_cobra_ni_imprime(self):
        self.pin()
        old = Pedido.objects.count()
        text = self.api(**self.mesa).json()['texto']
        for fragment in ('Tina', 'Milanesa', '$ 4.500', '$ 9.000', '$ 1.500', 'no fiscal'):
            self.assertIn(fragment, text)
        self.assertEqual(Pedido.objects.count(), old)
        self.assertEqual(ComprobanteDigitalAccion.objects.count(), 0)

    def test_whatsapp_destinatario_argentino_y_auditoria_sin_telefono(self):
        self.pin()
        response = self.api(**self.mesa, accion='enlace', telefono='011 15 2345-6789')
        self.assertEqual(response.status_code, 200, response.content)
        resultado = response.json()
        url = urlsplit(resultado['url'])
        self.assertEqual(url.scheme, 'https')
        self.assertEqual(url.netloc, 'wa.me')
        self.assertEqual(url.path, '/5491123456789')
        self.assertIn('Milanesa', parse_qs(url.query)['text'][0])
        self.assertNotIn(self.client.session.session_key, signing.loads(resultado['audit'], salt=SALT).values())
        action = ComprobanteDigitalAccion.objects.get()
        self.assertEqual(action.estado, 'enlace_preparado')
        self.assertNotIn('23456789', action.destinatario_hash)
        self.assertEqual(self.api(accion='audit', audit=resultado['audit'], estado='enlace_abierto').status_code, 200)
        action.refresh_from_db()
        self.assertEqual(action.estado, 'enlace_abierto')
        self.assertEqual(self.api(**self.mesa, accion='enlace', telefono='111').status_code, 400)
        with self.assertRaises(ErrorComprobante):
            numero_whatsapp('+541234')
        self.assertEqual(numero_whatsapp('005491123456789'), '5491123456789')

    def test_enlace_para_adjuntar_pdf_no_incluye_el_detalle(self):
        self.pin()
        resultado = self.api(**self.mesa, accion='enlace', formato='pdf', telefono='011 15 2345-6789').json()
        self.assertEqual(resultado['url'], 'https://wa.me/5491123456789')
        self.assertEqual(ComprobanteDigitalAccion.objects.get().formato, 'pdf')
        pdf = self.api(**self.mesa, accion='pdf')
        self.assertEqual(pdf.status_code, 200, pdf.content[:120])
        self.assertEqual(pdf['Content-Disposition'], 'attachment; filename="ticket-mesa-7.pdf"')
        self.assertRegex(pdf.content, rb'/MediaBox\s*\[\s*0\s+0\s+226\.77\d+')

    def test_remite_saldo_periodo_pago_y_formatos(self):
        self.pin()
        origen = {'origen':'cuenta','ref':self.cuenta.pk}
        only = self.api(**origen, detalle='saldo').json()['texto']
        self.assertIn('$ 10.000 pendiente', only)
        self.assertNotIn('Almuerzo', only)
        ayer = timezone.now() - timedelta(days=1)
        MovimientoCuentaCorriente.objects.filter(pk=self.consumo.pk).update(fecha=ayer)
        hoy = timezone.localdate().isoformat()
        durante = self.api(**origen, detalle='periodo', desde=hoy, hasta=hoy).json()['texto']
        self.assertIn('Saldo anterior · $ 12.000 pendiente', durante)
        self.assertIn('Transferencia', durante)
        self.assertNotIn('Almuerzo', durante)
        pago = self.api(origen='pago', ref=self.cuenta.pk, movimiento=self.pago.pk)
        self.assertIn('Pago registrado · $ 2.000', pago.json()['texto'])
        for tipo, header, mime in (('pdf', b'%PDF', 'application/pdf'), ('png', b'\x89PNG', 'image/png')):
            res = self.api(**origen, accion=tipo)
            self.assertEqual(res.status_code, 200, res.content[:80])
            self.assertEqual(res['Content-Type'], mime)
            self.assertTrue(res.content.startswith(header))
        self.assertEqual(self.cuenta.movimientos.count(), 2)
        self.assertEqual(self.cuenta.saldo_actual, -10000)

    def test_error_pdf_no_interrumpe_la_vista_previa(self):
        self.pin()
        with patch('pedidos.whatsapp_views.crear_pdf', side_effect=OSError):
            self.assertEqual(self.api(**self.mesa, accion='pdf').status_code, 500)
        self.assertEqual(self.api(**self.mesa).status_code, 200)
        self.assertEqual(ComprobanteDigitalAccion.objects.get().estado, 'error')

    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_contingencia_solo_copias_y_aviso(self):
        self.pin()
        copia = self.mesa['mesa']
        WebSharedSalon.objects.create(pk=1, version=2, datos={'7': copia})
        web = self.client.get(reverse('pedidos:contingencia'))
        self.assertContains(web, 'Mesa 7')
        self.assertContains(web, 'Cliente de prueba')
        args = dict(origen='copia_mesa', ref='7', fuente='salon')
        self.assertIn('Respaldo', self.api(**args).json()['aviso'])
        self.assertEqual(self.api(**args, accion='pdf').status_code, 409)
        self.assertEqual(self.api(**args, accion='pdf', confirmar=True).status_code, 200)
        self.assertEqual(WebSharedSalon.objects.get(pk=1).datos, {'7':copia})

    def test_cambio_del_saldo_invalida_la_vista_previa(self):
        self.pin()
        origen = {'origen':'cuenta', 'ref': self.cuenta.pk}
        antes = self.api(**origen).json()['vista']
        self.cuenta.movimientos.create(tipo='pago', monto='10')
        self.assertEqual(self.api(**origen, accion='pdf', vista=antes).status_code, 409)
        self.assertFalse(ComprobanteDigitalAccion.objects.exists())

    def test_config_privada_y_persistencia(self):
        owner = get_user_model().objects.create_superuser(username='owner-test', password='test')
        self.client.force_login(owner)
        res = self.client.post(reverse('pedidos:whatsapp_configurar'), {
            'region':'AR','principal':'+5491123456789','frecuentes':'Guardado | +5491123456789',
            'formato':'png','escudo':'principal',
        })
        self.assertEqual(res.status_code, 302)
        self.assertEqual(WhatsAppAjustes.objects.get().datos['formato'],'png')
        self.client.logout()
        self.assertNotContains(self.client.get(reverse('pedidos:bienvenida')), '1123456789')
