"""Pruebas con datos ficticios, firmas reales y dobles de proveedores; nunca red externa."""
import base64
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.db import connection, connections, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopLink, DesktopRegisteredDevice, RemoteObjectMap, WebInstallation
from desktop6c.security import token_hash
from desktop6e.models import WebSharedSalon, Desktop6f12ManagedDevice, Desktop6eDevice
from pedidos.models import Categoria, Configuracion, DetallePedido, Pedido, Producto, PuntoVenta
from sterak_entitlements_client import canonical_json
from .authorization import allowed, save_snapshot, refresh_web
from .models import Article, CancellationReview, Movement, Purchase, StockEvent, StockState, WhatsAppEvent
from .models import WhatsAppDraft, WhatsAppReply
from .stock import StockConflict, record, register_sale, register_cancellation, event_digest, merge, wire
from .whatsapp import create_table, process_event, parse_order


def make_article(code='COLA'):
    key = uuid4()
    record('article', {'id': str(key), 'version': 0, 'code': code, 'name': 'Coca Cola', 'category': 'Bebidas',
        'unit': 'unidad', 'minimum': '3', 'cost': '150', 'active': True}, 'prueba')
    record('movement', {'article': str(key), 'kind': 'entrada', 'quantity': '20', 'reference': 'Inicial'}, 'prueba')
    return Article.objects.get(pk=key)


@override_settings(STERAK_6F12E_PILOTO=False, STERAK_6F12F_R52_DESKTOP=False, STERAK_DESKTOP_MODE=False)
class ModuleTests(TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.project = str(uuid4())
        self.public = base64.urlsafe_b64encode(self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        self.patch = patch.dict(os.environ, {'STERAK_MODULE_PROJECT_ID': self.project, 'STERAK_MODULE_PUBLIC_KEY': self.public,
                    'STERAK_MODULE_MANAGE_URL': 'https://manage.example.test', 'STERAK_MODULE_PROJECT_CREDENTIAL': 'testing-only'})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.authorize()
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.article = make_article()
        self.category = Categoria.objects.create(nombre='Bebidas')
        self.product = Producto.objects.create(nombre='Coca-Cola', categoria=self.category, precio=1000, codigo_rapido='10')
        self.other = Producto.objects.create(nombre='Hamburguesa', categoria=self.category, precio=3000, codigo_rapido='11')
        self.point = PuntoVenta.objects.create(slug='menu', nombre='Buffet', telefono='')
        self.product.puntos_venta.add(self.point)
        self.other.puntos_venta.add(self.point)
        record('link', {'article': str(self.article.pk), 'product_id': self.product.pk, 'factor': '2', 'version': 0, 'active': True}, 'prueba')

    def document(self, enabled=True, permissions=None, project=None, issued=None):
        issued = int(time.time()) if issued is None else issued
        payload = {'version':1, 'project_id': project or self.project, 'issued_at': issued, 'refresh_after': issued+900, 'modules': {
            'sterak-stock': {'enabled': enabled, 'permissions': permissions if permissions is not None else ['stock.read','stock.write','stock.suppliers'],
                             'online_until':issued+900, 'offline_until':issued+172800},
            'whatsapp': {'enabled':enabled, 'permissions':['whatsapp.send','whatsapp.receive'], 'online_until':issued+900, 'offline_until':issued},
        }}
        return {'payload':payload, 'signature':base64.urlsafe_b64encode(self.key.sign(canonical_json(payload))).decode()}

    def authorize(self, enabled=True, permissions=None):
        save_snapshot(self.project, self.public, self.document(enabled, permissions), online=True)

    @patch("sterak_modules.views.manage_request")
    def test_dashboard_support_uses_server_credentials_and_csrf(self, send):
        from django.test import Client
        endpoint = reverse('sterak_modules:support')
        self.assertEqual(Client().get(endpoint).status_code, 403)
        self.assertEqual(Client().post(endpoint, {'text': 'Hola'}).status_code, 403)
        self.client.handler.enforce_csrf_checks = True
        self.assertEqual(self.client.post(endpoint, {'text': 'Hola'}).status_code, 403)
        send.assert_not_called()
        self.client.handler.enforce_csrf_checks = False
        self.authorize(enabled=False)
        send.return_value = (200, {'messages': []})
        self.assertEqual(self.client.get(endpoint).json(), {'messages': []})
        key = str(uuid4())
        result = self.client.post(endpoint, {'text': ' Ayuda ', 'client': 'otro'}, HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(result.status_code, 200)
        send.assert_called_with('POST', 'support/', body={'text': 'Ayuda'}, key=key)
        self.assertEqual(self.client.post(endpoint, {'text': 'Hola'}).status_code, 400)
        with self.settings(STERAK_DESKTOP_MODE=True):
            self.assertEqual(self.client.get(endpoint).status_code, 403)

    @patch("sterak_modules.views.manage_request")
    def test_my_plan_is_owner_only(self, send):
        from django.contrib.auth import get_user_model
        endpoint = reverse('sterak_modules:my_plan')
        self.assertEqual(self.client.get(endpoint).status_code, 302)
        self.assertEqual(self.client.post(endpoint, {'kind': 'plan', 'id': '3', 'amount': '1'}).status_code, 403)
        send.assert_not_called()
        self.client.force_login(get_user_model().objects.create_superuser('owner-plan', 'owner@example.test', 'test-only'))
        send.return_value = (200, {'available': False, 'offers': [], 'active': []})
        self.assertContains(self.client.get(endpoint), 'Mi plan')
        self.assertNotContains(self.client.get(endpoint), 'Pagar con Mercado Pago')
        send.return_value = (200, {'checkout': 'https://www.mercadopago.com.ar/checkout/test'})
        reply = self.client.post(endpoint, {'kind': 'module', 'id': '3', 'amount': '1000.00'})
        self.assertEqual(reply.status_code, 302)
        self.assertEqual(reply.url, 'https://www.mercadopago.com.ar/checkout/test')
        send.assert_called_with('POST', 'billing/', body={'kind': 'module', 'id': 3, 'amount': '1000.00'})

    @patch('sterak_modules.views.manage_request')
    def test_owner_can_authorize_or_cancel_subscription(self, send):
        from django.contrib.auth import get_user_model
        endpoint = reverse('sterak_modules:my_plan')
        self.client.force_login(get_user_model().objects.create_superuser('monthly', 'owner@example.test', 'test-only'))
        item = {'id': 4, 'name': 'Stock', 'kind': 'module', 'monthly': '5000.00', 'until': None}
        send.return_value = (200, {'available': True, 'offers': [item], 'active': []})
        self.assertContains(self.client.get(endpoint), 'Autorizar débito mensual')
        send.return_value = (200, {'checkout': 'https://www.mercadopago.com.ar/subscriptions/test'})
        self.assertEqual(self.client.post(endpoint, {'id': '4', 'kind': 'module', 'monthly': '5000.00',
                                                    'subscribe': '1', 'email': 'buyer@example.test'}).status_code, 302)
        send.assert_called_with('POST', 'billing/', body={'kind': 'module', 'id': 4, 'monthly': '5000.00',
                                                          'email': 'buyer@example.test', 'until': ''})
        send.return_value = (200, {'cancelled': True})
        self.assertEqual(self.client.post(endpoint, {'cancel': 'test-id'}).status_code, 302)
        send.assert_called_with('POST', 'billing/', body={'cancel': 'test-id'})

    def plan(self, *slugs):
        payload = self.document(enabled=False)['payload']
        payload['plan_controlled'] = True
        for key, permission in [('carta', 'carta.use'), ('pedidos', 'pedidos.use'), ('salon-pos', 'salon.use'),
                                ('proveedores', 'suppliers.use'), ('qr-mesa', 'qr.mesa')]:
            payload['modules'][key] = {'enabled': key in slugs, 'permissions': [permission],
                                      'online_until': payload['issued_at'] + 900,
                                      'offline_until': payload['issued_at'] + 3600}
        signature = base64.urlsafe_b64encode(self.key.sign(canonical_json(payload))).decode()
        save_snapshot(self.project, self.public, {'payload': payload, 'signature': signature}, online=True)

    def test_panel_refreshes_before_signed_expiry(self):
        from django.core.cache import cache
        from django.test import Client
        from .models import ModuleAuthorization

        endpoint = reverse('sterak_modules:plan_revision')
        self.assertEqual(Client().get(endpoint).status_code, 403)
        # Ambas autorizaciones se emiten en el mismo segundo para evitar una baja obsoleta.
        with patch('sterak_modules.authorization.time.time', return_value=int(time.time())):
            self.plan('carta')
            carta = ModuleAuthorization.objects.get(pk=1).document
            self.plan('carta', 'salon-pos')
            full = ModuleAuthorization.objects.get(pk=1).document
        before = self.client.get(endpoint).json()['revision']
        self.assertTrue(before)
        self.assertEqual(self.client.get(reverse('pedidos:panel_control')).context['sterak_plan_revision'], before)
        with patch('sterak_modules.authorization.manage_request', return_value=(200, carta)) as send:
            cache.delete('sterak-modules-dashboard-refresh')
            with patch('sterak_modules.authorization.time.time', return_value=full['payload']['issued_at'] + 4):
                current = self.client.get(endpoint)
                self.assertNotEqual(current.json()['revision'], before)
                self.assertEqual(self.client.get(reverse('pedidos:salon')).status_code, 403)
                send.assert_called_once_with('GET', 'modules/')
        self.assertIn('no-store', current['Cache-Control'])

    def test_carta_solo_consulta_y_pedidos_pausados(self):
        config, _ = Configuracion.objects.get_or_create(pk=1)
        config.buffet_habilitado = True
        config.save()
        self.plan('carta')
        url = reverse('pedidos:inicio') + '?puesto=menu'
        add = reverse('pedidos:agregar_al_carrito', args=[self.product.pk]) + '?puesto=menu'
        response = self.client.get(url)
        self.assertFalse(response.context['buffet_habilitado'])
        self.assertNotContains(response, 'class="btn-agregar"')
        self.assertEqual(self.client.post(add).status_code, 403)
        self.plan('carta', 'salon-pos')
        self.assertTrue(self.client.get(url).context['buffet_habilitado'])
        config.buffet_habilitado = False
        config.save()
        response = self.client.get(url)
        self.assertFalse(response.context['buffet_habilitado'])
        self.assertNotContains(response, 'class="btn-agregar"')
        self.assertNotContains(response, 'id="carrito-sidebar"')

    def test_carta_sola_oculta_operacion_y_bloquea_accesos(self):
        self.plan('carta')
        url = reverse('pedidos:panel_control')
        panel = self.client.get(url)
        self.assertContains(panel, 'Cambiar precios de la carta')
        for item in ('btn-tab-pedidos', 'btn-tab-caja', 'tab-pedidos', 'tab-caja', 'Para llevar',
                     'Salón POS', 'Cajas por mostrador', 'Pedidos web pausados', 'Borrar historial'):
            self.assertNotContains(panel, item)
        self.assertEqual(self.client.get(url + '?fragmento=pedidos').status_code, 403)
        prices = self.client.get(reverse('pedidos:panel_menu_ventana') + '?modo=precios')
        self.assertContains(prices, 'Volver al panel')
        self.assertNotContains(prices, 'Solo Salón')
        self.assertEqual(self.client.get(reverse('pedidos:caja_mostrador', args=['menu'])).status_code, 403)
        self.assertEqual(self.client.post(reverse('pedidos:pedidos_para_llevar')).status_code, 403)
        self.assertEqual(self.client.get(reverse('pedidos:panel_menu_ventana') + '?catalogo=salon').status_code, 403)
        self.assertEqual(self.client.post(reverse('pedidos:actualizar_configuracion'),
                                          {'campo': 'buffet_habilitado', 'valor': '1'}).status_code, 403)

    @patch.dict(os.environ, {'SF_DELIVERY_ENABLED': '1', 'RESTAURANT_WHATSAPP': '+54 9 11 2345 6789'})
    def test_carta_y_pedidos_permite_retiro_y_delivery_sin_mesas(self):
        self.plan('carta', 'pedidos')
        config, _ = Configuracion.objects.get_or_create(pk=1)
        config.buffet_habilitado = True
        config.save()
        url = reverse('pedidos:inicio') + '?puesto=menu'
        response = self.client.get(url)
        self.assertContains(response, 'value="mostrador"')
        self.assertContains(response, 'value="domicilio"')
        self.assertNotContains(response, 'value="mesa"')
        add = reverse('pedidos:agregar_al_carrito', args=[self.product.pk]) + '?puesto=menu'
        self.assertEqual(self.client.post(add).json()['status'], 'ok')
        data = {'tipo_pago': 'efectivo', 'tipo_entrega': 'mesa', 'numero_mesa': '52',
                'nombre_cliente': 'Prueba', 'telefono_cliente': '11 2345 6789',
                'revision': self.client.get(reverse('pedidos:ver_carrito')).json()['revision']}
        checkout = reverse('pedidos:procesar_pedido')
        self.assertEqual(self.client.post(checkout, data).status_code, 403)
        self.assertFalse(Pedido.objects.exists())
        for modo in ('domicilio', 'mostrador'):
            if modo == 'mostrador':
                self.assertEqual(self.client.post(add).json()['status'], 'ok')
                data['revision'] = self.client.get(reverse('pedidos:ver_carrito')).json()['revision']
            data.update(tipo_entrega=modo, numero_mesa='', direccion='Calle 123')
            reply = self.client.post(checkout, data)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(Pedido.objects.get(pk=reply.json()['pedido_id']).tipo_entrega, modo)

    @patch.dict(os.environ, {'SF_DELIVERY_ENABLED': '1'})
    def test_entregas_web_por_negocio_y_carrito_anterior(self):
        from django.contrib.auth import get_user_model
        from entregas_r25.models import PreferenciasEntrega

        self.plan('carta', 'pedidos')
        Configuracion.objects.update_or_create(pk=1, defaults={'buffet_habilitado': True})
        owner = get_user_model().objects.create_superuser('entregas', password=None)
        editor = self.client
        editor.force_login(owner)
        settings_url = reverse('marca:configurar')
        self.assertContains(editor.get(settings_url), 'id="sf5f-tab-entregas"')
        self.assertEqual(editor.post(settings_url, {'seccion_negocio': 'entregas', 'retiro_web': '1'}).status_code, 302)
        menu = reverse('pedidos:inicio') + '?puesto=menu'
        response = editor.get(menu)
        self.assertContains(response, 'value="mostrador"')
        self.assertNotContains(response, 'value="domicilio"')
        add = reverse('pedidos:agregar_al_carrito', args=[self.product.pk]) + '?puesto=menu'
        self.assertEqual(editor.post(add).json()['status'], 'ok')
        checkout = reverse('pedidos:procesar_pedido')
        data = {'tipo_pago': 'efectivo', 'nombre_cliente': 'Prueba', 'telefono_cliente': '11 2345 6789',
                'revision': editor.get(reverse('pedidos:ver_carrito')).json()['revision']}
        self.assertEqual(editor.post(checkout, {**data, 'tipo_entrega': 'domicilio'}).status_code, 409)
        editor.post(settings_url, {'seccion_negocio': 'entregas', 'domicilio_web': '1'})
        response = editor.get(menu)
        self.assertNotContains(response, 'value="mostrador"')
        self.assertContains(response, 'value="domicilio"')
        for mode in ('mostrador', 'para_llevar'):
            self.assertEqual(editor.post(checkout, {**data, 'tipo_entrega': mode}).status_code, 409)
        editor.post(settings_url, {'seccion_negocio': 'entregas', 'domicilio_web': '1', 'retiro_web': '1'})
        response = editor.get(menu)
        self.assertContains(response, 'value="mostrador"')
        self.assertContains(response, 'value="domicilio"')
        editor.post(settings_url, {'seccion_negocio': 'entregas'})
        self.assertNotContains(editor.get(menu), 'form-checkout')
        self.assertEqual(editor.post(add).status_code, 409)
        self.assertFalse(Pedido.objects.exists())
        self.plan('carta')
        self.assertNotContains(editor.get(settings_url), 'id="sf5f-tab-entregas"')
        self.assertEqual(editor.post(settings_url, {'seccion_negocio': 'entregas', 'retiro_web': '1'}).status_code, 403)
        self.assertFalse(PreferenciasEntrega.objects.get(pk=1).retiro)
        self.assertFalse(PreferenciasEntrega.objects.get(pk=1).domicilio)
        self.plan('carta', 'salon-pos', 'qr-mesa')
        from pedidos.views import modalidades_web
        from sterak_modules.authorization import operational_access
        access = operational_access(editor.get(menu).wsgi_request)
        self.assertEqual(modalidades_web(access, Configuracion.objects.get(pk=1), 'menu', {'cuenta': 1}), {'mesa'})

    def test_carta_y_pedidos_blocks_salon_and_allows_direct_sale(self):
        self.plan('carta', 'pedidos')
        panel = self.client.get(reverse('pedidos:panel_control'))
        self.assertContains(panel, 'Para llevar')
        self.assertContains(panel, 'btn-tab-pedidos')
        self.assertContains(panel, 'Cambiar precios de la carta')
        self.assertNotContains(panel, 'Salón POS')
        for name in ['pedidos:salon', 'pedidos:configuracion_operativa', 'sterak_modules:qr_mesas',
                     'pedidos:impresoras_unificadas', 'pedidos:catalogo_salon_api']:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.assertContains(self.client.get(reverse('pedidos:caja_mostrador', args=['menu'])), 'Nuevo pedido para llevar')
        endpoint = reverse('pedidos:pedidos_para_llevar') + '?puesto=menu'
        data = {'solicitud_id': str(uuid4()), 'cliente': 'Prueba', 'pago': 'efectivo',
                'items': [{'producto_id': self.product.pk, 'cantidad': 1}]}
        result = self.client.post(endpoint, data, content_type='application/json')
        self.assertEqual(result.status_code, 201, result.content)
        order = Pedido.objects.get(pk=result.json()['pedido_id'])
        self.assertEqual(order.punto_venta, self.point)
        self.assertFalse(order.impreso_caja)
        state = reverse('pedidos:estado_para_llevar', args=[order.pk])
        for status in ('listo', 'entregado'):
            self.assertEqual(self.client.post(state, {'estado': status}, content_type='application/json').status_code, 200)
        self.plan('carta', 'salon-pos')
        self.assertEqual(self.client.get(reverse('pedidos:salon')).status_code, 200)
        self.assertEqual(self.client.get(reverse('sterak_modules:qr_mesas')).status_code, 403)
        self.plan('carta', 'salon-pos', 'qr-mesa')
        self.assertEqual(self.client.get(reverse('sterak_modules:qr_mesas') + '?mesa=1').status_code, 200)
        self.plan()
        self.assertEqual(self.client.post(endpoint, data, content_type='application/json').status_code, 403)

    def test_suppliers_without_inventory(self):
        self.plan('carta', 'proveedores')
        url = reverse('sterak_modules:stock')
        self.assertEqual(self.client.get(url+'?tab=inventory').status_code, 403)
        self.assertContains(self.client.get(url+'?tab=purchases'), 'Importe total')
        action = reverse('sterak_modules:stock_action')
        self.assertEqual(self.client.post(action, {'action': 'article'}).status_code, 403)
        supplier = str(uuid4())
        self.client.post(action, {'action': 'supplier', 'request_id': supplier, 'name': 'Prueba',
                                  'active': 'on', 'tab': 'suppliers'})
        purchase = str(uuid4())
        self.client.post(action, {'action': 'purchase', 'request_id': purchase, 'supplier': supplier,
                                  'reference': 'A-1', 'total': '1234.50', 'tab': 'purchases'})
        self.client.post(action, {'action': 'payment', 'request_id': str(uuid4()), 'purchase': purchase,
                                  'amount': '200.50', 'tab': 'payments'})
        from .models import Purchase
        self.assertEqual(Purchase.objects.get(pk=purchase).balance, Decimal('1034.00'))
        self.assertEqual(self.client.post(action, {'action': 'receive', 'purchase': purchase}).status_code, 403)
        self.plan('carta')
        self.assertEqual(self.client.get(url+'?tab=suppliers').status_code, 403)
        self.assertEqual(Purchase.objects.get(pk=purchase).balance, Decimal('1034.00'))

    def test_backend_permissions_and_disabling_keeps_data(self):
        url = reverse('sterak_modules:stock')
        for tab in ('inventory','movements','suppliers','purchases','payments','alerts'):
            result = self.client.get(url+'?tab='+tab)
            self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get(url+'?edit=invalido').status_code, 404)
        self.authorize(permissions=['stock.read'])
        self.assertEqual(self.client.get(url+'?tab=suppliers').status_code, 403)
        self.assertEqual(self.client.post(reverse('sterak_modules:stock_action'), {'action':'article'}).status_code, 403)
        self.authorize(False)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(Article.objects.get(pk=self.article.pk).quantity, 20)
        self.assertTrue(Movement.objects.exists())

    def test_bad_signature_other_project_expiry_and_revocation(self):
        with self.assertRaises(ValueError):
            save_snapshot(self.project, self.public, self.document(project=str(uuid4())), online=True)
        doc = self.document()
        doc['payload']['modules']['sterak-stock']['permissions'] = ['stock.admin']
        with self.assertRaises(ValueError):
            save_snapshot(self.project, self.public, doc, online=True)
        self.assertFalse(allowed('stock.read', now=int(time.time())+172801))
        with patch('sterak_modules.authorization.manage_request', return_value=(401, {})):
            refresh_web(force=True)
        self.assertFalse(allowed('stock.read'))

    def test_local_authorization_survives_disconnect_and_is_bound_to_installation(self):
        installation = uuid4()
        StockState.objects.update_or_create(pk=1, defaults={'installation': installation})
        link = DesktopLink.objects.create(server_url='https://shop.example.test', web_instance_id=installation, token_ciphertext='test')
        with override_settings(STERAK_DESKTOP_MODE=True):
            self.assertTrue(allowed('stock.write'))
            self.assertFalse(allowed('whatsapp.send'))
            link.web_instance_id = uuid4()
            link.save(update_fields=['web_instance_id'])
            self.assertFalse(allowed('stock.read'))

    def test_pos_charge_once_linked_only_and_no_history_dependency(self):
        data = {'mesa':'5', 'tipo_pago':'efectivo', 'operacion_id':str(uuid4()), 'items':[
            {'producto_id':self.product.pk,'codigo':'10','precio':1000,'cantidad':3},
            {'producto_id':self.other.pk,'codigo':'11','precio':3000,'cantidad':1}]}
        url = reverse('pedidos:cobrar_mesa_salon')
        for _ in range(2):
            result = self.client.post(url, data, content_type='application/json')
            self.assertEqual(result.status_code, 200, result.content)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity, 14)
        self.assertEqual(Movement.objects.filter(kind='venta').count(), 1)
        Pedido.objects.update(archivado_ventas=True)
        self.assertEqual(Movement.objects.filter(kind='venta').count(), 1)

    def test_manual_movements_recount_and_cancellation_physical_decision(self):
        article = str(self.article.pk)
        record('movement', {'article':article,'kind':'recuento','quantity':'17','expected':'20','reference':'Contado'}, 'test')
        with self.assertRaises(StockConflict):
            record('movement', {'article':article,'kind':'recuento','quantity':'18','expected':'20','reference':'Desactualizado'}, 'test')
        register_cancellation('Anulación mesa 3', uuid4(), [(self.product.pk, 2)])
        review = CancellationReview.objects.get()
        self.assertEqual(review.quantity, 4)
        record('review_cancel', {'review':str(review.pk),'quantity':'2','returned':True,'reference':'Volvió'}, 'test')
        record('review_cancel', {'review':str(review.pk),'quantity':'2','returned':False,'reference':'Se preparó'}, 'test')
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity, 15)
        review.refresh_from_db()
        self.assertEqual(review.remaining, 0)

    def test_takeaway_and_qr_payment_capture_only_confirmed(self):
        response = self.client.post(reverse('pedidos:pedidos_para_llevar'), {'solicitud_id':str(uuid4()),
            'pago':'pendiente','items':[{'producto_id':self.product.pk,'cantidad':2}]}, content_type='application/json')
        self.assertEqual(response.status_code,201,response.content)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,20)
        pk=response.json()['pedido_id']
        response=self.client.post(reverse('pedidos:cobrar_para_llevar',args=[pk]),{'pago':'efectivo'},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        order=Pedido.objects.create(estado='pendiente',tipo_pago='mercadopago',tipo_entrega='mostrador',total=1000,punto_venta=self.point)
        DetallePedido.objects.create(pedido=order,producto=self.product,cantidad=1,precio_unitario=1000)
        from pedidos.pagos_seguros_r23 import _acreditar_pedido
        self.assertEqual(_acreditar_pedido(order.pk,'prueba-qr',Decimal(1000))[1],200)
        self.assertEqual(_acreditar_pedido(order.pk,'prueba-qr',Decimal(1000))[1],200)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,14)
        self.assertEqual(Movement.objects.filter(kind='venta').count(),2)

    def test_desktop_sale_translates_catalog_ids_and_queues_once(self):
        installation=uuid4()
        StockState.objects.update_or_create(pk=1,defaults={'installation':installation})
        DesktopLink.objects.create(server_url='https://shop.example.test',web_instance_id=installation,token_ciphertext='test')
        RemoteObjectMap.objects.create(kind='producto',remote_id=self.product.pk,local_id=self.other.pk)
        order=Pedido.objects.create(estado='listo',tipo_pago='efectivo',tipo_entrega='mesa',total=3000)
        DetallePedido.objects.create(pedido=order,producto=self.other,cantidad=1,precio_unitario=3000)
        with override_settings(STERAK_DESKTOP_MODE=True):
            register_sale(order)
            register_sale(order)
        self.assertEqual(StockEvent.objects.filter(kind='sale',status='pending').count(),1)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,18)

    def test_machine_api_rejects_cross_installation_and_retries_same_event(self):
        if connection.vendor != 'postgresql':
            self.skipTest('Receptor persistente exige PostgreSQL.')
        web=WebInstallation.objects.get_or_create(pk=1)[0]
        raw='test-token-'+'a'*35
        token=DesktopAccessToken.objects.create(label='Caja',token_hash=token_hash(raw))
        device=DesktopRegisteredDevice.objects.create(device_uid=uuid4(),installation_id=web.instance_id,label='Caja',token=token)
        headers={'HTTP_AUTHORIZATION':'Bearer '+raw,'HTTP_X_STERAK_DEVICE':str(device.device_uid),
                 'HTTP_X_STERAK_INSTALLATION':str(web.instance_id)}
        url=reverse('sterak_modules:stock_api')
        bad={**headers,'HTTP_X_STERAK_INSTALLATION':str(uuid4())}
        self.assertEqual(self.client.get(url,**bad).status_code,403)
        snapshot=self.client.get(reverse('sterak_modules:authorization_api'),**headers).json()
        self.assertEqual(snapshot['project'],self.project)
        data={'uid':str(uuid4()),'sequence':None,'kind':'movement','payload':{'article':str(self.article.pk),'kind':'entrada','quantity':'2','reference':'PC'},
              'actor':'local','occurred_at':timezone.now().isoformat()}
        data['digest']=event_digest(data['kind'],data['payload'])
        for _ in range(2):
            response=self.client.post(url,data,content_type='application/json',**headers)
            self.assertEqual(response.status_code,200,response.content)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,22)
        self.assertEqual(self.client.get(url+'?after=0',**headers).json()['events'][-1]['uid'],data['uid'])

    def test_supplier_purchase_reception_and_partial_payments_idempotent(self):
        supplier, purchase, request = uuid4(), uuid4(), uuid4()
        record('supplier', {'id':str(supplier),'version':0,'name':'Mayorista','active':True}, 'test')
        record('purchase', {'id':str(purchase),'supplier':str(supplier),'reference':'R1',
            'lines':[{'article':str(self.article.pk),'quantity':'4','price':'200'}]}, 'test')
        record('receive', {'purchase':str(purchase)}, 'test', uid=request)
        record('receive', {'purchase':str(purchase)}, 'test', uid=request)
        with self.assertRaises(StockConflict):
            record('receive', {'purchase':str(purchase)}, 'test')
        record('payment', {'purchase':str(purchase),'amount':'300','reference':'Transferencia'}, 'test')
        with self.assertRaises(StockConflict):
            record('payment', {'purchase':str(purchase),'amount':'600'}, 'test')
        self.assertEqual(Purchase.objects.get(pk=purchase).balance, 500)
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity, 24)
        self.assertEqual(self.article.cost, 200)

    def test_offline_pending_merge_duplicate_and_conflict(self):
        seq = StockState.objects.get(pk=1).cursor
        article = str(self.article.pk)
        with override_settings(STERAK_DESKTOP_MODE=True):
            pending = record('movement', {'article':article,'kind':'recuento','quantity':'18','expected':'20','reference':'offline'}, 'local')
            remote = {'uid':str(uuid4()),'sequence':seq+1,'kind':'movement','payload':{'article':article,'kind':'salida','quantity':'3','reference':'web'},
                      'actor':'web','occurred_at':timezone.now().isoformat()}
            remote['digest'] = event_digest(remote['kind'], remote['payload'])
            merge([remote])
            self.article.refresh_from_db()
            pending.refresh_from_db()
            self.assertEqual(self.article.quantity, 17)
            self.assertEqual(pending.status, 'conflict')
            with self.assertRaises(StockConflict):
                merge([remote])
            local = record('movement', {'article':article,'kind':'entrada','quantity':'2','reference':'offline'}, 'local')
            data = wire(local)
            data['sequence'] = seq+2
            merge([data])
            self.article.refresh_from_db()
            self.assertEqual(self.article.quantity, 19)
            self.assertEqual(StockEvent.objects.get(pk=local.pk).status, 'confirmed')

    def test_desktop_sync_recovery_preserves_optimistic_movement(self):
        from .stock_sync import sync_desktop
        installation=uuid4()
        StockState.objects.update_or_create(pk=1, defaults={'installation':installation})
        link=DesktopLink.objects.create(server_url='https://shop.example.test',web_instance_id=installation,token_ciphertext='test')
        Desktop6eDevice.objects.create()
        cursor=StockState.objects.get(pk=1).cursor
        remote=[]
        def request(method, server, path, headers, body=None):
            if path.endswith('/authorization/'):
                return 200,{'installation':str(installation),'project':self.project,'public_key':self.public,'document':self.document()}
            if method=='GET':
                after=int(path.split('after=')[1])
                return 200,{'installation':str(installation),'events':[event for event in remote if event['sequence']>after],'more':False}
            event=dict(body, sequence=cursor+1)
            remote.append(event)
            return 200, {'event':event}
        with override_settings(STERAK_DESKTOP_MODE=True):
            event=record('movement',{'article':str(self.article.pk),'kind':'entrada','quantity':'3','reference':'offline'},'PC')
            with patch('sterak_modules.stock_sync._datos_vinculo',return_value=(link,link.server_url,'test')), patch('sterak_modules.stock_sync._request',side_effect=request):
                sync_desktop()
                sync_desktop()
            self.assertEqual(StockEvent.objects.get(pk=event.pk).status,'confirmed')
            self.article.refresh_from_db()
            self.assertEqual(self.article.quantity,23)
            self.assertEqual(len(remote),1)

    def test_csv_import_and_export(self):
        from .stock import import_articles
        raw='codigo;nombre;categoria;unidad;minimo;costo;cantidad\nL01;Leche;Bebidas;litro;2;500;6\n'.encode('utf-8-sig')
        self.assertEqual(import_articles(raw, 'test'),1)
        self.assertEqual(Article.objects.get(code='L01').quantity,6)
        with self.assertRaises(StockConflict):
            import_articles(raw,'test')
        response=self.client.get(reverse('sterak_modules:stock_export'))
        self.assertContains(response,'L01')

    def test_whatsapp_parser_validates_catalog_and_ambiguity(self):
        items = parse_order('Hola, quiero dos Coca-Colas y tres hamburguesas sin cebolla', [self.product,self.other])
        self.assertEqual([line['quantity'] for line in items], [2,3])
        self.assertEqual(items[1]['note'], 'Sin cebolla')
        with self.assertRaises(ValueError):
            parse_order('quiero 2 productos inventados', [self.product])
        with self.assertRaises(ValueError):
            parse_order('2 coca', [self.product, self.product])

    @override_settings(STERAK_WEB_MESAS_COMPARTIDAS=True)
    def test_whatsapp_session_confirmation_replay_and_disconnected_pos(self):
        if connection.vendor != 'postgresql':
            self.skipTest('El salón compartido exige PostgreSQL.')
        account, device = uuid4(), uuid4()
        installation = WebInstallation.objects.get_or_create(pk=1)[0].instance_id
        managed = Desktop6f12ManagedDevice.objects.create(device_id=device, installation_id=installation,
            token_label='ensayo', activated=True, last_seen_at=timezone.now())
        state = WebSharedSalon.objects.create(pk=1, datos={'5':{'pos_id': str(account),'items':[], '_sf12e_device':str(device)}})
        table, token = create_table('5')
        def message(text, sender='5491112345678'):
            return WhatsAppEvent.objects.create(id=uuid4(), provider_id=str(uuid4()), sender=sender, text=text, received_at=timezone.now())
        bind = message('MESA '+token)
        process_event(bind.pk)
        attacker = message('MESA '+token, '5491199999999')
        process_event(attacker.pk)
        table.refresh_from_db()
        self.assertEqual(table.sender, bind.sender)
        event = message('quiero dos Coca-Colas y tres hamburguesas sin cebolla')
        process_event(event.pk)
        draft = WhatsAppDraft.objects.get(table=table)
        self.assertEqual(Pedido.objects.count(), 0)
        confirm = message('CONFIRMAR '+draft.code)
        managed.last_seen_at = timezone.now()-timedelta(minutes=5)
        managed.save(update_fields=['last_seen_at'])
        process_event(confirm.pk)
        self.assertEqual(Pedido.objects.count(), 0)
        confirm.refresh_from_db()
        self.assertEqual(confirm.state,'pending')
        managed.last_seen_at=timezone.now()
        managed.save(update_fields=['last_seen_at'])
        process_event(confirm.pk)
        process_event(confirm.pk)
        self.assertEqual(Pedido.objects.count(),1)
        self.assertEqual(Pedido.objects.get().total,11000)
        self.assertEqual(DetallePedido.objects.count(),2)
        pending=self.client.get(reverse('pedidos:api_pedidos_pendientes')).json()['pedidos']
        self.assertIn(Pedido.objects.get().pk,[item['id'] for item in pending])
        state.refresh_from_db()
        from desktop6e.bidirectional_client_6f12e import _ocupadas
        normalized = _ocupadas(state.datos)
        self.assertEqual(len(normalized['5']['items']),2)
        self.assertTrue(all(item['origen']=='whatsapp' and item['detalle_id'] for item in normalized['5']['items']))
        from pedidos.anulaciones_remotas import validar_cambio_cuentas
        from desktop6e.web_shared_salon_6f12d import ConflictoWeb
        with self.assertRaises(ConflictoWeb):
            validar_cambio_cuentas(state.datos, {})
        from desktop6e.cobros_6f12f import _cobrar
        payment={'schema':1,'installation_id':str(installation),'device_id':str(device),'operacion_id':str(uuid4()),
                 'mesa':'5','expected_version':state.version,'tipo_pago':'efectivo','total_esperado':'11000.00'}
        closed=_cobrar(payment,installation,device)
        self.assertEqual(_cobrar(payment,installation,device)['pedido_id'],closed['pedido_id'])
        draft.refresh_from_db()
        self.assertEqual(draft.paid_order_id,closed['pedido_id'])
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,16)
        from pedidos.ventas_jornada import ventas_registradas
        self.assertEqual(ventas_registradas().count(),1)
        self.assertEqual(ventas_registradas().get().total,11000)
        state.refresh_from_db()
        state.datos={'5':{'pos_id':str(uuid4()),'items':[]}}
        state.save(update_fields=['datos'])
        process_event(message('2 Coca-Cola').pk)
        self.assertEqual(WhatsAppDraft.objects.count(),1)

    def test_whatsapp_transport_ack_and_outbound_idempotency(self):
        from .whatsapp import collect, send_replies, poll_replies, reply
        uid=uuid4(); remote_id=uuid4()
        incoming={'id':str(uid),'type':'message','received_at':timezone.now().isoformat(),
                  'data':{'event':{'id':'wamid.test','from':'5491112345678','type':'text','text':{'body':'Hola'}}}}
        calls=[]
        def transport(method,path,**kwargs):
            calls.append((method,path,kwargs))
            if path=='whatsapp/events/': return 200,{'events':[incoming]}
            if path=='whatsapp/events/ack/': return 200,{}
            if path=='whatsapp/messages/': return 202,{'id':str(remote_id),'state':'queued'}
            return 200,{'id':str(remote_id),'state':'sent','delivery_status':'delivered','error':''}
        with patch('sterak_modules.whatsapp.manage_request', side_effect=transport), patch.dict(os.environ,{'STERAK_WHATSAPP_TEMPLATE_CLARIFY':'clarify_test'}):
            collect(); collect()
            self.assertEqual(WhatsAppEvent.objects.filter(pk=uid).count(),1)
            incoming_event=WhatsAppEvent.objects.get(pk=uid)
            reply(incoming_event,'clarify','Escaneá un QR.')
            reply(incoming_event,'clarify','Escaneá un QR.')
            send_replies(); send_replies(); poll_replies()
        messages=[call for call in calls if call[1]=='whatsapp/messages/']
        self.assertEqual(len(messages),1)
        self.assertEqual(WhatsAppReply.objects.get(event_id=uid).state,'delivered')

    @override_settings(STERAK_WEB_MESAS_COMPARTIDAS=True)
    def test_whatsapp_web_charge_uses_original_order_once(self):
        if connection.vendor != 'postgresql':
            self.skipTest('El salón compartido exige PostgreSQL.')
        account=uuid4()
        state=WebSharedSalon.objects.create(pk=1,datos={'6':{'pos_id':str(account),'items':[]}})
        with patch.dict(os.environ,{'STERAK_WHATSAPP_NUMBER':'5491100000000'}):
            qr_response=self.client.post(reverse('sterak_modules:whatsapp'),{'mesa':'6'})
            self.assertContains(qr_response,'data:image/png;base64,')
        table, token=create_table('6')
        def message(text):
            event=WhatsAppEvent.objects.create(id=uuid4(),provider_id=str(uuid4()),sender='5491112345678',text=text,received_at=timezone.now())
            process_event(event.pk)
        message('MESA '+token)
        message('dos Coca-Colas')
        draft=WhatsAppDraft.objects.get(table=table)
        message('CONFIRMAR '+draft.code)
        draft.refresh_from_db(); state.refresh_from_db()
        payload={'mesa':'6','tipo_pago':'efectivo','operacion_id':str(uuid4()),'cuenta_pos_id':str(account),
                 'web_shared_version':state.version,'items':state.datos['6']['items']}
        for _ in range(2):
            result=self.client.post(reverse('pedidos:cobrar_mesa_salon'),payload,content_type='application/json')
            self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(Pedido.objects.count(),1)
        self.assertEqual(Pedido.objects.get(pk=draft.order_id).estado,'entregado')
        self.article.refresh_from_db()
        self.assertEqual(self.article.quantity,16)


class ConcurrentStockTests(TransactionTestCase):
    def test_two_sales_same_event_and_distinct_sale_updates(self):
        if connection.vendor != 'postgresql':
            self.skipTest('La concurrencia de servidor se comprueba en PostgreSQL.')
        article = make_article()
        uid, barrier = uuid4(), Barrier(2)
        data = {'reference':'venta prueba','lines':[{'article':str(article.pk),'quantity':'3'}]}
        def send(event_id):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                record('sale',data,'test',uid=event_id)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=[executor.submit(send,uid) for _ in range(2)]
            for result in results: result.result(timeout=20)
        article.refresh_from_db()
        self.assertEqual(article.quantity,17)
        barrier=Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=[executor.submit(send,uuid4()) for _ in range(2)]
            for result in results: result.result(timeout=20)
        article.refresh_from_db()
        self.assertEqual(article.quantity,11)
