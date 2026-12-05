"""R17.5B: pruebas sin hardware, ventas reales ni Neon."""
from decimal import Decimal
from uuid import uuid4
from unittest import SkipTest
from unittest.mock import patch
from django.apps import apps
from django.test import TestCase, override_settings

if not apps.is_installed('desktop6d'):
    raise SkipTest('Requiere SisPedidos.settings_desktop.')

from pedidos.models import Categoria, Producto, Pedido, DetallePedido, PedidoParaLlevar, ConfiguracionImpresorasPOS
from .models import AjustesDesktop6D, ImpresoraAdicional, ImpresionLocal6D
from .ruteo_r175b import crear_trabajos, bytes_congelados, guardar_ruteo
from . import printing

@override_settings(STERAK_DESKTOP_MODE=True)
class RuteoTests(TestCase):
    def setUp(self):
        self.comidas=Categoria.objects.create(nombre='Comidas')
        self.bebidas=Categoria.objects.create(nombre='Bebidas')
        self.cafe=Categoria.objects.create(nombre='Cafe')
        self.extra=ImpresoraAdicional.objects.create(nombre='Cafeteria',modo='windows',cola_windows='CAFE',ancho=58)
        self.aj=AjustesDesktop6D.objects.create(pk=1,ruteo_activo=True,rutas_categorias={
            str(self.bebidas.pk):'barra',str(self.cafe.pk):'extra:'+str(self.extra.pk)})
        self.cfg=ConfiguracionImpresorasPOS.objects.create(pk=1,cocina_modo='windows',cocina_windows='COCINA',barra_modo='windows',barra_windows='BARRA')
    def pedido(self,entrega='para_llevar'):
        p=Pedido.objects.create(tipo_entrega=entrega,estado='preparacion',tipo_pago='pendiente_para_llevar',total=30)
        PedidoParaLlevar.objects.create(pedido=p,solicitud_id=uuid4(),observaciones='SIN SAL')
        for cat,nombre in ((self.comidas,'MILANESA'),(self.bebidas,'GASEOSA'),(self.cafe,'LATTE')):
            prod=Producto.objects.create(categoria=cat,nombre=nombre,precio=10)
            DetallePedido.objects.create(pedido=p,producto=prod,cantidad=1,precio_unitario=10,
                variante_elegida='Especial (+500)',aviso_celiaco=nombre=='MILANESA')
        return p
    def jobs(self,p):
        return {j.destino:j for j in ImpresionLocal6D.objects.filter(referencia_id=p.pk,tipo='pedido')}
    def test_divide_y_no_duplica(self):
        p=self.pedido()
        self.assertEqual(crear_trabajos(p),3)
        self.assertEqual(crear_trabajos(p),0)
        printing._descubrir_trabajos()
        jobs=self.jobs(p)
        self.assertEqual(len(jobs),3)
        for dest,producto in [('cocina',b'MILANESA'),('barra',b'GASEOSA'),('extra:'+str(self.extra.pk),b'LATTE')]:
            raw=bytes_congelados(jobs[dest])
            self.assertIn(producto,raw)
            self.assertNotIn(b'+500',raw)
            self.assertNotIn(b'$10',raw)
            self.assertIn(b'SIN SAL',raw)
            for otro in [b'MILANESA',b'GASEOSA',b'LATTE']:
                if otro!=producto:self.assertNotIn(otro,raw)
        self.assertIn(b'CELIACO',bytes_congelados(jobs['cocina']))
    def test_salon_no_rutea(self):
        self.assertEqual(crear_trabajos(self.pedido('salon')),0)
    def test_apagado_conserva_cocina_legada(self):
        self.aj.ruteo_activo=False
        self.aj.save()
        p=self.pedido()
        self.assertEqual(crear_trabajos(p),0)
        printing._descubrir_trabajos()
        self.assertEqual(list(self.jobs(p)),['cocina'])
        self.assertEqual(self.jobs(p)['cocina'].comanda_b64,'')
    def test_cambio_regla_no_cambia_trabajo(self):
        p=self.pedido()
        crear_trabajos(p)
        antes={k:v.comanda_b64 for k,v in self.jobs(p).items()}
        guardar_ruteo({'ruteo_activo':'on'})
        self.assertEqual(crear_trabajos(p),0)
        self.assertEqual(antes,{k:v.comanda_b64 for k,v in self.jobs(p).items()})
    @patch('desktop6d.printing._send_windows')
    def test_finaliza_solo_todos_los_destinos(self,send):
        p=self.pedido();crear_trabajos(p)
        jobs=list(self.jobs(p).values())
        printing.procesar_una(jobs[0],self.cfg)
        p.refresh_from_db();self.assertFalse(p.impreso_caja)
        for job in jobs[1:]:printing.procesar_una(job,self.cfg)
        p.refresh_from_db();self.assertTrue(p.impreso_caja)
        self.assertEqual(send.call_count,3)
        printing.procesar_una(jobs[0],self.cfg)
        self.assertEqual(send.call_count,3)
    @patch('desktop6d.printing._send_windows',side_effect=printing.UncertainPrintError('incierto'))
    def test_incierto_no_repite(self,send):
        p=self.pedido();crear_trabajos(p)
        job=self.jobs(p)['cocina']
        printing.procesar_una(job,self.cfg)
        printing.procesar_una(job,self.cfg)
        job.refresh_from_db();self.assertEqual(job.estado,'incierto')
        self.assertEqual(send.call_count,1)
    def test_api_antigua_no_reconoce_ruteado(self):
        from django.urls import reverse
        p=self.pedido();crear_trabajos(p)
        sesion=self.client.session
        sesion['dashboard_auth']=True
        sesion.save()
        response=self.client.get(reverse('pedidos:api_pedidos_pendientes'))
        self.assertEqual(response.status_code,200,response.content)
        self.assertNotIn(p.pk,[pedido['id'] for pedido in response.json()['pedidos']])
        ack=self.client.post(reverse('pedidos:api_marcar_impreso',args=[p.pk]))
        self.assertEqual(ack.status_code,409)
        p.refresh_from_db()
        self.assertFalse(p.impreso_caja)
    def test_repara_finalizacion_sin_reimprimir(self):
        p=self.pedido();crear_trabajos(p)
        ImpresionLocal6D.objects.filter(referencia_id=p.pk).update(estado='enviado')
        printing._descubrir_trabajos()
        p.refresh_from_db();self.assertTrue(p.impreso_caja)
