from decimal import Decimal
from urllib.parse import urlsplit, parse_qs
from unittest.mock import MagicMock, patch
import requests
from django.test import SimpleTestCase
from . import modo_payment_requests as modo

IDENT = '49e8ed80-903c-4110-bab2-1c4a31ee8582'


class ModoPaymentRequestsTests(SimpleTestCase):
    def data(self):
        return {'entorno': 'preprod', 'api': 'v2', 'access_token': 'test-token-0123456789',
                'cc_code': '1CSI', 'processor_code': 'P1011'}

    def mock_response(self, post, status=201, body=None):
        response = MagicMock()
        response.status_code = status
        response.iter_content.return_value = [body if body is not None else ('{"id":"'+IDENT+'","deeplink":"https://evil.example/"}').encode()]
        post.return_value.__enter__.return_value = response

    def test_payload_uses_ars_and_no_personal_data(self):
        body = modo.payload(self.data(), Decimal('500.00'), 'sf-test-123')
        self.assertEqual(body['currency'], 'ARS')
        self.assertEqual(body['amount'], 500)
        self.assertEqual(set(body), {'description', 'amount', 'currency', 'external_intention_id', 'processor_code', 'cc_code'})

    def test_reject_production_or_unknown_environment(self):
        for env in ('prod', '', None):
            with self.assertRaises(ValueError): modo.payload({**self.data(), 'entorno': env}, 500, 'ref')

    def test_invalid_amounts(self):
        for n in ('NaN', 'Infinity', '0', '-2', '1.001', '100000000', None):
            with self.assertRaises(ValueError): modo.payload(self.data(), n, 'ref')

    def test_invalid_reference_and_codes(self):
        for reference in ('', '<bad>', 'a'*101):
            with self.assertRaises(ValueError): modo.payload(self.data(), 500, reference)
        for code in ('P1000', '<bad>', ''):
            with self.assertRaises(ValueError): modo.payload({**self.data(), 'processor_code': code}, 500, 'ref')

    @patch('entregas_r25.modo_payment_requests.requests.post')
    def test_fixed_preprod_url_and_ignores_provider_redirect(self, post):
        self.mock_response(post)
        result = modo.crear_solicitud(self.data(), 500, 'ref', 'Restaurante')
        self.assertEqual(result, {'id': IDENT, 'reference': 'ref', 'entorno': 'preprod'})
        self.assertEqual(post.call_args.args[0], modo.PREPROD+'/v2/payment-requests/')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])
        self.assertEqual(post.call_args.kwargs['headers']['User-Agent'], 'Restaurante')

    @patch('entregas_r25.modo_payment_requests.requests.post')
    def test_failure_does_not_echo_provider_body(self, post):
        for code in (302, 400, 401, 500):
            self.mock_response(post, code, b'SECRET-EXAMPLE')
            with self.assertRaises(ValueError) as ctx: modo.crear_solicitud(self.data(), 500, 'ref', 'Test')
            self.assertNotIn('SECRET-EXAMPLE', str(ctx.exception))

    @patch('entregas_r25.modo_payment_requests.requests.post')
    def test_timeout_never_retries(self, post):
        post.side_effect = requests.Timeout('test')
        with self.assertRaises(ValueError): modo.crear_solicitud(self.data(), 500, 'ref', 'Test')
        post.assert_called_once()

    @patch('entregas_r25.modo_payment_requests.requests.post')
    def test_bad_response(self, post):
        for body in (b'x'*65537, b'{}', b'[]', b'{"id":"bad"}', b'not-json'):
            self.mock_response(post, body=body)
            with self.assertRaises(ValueError): modo.crear_solicitud(self.data(), 500, 'ref', 'Test')

    def test_hosted_checkout(self):
        result = urlsplit(modo.url_checkout(IDENT, 'https://restaurant.example', '/pagos/integraciones/'))
        self.assertEqual((result.scheme, result.netloc, result.path), ('https','site.preprod.modo.com.ar','/checkout'))
        params = parse_qs(result.query)
        self.assertEqual(params['id'], [IDENT])
        self.assertEqual(params['callbackSuccess'], ['https://restaurant.example/pagos/integraciones/?modo_prueba=retorno'])
        self.assertNotEqual(params['callback'], params['callbackSuccess'])

    def test_invalid_callback(self):
        for host in ('http://restaurant.example','https://user@restaurant.example','https://restaurant.example/?x=1','https://restaurant.example:8000','https://restaurant.example/path'):
            with self.assertRaises(ValueError): modo.url_checkout(IDENT, host, '/pagos/')
        for path in ('//evil.example/', '/a?x=y/', '/a/../b/', 'https://evil.example/'):
            with self.assertRaises(ValueError): modo.url_checkout(IDENT, 'https://restaurant.example', path)
