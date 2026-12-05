import os
from datetime import timedelta
from unittest.mock import patch
from cryptography.fernet import Fernet
from django.test import TestCase, override_settings
from django.utils import timezone
from . import integraciones_vault as vault
from .mp_credenciales import credenciales, vault_activa
from .models import IntegracionPago


@override_settings(STERAK_DESKTOP_MODE=False)
class CredencialesMPTests(TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            'SF_PAYMENT_VAULT_KEY': Fernet.generate_key().decode(),
            'SF_MP_USE_VAULT':'', 'SF_MP_OAUTH_WEBHOOK_SECRET':'',
            'MP_ACCESS_TOKEN':'demo-legacy-access', 'MP_WEBHOOK_SECRET':'demo-webhook-secret', 'MP_COLLECTOR_ID':'123',
        })
        self.env.start(); self.addCleanup(self.env.stop)

    def make(self, account='123', origin='manual', verified=True, expired=False):
        data={'access_token':'demo-vault-access-01234567','webhook_secret':'demo-webhook-secret'}
        return IntegracionPago.objects.create(proveedor='mercadopago',origen=origin,cuenta=account,
            secreto=vault.seal(data),verificado=verified,
            vence=timezone.now()+timedelta(seconds=-60 if expired else 3600) if origin=='oauth' else None)

    def test_legacy_default_even_with_row(self):
        self.make()
        self.assertFalse(vault_activa())
        self.assertEqual(credenciales().access,'demo-legacy-access')

    def test_vault_same_receiver(self):
        self.make()
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            result=credenciales()
            self.assertEqual(result.access,'demo-vault-access-01234567')
            self.assertEqual(result.collector,'123')
            self.assertNotIn(result.access,repr(result))
            self.assertNotIn(result.webhook,repr(result))

    def test_vault_no_fallback(self):
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            self.assertIsNone(credenciales())

    def test_other_receiver_blocked(self):
        self.make(account='987')
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            self.assertIsNone(credenciales())

    def test_other_signer_blocked(self):
        self.make()
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1','MP_WEBHOOK_SECRET':'other-secret'}):
            self.assertIsNone(credenciales())

    def test_unverified_blocked(self):
        self.make(verified=False)
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            self.assertIsNone(credenciales())

    def test_oauth_needs_webhook_secret(self):
        self.make(origin='oauth')
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            self.assertIsNone(credenciales())
            with patch.dict(os.environ,{'SF_MP_OAUTH_WEBHOOK_SECRET':'demo-webhook-secret'}):
                self.assertEqual(credenciales().collector,'123')

    def test_expired_oauth_blocked(self):
        self.make(origin='oauth',expired=True)
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1','SF_MP_OAUTH_WEBHOOK_SECRET':'demo-webhook-secret'}):
            self.assertIsNone(credenciales())

    def test_new_install_without_legacy(self):
        self.make()
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1','MP_ACCESS_TOKEN':'','MP_WEBHOOK_SECRET':'','MP_COLLECTOR_ID':''}):
            self.assertEqual(credenciales().collector,'123')

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_desktop_no_vault(self):
        self.make()
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            self.assertIsNone(credenciales())

    def test_store_frozen_during_pilot(self):
        self.make()
        with patch.dict(os.environ,{'SF_MP_USE_VAULT':'1'}):
            with self.assertRaises(ValueError):
                vault.store('mercadopago','manual',{},'999',None,True)
            self.assertEqual(IntegracionPago.objects.get(pk='mercadopago').cuenta,'123')
