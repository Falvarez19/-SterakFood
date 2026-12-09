"""R25L: central verification and bounded local offline access."""
import json
import uuid
from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model, authenticate
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from desktop6e.models import Desktop6eDevice
from .models import (DesktopAccessToken, DesktopLink, DesktopRegisteredDevice,
                     OwnerOfflineIdentity, WebInstallation)
from .security import token_hash
from .owner_identity import DesktopOwnerBackend, OfflineNetwork, RemoteDenied

BACKEND = 'desktop6c.owner_identity.DesktopOwnerBackend'
SECRET = 'test-owner-password-long'
TOKEN = 'test_' + 'x' * 40


@override_settings(
    STERAK_DESKTOP_MODE=True,
    DESKTOP_INSTALL_NAME='Buffet Club San Martín',
    DESKTOP_FOODTRUCK_WEB_URL='https://buffetclubsm.com.ar/dashboard/foodtruck/',
    PANEL_PIN='24681357',
    ALLOWED_HOSTS=['testserver'],
    SECURE_SSL_REDIRECT=False,
)
class VinculacionInstaladorTests(TestCase):
    def entrar_con_pin(self):
        return self.client.post(reverse('pedidos:login_dashboard'), {'pin': '24681357'})

    @patch('desktop6c.pairing_6f12.requests.post')
    def test_vincula_con_pin_y_codigo_sin_conceder_acceso_de_propietario(self, remoto):
        servidor = 'https://buffetclubsm.com.ar'
        url = reverse('desktop6c:vincular_codigo')
        datos = {'server_url': servidor, 'codigo': 'ABCD-EFGH-IJKL-MNOP-QRST'}
        self.assertRedirects(self.client.post(url, datos), reverse('desktop6c:home'), fetch_redirect_response=False)
        remoto.assert_not_called()
        self.entrar_con_pin()
        self.assertContains(self.client.get(url), f'value="{servidor}" readonly')
        with (
            patch('desktop6c.pairing_6f12.clean_server_url', side_effect=lambda valor: valor),
            patch('desktop6c.sync.run_sync') as sincronizar,
        ):
            respuesta = remoto.return_value.__enter__.return_value
            respuesta.status_code = 201
            respuesta.content = b'{}'
            instancia = uuid.uuid4()
            respuesta.json.side_effect = lambda: {
                'status': 'ok', 'schema': 1, 'installation_id': str(instancia),
                'device_uid': str(Desktop6eDevice.objects.get(pk=1).uid), 'token': TOKEN,
            }
            self.assertRedirects(self.client.post(url, datos), reverse('desktop6c:home'), fetch_redirect_response=False)
            sincronizar.assert_not_called()
        self.assertEqual(DesktopLink.objects.get().web_instance_id, instancia)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(self.client.get(reverse('desktop6c:pair')), 'Vincular tu restaurante')
        self.assertRedirects(self.client.post(url, datos), reverse('desktop6c:home'), fetch_redirect_response=False)
        remoto.assert_called_once()

    @patch('desktop6c.pairing_6f12.requests.post')
    def test_rechaza_otro_dominio_y_conserva_datos_locales(self, remoto):
        from pedidos.models import Pedido

        self.entrar_con_pin()
        url = reverse('desktop6c:vincular_codigo')
        datos = {'server_url': 'https://otro.example', 'codigo': 'ABCD-EFGH-IJKL-MNOP-QRST'}
        self.assertContains(self.client.post(url, datos), 'Usá la dirección del restaurante')
        Pedido.objects.create(total=100, tipo_pago='efectivo', estado='entregado')
        datos['server_url'] = 'https://buffetclubsm.com.ar'
        self.assertContains(self.client.post(url, datos), 'Hace falta migración asistida')
        remoto.assert_not_called()
        self.assertFalse(DesktopLink.objects.exists())

    def test_renueva_el_mismo_equipo_aunque_tenga_ventas_locales(self):
        from pedidos.models import Pedido
        from .security import decrypt_token

        servidor = 'https://buffetclubsm.com.ar'
        instancia = uuid.uuid4()
        equipo = Desktop6eDevice.objects.create(pk=1)
        link = DesktopLink.objects.create(server_url=servidor, web_instance_id=instancia,
                                         token_ciphertext='credencial-anterior-ensayo')
        venta = Pedido.objects.create(total=100, tipo_pago='efectivo', estado='entregado')
        self.entrar_con_pin()
        url = reverse('desktop6c:vincular_codigo', query={'renovar': '1'})
        self.assertContains(self.client.get(url), 'Renovar vínculo')
        datos = {'server_url': servidor, 'codigo': 'ABCD-EFGH-IJKL-MNOP-QRST'}
        with (
            patch('desktop6c.pairing_6f12.clean_server_url', side_effect=lambda valor: valor),
            patch('desktop6c.pairing_6f12.requests.post') as remoto,
        ):
            respuesta = remoto.return_value.__enter__.return_value
            respuesta.status_code = 201
            respuesta.content = b'{}'
            acuse = {'status': 'ok', 'schema': 1, 'device_uid': str(equipo.uid), 'token': TOKEN}
            respuesta.json.return_value = {**acuse, 'installation_id': str(uuid.uuid4())}
            self.assertContains(self.client.post(url, datos), 'El código pertenece a otro restaurante')
            link.refresh_from_db()
            self.assertEqual(link.token_ciphertext, 'credencial-anterior-ensayo')
            respuesta.json.return_value = {**acuse, 'installation_id': str(instancia)}
            self.assertRedirects(self.client.post(url, datos), reverse('desktop6c:home'), fetch_redirect_response=False)
        link.refresh_from_db()
        self.assertEqual(decrypt_token(link.token_ciphertext), TOKEN)
        self.assertEqual(Pedido.objects.get(pk=venta.pk).total, 100)
        self.assertEqual(Desktop6eDevice.objects.get(pk=1).uid, equipo.uid)

    @override_settings(DESKTOP_FOODTRUCK_OFFLINE=True)
    def test_pin_abre_foodtruck_en_el_instalador(self):
        url = reverse('pedidos:caja_foodtruck')
        login = reverse('pedidos:login_dashboard', query={'next': url})
        self.assertRedirects(self.client.get(url), login.replace('%2F', '/'), fetch_redirect_response=False)
        self.assertRedirects(self.client.post(login, {'pin': '24681357', 'next': url}), url,
                             fetch_redirect_response=False)


@override_settings(STERAK_DESKTOP_MODE=False, ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False)
class CentralOwnerTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.installation = WebInstallation.objects.create(pk=1)
        self.device = uuid.uuid4()
        self.token = DesktopAccessToken.objects.create(label='Test',token_hash=token_hash(TOKEN))
        self.registration = DesktopRegisteredDevice.objects.create(
            device_uid=self.device, installation_id=self.installation.instance_id, label='Test',token=self.token)
        self.owner = get_user_model().objects.create_superuser(username='owner-web', password=SECRET)
        self.url = reverse('desktop6c:verify_owner')
        self.headers = {'HTTP_AUTHORIZATION':'Bearer '+TOKEN,'HTTP_X_STERAK_DEVICE':str(self.device),
                        'HTTP_X_STERAK_INSTALLATION':str(self.installation.instance_id)}

    def post(self, username='owner-web', password=SECRET, secure=True, headers=None):
        return self.client.post(self.url, json.dumps({'username':username,'password':password}),
                                content_type='application/json',secure=secure,
                                **(self.headers if headers is None else headers))

    def test_verification_returns_identity_only(self):
        r = self.post()
        self.assertEqual(r.status_code,200)
        self.assertEqual(set(r.json()),{'schema','installation','device','owner_id','username'})
        self.assertEqual(r.json()['owner_id'],str(self.owner.pk))
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_invalid_password_no_identity(self):
        self.assertEqual(self.post(password='wrong-password').status_code,401)

    def test_regular_user_denied(self):
        get_user_model().objects.create_user(username='cashier',password=SECRET)
        self.assertEqual(self.post(username='cashier').status_code,401)

    def test_revoked_device_denied(self):
        self.registration.revoked_at=timezone.now()
        self.registration.save(update_fields=['revoked_at'])
        self.assertEqual(self.post().status_code,403)

    def test_wrong_installation_denied(self):
        self.headers['HTTP_X_STERAK_INSTALLATION']=str(uuid.uuid4())
        self.assertEqual(self.post().status_code,403)

    def test_bearer_missing_and_http_denied(self):
        self.assertEqual(self.post(headers={}).status_code,403)
        self.assertEqual(self.post(secure=False).status_code,403)


@override_settings(STERAK_DESKTOP_MODE=True, AUTHENTICATION_BACKENDS=[BACKEND],
                   ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False,
                   PASSWORD_HASHERS=['django.contrib.auth.hashers.PBKDF2PasswordHasher'])
class DesktopOwnerTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.installation = uuid.uuid4()
        self.device = Desktop6eDevice.objects.create(pk=1)
        self.link = DesktopLink.objects.create(server_url='https://restaurant.invalid',
            web_instance_id=self.installation,token_ciphertext='unused-in-mocked-test')
        self.old = get_user_model().objects.create_superuser(username='propietario',password='old-local-secret')
        self.data={'schema':1,'installation':str(self.installation),'device':str(self.device.uid),
                   'owner_id':'12','username':'owner-web'}
        self.url=reverse('marca:acceso')+'?sf_modal=1'

    def provision(self, password=SECRET):
        with patch('desktop6c.owner_identity.validate_remote',return_value=self.data):
            return authenticate(username='owner-web',password=password)

    def test_initial_online_login_preserves_pos(self):
        session=self.client.session
        session['dashboard_auth']=True
        session.save()
        with patch('desktop6c.owner_identity.validate_remote',return_value=self.data):
            r=self.client.post(self.url,{'username':'owner-web','password':SECRET})
        self.assertEqual(r.status_code,302)
        self.assertTrue(self.client.session['dashboard_auth'])
        row=OwnerOfflineIdentity.objects.get(pk=1)
        self.assertNotEqual(row.local_user_id,self.old.pk)
        self.assertNotEqual(row.verifier,SECRET)
        self.assertFalse(row.local_user.has_usable_password())
        self.assertEqual(self.client.post(reverse('marca:cerrar_propietario')).status_code,204)
        self.assertTrue(self.client.session['dashboard_auth'])

    def test_linked_desktop_ajax_login_and_close(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        with patch('desktop6c.owner_identity.validate_remote', return_value=self.data):
            r = self.client.post(self.url + '&sf_ajax=1', {'username':'owner-web','password':SECRET})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['ok'])
        self.assertTrue(self.client.session['dashboard_auth'])
        self.assertEqual(self.client.get(r.json()['next']).status_code, 200)
        self.assertEqual(self.client.post(reverse('marca:cerrar_propietario')).status_code, 204)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertTrue(self.client.session['dashboard_auth'])

    def test_offline_before_first_validation_denied(self):
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))
            self.assertIsNone(authenticate(username='propietario',password='old-local-secret'))

    def test_offline_after_validation(self):
        user=self.provision()
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertEqual(authenticate(username='owner-web',password=SECRET).pk,user.pk)
            self.assertIsNone(authenticate(username='owner-web',password='incorrect'))
            self.assertIsNone(authenticate(username='propietario',password='old-local-secret'))

    def test_expired_offline_lease_denied(self):
        user=self.provision()
        OwnerOfflineIdentity.objects.update(verified_at=timezone.now()-timedelta(days=8))
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))
        self.assertIsNone(DesktopOwnerBackend().get_user(user.pk))

    def test_online_denial_never_falls_back(self):
        user=self.provision()
        with patch('desktop6c.owner_identity.validate_remote',side_effect=RemoteDenied(401)):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))
        self.assertIsNone(DesktopOwnerBackend().get_user(user.pk))
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))

    def test_password_change_replaces_local_verifier(self):
        user=self.provision()
        old_hash=user.get_session_auth_hash()
        new=self.provision('new-central-secret')
        self.assertEqual(user.pk,new.pk)
        self.assertNotEqual(old_hash,new.get_session_auth_hash())
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))
            self.assertEqual(authenticate(username='owner-web',password='new-central-secret').pk,new.pk)

    def test_revoked_device_invalidates_offline_cache(self):
        self.provision()
        with patch('desktop6c.owner_identity.validate_remote',side_effect=RemoteDenied(403)):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))
        with patch('desktop6c.owner_identity.validate_remote',side_effect=OfflineNetwork):
            self.assertIsNone(authenticate(username='owner-web',password=SECRET))

    def test_bootstrap_not_deleted_and_only_unlinked(self):
        self.assertIsNone(DesktopOwnerBackend().get_user(self.old.pk))
        self.link.delete()
        self.assertEqual(authenticate(username='propietario',password='old-local-secret').pk,self.old.pk)
