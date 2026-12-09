"""Regresiones R19.2. Base de pruebas y red simulada; nunca toca Neon."""
import json
from uuid import uuid4
from unittest.mock import patch
from decimal import Decimal

import requests
from django.test import TestCase, override_settings, Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from pedidos.models import (
    Categoria, Configuracion, CorteHistorialVentas, CuentaCorriente,
    Pedido, PedidoParaLlevar, Producto, PuntoVenta,
)
from pedidos.cierre_sincronizado_r192 import archivar_central
from pedidos.foodtruck_web import accion_web, lista_web
from desktop6e.historial_ventas_6f12f import _ventas_neon


@override_settings(STERAK_DESKTOP_MODE=False, STERAK_6F12E_PILOTO=False)
class CierreR192Tests(TestCase):
    def setUp(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.url = reverse('pedidos:reiniciar_historial_ventas')
        self.op = str(uuid4())

    def venta(self, **kwargs):
        base = dict(tipo_entrega='mesa', nombre_cliente='POS SALON', estado='listo',
                    tipo_pago='efectivo', total=Decimal('100.00'))
        return Pedido.objects.create(**{**base, **kwargs})

    def post(self, op=None):
        return self.client.post(self.url, json.dumps({'confirmacion':'REINICIAR',
                                'operacion_id':op or self.op}), content_type='application/json')

    def test_cierre_vacia_historial_y_resumen_sin_borrar_pedidos(self):
        ventas = [self.venta(tipo_pago=medio) for medio in ('efectivo','debito','mercadopago','cuenta_corriente')]
        pago = self.venta(tipo_entrega='para_llevar', estado='preparacion')
        PedidoParaLlevar.objects.create(pedido=pago, solicitud_id=uuid4(), fecha_cobro=timezone.now())
        pendiente = self.venta(tipo_entrega='para_llevar', estado='preparacion', tipo_pago='pendiente_para_llevar')
        PedidoParaLlevar.objects.create(pedido=pendiente, solicitud_id=uuid4())
        qr = self.venta(estado='preparacion', nombre_cliente='QR')
        cuenta = CuentaCorriente.objects.create(nombre='Cliente de prueba', activa=True)
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(set(Pedido.objects.filter(archivado_ventas=True).values_list('pk',flat=True)),
                         {p.pk for p in ventas + [pago]})
        self.assertEqual(Pedido.objects.count(), 7)
        self.assertTrue(CuentaCorriente.objects.filter(pk=cuenta.pk).exists())
        self.assertEqual(_ventas_neon()['ventas'], [])
        self.assertEqual(self.client.get(reverse('pedidos:api_resumen_ventas')).json()['gran_total'], 0)
        self.assertEqual(self.client.get(reverse('pedidos:salon_resumen_ventas_api')).json()['total_registrado'], 0)
        self.assertIn(pago.pk, [p['id'] for p in self.client.get(reverse('pedidos:pedidos_para_llevar')).json()['pedidos']])
        pago.refresh_from_db()
        self.assertEqual(pago.estado, 'preparacion')
        self.assertFalse(Pedido.objects.get(pk=qr.pk).archivado_ventas)

    def test_reintento_no_archiva_ventas_del_siguiente_turno(self):
        self.venta()
        a = self.post()
        nueva = self.venta()
        b = self.post()
        self.assertEqual(a.json(), b.json())
        self.assertFalse(Pedido.objects.get(pk=nueva.pk).archivado_ventas)
        self.assertEqual(CorteHistorialVentas.objects.count(), 1)

    @patch.dict('os.environ', {'RESTAURANT_WHATSAPP': '+5491123456789'})
    def test_reinicia_numero_web_en_ambos_mostradores_y_preserva_pedidos_abiertos(self):
        buffet = PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck', ultimo_numero_pedido=8)
        categoria = Categoria.objects.create(nombre='Cocina')
        producto = Producto.objects.create(nombre='Tostado', categoria=categoria, precio='100.00')
        producto.puntos_venta.add(buffet, foodtruck)
        Configuracion.objects.create(pk=1, buffet_habilitado=True)

        def pedir(puesto, numero):
            cliente = Client()
            cliente.get(reverse('pedidos:inicio'), {'puesto': puesto.slug})
            agregado = cliente.post(reverse('pedidos:agregar_al_carrito', args=[producto.pk]), query_params={'puesto': puesto.slug})
            self.assertEqual(agregado.json()['status'], 'ok')
            respuesta = cliente.post(reverse('pedidos:procesar_pedido'), {
                'nombre_cliente': 'Ensayo', 'tipo_pago': 'efectivo', 'tipo_entrega': 'mostrador',
            })
            self.assertEqual(respuesta.json()['numero_mostrador'], numero)
            pedido = Pedido.objects.get(pk=respuesta.json()['pedido_id'])
            seguimiento = cliente.get(reverse('pedidos:seguimiento_pedido', args=[pedido.pk]))
            self.assertContains(seguimiento, f'Pedido Nº {numero}</h1>')
            return pedido

        buffet_anterior = pedir(buffet, 1)
        foodtruck_anterior = pedir(foodtruck, 9)
        cerrado = self.venta(punto_venta=foodtruck, numero_mostrador=1)
        corte = self.post()
        self.assertEqual(corte.status_code, 200)
        buffet_nuevo = pedir(buffet, 1)
        foodtruck_nuevo = pedir(foodtruck, 1)
        self.assertNotEqual(buffet_anterior.serie_mostrador, buffet_nuevo.serie_mostrador)
        self.assertEqual(self.post().json(), corte.json())
        pedir(buffet, 2)
        pedir(foodtruck, 2)

        for anterior in [buffet_anterior, foodtruck_anterior, buffet_nuevo, foodtruck_nuevo]:
            anterior.refresh_from_db()
            self.assertEqual(anterior.estado, 'pendiente_confirmacion')
            self.assertFalse(anterior.archivado_ventas)
        cerrado.refresh_from_db()
        self.assertEqual(cerrado.numero_mostrador, 1)
        self.assertTrue(cerrado.archivado_ventas)
        panel = self.client.get(reverse('pedidos:panel_control'), {'tab': 'pedidos'})
        self.assertContains(panel, 'Turno anterior')
        pedidos = self.client.get(reverse('pedidos:caja_foodtruck')).context['pedidos']
        self.assertLess(list(pedidos).index(foodtruck_nuevo), list(pedidos).index(foodtruck_anterior))

    def test_panel_entrega_venta_directa_archivada_con_ticket_confirmado(self):
        puesto = PuntoVenta.objects.create(nombre='Foodtruck', slug='foodtruck')
        pedido = self.venta(tipo_entrega='para_llevar', punto_venta=puesto, nombre_cliente='Venta de ensayo')
        PedidoParaLlevar.objects.create(pedido=pedido, solicitud_id=uuid4(), fecha_cobro=timezone.now())
        salon = self.venta()
        self.assertEqual(self.post().status_code, 200)
        pedido.refresh_from_db()
        corte = pedido.corte_ventas

        entregar = reverse('pedidos:cambiar_estado_pedido', args=[pedido.pk, 'entregado'])
        cancelar = reverse('pedidos:cambiar_estado_pedido', args=[pedido.pk, 'cancelado'])
        panel = self.client.get(reverse('pedidos:panel_control'))
        self.assertContains(panel, entregar)
        self.assertContains(panel, reverse('pedidos:imprimir_foodtruck', args=[pedido.pk]))
        self.assertNotContains(panel, cancelar)
        self.assertContains(self.client.get(reverse('pedidos:caja_foodtruck')), entregar)
        self.assertEqual(self.client.post(cancelar).status_code, 409)
        self.assertEqual(self.client.post(
            reverse('pedidos:cambiar_estado_pedido', args=[salon.pk, 'entregado'])).status_code, 409)

        respuesta = self.client.post(entregar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn('impresión', respuesta.json()['mensaje'])
        self.assertEqual(self.client.post(reverse('pedidos:api_marcar_impreso', args=[pedido.pk])).status_code, 200)
        for _ in range(2):
            respuesta = self.client.post(entregar, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.json()['estado'], 'entregado')
        pedido.refresh_from_db()
        corte.refresh_from_db()
        self.assertTrue(pedido.archivado_ventas)
        self.assertEqual(pedido.corte_ventas_id, corte.pk)
        self.assertEqual(corte.total_archivado, Decimal('200.00'))
        self.assertNotContains(self.client.get(reverse('pedidos:panel_control')), entregar)

    @patch('pedidos.foodtruck_web._equipo_web', return_value=True)
    def test_pedido_online_listo_sigue_operativo_despues_del_cierre(self, equipo_web):
        puesto = PuntoVenta.objects.create(nombre='Foodtruck', slug='foodtruck')
        pedido = self.venta(tipo_entrega='mostrador', punto_venta=puesto, nombre_cliente='Pedido desde la carta')
        self.assertEqual(self.post().status_code, 200)
        ruta_entrega = reverse('pedidos:cambiar_estado_pedido', args=[pedido.pk, 'entregado'])
        self.assertContains(self.client.get(reverse('pedidos:panel_control')), ruta_entrega)

        fabrica = RequestFactory()
        listado = fabrica.get('/', HTTP_X_STERAK_INSTALLATION=str(uuid4()))
        self.assertEqual([fila['id'] for fila in json.loads(lista_web(listado).content)['pedidos']], [pedido.pk])
        accion = fabrica.post('/')
        self.assertEqual(accion_web(accion, pedido.pk, 'listo').status_code, 409)
        self.assertEqual(accion_web(accion, pedido.pk, 'entregado').status_code, 200)
        self.assertEqual(accion_web(accion, pedido.pk, 'entregado').status_code, 200)
        self.assertEqual(json.loads(lista_web(listado).content)['pedidos'], [])
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, 'entregado')
        self.assertTrue(pedido.archivado_ventas)

    def test_rechaza_sin_sesion_y_confirmacion(self):
        self.assertEqual(Client().post(self.url, '{}', content_type='application/json').status_code, 403)
        self.assertEqual(self.client.post(self.url, '[]', content_type='application/json').status_code, 400)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(CorteHistorialVentas.objects.count(), 0)

    @override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True, STERAK_6F12F_R52_DESKTOP=True)
    @patch('pedidos.cierre_sincronizado_r192._remoto')
    def test_desktop_reintenta_mismo_plan_y_no_archiva_sin_acuse(self, remoto):
        inicial = self.venta()
        remoto.side_effect = requests.Timeout()
        self.assertEqual(self.post().status_code, 503)
        self.assertFalse(Pedido.objects.get(pk=inicial.pk).archivado_ventas)
        pendiente = CorteHistorialVentas.objects.get()
        self.assertFalse(pendiente.confirmado)
        posterior = self.venta()
        remoto.side_effect = None
        remoto.return_value = {'corte_id': 33, 'cantidad_archivada': 4}
        a = self.post()
        self.assertEqual(a.status_code, 200, a.content)
        self.assertEqual(a.json()['cantidad_archivada'], 5)
        self.assertEqual(remoto.call_args.args[0], pendiente.operacion_id)
        self.assertTrue(Pedido.objects.get(pk=inicial.pk).archivado_ventas)
        self.assertFalse(Pedido.objects.get(pk=posterior.pk).archivado_ventas)
        b = self.post()
        self.assertEqual(a.json(), b.json())
        self.assertEqual(remoto.call_count, 2)
        self.assertEqual(CorteHistorialVentas.objects.count(), 1)

    @override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True, STERAK_6F12F_R52_DESKTOP=False)
    @patch('pedidos.cierre_sincronizado_r192._remoto')
    def test_desktop_no_autorizado_no_archiva(self, remoto):
        self.venta()
        self.assertEqual(self.post().status_code, 409)
        remoto.assert_not_called()
        self.assertFalse(Pedido.objects.filter(archivado_ventas=True).exists())

    def test_api_central_requiere_token(self):
        url = reverse('desktop6c:cierre_ventas_r192')
        self.assertEqual(self.client.post(url, '{}', content_type='application/json').status_code, 401)

    @override_settings(STERAK_6F12F_COBROS_DIRECTOS=True)
    @patch('pedidos.cierre_sincronizado_r192._disponible_r53')
    @patch('pedidos.cierre_sincronizado_r192._identidad')
    @patch('pedidos.cierre_sincronizado_r192._authenticate')
    def test_api_central_requiere_equipo_autorizado_y_es_idempotente(self, auth, identidad, disponible):
        auth.return_value = object()
        identidad.return_value = (uuid4(), uuid4())
        disponible.return_value = False
        url = reverse('desktop6c:cierre_ventas_r192')
        payload = json.dumps({'confirmacion':'REINICIAR', 'operacion_id':self.op})
        self.venta()
        self.assertEqual(self.client.post(url, payload, content_type='application/json').status_code, 403)
        self.assertFalse(Pedido.objects.filter(archivado_ventas=True).exists())
        disponible.return_value = True
        a = self.client.post(url, payload, content_type='application/json')
        self.assertEqual(a.status_code, 200, a.content)
        nueva = self.venta()
        b = self.client.post(url, payload, content_type='application/json')
        self.assertEqual(a.json(), b.json())
        self.assertFalse(Pedido.objects.get(pk=nueva.pk).archivado_ventas)
