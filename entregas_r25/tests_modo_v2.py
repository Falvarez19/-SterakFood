from unittest.mock import Mock, patch
from django.test import SimpleTestCase
from . import modo_v2 as modo


class ModoV2Tests(SimpleTestCase):
    def data(self):
        return {'username':'merchant-test','password':'test-password','processor_code':'P1019','cc_code':'1CSI'}

    def response(self, body, status=201):
        resp=Mock(status_code=status)
        resp.iter_content.return_value=[body]
        ctx=Mock();ctx.__enter__=Mock(return_value=resp);ctx.__exit__=Mock(return_value=False)
        return ctx

    def test_codes(self):
        self.assertEqual(modo.datos(self.data())['processor_code'],'P1019')
        with self.assertRaises(ValueError):modo.datos({**self.data(),'cc_code':'<bad>'})

    @patch('entregas_r25.modo_v2.requests.post')
    def test_preprod_only(self, post):
        post.return_value=self.response(b'{"access_token":"test-token-0123456789","token_type":"Bearer","expires_in":604800}')
        data, expiry=modo.autenticar(self.data(),'Restaurante de prueba')
        self.assertEqual(data['entorno'],'preprod')
        self.assertEqual(data['api'],'v2')
        self.assertEqual(post.call_args.args[0],modo.PREPROD+'/v2/stores/companies/token')
        self.assertFalse(post.call_args.kwargs['allow_redirects'])
        self.assertEqual(post.call_args.kwargs['headers']['User-Agent'],'Restaurante de prueba')
        self.assertEqual(set(post.call_args.kwargs['json']),{'username','password'})

    @patch('entregas_r25.modo_v2.requests.post')
    def test_rejected(self, post):
        post.return_value=self.response(b'{"error":"SECRET-NOT-FOR-UI"}',401)
        with self.assertRaises(ValueError) as ctx:modo.autenticar(self.data(),'Test')
        self.assertNotIn('SECRET-NOT-FOR-UI',str(ctx.exception))

    @patch('entregas_r25.modo_v2.requests.post')
    def test_invalid_ttl(self, post):
        post.return_value=self.response(b'{"access_token":"test-token-0123456789","token_type":"Bearer","expires_in":true}')
        with self.assertRaises(ValueError):modo.autenticar(self.data(),'Test')

    @patch('entregas_r25.modo_v2.requests.post')
    def test_redirect_rejected(self, post):
        post.return_value=self.response(b'{}',302)
        with self.assertRaises(ValueError):modo.autenticar(self.data(),'Test')

    @patch('entregas_r25.modo_v2.requests.post')
    def test_oversized(self, post):
        post.return_value=self.response(b'x'*65537)
        with self.assertRaises(ValueError):modo.autenticar(self.data(),'Test')
