import base64
import json
from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch, MagicMock
import requests
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from . import modo_conciliacion as m

ID='49e8ed80-903c-4110-bab2-1c4a31ee8582'
REF='sf-test-'+'a'*32


def b64(raw):return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()
def integer(n):return b64(n.to_bytes((n.bit_length()+7)//8,'big'))
def encode(obj):return b64(json.dumps(obj,separators=(',',':')).encode())


class ModoConciliacionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        nums=cls.key.public_key().public_numbers()
        cls.jwks={'keys':[{'kid':'test','kty':'RSA','alg':'RS256','n':integer(nums.n),'e':integer(nums.e)}]}

    def setUp(self):
        self.event={'id':ID,'external_intention_id':REF,'status':'ACCEPTED','amount':500,'payment_recipient':'test-shop'}
        self.remote={'id':ID,'status':'ACCEPTED','transaction_data':{'payment_request_id':ID,'status':'APPROVED','amount':'500.000','payment_recipient':'test-shop'}}

    def signed(self,header=None):
        p=encode(header or {'alg':'RS256','kid':'test'});body=encode(self.event)
        sig=b64(self.key.sign((p+'.'+body).encode(),padding.PKCS1v15(),hashes.SHA256()))
        return {**self.event,'signature':{'protected':p,'payload':body,'signature':sig}}

    def verify(self,body):return m.verificar_firma(json.dumps(body).encode(),self.jwks)
    def reconcile(self):return m.conciliar(self.event,self.remote,ident=ID,referencia=REF,importe=Decimal('500'),destinatario='test-shop')

    def test_valid_signature(self):self.assertEqual(self.verify(self.signed()),self.event)
    def test_tampered_body(self):
        body=self.signed();body['amount']=501
        with self.assertRaises(ValueError):self.verify(body)
    def test_tampered_signature(self):
        body=self.signed();body['signature']['signature']=b64(b'x'*256)
        with self.assertRaises(ValueError):self.verify(body)
    def test_reject_none_and_unknown_key(self):
        for header in ({'alg':'none','kid':'test'},{'alg':'RS256','kid':'unknown'},{'alg':'RS256','kid':'test','jku':'https://invalid.example'}):
            with self.assertRaises(ValueError):self.verify(self.signed(header))
    def test_reject_ambiguous_json(self):
        with self.assertRaises(ValueError):m.parse(b'{"id":1,"id":2}')
    def test_reject_bool_number_substitution(self):
        self.event['amount']=1;body=self.signed();body['amount']=True
        with self.assertRaises(ValueError):self.verify(body)
    def test_matching_accepted(self):self.assertEqual(self.reconcile()['estado'],'PRUEBA_CONCILIADA')
    def test_rejected_refund_or_pending(self):
        for status in ('REJECTED','REFUNDED','PARTIAL_REFUND','PROCESSING'):
            self.remote['status']=status
            with self.assertRaises(ValueError):self.reconcile()
    def test_wrong_amount(self):
        self.remote['transaction_data']['amount']='501.00'
        with self.assertRaises(ValueError):self.reconcile()
    def test_wrong_recipient(self):
        self.event['payment_recipient']='other'
        with self.assertRaises(ValueError):self.reconcile()
    def test_wrong_reference(self):
        self.event['external_intention_id']='other'
        with self.assertRaises(ValueError):self.reconcile()
    def test_wrong_transaction_id(self):
        self.remote['transaction_data']['payment_request_id']='other'
        with self.assertRaises(ValueError):self.reconcile()
    def test_split_rejected(self):
        self.event['sub_payments']=[{'amount':500}]
        with self.assertRaises(ValueError):self.reconcile()
    @patch.object(m.requests,'get')
    def test_query_preprod_only(self,get):
        with self.assertRaises(ValueError):m.consultar({'entorno':'prod','api':'v2'},ID,'Test')
        get.assert_not_called()
        response=MagicMock();response.status_code=200;response.iter_content.return_value=[json.dumps(self.remote).encode()]
        get.return_value.__enter__.return_value=response
        data={'api':'v2','entorno':'preprod','access_token':'test-token-0123456789'}
        self.assertEqual(m.consultar(data,ID,'Test'),self.remote)
        self.assertEqual(get.call_args.args[0],m.PREPROD+'/v2/payment-requests/'+ID+'/data')
        self.assertFalse(get.call_args.kwargs['allow_redirects'])
    @patch.object(m.requests,'get',side_effect=requests.Timeout)
    def test_timeout(self,get):
        with self.assertRaises(ValueError):m.cargar_claves('Test')
        get.assert_called_once()
