"""Configuración de plano sin tocar Pedido, pagos, impresoras o comanda."""
import json
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from pedidos.salon_layout import _validar
from pedidos.models import DistribucionSalon, Pedido


class Validacion(SimpleTestCase):
    def test_acepta_200_mesas_distintas(self):
        modo,mesas=_validar({'modo':'plano','mesas':{
            str(i):{'x':i%90,'y':i%90,'forma':'redonda'} for i in range(1,201)}})
        self.assertEqual(len(mesas),200)
        self.assertEqual(modo,'plano')

    def test_rechaza_coordenadas_y_numeros_invalidos(self):
        casos=[{'0':{'x':3,'y':4,'forma':'redonda'}},
               {'201':{'x':3,'y':4,'forma':'redonda'}},
               {'01':{'x':3,'y':4,'forma':'redonda'}},
               {'1':{'x':True,'y':4,'forma':'redonda'}},
               {'1':{'x':91,'y':4,'forma':'redonda'}},
               {'1':{'x':3,'y':4,'forma':'triangular'}}]
        for mesas in casos:
            with self.subTest(mesas=mesas),self.assertRaises(ValueError):
                _validar({'modo':'plano','mesas':mesas})


@override_settings(STERAK_DESKTOP_MODE=False)
class PantallaDeConfiguracion(TestCase):
    def setUp(self):
        session=self.client.session
        session['dashboard_auth']=True
        session.save()
        self.url=reverse('pedidos:salon_layout_api')

    def test_guardar_y_leer_plano_no_cambia_ventas(self):
        antes=Pedido.objects.count()
        data={'version':0,'modo':'plano',
              'mesas':{'5':{'x':22,'y':48,'forma':'rectangular'}}}
        r=self.client.post(self.url,data=json.dumps(data),content_type='application/json')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['version'],1)
        consulta=self.client.get(self.url).json()
        self.assertEqual(consulta['mesas']['5']['x'],22)
        self.assertEqual(consulta['modo'],'plano')
        self.assertEqual(Pedido.objects.count(),antes)

    def test_cas_no_pisa_configuracion_ajena(self):
        a={'version':0,'modo':'plano', 'mesas':{'5':{'x':2,'y':3,'forma':'redonda'}}}
        b={'version':0,'modo':'plano', 'mesas':{'5':{'x':10,'y':40,'forma':'redonda'}}}
        self.assertEqual(self.client.post(self.url,json.dumps(a),content_type='application/json').status_code,200)
        self.assertEqual(self.client.post(self.url,json.dumps(b),content_type='application/json').status_code,409)
        self.assertEqual(DistribucionSalon.objects.get(pk=1).mesas['5']['x'],2)

    def test_sin_sesion_no_modifica_nada(self):
        self.client.logout()
        r=self.client.post(self.url,data=json.dumps({'version':0,'modo':'plano','mesas':{}}),content_type='application/json')
        self.assertEqual(r.status_code,403)
        self.assertFalse(DistribucionSalon.objects.exists())

    def test_guardar_nombre_en_cuadros_y_cambiar_a_plano(self):
        antes=Pedido.objects.count()
        data={'version':0,'modo':'cuadros','mesas':{
            '__config__':{'cantidad':3,'modo':'cuadros','tema_menu':'oscuro'},
            '1':{'x':5,'y':5,'forma':'redonda','numero_visible':10,'etiqueta':'VIP'},
            '2':{'x':14,'y':5,'forma':'redonda','numero_visible':20,'etiqueta':'Terraza'},
            '3':{'x':24,'y':5,'forma':'rectangular','numero_visible':30,'etiqueta':''}}}
        r=self.client.post(self.url,json.dumps(data),content_type='application/json')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['mesas']['1']['etiqueta'],'VIP')
        data['version']=r.json()['version']
        data['modo']='plano'
        data['mesas']['__config__']['modo']='plano'
        r=self.client.post(self.url,json.dumps(data),content_type='application/json')
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['modo'],'plano')
        self.assertEqual(r.json()['mesas']['1']['numero_visible'],10)
        self.assertEqual(Pedido.objects.count(),antes)

    def test_editor_muestra_controles_para_cuadros(self):
        r=self.client.get(reverse('pedidos:configuracion_operativa'))
        self.assertContains(r,'data-sf-modo-editor="cuadros"')
        self.assertContains(r,'Nombre opcional')
        self.assertContains(r,'data-sf-solo-plano')
