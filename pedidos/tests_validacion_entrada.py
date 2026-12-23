"""Regresión de entradas inválidas y límites operativos. Solo DB de pruebas."""
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from desktop6e.models import WebSharedSalon
from .models import (
    Categoria, CheckoutPedido, Configuracion, CuentaCorriente, DetallePedido,
    MovimientoCuentaCorriente, Pedido, Producto, PuntoVenta, RespaldoMesasLocal,
)


@override_settings(STERAK_DESKTOP_MODE=False, STERAK_WEB_MESAS_COMPARTIDAS=False,
                   STERAK_6F12F_R52_DESKTOP=False, STERAK_6F12E_PILOTO=False,
                   SM_LOCAL_MODE=False)
class EntradasInvalidasTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.config = Configuracion.objects.create(pk=1, salon_habilitado=True, buffet_habilitado=True)
        self.producto = Producto.objects.create(
            categoria=Categoria.objects.create(nombre='Platos'), nombre='Plato prueba',
            precio=Decimal('12000.00'), codigo_rapido='5', disponible=True)
        self.puesto = PuntoVenta.objects.create(nombre='Buffet', slug='menu')
        self.producto.puntos_venta.add(self.puesto)
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.fila = {'producto_id': self.producto.pk, 'codigo': '5',
                     'nombre': self.producto.nombre, 'cantidad': 1, 'precio': '12000.00'}
        guard = patch('requests.sessions.Session.request', side_effect=AssertionError('Red externa prohibida'))
        guard.start()
        self.addCleanup(guard.stop)

    def post(self, ruta, datos, args=None):
        import json
        return self.client.post(reverse('pedidos:' + ruta, args=args), json.dumps(datos),
                                content_type='application/json')

    def test_json_no_objeto_regresa_error_controlado(self):
        for ruta in ('cobrar_mesa_salon', 'imprimir_ticket_salon', 'fiscal_guardar_borrador',
                     'guardar_mesas_visibles', 'actualizar_configuracion', 'pedidos_para_llevar'):
            for datos in ([], None, 3, 'texto'):
                with self.subTest(ruta=ruta, datos=datos):
                    self.assertEqual(self.post(ruta, datos).status_code, 400)

    def test_cantidades_incorrectas_no_cobran_ni_imprimen(self):
        for valor in (True, 1.7, 0, -1, 1001, '1e2', float('inf'), float('nan'), '<b>'):
            with self.subTest(valor=valor):
                fila = {**self.fila, 'cantidad': valor}
                datos = {'mesa': '12', 'tipo_pago': 'efectivo', 'items': [fila]}
                for ruta in ('cobrar_mesa_salon', 'imprimir_ticket_salon'):
                    self.assertEqual(self.post(ruta, datos).status_code, 400)
                self.assertEqual(self.post('pedidos_para_llevar', {
                    'solicitud_id': str(uuid4()), 'items': [fila]}).status_code, 400)
        self.assertFalse(Pedido.objects.exists())
        self.assertFalse(DetallePedido.objects.exists())

    def test_ticket_completo_o_nada(self):
        for extras in ({'cantidad': True}, {'precio': 'NaN'}, {'precio': '100000000'},
                       {'precio':'12.345'}, {'producto_id': 2**65, 'codigo': '5'}):
            res = self.post('imprimir_ticket_salon', {
                'mesa': '1', 'items': [self.fila, {**self.fila, **extras}]})
            self.assertEqual(res.status_code, 400, res.content)
        self.assertFalse(Pedido.objects.exists())
        res = self.post('imprimir_ticket_salon', {'mesa': 1, 'items': [self.fila]})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(Pedido.objects.get().total, Decimal('12000.00'))
        self.assertEqual(Pedido.objects.get().tipo_pago, 'ticket_salon_temporal')

    def test_mesa_fuera_de_rango_y_booleanos_no_alteran_configuracion(self):
        for mesa in (201, 0, True, '²', '9' * 100, '1.5'):
            for ruta in ('imprimir_ticket_salon', 'cobrar_mesa_salon'):
                self.assertEqual(self.post(ruta, {'mesa': mesa, 'items': [self.fila],
                                                 'tipo_pago': 'efectivo'}).status_code, 400)
            self.assertEqual(self.post('guardar_mesas_visibles', {'numero_mesas_visibles': mesa}).status_code, 400)
        self.assertEqual(self.post('actualizar_configuracion', {'campo': 'salon_habilitado', 'valor': 7}).status_code, 400)
        self.config.refresh_from_db()
        self.assertTrue(self.config.salon_habilitado)

    def test_limites_texto_y_centavos_en_cuentas_corrientes(self):
        cab = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}
        url = reverse('pedidos:crear_cuenta_corriente')
        for datos in ({'nombre':'x'*121}, {'nombre':'Ana', 'telefono':'9'*31},
                      {'nombre':'Ana', 'nota':'a\x00b'}, {'nombre':'Ana', 'saldo_inicial':'1.234'}):
            self.assertEqual(self.client.post(url, datos, **cab).status_code, 400)
        self.assertFalse(CuentaCorriente.objects.exists())
        cuenta = CuentaCorriente.objects.create(nombre='Cuenta')
        url = reverse('pedidos:agregar_movimiento_cuenta', args=[cuenta.pk])
        for monto in ('0.001', '1.234', 'NaN', 'Infinity', '10000000000.00', '1e9999999'):
            self.assertEqual(self.client.post(url, {'monto':monto}, **cab).status_code, 400)
        self.assertEqual(self.client.post(url, {'monto':'10', 'descripcion':'x'*181}, **cab).status_code, 400)
        self.assertFalse(MovimientoCuentaCorriente.objects.exists())
        self.assertEqual(self.client.post(url, {'monto':'1.234,50'}, **cab).status_code, 200)
        self.assertEqual(MovimientoCuentaCorriente.objects.get().monto, Decimal('-1234.50'))

    def test_asignar_mostrador_inexistente_no_cambia_catalogo(self):
        url = reverse('pedidos:actualizar_producto_puestos', args=[self.producto.pk])
        for invalido in ('texto', '999999999999999999999', str(self.puesto.pk + 1)):
            self.assertEqual(self.client.post(url, {'puestos': [invalido]}).status_code, 400)
        self.assertEqual(list(self.producto.puntos_venta.all()), [self.puesto])

    def test_checkout_no_permite_saltar_mostrador(self):
        visitante = Client()
        agregar = reverse('pedidos:agregar_al_carrito', args=[self.producto.pk])
        self.assertEqual(visitante.post(agregar).status_code, 400)
        self.assertEqual(visitante.post(agregar + '?puesto=menu').status_code, 200)
        self.puesto.abierto = False
        self.puesto.save(update_fields=['abierto'])
        self.assertEqual(visitante.post(agregar).status_code, 409)
        self.assertEqual(visitante.post(reverse('pedidos:procesar_pedido'),
                                        {'tipo_pago':'efectivo','tipo_entrega':'mesa','numero_mesa':'1'}).status_code, 409)
        self.assertFalse(Pedido.objects.exists())

    def test_cambio_de_mostrador_vacia_carrito_anterior(self):
        otro = PuntoVenta.objects.create(nombre='Foodtruck', slug='foodtruck')
        otra_ficha = Producto.objects.create(categoria=self.producto.categoria, nombre='Otra ficha', precio=100)
        otra_ficha.puntos_venta.add(otro)
        cliente = Client()
        agregar = reverse('pedidos:agregar_al_carrito', args=[self.producto.pk])
        agregar_otro = reverse('pedidos:agregar_al_carrito', args=[otra_ficha.pk])
        self.assertEqual(cliente.post(agregar + '?puesto=menu').status_code, 200)
        self.assertEqual(cliente.post(agregar_otro + '?puesto=foodtruck').status_code, 200)
        self.assertEqual(cliente.session['puesto_carrito'], 'foodtruck')
        self.assertEqual([x['producto_id'] for x in cliente.session['carrito'].values()], [otra_ficha.pk])

    def test_checkout_rechaza_nombre_reservado_y_texto_invalido(self):
        visitante = Client()
        agregar = reverse('pedidos:agregar_al_carrito', args=[self.producto.pk])
        visitante.post(agregar + '?puesto=menu')
        for nombre in ('POS SALON PARCIAL', 'Ana\x00B'):
            self.assertEqual(visitante.post(reverse('pedidos:procesar_pedido'), {
                'tipo_pago':'efectivo','tipo_entrega':'mesa','numero_mesa':'1','nombre_cliente':nombre}).status_code, 400)
        self.assertFalse(Pedido.objects.exists())

    def test_el_pago_online_pendiente_conserva_importe_e_identidad(self):
        pedido = Pedido.objects.create(total=self.producto.precio, estado='pendiente', tipo_pago='mercadopago')
        CheckoutPedido.objects.create(pedido=pedido, clave='a'*64, sesion='b'*64)
        detalle = DetallePedido.objects.create(pedido=pedido, producto=self.producto, cantidad=1,
                                               precio_unitario=self.producto.precio)
        self.assertEqual(self.post('eliminar_item_pedido', {}, [detalle.pk]).status_code, 409)
        self.assertEqual(self.post('eliminar_pedido', {}, [pedido.pk]).status_code, 409)
        pedido.refresh_from_db()
        self.assertEqual(pedido.total, self.producto.precio)
        self.assertTrue(DetallePedido.objects.filter(pk=detalle.pk).exists())

    @override_settings(STERAK_DESKTOP_MODE=True, SM_LOCAL_MODE=True)
    def test_respaldo_local_rechaza_comanda_corrupta_sin_sobrescribir(self):
        anterior = {'1': {'items': [self.fila]}}
        RespaldoMesasLocal.objects.create(pk=1, version=2, datos=anterior)
        for cambio in ({'cantidad': -1}, {'precio': 'NaN'}, {'cant_pagar':'<b>'}, {'precio':12.345}):
            view = self.post('respaldo_mesas_local_api', {
                'version':2, 'cuentas': {'1': {'items':[dict(self.fila, **cambio)]}}})
            self.assertEqual(view.status_code, 400, view.content)
        respaldo = RespaldoMesasLocal.objects.get(pk=1)
        self.assertEqual(respaldo.version, 2)
        self.assertEqual(respaldo.datos, anterior)

    @patch('desktop6e.web_shared_salon_6f12d.activo', return_value=True)
    def test_respaldo_web_mismas_validaciones(self, _):
        WebSharedSalon.objects.create(pk=1, version=0, datos={})
        for cambio in ({'cantidad': 1.5}, {'precio': float('inf')}, {'cant_pagar':'<b>'}):
            view = self.post('sf12d_mesas_compartidas', {
                'version':0, 'cuentas': {'1': {'items':[dict(self.fila, **cambio)]}}})
            self.assertEqual(view.status_code, 400, view.content)
        self.assertEqual(WebSharedSalon.objects.get(pk=1).version, 0)
