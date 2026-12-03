from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase, Client, override_settings
from django.urls import reverse
from pedidos.models import Pedido
from .models import Contacto, Entrega
from .service import phone_key, validate, save_order, fee

class DeliveryValidation(SimpleTestCase):
    def test_phone(self):
        self.assertEqual(phone_key('+54 9 11 2345-6789'),'1123456789')
        self.assertEqual(phone_key('11 2345 6789'),'1123456789')
        for invalid in ('123','abc','+54 9 11 2345 6789 ext 2'):
            with self.assertRaises(ValueError):phone_key(invalid)
    def test_address_required(self):
        with self.assertRaises(ValueError):validate({},'domicilio')
    def test_pickup_ignores_address(self):
        self.assertEqual(validate({'direccion':'x'},'retiro')['direccion'],'')
    @patch.dict('os.environ',{'SF_DELIVERY_ENABLED':'1'})
    def test_free_delivery_explicit(self):
        self.assertEqual(validate({'direccion':'Calle 123'},'domicilio',public=True)['envio'],Decimal('0'))
    @patch.dict('os.environ',{'SF_DELIVERY_ENABLED':''})
    def test_disabled_delivery(self):
        with self.assertRaises(ValueError):validate({'direccion':'Calle 123'},'domicilio',public=True)
    @patch.dict('os.environ',{'SF_DELIVERY_ENABLED':'1'})
    def test_server_fee(self):
        self.assertEqual(validate({'direccion':'Calle 123','envio':1500},'domicilio',public=True)['envio'],Decimal('0'))

class DeliveryDirectory(TestCase):
    def setUp(self):
        self.p=Pedido.objects.create(nombre_cliente='Ana',telefono_cliente='1123456789',tipo_entrega='para_llevar')
        save_order(self.p,validate({'direccion':'San Martín 123','piso_depto':'2 B'},'domicilio'),remember=True)
    def test_lookup_requires_staff(self):
        self.assertEqual(self.client.post(reverse('pedidos:r25_contacto'),{'telefono':'1123456789'}).status_code,403)
    def test_lookup_csrf(self):
        c=Client(enforce_csrf_checks=True);s=c.session;s['dashboard_auth']=True;s.save()
        self.assertEqual(c.post(reverse('pedidos:r25_contacto'),{'telefono':'1123456789'}).status_code,403)
    def test_staff_lookup(self):
        s=self.client.session;s['dashboard_auth']=True;s.save()
        r=self.client.post(reverse('pedidos:r25_contacto'),{'telefono':'+54 9 11 2345 6789'})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['cliente']['direccion'],'San Martín 123')
        self.assertIn('no-store',r['Cache-Control'])
    def test_pickup_preserves_address(self):
        p=Pedido.objects.create(nombre_cliente='Ana',telefono_cliente='1123456789')
        save_order(p,validate({},'retiro'),remember=True)
        self.assertEqual(Contacto.objects.get().direccion,'San Martín 123')
        self.assertEqual(Contacto.objects.count(),1)
    def test_public_does_not_overwrite_directory(self):
        p=Pedido.objects.create(nombre_cliente='Otro',telefono_cliente='1123456789')
        save_order(p,validate({'direccion':'Otra 123'},'domicilio'),remember=False)
        self.assertEqual(Contacto.objects.get().nombre,'Ana')
