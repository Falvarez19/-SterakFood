import os
from unittest.mock import patch
from django.test import SimpleTestCase
from entregas_r25 import mp_credenciales as mp
from entregas_r25 import pagos


class CheckoutMaintenanceTests(SimpleTestCase):
    def test_paused_does_not_resolve_checkout(self):
        with patch.dict(os.environ, {'SF_MP_PAUSE_CHECKOUT': '1'}), patch.object(mp, 'credenciales') as resolver:
            self.assertIsNone(mp.credenciales_checkout())
            resolver.assert_not_called()

    def test_paused_does_not_change_confirmation_credentials(self):
        cred = mp.CredencialesMP('demo-access', 'demo-webhook', '123')
        with patch.dict(os.environ, {'SF_MP_PAUSE_CHECKOUT': '1'}), patch.object(mp, 'credenciales', return_value=cred):
            self.assertIs(mp.credenciales(), cred)
            self.assertIsNone(mp.credenciales_checkout())
            self.assertFalse(pagos.mp_configurado())

    def test_unpaused_preserves_resolver(self):
        with patch.dict(os.environ, {'SF_MP_PAUSE_CHECKOUT': '0'}), patch.object(mp, 'credenciales') as resolver:
            self.assertIs(mp.credenciales_checkout(), resolver.return_value)
            resolver.assert_called_once_with()

    def test_empty_flag_preserves_behavior(self):
        with patch.dict(os.environ, {'SF_MP_PAUSE_CHECKOUT': ''}), patch.object(mp, 'credenciales', return_value=None):
            self.assertFalse(mp.checkout_pausado())
            self.assertIsNone(mp.credenciales_checkout())

    def test_malformed_flag_fails_closed(self):
        with patch.dict(os.environ, {'SF_MP_PAUSE_CHECKOUT': 'unexpected'}):
            self.assertTrue(mp.checkout_pausado())
            self.assertIsNone(mp.credenciales_checkout())
