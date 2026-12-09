from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse


@override_settings(STERAK_DESKTOP_MODE=False)
@patch.dict('os.environ', {
    'STERAK_MANAGE_PIN_ORIGIN': 'https://gestiones.example.test',
    'STERAK_MANAGE_PIN_TOKEN': 'ensayo',
})
class AyudaPinTests(TestCase):
    def test_envia_solamente_el_aviso_con_csrf_y_sin_crear_una_sesion_de_caja(self):
        navegador = Client(enforce_csrf_checks=True)
        login = navegador.get(reverse('pedidos:login_dashboard'))
        self.assertContains(login, 'Olvidé mi PIN')
        ayuda = reverse('pedidos:ayuda_pin')
        with patch('pedidos.ayuda_pin.requests.post') as enviar:
            self.assertEqual(navegador.get(ayuda).status_code, 405)
            self.assertEqual(navegador.post(ayuda).status_code, 403)
            enviar.assert_not_called()
            enviar.return_value.status_code = 201
            enviar.return_value.json.return_value = {'received': True}
            respuesta = navegador.post(ayuda, {'pin': 'ficticio'}, follow=True,
                                       HTTP_X_CSRFTOKEN=navegador.cookies['csrftoken'].value)
            enviar.assert_called_once_with(
                'https://gestiones.example.test/actualizaciones/api/soporte-pin/v1/',
                headers={'Authorization': 'Bearer ensayo'}, timeout=(3, 5), allow_redirects=False,
            )
        self.assertContains(respuesta, 'Aviso enviado a SterakManage')
        self.assertNotIn('dashboard_auth', navegador.session)

    @override_settings(STERAK_DESKTOP_MODE=True,
                       DESKTOP_FOODTRUCK_WEB_URL='https://buffet.example.test/dashboard/foodtruck/')
    def test_desktop_abre_la_asistencia_de_la_web(self):
        login = self.client.get(reverse('pedidos:login_dashboard'))
        self.assertContains(login, 'https://buffet.example.test/dashboard/login/#soporte-pin')
