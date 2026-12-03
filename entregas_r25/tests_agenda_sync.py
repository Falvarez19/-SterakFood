from unittest.mock import patch
from django.test import SimpleTestCase, TestCase, Client
from django.urls import reverse
from uuid import uuid4
from .contact_decision import decide, digest
from .contact_sync import replace, snapshot, validate_value
from .models import Contacto, ContactSyncBase
from .contact_client import cycle

A = {'nombre':'Ana', 'direccion':'Calle 10', 'piso_depto':''}
B = {**A, 'direccion':'Calle 20'}
C = {**A, 'direccion':'Calle 30'}
KEY = '1123456789'

class DecisionTests(SimpleTestCase):
    def test_new(self):
        self.assertEqual(decide(A,None,None),'push')
        self.assertEqual(decide(None,A,None),'pull')
    def test_initial_difference(self):
        self.assertEqual(decide(A,B,None),'conflict')
    def test_edit(self):
        self.assertEqual(decide(B,A,digest(A)),'push')
        self.assertEqual(decide(A,B,digest(A)),'pull')
    def test_simultaneous(self):
        self.assertEqual(decide(B,C,digest(A)),'conflict')
    def test_deletion(self):
        self.assertEqual(decide(A,None,digest(A)),'conflict')
        self.assertEqual(decide(None,A,digest(A)),'conflict')
    def test_allowlist(self):
        with self.assertRaises(ValueError): validate_value({**A,'secret':'x'})

class FakeRemote:
    def __init__(self, rows): self.data = dict(rows)
    def rows(self): return dict(self.data)
    def put(self,key,expected,value):
        if self.data.get(key) != expected: raise ValueError('Conflict')
        self.data[key]=value

class AgendaTests(TestCase):
    def test_remote_cas(self):
        self.assertTrue(replace(KEY,None,A))
        self.assertTrue(replace(KEY,None,A))
        self.assertFalse(replace(KEY,None,B))
        self.assertEqual(snapshot()[KEY],A)
    def test_push_then_pull(self):
        i=uuid4(); r=FakeRemote({}); replace(KEY,None,A)
        self.assertEqual(cycle(r,i)['push'],1)
        r.data[KEY]=B
        self.assertEqual(cycle(r,i)['pull'],1)
        self.assertEqual(snapshot()[KEY],B)
    def test_conflict_keeps_both(self):
        i=uuid4(); r=FakeRemote({KEY:A}); replace(KEY,None,A); cycle(r,i)
        replace(KEY,A,B);r.data[KEY]=C
        self.assertEqual(cycle(r,i)['conflict'],1)
        self.assertEqual(snapshot()[KEY],B);self.assertEqual(r.data[KEY],C)
        self.assertTrue(ContactSyncBase.objects.get(installation=i,telefono=KEY).conflict)
    def test_local_delete_not_restored(self):
        i=uuid4();r=FakeRemote({KEY:A});replace(KEY,None,A);cycle(r,i)
        Contacto.objects.all().delete();cycle(r,i)
        self.assertFalse(Contacto.objects.exists())
    def test_endpoint_denies_public(self):
        response=self.client.post(reverse('desktop6c:contactos_r25'),{'schema':1,'action':'snapshot'},content_type='application/json')
        self.assertEqual(response.status_code,403)
    def test_endpoint_cas(self):
        with patch('entregas_r25.contact_api.authorize',return_value=uuid4()), patch('entregas_r25.contact_api.lock_contacts'):
            url=reverse('desktop6c:contactos_r25')
            body={'schema':1,'action':'put','phone':KEY,'expected':None,'value':A}
            self.assertEqual(self.client.post(url,body,content_type='application/json').status_code,200)
            body['value']=B
            self.assertEqual(self.client.post(url,body,content_type='application/json').status_code,409)
            result=self.client.post(url,{'schema':1,'action':'snapshot'},content_type='application/json')
            self.assertEqual(result.json()['rows'][KEY],A)
            self.assertIn('no-store',result['Cache-Control'])
