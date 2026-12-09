"""Contratos de la PWA privada con datos de prueba y sin servicios externos."""
import base64
import json
from datetime import datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6e.models import Desktop6eInbox, Desktop6eOutbox, WebSharedSalon
from pedidos.models import (
    BorradorFiscal,
    Configuracion,
    CorteHistorialVentas,
    FacturaFiscal,
    CuentaCorriente,
    GestionAviso,
    GestionEnvio,
    GestionSesion,
    GestionSuscripcion,
    Pedido,
    PedidoParaLlevar,
    PuntoVenta,
)


@override_settings(STERAK_DESKTOP_MODE=False, SM_GESTION_NOMBRE='SM Gestión')
class GestionTests(TestCase):
    def setUp(self):
        user = get_user_model()
        self.propietario = user.objects.create_superuser(username='propietario-qa')
        self.socio = user.objects.create_superuser(username='socio-qa')
        self.operador = user.objects.create_user(username='operador-qa')

    def test_manifest_independiente_con_escudo_instalable(self):
        publico = self.client.get('/manifest.json').json()
        privado = self.client.get(reverse('gestion:manifest')).json()
        self.assertNotEqual(publico['id'], privado['id'])
        self.assertEqual(privado['start_url'], privado['scope'])
        self.assertEqual(privado['display'], 'standalone')
        for icono in privado['icons']:
            respuesta = self.client.get(icono['src'])
            self.assertEqual(respuesta.status_code, 200)
            with Image.open(BytesIO(respuesta.content)) as imagen:
                medida = int(icono['sizes'].split('x')[0])
                self.assertEqual(imagen.size, (medida, medida))
        acceso = self.client.get(reverse('gestion:acceso'))
        self.assertContains(acceso, reverse('gestion:manifest'))
        self.assertContains(acceso, 'data-pwa-guia open')
        self.assertContains(acceso, 'Abrir como app web')
        self.assertContains(acceso, 'Agregar a la pantalla principal')

    def test_pin_y_cuenta_sin_permiso_no_acceden(self):
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.assertRedirects(self.client.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.client.force_login(self.operador)
        self.assertRedirects(self.client.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.assertEqual(self.client.post(reverse('gestion:notificaciones'), {}, content_type='application/json').status_code, 403)

    def test_redireccion_de_aviso_limitada_a_gestion(self):
        self.assertRedirects(self.client.get(reverse('gestion:pedidos')), '/gestion/acceso/?seccion=pedidos')
        self.client.force_login(self.propietario)
        acceso = reverse('gestion:acceso')
        self.assertRedirects(self.client.get(acceso + '?seccion=pedidos'), reverse('gestion:pedidos'))
        self.assertRedirects(self.client.get(acceso + '?seccion=https://example.invalid'), reverse('gestion:inicio'))

    def test_datos_reales_de_ensayo_y_politica_de_cache(self):
        self.client.force_login(self.propietario)
        Configuracion.objects.create(pk=1, numero_mesas_visibles=10)
        WebSharedSalon.objects.create(pk=1, datos={'3': {'mozo_nombre': 'Moza QA', 'items': [
            {'nombre': 'Minuta QA', 'cantidad': 2, 'precio': 900},
        ]}})
        cuenta = CuentaCorriente.objects.create(nombre='Cuenta QA')
        cuenta.movimientos.create(tipo='consumo', monto=-900)
        Pedido.objects.create(estado='listo', tipo_pago='efectivo', total=2000)
        Pedido.objects.create(estado='listo', tipo_pago='cuenta_corriente', total=900)
        respuesta = self.client.get(reverse('gestion:inicio'))
        self.assertEqual(respuesta.context['libres'], 9)
        self.assertEqual(respuesta.context['recaudado'], 2000)
        self.assertEqual(respuesta.context['deudas']['total'], 900)
        self.assertIn('no-store', respuesta['Cache-Control'])
        self.assertContains(self.client.get(reverse('gestion:mesas')), 'Minuta QA')
        self.assertContains(self.client.get(reverse('gestion:cuenta', args=[cuenta.pk])), 'Ver o compartir comprobante')
        self.assertContains(self.client.get(reverse('gestion:historial')), 'Historial de ventas')

    def test_revocacion_invalida_sesion_y_no_afecta_otra_cuenta(self):
        primero, segundo, socio = Client(), Client(), Client()
        for cliente, usuario in ((primero, self.propietario), (segundo, self.propietario), (socio, self.socio)):
            cliente.force_login(usuario)
            cliente.get(reverse('gestion:inicio'))
        for cliente, resultado in ((segundo, 302), (socio, 404)):
            sesion = GestionSesion.objects.get(clave_sesion=cliente.session.session_key)
            self.assertEqual(primero.post(reverse('gestion:revocar', args=[sesion.pk])).status_code, resultado)
        self.assertRedirects(segundo.get(reverse('gestion:inicio')), reverse('gestion:acceso'))
        self.assertEqual(socio.get(reverse('gestion:inicio')).status_code, 200)

    def test_caja_foodtruck_reune_web_y_desktop_sin_duplicar(self):
        self.client.force_login(self.propietario)
        fecha = timezone.localdate() - timedelta(days=1)
        instante = timezone.make_aware(datetime.combine(fecha, time(12)))
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        instalacion = WebInstallation.objects.create(pk=1)
        terminal = uuid4()
        credencial = DesktopAccessToken.objects.create(label='Notebook Foodtruck', token_hash='a' * 64)
        DesktopRegisteredDevice.objects.create(device_uid=terminal, installation_id=instalacion.instance_id,
                                               token=credencial, label=credencial.label)
        def pedido(importe, **campos):
            venta = Pedido.objects.create(total=importe, tipo_pago='efectivo', **campos)
            Pedido.objects.filter(pk=venta.pk).update(fecha_creacion=instante)
            return venta

        pedido(1800, estado='listo', tipo_entrega='mesa')
        directo = pedido(2500, estado='preparacion', tipo_entrega='para_llevar', punto_venta=foodtruck)
        operacion = PedidoParaLlevar.objects.create(
            pedido=directo, solicitud_id=uuid4(), fecha_cobro=instante)
        pedido(1300, estado='entregado', tipo_entrega='mostrador', punto_venta=foodtruck)
        pedido(8000, estado='listo', tipo_entrega='mostrador', punto_venta=foodtruck)

        def sincronizar(numero, total, solicitud=None, equipo=None, **atributos):
            Desktop6eInbox.objects.create(
                event_id=uuid4(), device_id=equipo or terminal, installation_id=instalacion.instance_id,
                tipo='cobro.para_llevar', origen=f'pedido:{numero}',
                payload={'pedido_local_id': numero, 'fecha_cobro': instante.isoformat(),
                         'total': str(total), 'medio': 'debito',
                         'solicitud_id': str(solicitud or uuid4()), **atributos},
            )

        sincronizar(15, 2500, operacion.solicitud_id, mostrador='foodtruck')
        sincronizar(16, 2600, mostrador='foodtruck')
        sincronizar(17, 700)  # Formato anterior, recuperado por el vínculo.
        sincronizar(18, 9900, mostrador='menu')
        sincronizar(19, 10000, equipo=uuid4())
        sincronizar(20, 0, mostrador='foodtruck')
        historial = reverse('gestion:historial')
        respuesta = self.client.get(historial, {'fecha': fecha.isoformat()})
        self.assertContains(respuesta, 'Caja Foodtruck')
        self.assertEqual(respuesta.context['cajas']['foodtruck']['total'], 7100)
        self.assertEqual(respuesta.context['cajas']['foodtruck']['cantidad'], 4)
        self.assertEqual(respuesta.context['cajas']['menu']['total'], 11700)
        self.assertEqual(respuesta.context['recaudado'], 18800)
        self.assertEqual(len(respuesta.context['ventas_recientes']), 6)
        self.assertEqual(self.client.get(reverse('gestion:caja')).context['cajas']['foodtruck']['total'], 0)
        self.assertContains(self.client.get(reverse('gestion:inicio')), 'Caja Foodtruck')
        self.assertContains(self.client.get(reverse('marca:configurar')), 'Caja Foodtruck')
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        self.assertContains(self.client.get(reverse('pedidos:panel_control')), 'data-caja="foodtruck"')

        corte = CorteHistorialVentas.objects.create(operacion_id=uuid4())
        Pedido.objects.filter(estado__in=['listo', 'preparacion', 'entregado']).update(
            archivado_ventas=True, corte_ventas=corte)
        despues = self.client.get(historial, {'fecha': fecha.isoformat()})
        self.assertEqual(despues.context['cajas']['foodtruck']['total'], 0)
        self.assertEqual(despues.context['total'], Decimal('0'))

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_cobro_foodtruck_viaja_con_mostrador_y_numero(self):
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        with self.captureOnCommitCallbacks(execute=True):
            venta = Pedido.objects.create(
                punto_venta=foodtruck, numero_mostrador=5, tipo_entrega='para_llevar',
                estado='preparacion', tipo_pago='efectivo', total=7200)
            PedidoParaLlevar.objects.create(pedido=venta, solicitud_id=uuid4(), fecha_cobro=timezone.now())
        cobro = Desktop6eOutbox.objects.get(tipo='cobro.para_llevar').payload
        self.assertEqual(cobro['mostrador'], 'foodtruck')
        self.assertEqual(cobro['numero_local'], 5)

    def test_limpieza_por_mostrador_archiva_solo_la_caja_y_conserva_el_total(self):
        self.client.force_login(self.propietario)
        buffet = PuntoVenta.objects.create(slug='menu', nombre='Buffet', ultimo_numero_pedido=8)
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck', ultimo_numero_pedido=9)
        legacy = Pedido.objects.create(estado='entregado', tipo_entrega='mesa', tipo_pago='efectivo', total=800)
        buffet_web = Pedido.objects.create(punto_venta=buffet, tipo_entrega='mostrador',
                                           estado='entregado', tipo_pago='efectivo', total=500)
        truck_web = Pedido.objects.create(punto_venta=foodtruck, tipo_entrega='mostrador',
                                          estado='entregado', tipo_pago='efectivo', total=900)
        pendiente = Pedido.objects.create(punto_venta=buffet, tipo_entrega='mostrador',
                                          estado='pendiente_confirmacion', tipo_pago='efectivo', total=600)
        instalacion = WebInstallation.objects.create(pk=1)
        Desktop6eInbox.objects.create(
            event_id=uuid4(), device_id=uuid4(), installation_id=instalacion.instance_id,
            tipo='cobro.para_llevar', origen='pedido:20',
            payload={'mostrador': 'foodtruck', 'fecha_cobro': timezone.now().isoformat(),
                     'medio': 'efectivo', 'total': '400', 'solicitud_id': str(uuid4())},
        )
        historial = reverse('gestion:historial', query={'fecha': timezone.localdate().isoformat()})
        self.assertContains(self.client.get(historial), 'Borrar historial de Caja principal')
        url = reverse('gestion:limpiar_historial', args=['menu'], query={'fecha': timezone.localdate().isoformat()})
        confirmacion = self.client.get(url)
        self.assertContains(confirmacion, '¿Limpiar el historial?')
        self.assertContains(confirmacion, 'name="confirmacion" value="archivar">¿Seguro?</button>')
        self.assertEqual(CorteHistorialVentas.objects.count(), 0)
        datos = {'confirmacion': 'archivar', 'operacion': str(confirmacion.context['operacion'])}
        self.assertRedirects(self.client.post(url, datos), historial)
        self.assertRedirects(self.client.post(url, datos), historial)
        self.assertEqual(CorteHistorialVentas.objects.get().mostrador, 'menu')
        self.assertEqual(set(Pedido.objects.filter(archivado_ventas=True).values_list('pk', flat=True)),
                         {legacy.pk, buffet_web.pk})
        buffet.refresh_from_db()
        foodtruck.refresh_from_db()
        self.assertEqual((buffet.ultimo_numero_pedido, buffet.serie_pedidos), (0, 1))
        self.assertEqual((foodtruck.ultimo_numero_pedido, foodtruck.serie_pedidos), (9, 0))
        resumen = self.client.get(historial).context
        self.assertEqual(resumen['cajas']['foodtruck']['total'], 1300)
        self.assertEqual(resumen['control_ventas']['total_ventas'], 2600)
        self.assertIsNone(resumen['corte'])

        otro = reverse('gestion:limpiar_historial', args=['foodtruck'], query={'volver': 'caja'})
        self.assertRedirects(self.client.post(otro, {**datos, 'operacion': str(uuid4())}), reverse('gestion:caja'))
        resumen = self.client.get(historial).context
        self.assertEqual(resumen['total'], 0)
        self.assertEqual(resumen['control_ventas']['total_ventas'], 2600)
        truck_web.refresh_from_db()
        pendiente.refresh_from_db()
        self.assertTrue(truck_web.archivado_ventas)
        self.assertFalse(pendiente.archivado_ventas)

    def test_limpieza_caja_requiere_propietario_csrf_y_confirmacion(self):
        url = reverse('gestion:limpiar_historial', args=['menu'])
        venta = Pedido.objects.create(estado='entregado', tipo_pago='efectivo', total=800)
        datos = {'confirmacion': 'archivar', 'operacion': str(uuid4())}
        self.client.force_login(self.operador)
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.force_login(self.propietario)
        self.assertContains(self.client.post(url, {'operacion': datos['operacion']}), 'No se pudo confirmar')
        protegido = Client(enforce_csrf_checks=True)
        protegido.force_login(self.propietario)
        self.assertEqual(protegido.post(url, datos).status_code, 403)
        venta.refresh_from_db()
        self.assertFalse(venta.archivado_ventas)

    def test_totales_caja_incluyen_ventas_archivadas_y_cae_de_produccion(self):
        self.client.force_login(self.propietario)
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        hoy = timezone.localdate()
        hora_venta = timezone.make_aware(datetime.combine(hoy, time(12)))
        dia_anterior = hoy - timedelta(days=1)
        foodtruck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        corte = CorteHistorialVentas.objects.create(operacion_id=uuid4())
        CorteHistorialVentas.objects.filter(pk=corte.pk).update(fecha=hora_venta + timedelta(minutes=1))
        Pedido.objects.create(total=1000, tipo_pago='efectivo', estado='entregado', tipo_entrega='mesa')
        Pedido.objects.create(total=2000, tipo_pago='cuenta_corriente', estado='listo', tipo_entrega='mesa',
                              archivado_ventas=True, corte_ventas=corte)
        Pedido.objects.create(total=7000, tipo_pago='ticket_salon_temporal', estado='listo', tipo_entrega='mesa')
        Pedido.objects.create(total=5000, tipo_pago='pendiente_para_llevar', estado='preparacion')
        directa = Pedido.objects.create(total=650, tipo_pago='efectivo', estado='preparacion',
                                        tipo_entrega='para_llevar', punto_venta=foodtruck,
                                        archivado_ventas=True, corte_ventas=corte)
        orden = PedidoParaLlevar.objects.create(pedido=directa, solicitud_id=uuid4(), fecha_cobro=hora_venta)
        instalacion = WebInstallation.objects.create(pk=1)
        for numero, monto, solicitud in ((31, 650, orden.solicitud_id), (32, 375, uuid4())):
            Desktop6eInbox.objects.create(
                event_id=uuid4(), device_id=uuid4(), installation_id=instalacion.instance_id,
                tipo='cobro.para_llevar', origen=f'pedido:{numero}',
                payload={'mostrador': 'foodtruck', 'fecha_cobro': hora_venta.isoformat(),
                         'solicitud_id': str(solicitud), 'medio': 'efectivo', 'total': str(monto)},
            )

        def comprobante(numero, total, fecha=hoy, entorno='produccion', estado='autorizada', cae='12345678901234'):
            borrador = BorradorFiscal.objects.create(operacion_id=uuid4(), mesa='7', total_estimado=total)
            FacturaFiscal.objects.create(
                borrador=borrador, estado=estado, entorno=entorno, cuit_emisor='20123456786',
                punto_venta=1, numero=numero, tipo_comprobante=6, fecha_comprobante=fecha.strftime('%Y%m%d'),
                cae=cae, total=total,
            )

        comprobante(1, 1100)
        comprobante(2, 375)
        comprobante(3, 950, fecha=dia_anterior)
        comprobante(4, 7000, entorno='homologacion')
        comprobante(5, 6000, estado='rechazada')
        comprobante(6, 8000, estado='incierto')
        comprobante(7, 9000, cae='')

        caja = self.client.get(reverse('gestion:caja'))
        self.assertContains(caja, 'Total ventas')
        self.assertContains(caja, 'Facturado en ARCA')
        self.assertEqual(caja.context['control_ventas'], {
            'total_ventas': Decimal('4025'), 'facturado_arca': Decimal('1475'), 'cantidad_facturas_arca': 2,
        })
        self.assertEqual(caja.context['total'], Decimal('1000'))
        historial = self.client.get(reverse('gestion:historial'), {'fecha': dia_anterior.isoformat()})
        self.assertEqual(historial.context['control_ventas']['facturado_arca'], Decimal('950'))
        salon = self.client.get(reverse('pedidos:salon_resumen_ventas_api')).json()
        self.assertEqual(salon['total_ventas'], 4025)
        self.assertEqual(salon['total_registrado'], 1000)
        self.assertEqual(salon['total_facturado_fiscal'], 1475)
        self.assertEqual(salon['cantidad_facturas_fiscales'], 2)

    @override_settings(SM_VAPID_PUBLICA='test', SM_VAPID_PRIVADA='test', SM_VAPID_CONTACTO='mailto:qa@example.invalid')
    def test_push_exige_csrf_y_valida_el_destino(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.propietario)
        cliente.get(reverse('gestion:dispositivos'))
        url = reverse('gestion:notificaciones')
        punto = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        claves = {'p256dh': base64.urlsafe_b64encode(punto).decode().rstrip('='),
                  'auth': base64.urlsafe_b64encode(bytes(range(16))).decode().rstrip('=')}
        datos = {'endpoint': 'https://fcm.googleapis.com/fcm/send/demo', 'keys': claves, 'eventos': ['pedido']}
        self.assertEqual(cliente.post(url, datos, content_type='application/json').status_code, 403)
        headers = {'HTTP_X_CSRFTOKEN': cliente.cookies['csrftoken'].value}
        self.assertEqual(cliente.post(url, datos, content_type='application/json', **headers).status_code, 200)
        self.assertEqual(GestionSuscripcion.objects.get().eventos, ['pedido'])
        datos['endpoint'] = 'https://example.invalid/endpoint'
        self.assertEqual(cliente.post(url, datos, content_type='application/json', **headers).status_code, 400)
        self.assertEqual(GestionSuscripcion.objects.count(), 1)

    @override_settings(SM_VAPID_PUBLICA='demo', SM_VAPID_PRIVADA='demo', SM_VAPID_CONTACTO='mailto:qa@example.invalid')
    def test_despacho_no_repite_avisos_y_solo_entrega_preferencias(self):
        self.client.force_login(self.propietario)
        self.client.get(reverse('gestion:inicio'))
        sesion = GestionSesion.objects.get(usuario=self.propietario)
        suscripcion = GestionSuscripcion.objects.create(
            sesion=sesion, endpoint='https://fcm.googleapis.com/fcm/send/demo', claves={}, eventos=['pedido'])
        aviso = GestionAviso.objects.create(tipo='pedido', referencia=17)
        GestionAviso.objects.create(tipo='cierre', referencia=18)
        with patch('pywebpush.webpush') as enviar:
            call_command('enviar_notificaciones_gestion')
            call_command('enviar_notificaciones_gestion')
        enviar.assert_called_once()
        self.assertEqual(json.loads(enviar.call_args.kwargs['data']), {'tipo': 'pedido', 'id': aviso.pk})
        self.assertEqual(GestionEnvio.objects.get(suscripcion=suscripcion).resultado, 'enviado')
