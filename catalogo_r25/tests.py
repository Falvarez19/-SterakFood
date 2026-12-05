from django.test import SimpleTestCase,TestCase,override_settings,RequestFactory
from unittest.mock import patch
from .decision import decide
from . import data as D
from .models import Binding,Receipt
from .api import catalog
import uuid

class DecisionTests(SimpleTestCase):
    def test_initial_equal(self):self.assertEqual(decide({'p':1},{'p':1},None,None,False),'equal')
    def test_local_new(self):self.assertEqual(decide({'p':1},None,None,None,False),'create_remote')
    def test_remote_new(self):self.assertEqual(decide(None,{'p':1},None,None,False),'create_local')
    def test_initial_different(self):self.assertEqual(decide(1,2,None,None,False),'conflict')
    def test_local_edit(self):self.assertEqual(decide(2,1,1,1,True),'push')
    def test_web_edit(self):self.assertEqual(decide(1,2,1,1,True),'pull')
    def test_concurrent(self):self.assertEqual(decide(2,3,1,1,True),'conflict')
    def test_deletion(self):self.assertEqual(decide(None,1,1,1,True),'conflict')
    def test_same_change(self):self.assertEqual(decide(2,2,1,1,True),'equal')
    def test_desktop_refuses_api(self):
        with override_settings(STERAK_DESKTOP_MODE=True):self.assertEqual(catalog(RequestFactory().get('/')).status_code,404)
    def test_bad_color(self):
        row=D.MarcaNegocio(); data={f:getattr(row,f) for f in D.BRAND}; data['color_principal']='url(evil)'
        with self.assertRaises(ValueError):D.validate('marca',data)
    def test_bad_image_digest(self):
        with self.assertRaises(ValueError):D.validate_blob('foto',{'sha':'a'},b'x')

class LocalDataTests(TestCase):
    def test_product_remote_mapping(self):
        c=D.Categoria.objects.create(nombre='Prueba categoria R25'); p=D.PuntoVenta.objects.create(nombre='Prueba R25',slug='prueba-r25',telefono='123')
        Binding.objects.create(kind='categoria',local_id=c.pk,remote_id=1001);Binding.objects.create(kind='puesto',local_id=p.pk,remote_id=1002)
        v={'nombre':'Prueba producto R25','codigo_rapido':'R25','descripcion':'','precio':'120.00','disponible':True,'en_promocion':False,'orden':0,'categoria_id':1001,'puestos':[1002],**{f:'' for f in D.OPTIONS}}
        pk=D.apply('producto',None,v,local=True)
        self.assertEqual(D.read('producto',pk,True),v)
        with self.assertRaises(ValueError):D.apply('producto',None,v,local=True)
        with self.assertRaises(ValueError):
            D.apply('producto',None,v,local=True,remote_import=2002)
        Binding.objects.create(kind='producto',local_id=pk,remote_id=2001)
        second=D.apply('producto',None,v,local=True,remote_import=2002)
        self.assertNotEqual(second,pk)
        self.assertEqual(D.read('producto',second,True),v)
    def test_no_unmapped_product(self):
        c=D.Categoria.objects.create(nombre='No mapeada');p=D.Producto.objects.create(nombre='Local',categoria=c,precio=10)
        with self.assertRaises(D.MissingMapping):D.read('producto',p.pk,True)
    def test_receipt_id_unique(self):
        op=uuid.uuid4();Receipt.objects.create(pk=op,device=uuid.uuid4(),digest='a'*64,result={'remote_id':5})
        self.assertEqual(Receipt.objects.get(pk=op).result['remote_id'],5)
