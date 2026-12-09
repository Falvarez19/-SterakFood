from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import WifiInvitados
from .wifi_invitados import WifiForm, payload_wifi


@override_settings(STERAK_DESKTOP_MODE=False)
class WifiInvitadosTests(TestCase):
    def setUp(self):
        self.config = reverse('marca:wifi_configurar')
        self.publico = reverse('marca:wifi_publico')
        self.qr = reverse('marca:wifi_qr')
        self.datos = {'habilitado': 'on', 'ssid': 'Invitados', 'seguridad': 'WPA',
                      'clave': 'clave;1234'}

    def propietario(self):
        usuario = get_user_model().objects.create_superuser(
            username='dueno-wifi', email='wifi@example.test', password='password-test')
        self.client.force_login(usuario)

    def test_no_publica_por_defecto(self):
        self.assertEqual(self.client.get(self.publico).status_code, 404)
        self.assertEqual(self.client.get(self.qr).status_code, 404)
        WifiInvitados.objects.create(ssid='Privada', clave='no-publicar')
        self.assertEqual(self.client.get(self.publico).status_code, 404)
        self.assertEqual(self.client.get(self.qr).status_code, 404)

    def test_pin_operativo_no_autoriza_configuracion(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.assertRedirects(self.client.post(self.config, self.datos),
                             reverse('marca:acceso'), fetch_redirect_response=False)
        self.assertFalse(WifiInvitados.objects.exists())

    def test_propietario_guarda_y_publica_qr(self):
        self.propietario()
        self.assertContains(self.client.get(self.config), 'Wi-Fi de invitados')
        self.assertRedirects(self.client.post(self.config, self.datos), self.config,
                             fetch_redirect_response=False)
        red = WifiInvitados.objects.get(pk=1)
        self.assertTrue(red.habilitado)
        self.assertEqual(red.clave, 'clave;1234')
        self.client.logout()
        acceso_wifi = self.client.get(self.publico)
        self.assertContains(acceso_wifi, 'Invitados')
        self.assertContains(acceso_wifi, 'clave;1234')
        self.assertContains(acceso_wifi, 'data-wifi-copy="clave"')
        self.assertNotContains(acceso_wifi, 'data-wifi-android')
        self.assertContains(acceso_wifi, 'Mostrar código QR')
        self.assertNotContains(acceso_wifi, 'data-wifi-qr open')
        self.assertNotContains(acceso_wifi, f' src="{self.qr}"')
        qr = self.client.get(self.qr)
        self.assertEqual(qr.status_code, 200)
        self.assertEqual(qr['Content-Type'], 'image/png')
        self.assertTrue(qr.content.startswith(b'\x89PNG\r\n\x1a\n'))
        self.assertIn('no-store', qr['Cache-Control'])

    def test_menu_muestra_boton_solo_habilitado(self):
        from pedidos.models import PuntoVenta
        PuntoVenta.objects.create(nombre='Buffet', slug='buffet-wifi-test', telefono='')
        url = reverse('pedidos:inicio')
        self.assertNotContains(self.client.get(url), 'data-wifi-open')
        WifiInvitados.objects.create(habilitado=True, ssid='Invitados', clave='clave1234')
        respuesta = self.client.get(url)
        self.assertContains(respuesta, 'data-wifi-open', count=1)
        html = respuesta.content.decode(respuesta.charset)
        barra = html.split('<nav class="navbar">', 1)[1].split('</nav>', 1)[0]
        self.assertIn('data-wifi-open', barra)
        self.assertContains(respuesta, 'data-wifi-copy="clave"')
        self.assertNotContains(respuesta, 'data-wifi-android')
        self.assertNotContains(respuesta, f' src="{self.qr}"')
        bienvenida = self.client.get(reverse('pedidos:bienvenida'))
        self.assertContains(bienvenida, 'data-wifi-open', count=1)
        WifiInvitados.objects.update(habilitado=False)
        respuesta = self.client.get(url)
        self.assertNotContains(respuesta, 'data-wifi-open')
        self.assertNotContains(respuesta, 'clave1234')

    def test_validacion_y_escape(self):
        self.assertFalse(WifiForm({**self.datos, 'clave': 'corta'}).is_valid())
        self.assertFalse(WifiForm({**self.datos, 'ssid': 'é' * 17}).is_valid())
        red = WifiInvitados(ssid='A;B', seguridad='WPA', clave='1234:5678')
        self.assertEqual(payload_wifi(red), r'WIFI:T:WPA;S:A\;B;P:1234\:5678;;')
        abierto = WifiForm({**self.datos, 'seguridad': 'nopass'})
        self.assertTrue(abierto.is_valid(), abierto.errors)
        self.assertEqual(abierto.save().clave, '')

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_desktop_no_publica_ni_sobrescribe_red_central(self):
        self.propietario()
        self.assertContains(self.client.get(self.config), 'web de Render')
        self.assertEqual(self.client.post(self.config, self.datos).status_code, 200)
        self.assertFalse(WifiInvitados.objects.exists())
        self.assertEqual(self.client.get(self.qr).status_code, 404)
