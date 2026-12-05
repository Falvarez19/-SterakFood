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
