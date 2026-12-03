import os
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.test import TestCase, Client, SimpleTestCase, override_settings
from django.urls import reverse
from .models import IntegracionPago, IntentoOAuthPago
from . import integraciones_vault as vault


class VaultTests(SimpleTestCase):
    def test_cipher(self):
        with patch.dict(os.environ,{'SF_PAYMENT_VAULT_KEY':Fernet.generate_key().decode()}):
            data={'access_token':'test-secret-value'}; encrypted=vault.seal(data)
            self.assertNotIn(b'test-secret-value',encrypted)
            self.assertEqual(vault.unseal(encrypted),data)
    def test_no_key(self):
        with patch.dict(os.environ,{'SF_PAYMENT_VAULT_KEY':''}):
            with self.assertRaises(ValueError):vault.seal({'a':'b'})
    def test_pkce(self):
        self.assertEqual(vault.challenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk'),'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM')
    def test_invalid_token(self):
        with self.assertRaises(ValueError):vault.token('token\ninvalid')
    @patch('entregas_r25.integraciones_vault.mp_request',return_value={'id':123,'site_id':'MLB'})
    def test_other_country(self,_):
        with self.assertRaises(ValueError):vault.mp_identity('test-access-0123456789')
    def test_modo_missing(self):
        with self.assertRaises(ValueError):vault.modo_manual({'username':'test','password':'test'})


@override_settings(STERAK_DESKTOP_MODE=False)
class ProvisionTests(TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{'SF_PAYMENT_VAULT_KEY':Fernet.generate_key().decode()});self.env.start();self.addCleanup(self.env.stop)
        self.owner=get_user_model().objects.create_superuser(username='r25g5_owner',password='test-only-password')
        self.url=reverse('pedidos:r25_integraciones')
    def test_pin_denied(self):
        s=self.client.session;s['dashboard_auth']=True;s.save()
        self.assertEqual(self.client.get(self.url,secure=True).status_code,403)
    def test_csrf(self):
        c=Client(enforce_csrf_checks=True);c.force_login(self.owner)
        self.assertEqual(c.post(self.url,{'accion':'modo_manual'},secure=True).status_code,403)
    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_desktop_denies_save(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.url,{'accion':'modo_manual'},secure=True).status_code,403)
        self.assertEqual(IntegracionPago.objects.count(),0)
    def test_modo_is_not_verified(self):
        self.client.force_login(self.owner)
        r=self.client.post(self.url,{'accion':'modo_manual','username':'user-demo','password':'secret-demo','store_id':'store-demo'},secure=True)
        self.assertEqual(r.status_code,302)
        row=IntegracionPago.objects.get(pk='modo');self.assertFalse(row.verificado)
        self.assertNotIn(b'secret-demo',bytes(row.secreto))
    @patch('entregas_r25.integraciones_vault.mp_identity',return_value='123')
    def test_mp_identity_saved(self,_):
        self.client.force_login(self.owner)
        r=self.client.post(self.url,{'accion':'mp_manual','access_token':'test-access-0123456789','webhook_secret':'demo-secret'},secure=True)
        self.assertEqual(r.status_code,302)
        row=IntegracionPago.objects.get(pk='mercadopago');self.assertEqual(row.cuenta,'123');self.assertTrue(row.verificado)
        self.assertNotIn(b'test-access',bytes(row.secreto))
    @patch('entregas_r25.integraciones_vault.mp_request')
    def test_callback_without_state_no_network(self,remote):
        self.client.force_login(self.owner)
        r=self.client.get(reverse('pedidos:r25_mp_callback'),{'code':'demo','state':'x'*32},secure=True)
        self.assertEqual(r.status_code,302);remote.assert_not_called()
        self.assertEqual(IntegracionPago.objects.count(),0)
