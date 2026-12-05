"""Sin I/O de producción: habilitación directa y anti-reapertura por venta real."""
import hashlib
import json
from uuid import uuid4
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from desktop6e.cobros_6f12f import _disponible_r53
from desktop6e.bidirectional_client_6f12e import _merge


class ActivacionDirecta(SimpleTestCase):
    def setUp(self):
        self.device = str(uuid4())

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=True)
    def test_cobros_directos_solo_si_servidor_habilitado(self):
        with patch('desktop6e.cobros_6f12f._disponible', return_value=True):
            self.assertTrue(_disponible_r53(self.device, '1'))
            self.assertTrue(_disponible_r53(self.device, '99'))
            self.assertTrue(_disponible_r53(self.device, '200'))
            self.assertFalse(_disponible_r53(self.device, '201'))
            self.assertFalse(_disponible_r53(self.device, '00'))
            self.assertFalse(_disponible_r53(self.device, '07'))
            self.assertFalse(_disponible_r53(self.device, 'abc'))
        with patch('desktop6e.cobros_6f12f._disponible', return_value=False):
            self.assertFalse(_disponible_r53(self.device, '99'))

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=False)
    def test_sin_activacion_sigue_piloto_original(self):
        with patch('desktop6e.cobros_6f12f._disponible', return_value=True), \
             patch('desktop6e.cobros_6f12f._piloto_r53', return_value=(self.device,'99')):
            self.assertTrue(_disponible_r53(self.device,'99'))
            self.assertFalse(_disponible_r53(self.device,'10'))
            self.assertFalse(_disponible_r53(str(uuid4()),'99'))


class MesasCobradasNoSeReabren(SimpleTestCase):
    def setUp(self):
        self.equipo=str(uuid4())
        self.cuenta={'mozo_id':None,'mozo_nombre':'Ana','total':30000.0,
          '_sf12e_device':self.equipo,
          'items':[{'producto_id':194,'codigo':'11','nombre':'Bife',
                    'precio':30000.0,'cantidad':1,'seleccionado':False,'cant_pagar':1}]}
        digest=hashlib.sha256(json.dumps(self.cuenta,sort_keys=True,
              ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
        self.cierre={'mesa':'99','cuenta_hash':digest,'version':49}

    def test_cobro_confirmado_no_reabre_mesa_aun_si_sqlite_conserva_comanda(self):
        resultado=_merge({}, {'99':self.cuenta}, {}, self.equipo,
                         [self.cierre], 48, True)
        self.assertEqual(resultado,{})

    def test_un_cierre_de_version_vieja_no_borra_comanda_nueva(self):
        resultado=_merge({}, {'99':self.cuenta}, {}, self.equipo,
                         [self.cierre], 49, True)
        self.assertIn('99',resultado)

    def test_no_descarta_ediciones_pendientes_en_sqlite(self):
        resultado=_merge({}, {'99':self.cuenta}, {}, self.equipo,
                         [self.cierre], 48, False)
        self.assertIn('99',resultado)

    def test_cierre_de_otra_comanda_no_borra_mesa(self):
        nueva={**self.cuenta, 'total': 31000.0}
        resultado=_merge({}, {'99':nueva}, {}, self.equipo,
                         [self.cierre], 48, True)
        self.assertEqual(resultado['99'],nueva)

    def test_otra_mesa_se_conserva_en_el_merge(self):
        resultado=_merge({}, {'99':self.cuenta,'7':self.cuenta}, {}, self.equipo,
                         [self.cierre], 48, True)
        self.assertNotIn('99',resultado)
        self.assertIn('7',resultado)


class AcuseCentralTieneHuella(TestCase):
    def test_hash_del_cobro_idempotente_y_sin_doble_pedido(self):
        from pedidos.models import Categoria, Producto, Pedido
        from desktop6e.models import WebSharedSalon
        from desktop6e.cobros_6f12f import _cobrar
        from desktop6e.tests_contrato_cobro_atomico import solicitud
        i,d=uuid4(),uuid4()
        cat=Categoria.objects.create(nombre='Caja prueba')
        prod=Producto.objects.create(categoria=cat,nombre='Bife',codigo_rapido='11',precio='30000.00')
        WebSharedSalon.objects.create(pk=1,version=4,datos={'7':{
            '_sf12e_device':str(d),'mozo_nombre':'Ana',
            'items':[{'producto_id':prod.pk,'codigo':'11','nombre':'Bife','cantidad':1,'precio':30000.0}],
            'total':30000.0}})
        p=solicitud(i,d,total='30000.00',version=4)
        a=_cobrar(p,i,d)
        b=_cobrar(p,i,d)
        self.assertEqual(a['cuenta_hash'],b['cuenta_hash'])
        self.assertEqual(len(a['cuenta_hash']),64)
        self.assertEqual(a['device_id'],str(d))
        self.assertTrue(b['reintento'])
        self.assertEqual(Pedido.objects.count(),1)
