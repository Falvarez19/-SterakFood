"""Contratos de la PWA privada con datos de prueba y sin servicios externos."""
import base64
import json
from io import BytesIO
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from desktop6e.models import WebSharedSalon
from pedidos.models import (
    Configuracion,
    CuentaCorriente,
    GestionAviso,
    GestionEnvio,
    GestionSesion,
    GestionSuscripcion,
    Pedido,
)


@override_settings(STERAK_DESKTOP_MODE=False, SM_GESTION_NOMBRE='SM Gestión')
class GestionTests(TestCase):
    def setUp(self):
        user = get_user_model()
        self.propietario = user.objects.create_superuser(username='propietario-qa')
        self.socio = user.objects.create_superuser(username='socio-qa')
        self.operador = user.objects.create_user(username='operador-qa')

    def test_manifest_independiente_con_escudo_instalable(self):
        publico = self.client.get('/manifest.json').json()
        privado = self.client.get(reverse('gestion:manifest')).json()
        self.assertNotEqual(publico['id'], privado['id'])
        self.assertEqual(privado['start_url'], privado['scope'])
        self.assertEqual(privado['display'], 'standalone')
        for icono in privado['icons']:
            respuesta = self.client.get(icono['src'])
            self.assertEqual(respuesta.status_code, 200)
            with Image.open(BytesIO(respuesta.content)) as imagen:
                medida = int(icono['sizes'].split('x')[0])
                self.assertEqual(imagen.size, (medida, medida))
        acceso = self.client.get(reverse('gestion:acceso'))
        self.assertContains(acceso, reverse('gestion:manifest'))
        self.assertContains(acceso, 'data-pwa-guia open')
        self.assertContains(acceso, 'Abrir como app web')
        self.assertContains(acceso, 'Agregar a la pantalla principal')

    def test_pin_y_cuenta_sin_permiso_no_acceden(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.assertRedirects(self.client.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.client.force_login(self.operador)
        self.assertRedirects(self.client.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.assertEqual(self.client.post(reverse('gestion:notificaciones'), {}, content_type='application/json').status_code, 403)

    def test_redireccion_de_aviso_limitada_a_gestion(self):
        self.assertRedirects(self.client.get(reverse('gestion:pedidos')), '/gestion/acceso/?seccion=pedidos')
        self.client.force_login(self.propietario)
        acceso = reverse('gestion:acceso')
        self.assertRedirects(self.client.get(acceso + '?seccion=pedidos'), reverse('gestion:pedidos'))
        self.assertRedirects(self.client.get(acceso + '?seccion=https://example.invalid'), reverse('gestion:inicio'))

    def test_datos_reales_de_ensayo_y_politica_de_cache(self):
        self.client.force_login(self.propietario)
        Configuracion.objects.create(pk=1, numero_mesas_visibles=10)
        WebSharedSalon.objects.create(pk=1, datos={'3': {'mozo_nombre': 'Moza QA', 'items': [
            {'nombre': 'Minuta QA', 'cantidad': 2, 'precio': 900},
        ]}})
        cuenta = CuentaCorriente.objects.create(nombre='Cuenta QA')
        cuenta.movimientos.create(tipo='consumo', monto=900)
        Pedido.objects.create(estado='listo', tipo_pago='efectivo', total=2000)
        Pedido.objects.create(estado='listo', tipo_pago='cuenta_corriente', total=900)
        respuesta = self.client.get(reverse('gestion:inicio'))
        self.assertEqual(respuesta.context['libres'], 9)
        self.assertEqual(respuesta.context['recaudado'], 2000)
        self.assertEqual(respuesta.context['deudas']['total'], 900)
        self.assertIn('no-store', respuesta['Cache-Control'])
        self.assertContains(self.client.get(reverse('gestion:mesas')), 'Minuta QA')
        self.assertContains(self.client.get(reverse('gestion:cuenta', args=[cuenta.pk])), 'Ver o compartir comprobante')
        self.assertContains(self.client.get(reverse('gestion:historial')), 'Historial de ventas')

    def test_revocacion_invalida_sesion_y_no_afecta_otra_cuenta(self):
        primero, segundo, socio = Client(), Client(), Client()
        for cliente, usuario in ((primero, self.propietario), (segundo, self.propietario), (socio, self.socio)):
            cliente.force_login(usuario)
            cliente.get(reverse('gestion:inicio'))
        for cliente, resultado in ((segundo, 302), (socio, 404)):
            sesion = GestionSesion.objects.get(clave_sesion=cliente.session.session_key)
            self.assertEqual(primero.post(reverse('gestion:revocar', args=[sesion.pk])).status_code, resultado)
        self.assertRedirects(segundo.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.assertEqual(socio.get(reverse('gestion:inicio')).status_code, 200)

    @override_settings(SM_VAPID_PUBLICA='test', SM_VAPID_PRIVADA='test', SM_VAPID_CONTACTO='mailto:qa@example.invalid')
    def test_push_exige_csrf_y_valida_el_destino(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.propietario)
        cliente.get(reverse('gestion:dispositivos'))
        url = reverse('gestion:notificaciones')
        punto = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        claves = {'p256dh': base64.urlsafe_b64encode(punto).decode().rstrip('='),
                  'auth': base64.urlsafe_b64encode(bytes(range(16))).decode().rstrip('=')}
        datos = {'endpoint': 'https://fcm.googleapis.com/fcm/send/demo', 'keys': claves, 'eventos': ['pedido']}
        self.assertEqual(cliente.post(url, datos, content_type='application/json').status_code, 403)
        headers = {'HTTP_X_CSRFTOKEN': cliente.cookies['csrftoken'].value}
        self.assertEqual(cliente.post(url, datos, content_type='application/json', **headers).status_code, 200)
        self.assertEqual(GestionSuscripcion.objects.get().eventos, ['pedido'])
        datos['endpoint'] = 'https://example.invalid/endpoint'
        self.assertEqual(cliente.post(url, datos, content_type='application/json', **headers).status_code, 400)
        self.assertEqual(GestionSuscripcion.objects.count(), 1)

    @override_settings(SM_VAPID_PUBLICA='demo', SM_VAPID_PRIVADA='demo', SM_VAPID_CONTACTO='mailto:qa@example.invalid')
    def test_despacho_no_repite_avisos_y_solo_entrega_preferencias(self):
        self.client.force_login(self.propietario)
        self.client.get(reverse('gestion:inicio'))
        sesion = GestionSesion.objects.get(usuario=self.propietario)
        suscripcion = GestionSuscripcion.objects.create(
            sesion=sesion, endpoint='https://fcm.googleapis.com/fcm/send/demo', claves={}, eventos=['pedido'])
        aviso = GestionAviso.objects.create(tipo='pedido', referencia=17)
        GestionAviso.objects.create(tipo='cierre', referencia=18)
        with patch('pywebpush.webpush') as enviar:
            call_command('enviar_notificaciones_gestion')
            call_command('enviar_notificaciones_gestion')
        enviar.assert_called_once()
        self.assertEqual(json.loads(enviar.call_args.kwargs['data']), {'tipo': 'pedido', 'id': aviso.pk})
        self.assertEqual(GestionEnvio.objects.get(suscripcion=suscripcion).resultado, 'enviado')
