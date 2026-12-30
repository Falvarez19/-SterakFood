
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Categoria, CheckoutPedido, Configuracion, Pedido, Producto, PuntoVenta
from .pagos_seguros_r23 import referencia_checkout


@override_settings(STERAK_DESKTOP_MODE=False)
@patch.dict('os.environ', {
    'RESTAURANT_WHATSAPP': '+54 9 11 2345 6789',
    'TICKETERA_PRINT_TOKEN': 'ensayo-sin-secretos',
    'MP_ACCESS_TOKEN': 'token-simulado', 'MP_COLLECTOR_ID': '456',
    'MP_WEBHOOK_SECRET': '', 'SF_MP_USE_VAULT': '0',
    'SF_MP_PAUSE_CHECKOUT': '0', 'SF_MP_CONFIRMACION_POR_API': '1',
})
class CheckoutOnlineTests(TestCase):
    def setUp(self):
        self.puesto = PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        para_comer = Categoria.objects.create(nombre='Platos')
        para_tomar = Categoria.objects.create(nombre='Bebidas')
        self.tostado = Producto.objects.create(nombre='Tostado', categoria=para_comer, precio='1250.00')
        self.gaseosa = Producto.objects.create(nombre='Gaseosa', categoria=para_tomar, precio='500.00')
        self.tostado.puntos_venta.add(self.puesto)
        self.gaseosa.puntos_venta.add(self.puesto)
        Configuracion.objects.create(pk=1, buffet_habilitado=True, descuento_efectivo_activo=False)
        self.panel = Client()
        sesion = self.panel.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.impresora = {'HTTP_X_TICKETERA_TOKEN': 'ensayo-sin-secretos', 'HTTP_X_TICKETERA_PROTOCOLO': '2'}

    def comprar(self, pago='efectivo', modalidad='mostrador', *, incluir_telefono=True):
        self.client.get(reverse('pedidos:inicio'), {'puesto': self.puesto.slug})
        for producto in [self.tostado, self.tostado, self.gaseosa]:
            r = self.client.post(reverse('pedidos:agregar_al_carrito', args=[producto.pk]),
                                 query_params={'puesto': self.puesto.slug})
            self.assertEqual(r.json()['status'], 'ok')
        carrito = self.client.get(reverse('pedidos:ver_carrito')).json()
        request = {'tipo_pago': pago, 'tipo_entrega': modalidad, 'numero_mesa': '14' if modalidad == 'mesa' else '',
                   'nombre_cliente': 'Cliente demostración',
                   'revision': carrito['revision'], 'total': '0.01'}
        if incluir_telefono:
            request['telefono_cliente'] = '11 2345 6789'
        r = self.client.post(reverse('pedidos:procesar_pedido'), request)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json(), request

    def estado(self, pedido, estado, cliente=None):
        return (cliente or self.panel).post(reverse('pedidos:cambiar_estado_pedido', args=[pedido, estado]),
                                            HTTP_X_REQUESTED_WITH='XMLHttpRequest')

    def cola(self):
        return {p['id']: p for p in self.panel.get(reverse('pedidos:api_pedidos_pendientes'),
                                                    **self.impresora).json()['pedidos']}

    @patch('sterak_modules.qr_mesas.allowed', return_value=False)
    @patch('desktop6e.web_shared_salon_6f12d.activo', return_value=True)
    def test_qr_mesa_fijo_con_activacion_y_cierre(self, compartido, permiso):
        from uuid import uuid4
        from desktop6e.models import WebSharedSalon
        from desktop6e.bidirectional_client_6f12e import _ocupadas
        from desktop6e.web_shared_salon_6f12d import ConflictoWeb
        from sterak_modules.models import MesaQR
        from sterak_modules.qr_mesas import proteger
        from desktop6e.cobros_6f12f import _cobrar
        from desktop6e.tests_contrato_cobro_atomico import solicitud
        from .ventas_jornada import ventas_registradas

        imprimir = reverse('sterak_modules:qr_mesas') + '?mesa=52'
        self.assertEqual(self.client.get(imprimir).status_code, 302)
        self.assertContains(self.panel.get(imprimir), 'Mesa 52')
        codigo = MesaQR.objects.get(numero=52)
        url = reverse('sterak_modules:qr_mesa', args=[codigo.pk])
        self.assertContains(self.panel.get(imprimir), url)
        with override_settings(ALLOWED_HOSTS=['testserver', 'club.example.test']), patch.dict(
                'os.environ', {'STERAK_QR_PUBLIC_HOST': 'club.example.test'}):
            self.assertContains(self.panel.get(imprimir), 'https://club.example.test' + url)
        self.assertNotContains(self.client.get(url), 'form-checkout')
        permiso.return_value = True
        self.assertNotContains(self.client.get(url), 'form-checkout')
        instalacion, equipo = uuid4(), uuid4()
        cuenta = {'pos_id': str(uuid4()), '_sf12e_device': str(equipo),
                  'items': [{'producto_id': self.tostado.pk, 'codigo': '1',
                      'nombre': 'Tostado', 'cantidad': 1, 'precio': 1250}], 'total': 1250}
        from desktop6e.models import Desktop6f12ManagedDevice
        Desktop6f12ManagedDevice.objects.create(device_id=equipo, installation_id=instalacion,
                                               activated=True, last_seen_at=timezone.now())
        estado = WebSharedSalon.objects.create(pk=1, datos={'52': cuenta})
        pagina = self.client.get(url)
        self.assertContains(pagina, 'Mesa 52')
        self.assertContains(pagina, 'data-qr-mesa')
        self.assertNotContains(pagina, 'id="telefono_cliente"')
        self.client.post(reverse('pedidos:agregar_al_carrito', args=[self.gaseosa.pk]), query_params={'puesto': 'menu'})
        qr = self.client.session['qr_mesa']
        datos = {'tipo_entrega': 'mesa', 'tipo_pago': 'efectivo', 'numero_mesa': '52', 'nombre_cliente': 'QR Mesa 52',
                 'qr_mesa': qr['codigo'], 'qr_cuenta': qr['prueba'],
                 'revision': self.client.get(reverse('pedidos:ver_carrito')).json()['revision']}
        enviar = reverse('pedidos:procesar_pedido')
        self.assertEqual(self.client.post(enviar, {**datos, 'numero_mesa': '53'}).status_code, 409)
        permiso.return_value = False
        self.assertEqual(self.client.post(enviar, datos).status_code, 409)
        permiso.return_value = True
        with patch.dict('os.environ', {'RESTAURANT_WHATSAPP': ''}):
            r = self.client.post(enviar, datos)
            self.assertEqual(r.status_code, 200, r.content)
            self.assertEqual(r.json()['estado'], 'preparacion')
            self.assertNotIn('whatsapp_url', r.json())
            self.assertEqual(self.client.post(enviar, datos).json()['pedido_id'], r.json()['pedido_id'])
        estado.refresh_from_db()
        self.assertEqual(estado.datos['52']['total'], 1750)
        self.assertEqual(len(estado.datos['52']['items']), 2)
        self.assertEqual(estado.version, 1)
        self.assertEqual(Pedido.objects.count(), 1)
        self.assertEqual(self.panel.get(reverse('pedidos:salon_pedidos_web_api')).json()['items'], [])
        with self.assertRaises(ConflictoWeb):
            proteger(estado.datos, {'52': cuenta})
        self.assertTrue(_ocupadas(estado.datos)['52']['items'][1]['qr_mesa'])
        from desktop6e.cobros_online_r52 import _filas
        self.assertEqual(len(_filas(estado.datos['52']['items'])), 2)
        self.assertEqual(self.estado(r.json()['pedido_id'], 'listo').status_code, 200)
        self.assertFalse(ventas_registradas().exists())
        self.assertEqual(self.estado(r.json()['pedido_id'], 'entregado').status_code, 409)
        cobro = solicitud(instalacion, equipo, total='1750.00', version=estado.version)
        cobro['mesa'] = '52'
        self.assertEqual(Decimal(_cobrar(cobro, instalacion, equipo)['total']), Decimal('1750'))
        self.assertTrue(_cobrar(cobro, instalacion, equipo)['reintento'])
        self.assertEqual(Pedido.objects.get(pk=r.json()['pedido_id']).estado, 'entregado')
        self.assertEqual(ventas_registradas().count(), 1)
        self.assertEqual(ventas_registradas().get().total, Decimal('1750'))
        self.client.post(reverse('pedidos:agregar_al_carrito', args=[self.gaseosa.pk]), query_params={'puesto': 'menu'})
        datos['revision'] = self.client.get(reverse('pedidos:ver_carrito')).json()['revision']
        estado.datos = {'52': {**cuenta, 'pos_id': str(uuid4())}}
        estado.save()
        self.assertEqual(self.client.post(enviar, datos).status_code, 409)
        self.assertEqual(Pedido.objects.count(), 2)
        self.assertContains(self.client.get(url), 'data-qr-mesa')
        self.assertNotEqual(self.client.session['qr_mesa']['prueba'], qr['prueba'])

    def test_contacto_publico_de_cada_mostrador(self):
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck', telefono='+54 9 11 2345 6788')
        menu = reverse('pedidos:inicio')
        buffet = self.client.get(menu, {'puesto': self.puesto.slug})
        self.assertContains(buffet, 'https://wa.me/5491123456789?text=')
        carta_foodtruck = self.client.get(menu, {'puesto': foodtruck.slug})
        self.assertContains(carta_foodtruck, 'https://wa.me/5491123456788?text=')
        self.assertNotContains(carta_foodtruck, 'https://wa.me/5491123456789?text=')
        foodtruck.telefono = ''
        foodtruck.save(update_fields=['telefono'])
        with patch.dict('os.environ', {'RESTAURANT_WHATSAPP': ''}):
            sin_numero = self.client.get(menu, {'puesto': foodtruck.slug})
        self.assertNotContains(sin_numero, 'sf-carta-contacto')

    def test_propietario_configura_llamada_whatsapp_y_visibilidad_del_contacto(self):
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck', telefono='+54 9 11 2345 6788')
        propietario = get_user_model().objects.create(username='dueño-contacto', is_superuser=True)
        admin = Client()
        admin.force_login(propietario)
        configuracion = reverse('pedidos:whatsapp_configurar')
        carta = reverse('pedidos:inicio')
        opciones = {'region': 'AR', 'formato': 'texto', 'escudo': 'principal', 'principal': '+54 9 11 2345 6787'}

        def guardar(modo):
            return admin.post(configuracion, {**opciones, 'contacto_carta': modo})

        self.assertRedirects(guardar('llamada'), configuracion, fetch_redirect_response=False)
        self.assertContains(self.client.get(carta, {'puesto': foodtruck.slug}), 'href="tel:+5491123456788"')
        self.assertContains(self.client.get(carta, {'puesto': self.puesto.slug}), 'href="tel:+5491123456787"')

        invalida = guardar('otro')
        self.assertEqual(invalida.status_code, 200)
        self.assertContains(self.client.get(carta), 'href="tel:+5491123456787"')

        self.assertRedirects(self.panel.post(configuracion, {**opciones, 'contacto_carta': 'desactivado'}),
                             reverse('marca:acceso'), fetch_redirect_response=False)
        self.assertContains(self.client.get(carta), 'href="tel:+5491123456787"')
        self.assertRedirects(guardar('desactivado'), configuracion, fetch_redirect_response=False)
        self.assertNotContains(self.client.get(carta, {'puesto': foodtruck.slug}), 'sf-carta-contacto')

        self.assertRedirects(guardar('whatsapp'), configuracion, fetch_redirect_response=False)
        self.assertContains(self.client.get(carta, {'puesto': foodtruck.slug}), 'https://wa.me/5491123456788?text=')

        opciones['telefono_negocio'] = '+54 9 11 2345 6790'
        for modo, esperado in (('whatsapp', 'https://wa.me/5491123456790?text='), ('llamada', 'tel:+5491123456790')):
            self.assertRedirects(guardar(modo), configuracion, fetch_redirect_response=False)
            for puesto in (self.puesto, foodtruck):
                self.assertContains(self.client.get(carta, {'puesto': puesto.slug}), esperado)
        self.assertNotContains(admin.get(reverse('pedidos:whatsapp_destinatarios')), '5491123456790')
        self.assertRedirects(guardar('desactivado'), configuracion, fetch_redirect_response=False)
        self.assertNotContains(self.client.get(carta), 'sf-carta-contacto')

    def test_efectivo_whatsapp_recarga_y_aceptacion_manual_con_qr(self):
        datos, request = self.comprar(modalidad='mesa')
        pedido = Pedido.objects.get(pk=datos['pedido_id'])
        self.assertEqual(pedido.estado, 'pendiente_confirmacion')
        self.assertEqual(pedido.numero_mesa, '14')
        self.assertEqual(pedido.telefono_cliente, '')
        self.assertEqual(pedido.total, Decimal('3000.00'))
        url = urlsplit(datos['whatsapp_url'])
        self.assertEqual((url.netloc, url.path), ('wa.me', '/5491123456789'))
        texto = parse_qs(url.query)['text'][0]
        self.assertIn('Hola, quiero confirmar este pedido para pagar en efectivo.', texto)
        self.assertIn('2 Tostado', texto)
        self.assertIn('1 Gaseosa', texto)
        self.assertIn('Medio de pago: Efectivo', texto)
        self.assertNotIn('2345', texto)
        self.assertNotIn('Cliente', texto)
        self.assertNotIn(pedido.pk, self.cola())
        cola_qr = reverse('pedidos:salon_pedidos_web_api')
        self.assertNotContains(self.panel.get(cola_qr), 'Tostado')
        self.assertContains(self.panel.get(reverse('pedidos:panel_control')), 'Aceptar pedido')
        tracking = datos['seguimiento_url']
        for _ in range(2):
            self.assertContains(self.client.get(tracking), 'Pedido pendiente de confirmación')
            self.assertContains(self.client.get(tracking), 'wok-seguimiento.gif')
        repetir = self.client.post(reverse('pedidos:procesar_pedido'), request)
        self.assertEqual(repetir.json()['pedido_id'], pedido.pk)
        self.assertEqual(CheckoutPedido.objects.count(), 1)
        self.assertEqual(self.estado(pedido.pk, 'preparacion', self.client).status_code, 403)
        self.assertEqual(self.estado(pedido.pk, 'listo').status_code, 409)
        self.assertEqual(self.estado(pedido.pk, 'preparacion').status_code, 200)
        meta = CheckoutPedido.objects.get(pedido=pedido)
        self.assertEqual(meta.contacto, '')
        self.assertTrue(meta.actor_decision.startswith('panel:'))
        self.assertIsNotNone(meta.fecha_decision)
        self.assertEqual(self.estado(pedido.pk, 'preparacion').status_code, 200)
        meta.refresh_from_db()
        self.assertEqual(CheckoutPedido.objects.get(pedido=pedido).fecha_decision, meta.fecha_decision)
        self.assertIn(pedido.pk, self.cola())
        self.assertContains(self.panel.get(cola_qr), 'Tostado')
        estado = self.client.get(reverse('pedidos:api_estado_pedido', args=[pedido.pk]))
        self.assertEqual(estado.json()['estado'], 'preparacion')

    def test_cola_salon_recibe_pedidos_del_celular_y_respeta_la_decision(self):
        from uuid import uuid4
        from .models import DetallePedido

        datos, _ = self.comprar(modalidad='mesa', incluir_telefono=False)
        pedido_id = datos['pedido_id']
        puesto_truck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        Pedido.objects.create(punto_venta=puesto_truck, estado='pendiente_confirmacion', tipo_pago='efectivo')
        pos = Pedido.objects.create(punto_venta=self.puesto, estado='preparacion', nombre_cliente='POS SALON',
                                    tipo_entrega='mesa', tipo_pago='ticket_salon_temporal')
        url = reverse('pedidos:salon_pedidos_online')
        self.assertEqual(self.client.get(url).status_code, 403)
        pedidos = self.panel.get(url).json()['pedidos']
        self.assertEqual([p['id'] for p in pedidos], [pedido_id])
        self.assertEqual(pedidos[0]['mesa'], '14')
        self.assertEqual(pedidos[0]['acciones'], ['preparacion', 'rechazado'])
        self.assertEqual(sum(i['cantidad'] for i in pedidos[0]['items']), 3)
        # Mismo protocolo de una caja vinculada, con el dispositivo simulado.
        lista_remota = reverse('pedidos:mostrador_lista_web', args=['menu'])
        accion_remota = reverse('pedidos:mostrador_accion_web', args=['menu', pedido_id, 'preparacion'])
        self.assertEqual(self.client.get(lista_remota).status_code, 403)
        headers = {'HTTP_X_STERAK_INSTALLATION': str(uuid4()), 'HTTP_X_STERAK_DEVICE': str(uuid4())}
        with patch('pedidos.foodtruck_web._equipo_web', return_value=True):
            self.assertEqual(self.client.get(lista_remota, **headers).json()['pedidos'][0]['id'], pedido_id)
            self.assertEqual(self.client.post(accion_remota, **headers).status_code, 200)
            self.assertEqual(self.client.post(accion_remota, **headers).status_code, 200)
        self.assertEqual(self.client.get(reverse('pedidos:api_estado_pedido', args=[pedido_id])).json()['estado'], 'preparacion')
        self.assertEqual(self.panel.post(reverse('pedidos:salon_accion_online', args=[pedido_id, 'listo'])).status_code, 200)
        self.assertEqual(self.panel.post(reverse('pedidos:salon_accion_online', args=[pedido_id, 'entregado'])).status_code, 409)
        self.assertEqual(self.panel.post(reverse('pedidos:salon_accion_online', args=[pos.pk, 'listo'])).status_code, 404)
        self.assertTrue(DetallePedido.objects.filter(pedido_id=pedido_id).exists())

    def test_desktop_muestra_la_copia_web_y_procesa_la_accion_una_sola_vez(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import MagicMock
        solicitud = {'id': 77, 'numero': 3, 'estado': 'pendiente_confirmacion', 'acciones': ['preparacion']}
        respuesta = MagicMock()
        respuesta.status_code = 200
        respuesta.json.return_value = {'status': 'ok', 'mensaje': 'Pedido actualizado.'}
        respuesta.__enter__.return_value = respuesta
        with TemporaryDirectory() as carpeta, override_settings(STERAK_DESKTOP_MODE=True, DATA_DIR=Path(carpeta)):
            from .foodtruck_web import _directorio, _guardar
            _directorio('menu').mkdir(parents=True)
            _guardar({'conectado': True, 'ultima_consulta': timezone.now().isoformat(),
                      'pedidos': [solicitud], 'total': 1}, 'menu')
            url = reverse('pedidos:salon_pedidos_online')
            self.assertEqual(self.panel.get(url).json()['pedidos'], [solicitud])
            with (patch('pedidos.foodtruck_web._vinculo', return_value=('https://ejemplo.invalid', {})),
                  patch('pedidos.foodtruck_web.requests.post', return_value=respuesta) as enviar,
                  patch('pedidos.foodtruck_web._consultar')):
                accion = reverse('pedidos:salon_accion_online', args=[77, 'preparacion'])
                self.assertEqual(self.panel.post(accion).status_code, 200)
                enviar.assert_called_once()
                self.assertIn('/mostradores/menu/pedidos/77/preparacion/', enviar.call_args.args[0])

    def test_rechazo_visible_y_sin_comanda(self):
        datos, _ = self.comprar()
        pedido = datos['pedido_id']
        meta = CheckoutPedido.objects.select_related('pedido').get(pedido_id=pedido)
        self.assertEqual(meta.pedido.telefono_cliente, '11 2345 6789')
        self.assertTrue(meta.contacto)
        self.assertEqual(self.estado(pedido, 'rechazado').status_code, 200)
        self.assertEqual(self.estado(pedido, 'preparacion').status_code, 409)
        self.assertNotIn(pedido, self.cola())
        self.assertNotContains(self.client.get(datos['seguimiento_url']), 'Enviar pedido por WhatsApp')
        r = self.client.get(reverse('pedidos:api_estado_pedido', args=[pedido]))
        self.assertEqual(r.json()['estado'], 'rechazado')

    def test_bloquea_abuso_por_sesion_sin_atrapar_otros_clientes_en_la_misma_red(self):
        primero, _ = self.comprar()
        meta = CheckoutPedido.objects.get(pedido_id=primero['pedido_id'])
        for n in range(5):
            pedido = Pedido.objects.create(tipo_pago='efectivo', estado='pendiente_confirmacion')
            CheckoutPedido.objects.create(pedido=pedido, clave=f'{n:064x}', sesion=meta.sesion)
        self.client.get(reverse('pedidos:inicio'), {'puesto': self.puesto.slug})
        self.client.post(reverse('pedidos:agregar_al_carrito', args=[self.tostado.pk]),
                         query_params={'puesto': self.puesto.slug})
        self.assertEqual(self.client.post(reverse('pedidos:procesar_pedido'), {'tipo_pago': 'efectivo'}).status_code, 429)
        self.client = Client()
        self.comprar()

    def test_mp_tres_resultados_verificados_sin_whatsapp(self):
        with patch('pedidos.pagos_seguros_r23.mercadopago.SDK') as sdk:
            crear = sdk.return_value.preference.return_value.create
            crear.return_value = {'response': {'id': 'preferencia-ensayo'}}
            datos, request = self.comprar('mercadopago', modalidad='mesa', incluir_telefono=False)
            repite = self.client.post(reverse('pedidos:procesar_pedido'), request)
            self.assertEqual(datos['pedido_id'], repite.json()['pedido_id'])
            crear.assert_called_once()
        self.assertNotIn('whatsapp_url', datos)
        pedido = Pedido.objects.get(pk=datos['pedido_id'])
        self.assertEqual(pedido.telefono_cliente, '')
        self.assertEqual(pedido.numero_mesa, '14')
        confirmar = reverse('pedidos:confirmar_pago_mercadopago', args=[pedido.pk])
        pago = {'id': 123, 'status': 'pending', 'external_reference': referencia_checkout(pedido),
                'transaction_amount': '3000.00', 'currency_id': 'ARS', 'collector_id': 456, 'live_mode': True}
        for estado_mp, interno in [('pending', 'pendiente'), ('rejected', 'pago_rechazado'), ('approved', 'preparacion')]:
            CheckoutPedido.objects.filter(pedido=pedido).update(ultima_consulta_mp=timezone.now()-timedelta(minutes=1))
            pago['status'] = estado_mp
            busqueda = {'results': [dict(pago)], 'paging': {'total': 1}}
            with patch('pedidos.pagos_seguros_r23._consultar_mp', side_effect=[busqueda, dict(pago)]):
                self.client.post(confirmar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            pedido.refresh_from_db()
            self.assertEqual(pedido.estado, interno)
            self.assertEqual(pedido.pk in self.cola(), estado_mp == 'approved')

    def test_error_temporal_recupera_preferencia_sin_hacer_otro_pedido(self):
        with patch('pedidos.pagos_seguros_r23.mercadopago.SDK') as sdk:
            sdk.return_value.preference.return_value.create.side_effect = requests.Timeout()
            datos, request = self.comprar('mercadopago')
        self.assertIsNone(datos['mp_id'])
        with patch('pedidos.pagos_seguros_r23._consultar_mp', return_value={
            'total': 1, 'elements': [{'id': 'preferencia-recuperada', 'collector_id': 456}],
        }):
            respuesta = self.client.post(reverse('pedidos:procesar_pedido'), request)
        self.assertEqual(respuesta.json()['pedido_id'], datos['pedido_id'])
        self.assertEqual(respuesta.json()['mp_id'], 'preferencia-recuperada')
        self.assertEqual(CheckoutPedido.objects.count(), 1)

    def test_comanda_reserva_por_destino_reintentos_y_acuse_repetido(self):
        datos, _ = self.comprar()
        pedido = datos['pedido_id']
        url = reverse('pedidos:api_comanda_online', args=[pedido])

        def operacion(destino, accion, reserva=''):
            return self.panel.post(url, {'destino': destino, 'accion': accion, 'reserva': reserva},
                                   **self.impresora)

        self.assertEqual(operacion('cocina', 'reservar').status_code, 409)
        self.estado(pedido, 'preparacion')
        reserva = operacion('cocina', 'reservar').json()
        self.assertEqual(reserva['status'], 'reservado')
        self.assertEqual(operacion('cocina', 'reservar').json()['status'], 'enviando')
        self.assertEqual(operacion('cocina', 'reintentar', reserva['token']).status_code, 200)
        nueva = operacion('cocina', 'reservar').json()
        self.assertNotEqual(nueva['token'], reserva['token'])
        for _ in range(2):
            self.assertEqual(operacion('cocina', 'confirmar', nueva['token']).status_code, 200)
        self.assertEqual(operacion('cocina', 'reservar').json()['status'], 'impreso')
        self.assertIn(pedido, self.cola())
        barra = operacion('barra', 'reservar').json()
        self.assertEqual(operacion('barra', 'confirmar', barra['token']).status_code, 200)
        self.assertNotIn(pedido, self.cola())

    def test_trabajo_programado_confirma_aunque_cliente_no_regrese(self):
        with patch('pedidos.pagos_seguros_r23.mercadopago.SDK') as sdk:
            sdk.return_value.preference.return_value.create.return_value = {'response': {'id': 'preferencia-trabajo'}}
            datos, _ = self.comprar('mercadopago')
        pedido = Pedido.objects.get(pk=datos['pedido_id'])
        pago = {'id': 323, 'status': 'approved', 'external_reference': referencia_checkout(pedido),
                'transaction_amount': '3000.00', 'currency_id': 'ARS', 'collector_id': 456, 'live_mode': True}
        with patch('pedidos.pagos_seguros_r23._consultar_mp',
                   side_effect=[{'results': [pago], 'paging': {'total': 1}}, pago]):
            call_command('reconciliar_pagos_online')
        self.assertIn(pedido.pk, self.cola())


@override_settings(STERAK_DESKTOP_MODE=False)
@patch.dict('os.environ', {'RESTAURANT_WHATSAPP': '+5491123456789'})
class CheckoutConcurrenteTests(TransactionTestCase):
    def test_dos_solicitudes_simultaneas_devuelven_el_mismo_pedido(self):
        if connection.vendor != 'postgresql':
            self.skipTest('Comprueba el bloqueo de sesión en PostgreSQL.')
        mostrador = PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        categoria = Categoria.objects.create(nombre='Platos')
        producto = Producto.objects.create(nombre='Prueba', categoria=categoria, precio='1000')
        producto.puntos_venta.add(mostrador)
        Configuracion.objects.create(pk=1, buffet_habilitado=True)
        comprador = Client()
        comprador.get(reverse('pedidos:inicio'), {'puesto': 'menu'})
        comprador.post(reverse('pedidos:agregar_al_carrito', args=[producto.pk]), query_params={'puesto': 'menu'})
        cookie = comprador.cookies[settings.SESSION_COOKIE_NAME].value
        revision = comprador.get(reverse('pedidos:ver_carrito')).json()['revision']
        barrera = Barrier(2)

        def confirmar():
            cliente = Client()
            cliente.cookies[settings.SESSION_COOKIE_NAME] = cookie
            try:
                barrera.wait(timeout=8)
                r = cliente.post(reverse('pedidos:procesar_pedido'), {'tipo_pago': 'efectivo', 'revision': revision})
                return r.status_code, r.json()['pedido_id']
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            resultados = list(pool.map(lambda _: confirmar(), range(2)))
        self.assertEqual(resultados[0], resultados[1])
        self.assertEqual(resultados[0][0], 200)
        self.assertEqual(CheckoutPedido.objects.count(), 1)
