from unittest.mock import Mock, patch
from uuid import uuid4

import requests
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from entregas_r25.models import AjustesTicketEfectivo, PreferenciasPago
from pedidos.models import Configuracion, Mozo

from .models import DesktopAccessToken, DesktopLink, DesktopRegisteredDevice, WebInstallation
from .operativa import CONFIGURACION, _ajustes, aplicar_operativa


class OperativaTests(TestCase):
    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_solo_equipo_registrado_lee_personal_y_configuracion(self):
        from .security import token_hash

        secreto = 'q' * 40
        token = DesktopAccessToken.objects.create(label='Caja ensayo', token_hash=token_hash(secreto))
        instalacion = WebInstallation.objects.create(pk=1)
        terminal = DesktopRegisteredDevice.objects.create(
            device_uid=uuid4(), installation_id=instalacion.instance_id, token=token, label='Caja ensayo')
        mozo = Mozo.objects.create(nombre='Encargado de ensayo')
        url = reverse('desktop6c:configuracion_operativa')
        autorizacion = {'HTTP_AUTHORIZATION': 'Bearer ' + secreto,
                        'HTTP_X_STERAK_INSTALLATION': str(instalacion.instance_id)}
        with patch.object(connection, 'vendor', 'postgresql'):
            self.assertEqual(self.client.get(url).status_code, 401)
            self.assertEqual(self.client.get(url, **autorizacion).status_code, 403)
            r = self.client.get(url, HTTP_X_STERAK_DEVICE=str(terminal.device_uid), **autorizacion)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()['mozos'], [{'id': mozo.pk, 'nombre': mozo.nombre}])
            self.assertEqual(set(r.json()), {'schema', 'installation_id', 'mozos', 'configuracion', 'pagos',
                                             'ticket_efectivo'})

    def test_importa_mozos_y_ajustes_sin_duplicar_ni_eliminar_personal_propio(self):
        instalacion = uuid4()
        mozo_local = Mozo.objects.create(nombre='Personal local')
        datos = {
            'schema': 1, 'installation_id': str(instalacion),
            'mozos': [{'id': 17, 'nombre': 'Mesa de ensayo'}],
            'configuracion': {**_ajustes(Configuracion, CONFIGURACION), 'numero_mesas_visibles': 120},
            'pagos': {'mercadopago': True, 'efectivo': True, 'mostrar_modo': True},
            'ticket_efectivo': {'activo': True},
        }
        aplicar_operativa(datos, instalacion)
        aplicar_operativa(datos, instalacion)
        self.assertEqual(Mozo.objects.get(nombre='Mesa de ensayo').pk, 17)
        self.assertEqual(Mozo.objects.count(), 2)
        self.assertEqual(Configuracion.objects.get(pk=1).numero_mesas_visibles, 120)
        self.assertTrue(PreferenciasPago.objects.get(pk=1).mostrar_modo)
        self.assertTrue(AjustesTicketEfectivo.objects.get(pk=1).activo)
        datos['mozos'] = []
        aplicar_operativa(datos, instalacion)
        self.assertEqual(list(Mozo.objects.all()), [mozo_local])

    def test_rechazo_de_otra_instalacion_no_reemplaza_la_copia_local(self):
        with self.assertRaises(ValueError):
            aplicar_operativa({'schema': 1, 'installation_id': str(uuid4())}, uuid4())
        self.assertFalse(Configuracion.objects.exists())

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_mostrador_nuevo_cobra_offline_y_reenvia_el_mismo_evento(self):
        from desktop6e.models import Desktop6eOutbox, Desktop6eSettings
        from desktop6e.sender import ReceptorNoListo, enviar_pendientes
        from pedidos.models import Categoria, Pedido, Producto, PuntoVenta

        Configuracion.objects.create(pk=1)
        puesto = PuntoVenta.objects.create(nombre='Terraza', slug='terraza')
        producto = Producto.objects.create(nombre='Bebida', precio=2500,
                                           categoria=Categoria.objects.create(nombre='Bebidas'))
        producto.puntos_venta.add(puesto)
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()
        pantalla = self.client.get(reverse('pedidos:caja_mostrador', args=[puesto.slug]))
        self.assertContains(pantalla, '?puesto=terraza')
        self.assertContains(pantalla, 'id="pl-aviso"', count=1)
        with (
            self.captureOnCommitCallbacks(execute=True),
            patch.dict('sys.modules', {'desktop6d.ruteo_r175b': Mock()}),
        ):
            venta = self.client.post(reverse('pedidos:pedidos_para_llevar') + '?puesto=terraza', {
                'solicitud_id': str(uuid4()), 'pago': 'efectivo',
                'items': [{'producto_id': producto.pk, 'cantidad': 1}],
            }, content_type='application/json')
        self.assertEqual(venta.status_code, 201)
        pedido = Pedido.objects.get(pk=venta.json()['pedido_id'])
        self.assertEqual(pedido.punto_venta, puesto)
        evento = Desktop6eOutbox.objects.get(tipo='cobro.para_llevar')
        self.assertEqual(evento.payload['mostrador'], 'terraza')
        Desktop6eSettings.objects.create(pk=1, enviar_automaticamente=True)
        with (
            patch('desktop6e.sender.comprobar_receptor', return_value=True),
            patch('desktop6e.sender._datos_vinculo') as vinculo,
            patch('desktop6e.sender.requests.post') as nube,
        ):
            vinculo.return_value = (
                DesktopLink.objects.create(server_url='https://buffetclubsm.com.ar',
                                           web_instance_id=uuid4(), token_ciphertext='prueba'),
                'https://buffetclubsm.com.ar', 'x' * 40,
            )
            nube.side_effect = requests.ConnectionError()
            with self.assertRaises(ReceptorNoListo):
                enviar_pendientes()
            evento.refresh_from_db()
            self.assertEqual(evento.status, 'pendiente')
            nube.side_effect = None
            respuesta = nube.return_value.__enter__.return_value
            respuesta.status_code = 201
            respuesta.content = b'{}'
            nube.side_effect = lambda *a, **kwargs: self._acuse(nube, respuesta, kwargs['json']['event_id'])
            self.assertEqual(enviar_pendientes()['pendientes'], 0)
        evento.refresh_from_db()
        self.assertEqual(evento.status, 'confirmado')
        self.assertIsNotNone(evento.acknowledged_at)

    @staticmethod
    def _acuse(nube, respuesta, evento):
        respuesta.json.return_value = {'status': 'ok', 'event_id': evento}
        return nube.return_value

    @override_settings(STERAK_DESKTOP_MODE=False)
    def test_caja_central_cuenta_la_venta_sincronizada_una_sola_vez(self):
        from desktop6e.models import Desktop6eInbox
        from pedidos.models import Pedido, PedidoParaLlevar, PuntoVenta
        from pedidos.ventas_jornada import resumen_cajas

        ahora = timezone.now()
        puesto = PuntoVenta.objects.create(nombre='Terraza', slug='terraza')
        instalacion = WebInstallation.objects.create(pk=1)
        solicitud = uuid4()
        Desktop6eInbox.objects.create(
            event_id=uuid4(), device_id=uuid4(), installation_id=instalacion.instance_id,
            tipo='cobro.para_llevar', origen='pedido:12',
            payload={'mostrador': puesto.slug, 'solicitud_id': str(solicitud),
                     'medio': 'efectivo', 'total': '2500', 'fecha_cobro': ahora.isoformat()},
        )
        self.assertEqual(resumen_cajas()['cajas']['terraza']['total'], 2500)
        central = Pedido.objects.create(
            punto_venta=puesto, estado='preparacion', tipo_pago='efectivo',
            tipo_entrega='para_llevar', total=2500)
        PedidoParaLlevar.objects.create(pedido=central, solicitud_id=solicitud, fecha_cobro=ahora)
        self.assertEqual(resumen_cajas()['cajas']['terraza']['total'], 2500)
