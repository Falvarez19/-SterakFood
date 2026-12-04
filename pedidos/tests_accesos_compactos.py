"""Regression: compact access windows preserve PIN/owner separation."""
import secrets
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

@override_settings(ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False,
                   PANEL_PIN='482761', PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CompactAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.pin = reverse('pedidos:login_dashboard')
        self.salon = reverse('pedidos:salon')
        self.owner_login = reverse('marca:acceso')
        self.config = reverse('marca:configurar')
        self.password = secrets.token_urlsafe(24)
        self.owner = get_user_model().objects.create_superuser(
            username='owner_test', password=self.password)

    def test_pin_starts_salon_without_owner_login(self):
        self.assertContains(self.client.get(self.pin), 'name="pin"')
        r = self.client.post(self.pin, {'pin':'482761', 'next':self.salon})
        self.assertRedirects(r,self.salon,fetch_redirect_response=False)
        self.assertTrue(self.client.session.get('dashboard_auth'))
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_pin_does_not_grant_owner_access(self):
        self.client.post(self.pin, {'pin':'482761'})
        r = self.client.get(self.config+'?sf_modal=1')
        self.assertRedirects(r,self.owner_login+'?sf_modal=1',fetch_redirect_response=False)

    def test_owner_login_preserves_modal(self):
        r = self.client.get(self.owner_login+'?sf_modal=1')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r['X-Frame-Options'],'SAMEORIGIN')
        self.assertContains(r,'data-sf-access-window="owner"')
        r = self.client.post(self.owner_login+'?sf_modal=1',
                             {'username':self.owner.username,'password':self.password})
        self.assertRedirects(r,self.config+'?sf_modal=1',fetch_redirect_response=False)

    def test_bad_owner_password_keeps_modal_and_no_identity(self):
        r = self.client.post(self.owner_login+'?sf_modal=1',
                             {'username':self.owner.username,'password':'incorrecta'})
        self.assertContains(r,'sf-access-embedded')
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_owner_access_outside_modal_keeps_original_redirect(self):
        r = self.client.post(self.owner_login,
                             {'username':self.owner.username,'password':self.password})
        self.assertRedirects(r,self.config,fetch_redirect_response=False)

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_linked_desktop_goes_to_protected_salon(self):
        with patch('desktop6c.views.DesktopLink.objects.exists',return_value=True):
            r = self.client.get(reverse('desktop6c:home'))
        self.assertRedirects(r,self.salon,fetch_redirect_response=False)
        r = self.client.get(self.salon)
        self.assertRedirects(r,self.pin+'?next='+self.salon,fetch_redirect_response=False)

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_unlinked_desktop_still_requires_pairing(self):
        with patch('desktop6c.views.DesktopLink.objects.exists',return_value=False):
            r = self.client.get(reverse('desktop6c:home'))
        self.assertRedirects(r,reverse('desktop6c:pair'),fetch_redirect_response=False)
