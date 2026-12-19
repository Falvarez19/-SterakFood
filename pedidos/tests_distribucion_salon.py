"""Configuración de plano sin tocar Pedido, pagos, impresoras o comanda."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import requests
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from pedidos.salon_layout import _validar
from pedidos.models import DistribucionSalon, Pedido, RespaldoMesasLocal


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

    def test_ids_visibles_deben_ser_distintos_dentro_del_rango(self):
        for lista in ([30, 30], [0, 34], [34, 201], [True, 34], [34], '30-34'):
            with self.subTest(lista=lista), self.assertRaises(ValueError):
                _validar({'modo': 'cuadros', 'mesas': {'__config__': {'cantidad': 2, 'visibles': lista}}})

    def test_valida_numeros_repetidos_en_seleccion_no_consecutiva(self):
        datos = {'modo': 'cuadros', 'mesas': {
            '__config__': {'cantidad': 2, 'visibles': [34, 178]},
            '34': {'x': 4, 'y': 8, 'forma': 'redonda', 'numero_visible': 178},
        }}
        with self.assertRaisesMessage(ValueError, 'mismo número visible'):
            _validar(datos)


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

    def test_tamano_compartido_y_cliente_anterior(self):
        data = {'version': 0, 'modo': 'cuadros', 'mesas': {},
                'tamano_numeradas': 'grande', 'tamano_nombradas': 'compacto'}
        response = self.client.post(self.url, json.dumps(data), content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['tamano_numeradas'], 'grande')
        self.assertEqual(response.json()['tamano_nombradas'], 'grande')
        old = {'version': response.json()['version'], 'modo': 'plano', 'mesas': {}}
        self.assertEqual(self.client.post(self.url, json.dumps(old), content_type='application/json').status_code, 200)
        meta = self.client.get(self.url).json()
        self.assertEqual((meta['tamano_numeradas'], meta['tamano_nombradas']), ('grande', 'grande'))
        old['version'] = meta['version']
        old['tamano_numeradas'] = 'invalido'
        self.assertEqual(self.client.post(self.url, json.dumps(old), content_type='application/json').status_code, 400)

    def test_configuracion_previa_con_tamanos_distintos_usa_el_de_mesas_numeradas(self):
        row = DistribucionSalon.objects.create(pk=1, tamano_numeradas='mediano', tamano_nombradas='grande')
        respuesta = self.client.get(self.url).json()
        self.assertEqual((respuesta['tamano_numeradas'], respuesta['tamano_nombradas']), ('mediano', 'mediano'))
        datos = {'version': row.version, 'modo': 'cuadros', 'mesas': {},
                 'tamano_numeradas': 'compacto', 'tamano_nombradas': 'grande'}
        self.assertEqual(self.client.post(self.url, json.dumps(datos), content_type='application/json').status_code, 200)
        row.refresh_from_db()
        self.assertEqual((row.tamano_numeradas, row.tamano_nombradas), ('compacto', 'compacto'))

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

    def test_guarda_seleccion_y_orden_sin_borrar_comandas(self):
        from catalogo_r25.data import read, validate

        seleccion = [34, 30, 43, 55, 88, 120, 178, 199]
        cuenta = RespaldoMesasLocal.objects.create(pk=1, version=4, datos={'11': {'items': [{'cantidad': 1}]}})
        datos = {
            'version': 0, 'modo': 'cuadros', 'mesas': {
                '__config__': {'cantidad': len(seleccion), 'visibles': seleccion},
                '34': {'forma': 'redonda', 'x': 12, 'y': 55, 'etiqueta': 'Freddy'},
                '11': {'forma': 'rectangular', 'x': 15, 'y': 18, 'etiqueta': 'Ventana'},
            },
        }
        respuesta = self.client.post(self.url, datos, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200)
        plano = read('plano', 1)
        validate('plano', plano)
        self.assertEqual(plano['mesas']['__config__']['visibles'], seleccion)
        self.assertEqual(plano['mesas']['11']['etiqueta'], 'Ventana')
        self.assertEqual(plano['mesas']['34']['numero_visible'], 34)

        salon = self.client.get(reverse('pedidos:salon'))
        self.assertEqual(salon.context['mesas'][:len(seleccion)], seleccion)
        self.assertEqual(salon.context['mesas_visibles'], set(seleccion))
        self.assertEqual(salon.context['cantidad_mesas_inicial'], len(seleccion))
        self.assertContains(salon, 'data-mesa="11"')
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.datos, {'11': {'items': [{'cantidad': 1}]}})

    def test_editor_muestra_controles_para_cuadros(self):
        r=self.client.get(reverse('pedidos:configuracion_operativa'))
        self.assertContains(r,'data-sf-modo-editor="cuadros"')
        self.assertContains(r,'Nombre opcional')
        self.assertContains(r, 'Ocultar mesa seleccionada')
        self.assertContains(r, '30-43, 50-70, 88-99, 110-130, 178-199')
        self.assertContains(r,'data-sf-solo-plano')


@override_settings(STERAK_DESKTOP_MODE=True, DESKTOP_FOODTRUCK_OFFLINE=False,
                   SM_LOCAL_MODE=True, DESKTOP_INSTALL_NAME='Buffet Club San Martín')
class PlanoVinculadoDesktopTests(TestCase):
    def setUp(self):
        from desktop6c.models import DesktopLink
        data_dir = TemporaryDirectory()
        self.addCleanup(data_dir.cleanup)
        # Los tests usan el mismo almacén local y candado que el instalador.
        configuracion = self.settings(DATA_DIR=Path(data_dir.name))
        configuracion.enable()
        self.addCleanup(configuracion.disable)
        DesktopLink.objects.create(server_url='https://buffetclubsm.com.ar',
                                   web_instance_id=uuid4(), token_ciphertext='fixture')
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.plano = {'status': 'ok', 'version': 11, 'modo': 'cuadros', 'mesas': {
            '__config__': {'cantidad': 3, 'visibles': [178, 34, 50]},
            '34': {'x': 8, 'y': 12, 'forma': 'redonda', 'etiqueta': 'Mesa de ensayo', 'numero_visible': 61},
        }}

    @patch('pedidos.salon_layout._remoto')
    def test_salon_lee_orden_nombre_y_codigo_y_conserva_copia_offline(self, remoto):
        respaldo = RespaldoMesasLocal.objects.create(pk=1, version=2, datos={'1': {'items': [{'cantidad': 1}]}})
        remoto.side_effect = [(self.plano, 200), requests.ConnectionError()]
        url = reverse('pedidos:salon')
        online = self.client.get(url)
        self.assertEqual(online.context['mesas'][:3], [178, 34, 50])
        self.assertEqual(online.context['plano_inicial']['mesas']['34']['numero_visible'], 61)
        self.assertContains(online, 'Panel web')
        offline = self.client.get(url)
        self.assertEqual(offline.context['mesas'][:3], [178, 34, 50])
        self.assertEqual(DistribucionSalon.objects.get().version, 11)
        respaldo.refresh_from_db()
        self.assertEqual(respaldo.datos, {'1': {'items': [{'cantidad': 1}]}})

    @patch('pedidos.salon_layout._remoto')
    def test_editor_envia_a_la_web_y_conserva_el_plano_si_falla_internet(self, remoto):
        remoto.side_effect = [(self.plano, 200), (self.plano, 200), requests.ConnectionError()]
        url = reverse('pedidos:salon_layout_api')
        self.assertEqual(self.client.get(url).json()['sincronizacion'], 'neon')
        r = self.client.post(url, self.plano, content_type='application/json')
        self.assertEqual(r.json()['sincronizacion'], 'neon')
        self.assertEqual(remoto.call_args.args, ('POST', self.plano))
        self.assertEqual(self.client.post(url, self.plano, content_type='application/json').status_code, 503)
        self.assertEqual(DistribucionSalon.objects.get().version, 11)

    @patch('desktop6c.views.clean_server_url', side_effect=lambda url: url)
    def test_panel_web_abre_el_mismo_central_para_cada_acceso(self, validar_servidor):
        url = reverse('desktop6c:panel_web')
        for consulta, pagina in (('', 'pedidos:panel_control'), ('?vista=foodtruck', 'pedidos:caja_foodtruck')):
            self.assertRedirects(self.client.get(url + consulta), 'https://buffetclubsm.com.ar' + reverse(pagina),
                                 fetch_redirect_response=False)


@override_settings(STERAK_DESKTOP_MODE=False)
class PermisosPlanoDesktop(TestCase):
    def setUp(self):
        from uuid import uuid4
        from desktop6c.models import WebInstallation, DesktopAccessToken, DesktopRegisteredDevice
        self.inst = WebInstallation.objects.create(pk=1)
        self.dev = uuid4()
        self.token = DesktopAccessToken.objects.create(label='Caja autorizada', token_hash='a' * 64)
        self.reg = DesktopRegisteredDevice.objects.create(
            device_uid=self.dev, installation_id=self.inst.instance_id, label='Caja autorizada', token=self.token)
        self.url = reverse('pedidos:desktop_layout_api')
        self.headers = {'HTTP_X_STERAK_DEVICE': str(self.dev),
                        'HTTP_X_STERAK_INSTALLATION': str(self.inst.instance_id)}

    def consultar(self, metodo='get', **headers):
        from unittest.mock import patch
        from desktop6c.api import _authenticate
        from django.db import connection
        with patch('desktop6c.api._authenticate', return_value=self.token), patch.object(connection, 'vendor', 'postgresql'):
            if metodo == 'post':
                return self.client.post(self.url, json.dumps({'version': 0, 'modo': 'cuadros',
                    'mesas': {'1': {'x': 1, 'y': 2, 'forma': 'redonda', 'etiqueta': 'VIP'}}}),
                    content_type='application/json', **headers)
            return self.client.get(self.url, **headers)

    def test_registrado_puede_guardar_plano_sin_piloto_de_cobro(self):
        from django.test import RequestFactory
        from desktop6e.cobros_6f12f import _identidad, RechazoCobro
        self.assertEqual(self.consultar(**self.headers).status_code, 200)
        self.assertEqual(self.consultar('post', **self.headers).status_code, 200)
        self.assertEqual(DistribucionSalon.objects.get(pk=1).mesas['1']['etiqueta'], 'VIP')
        with self.assertRaises(RechazoCobro):
            _identidad(RequestFactory().get('/', **self.headers), self.token)

    def test_revocado_y_otra_instalacion_no_acceden(self):
        from django.utils import timezone
        from uuid import uuid4
        self.assertEqual(self.consultar(**{**self.headers, 'HTTP_X_STERAK_INSTALLATION': str(uuid4())}).status_code, 403)
        self.assertEqual(self.consultar(**{**self.headers, 'HTTP_X_STERAK_DEVICE': str(uuid4())}).status_code, 403)
        self.reg.revoked_at = timezone.now()
        self.reg.save(update_fields=['revoked_at'])
        self.assertEqual(self.consultar('post', **self.headers).status_code, 403)
        self.assertFalse(DistribucionSalon.objects.exists())
