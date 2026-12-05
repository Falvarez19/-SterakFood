"""Pruebas AppSec R23: sin conexiones reales ni datos de producción."""
from decimal import Decimal
from unittest.mock import patch, Mock
import hashlib
import hmac
import json

from django.test import TestCase, Client, override_settings
from django.urls import reverse
from pedidos.models import Producto, Categoria, Pedido, Configuracion
from pedidos.pagos_seguros_r23 import validar_linea


@override_settings(STERAK_DESKTOP_MODE=False, STERAK_6F12E_PILOTO=False,
                   STERAK_WEB_MESAS_COMPARTIDAS=False)
class AppSecR23Tests(TestCase):
    def setUp(self):
        cat = Categoria.objects.create(nombre='Comidas')
        self.prod = Producto.objects.create(categoria=cat, nombre='Milanesa',
            codigo_rapido='100', precio=Decimal('1000.00'), disponible=True)
        self.pedido = Pedido.objects.create(estado='pendiente', tipo_pago='mercadopago',
            total=Decimal('1000.00'), tipo_entrega='mostrador')
        Configuracion.objects.create(pk=1, salon_habilitado=True, buffet_habilitado=True)

    def auth(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()

    def test_panel_rechaza_anonimo(self):
        for name, args in [('agregar_producto', []), ('editar_producto',[self.prod.pk]),
            ('editar_precio',[self.prod.pk]), ('eliminar_producto',[self.prod.pk]),
            ('cambiar_disponibilidad',[self.prod.pk]), ('eliminar_pedido',[self.pedido.pk]),
            ('cambiar_estado_pedido',[self.pedido.pk,'listo'])]:
            with self.subTest(name=name):
                self.assertEqual(self.client.post(reverse('pedidos:'+name,args=args)).status_code,403)
        self.assertTrue(Producto.objects.filter(pk=self.prod.pk).exists())
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado,'pendiente')

    def test_panel_get_no_modifica_y_post_sin_csrf_denegado(self):
        self.auth()
        url=reverse('pedidos:eliminar_producto',args=[self.prod.pk])
        self.assertEqual(self.client.get(url).status_code,405)
        self.client.handler.enforce_csrf_checks=True
        self.assertEqual(self.client.post(url).status_code,403)
        self.assertTrue(Producto.objects.filter(pk=self.prod.pk).exists())

    def test_precio_negativo_o_no_finito_rechazado(self):
        self.auth()
        url=reverse('pedidos:editar_precio',args=[self.prod.pk])
        for precio in ('-1','NaN','Infinity','100000000','1.234'):
            self.assertEqual(self.client.post(url,{'precio':precio}).status_code,400)
        self.prod.refresh_from_db()
        self.assertEqual(self.prod.precio,Decimal('1000.00'))

    def test_modificador_falso_no_se_acepta(self):
        with self.assertRaises(ValueError):
            validar_linea(self.prod,{'cantidad':1,'variante':'Inventado (-999)'})
        self.prod.variantes='Común, Napolitana (+100)'
        self.prod.save()
        self.assertEqual(validar_linea(self.prod,{'cantidad':2,'variante':'Napolitana (+100)'})[2],Decimal('1100.00'))

    def test_checkout_revalida_carrito_y_no_guarda_parcial(self):
        ses=self.client.session
        ses['carrito']={'1':{'producto_id':self.prod.pk,'cantidad':1,'variante':'Inventado (-999)'}}
        ses.save()
        r=self.client.post(reverse('pedidos:procesar_pedido'),{'tipo_pago':'efectivo','tipo_entrega':'mostrador'})
        self.assertEqual(r.status_code,400,r.content)
        self.assertEqual(Pedido.objects.count(),1)

    def test_seguimiento_solo_sesion_propia(self):
        url=reverse('pedidos:seguimiento_pedido',args=[self.pedido.pk])
        self.assertEqual(self.client.get(url).status_code,404)
        s=self.client.session
        s['pedidos_propios_r23']=[self.pedido.pk]
        s.save()
        self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(Client().get(url).status_code,404)

    def test_precio_manipulado_en_salon_no_registra_venta(self):
        self.auth()
        data={'mesa':'1','tipo_pago':'efectivo','mozo':'Test','modo_fiscal':False,
              'operacion_id':'test-r23-precio-001',
              'items':[{'producto_id':self.prod.pk,'codigo':'100','nombre':'Milanesa','cantidad':1,'precio':'1.00'}]}
        r=self.client.post(reverse('pedidos:cobrar_mesa_salon'),json.dumps(data),content_type='application/json')
        self.assertEqual(r.status_code,400,r.content)
        self.assertEqual(Pedido.objects.count(),1)

    @patch.dict('os.environ',{'MP_WEBHOOK_SECRET':'solo-prueba','MP_ACCESS_TOKEN':'test-no-real','MP_COLLECTOR_ID':'456'})
    @patch('pedidos.pagos_seguros_r23.requests.get')
    def test_webhook_firma_monto_y_reintento(self,get):
        url=reverse('pedidos:webhook_mercadopago')+'?data.id=123'
        body=json.dumps({'type':'payment','data':{'id':'123'}})
        r=self.client.post(url,body,content_type='application/json')
        self.assertEqual(r.status_code,403)
        get.assert_not_called()
        rid='request-prueba'
        ts='1781009491'
        firma=hmac.new(b'solo-prueba',f'id:123;request-id:{rid};ts:{ts};'.encode(),hashlib.sha256).hexdigest()
        headers={'HTTP_X_REQUEST_ID':rid,'HTTP_X_SIGNATURE':f'ts={ts},v1={firma}'}
        respuesta=get.return_value.__enter__.return_value
        respuesta.status_code=200
        respuesta.content=b'{}'
        info={'id':123,'status':'approved','external_reference':str(self.pedido.pk),
              'transaction_amount':'1.00','currency_id':'ARS','collector_id':456,'live_mode':True}
        respuesta.json.return_value=info
        r=self.client.post(url,body,content_type='application/json',**headers)
        self.assertEqual(r.status_code,409,r.content)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado,'pendiente')
        info['transaction_amount']='1000.00'
        for _ in range(2):
            r=self.client.post(url,body,content_type='application/json',**headers)
            self.assertEqual(r.status_code,200,r.content)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado,'preparacion')
        self.assertEqual(self.pedido.mercado_pago_id,'123')
