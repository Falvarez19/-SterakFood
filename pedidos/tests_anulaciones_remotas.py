from datetime import timedelta
from unittest.mock import Mock, patch
from uuid import uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from desktop6c.models import DesktopAccessToken, DesktopRegisteredDevice, WebInstallation
from desktop6c.security import token_hash
from desktop6e.models import Desktop6eDevice, Desktop6eOutbox, Desktop6f12ManagedDevice, SolicitudAnulacionSalon, WebSharedSalon
from .anulaciones_remotas import estado_grilla, huella_cuenta, procesar_en_desktop, validar_cambio_cuentas
from .anulaciones_salon import _items, validar_cuenta_para_cobro
from .models import AnulacionSalon, Configuracion, FacturaFiscal, OperacionCobroSalon, Pedido, RespaldoMesasLocal


@override_settings(STERAK_6F12E_PILOTO=True, STERAK_COBRO_CRUZADO_WEB=True,
                   STERAK_DESKTOP_MODE=False, SM_LOCAL_MODE=False)
class AnulacionRemotaTests(TestCase):
    def setUp(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        Configuracion.objects.create(pk=1, salon_habilitado=True)
        self.instalacion = WebInstallation.objects.create(pk=1).instance_id
        self.equipo = uuid4()
        self.otro = uuid4()
        self.token = 'prueba-' + 'a' * 40
        self.otro_token = 'prueba-' + 'b' * 40
        for equipo, raw in ((self.equipo, self.token), (self.otro, self.otro_token)):
            token = DesktopAccessToken.objects.create(label=str(equipo), token_hash=token_hash(raw))
            DesktopRegisteredDevice.objects.create(device_uid=equipo, installation_id=self.instalacion,
                                                    token=token, label='Caja Salón')
            Desktop6f12ManagedDevice.objects.create(device_id=equipo, installation_id=self.instalacion,
                         token_label=token.label, activated=True, last_seen_at=timezone.now())
        self.cuenta_id = str(uuid4())
        self.items = [{'producto_id': 9, 'codigo': '9', 'nombre': 'Café', 'cantidad': 2, 'precio': 3500}]
        self.cuenta = {'pos_id': self.cuenta_id, '_sf12e_device': str(self.equipo),
                       'mozo_nombre': 'Andrea', 'items': self.items}
        self.registro = WebSharedSalon.objects.create(pk=1, version=4, datos={'50': self.cuenta})

    def solicitar(self, version=4, **extra):
        with patch('pedidos.anulaciones_salon.activo', return_value=True):
            return self.client.post(reverse('pedidos:anular_cuenta_salon'),
                                    {'mesa': '50', 'cuenta_id': self.cuenta_id,
                                     'confirmar': True, 'version': version, 'items': self.items, **extra},
                                    content_type='application/json')

    def equipo_post(self, sid, datos, otro=False):
        with patch('pedidos.anulaciones_remotas.activo', return_value=True):
            return self.client.post(reverse('pedidos:solicitud_anulacion_central', args=[sid]), datos,
                                    content_type='application/json', HTTP_AUTHORIZATION='Bearer ' + (self.otro_token if otro else self.token),
                                    HTTP_X_STERAK_DEVICE=str(self.otro if otro else self.equipo),
                                    HTTP_X_STERAK_INSTALLATION=str(self.instalacion))

    def test_solicitud_confirmada_por_caja_una_vez(self):
        resp = self.solicitar()
        self.assertEqual(resp.status_code, 200, resp.content)
        solicitud = resp.json()
        self.assertEqual(solicitud['status'], 'pendiente')
        sid = solicitud['solicitud_id']
        self.assertEqual(self.solicitar().json()['solicitud_id'], sid)
        self.assertFalse(AnulacionSalon.objects.exists())
        with self.assertRaisesMessage(ValueError, 'solicitud de anulación pendiente'):
            validar_cuenta_para_cobro(self.cuenta_id)
        with self.assertRaisesMessage(ValueError, 'solicitud de anulación en curso'):
            validar_cambio_cuentas(self.registro.datos, {})
        self.assertEqual(self.equipo_post(sid, {'accion': 'tomar'}, otro=True).status_code, 403)
        self.assertEqual(self.equipo_post(sid, {'accion': 'tomar'}).json()['status'], 'procesando')
        payload = {
            'accion': 'confirmar', 'cuenta_hash': huella_cuenta('50', self.cuenta),
            'anulacion': {'cuenta_id': self.cuenta_id, 'mesa': '50', 'total': '7000.00',
                         'items': _items(self.items), 'pedidos': [], 'fecha': timezone.now().isoformat(),
                         'turno': 'prueba', 'mozo': 'Andrea', 'operador': 'POS'},
        }
        respuesta = self.equipo_post(sid, payload)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['status'], 'ok')
        self.assertEqual(self.equipo_post(sid, payload).json(), respuesta.json())
        self.registro.refresh_from_db()
        self.assertEqual((self.registro.datos, self.registro.version), ({}, 5))
        self.assertEqual(AnulacionSalon.objects.count(), 1)
        self.assertEqual(AnulacionSalon.objects.get().total, 7000)
        self.assertFalse(OperacionCobroSalon.objects.exists())
        self.assertFalse(FacturaFiscal.objects.exists())
        self.assertFalse(Pedido.objects.exists())
        with self.assertRaisesMessage(ValueError, 'ya fue anulada'):
            validar_cambio_cuentas({}, {'50': self.cuenta})

    def test_origen_desconectado_y_vencimiento(self):
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now()-timedelta(minutes=3))
        respuesta = self.solicitar()
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        datos = respuesta.json()
        self.assertEqual(datos['status'], 'pendiente')
        self.assertTrue(datos['esperando_conexion'])
        self.assertTrue(datos['retirable'])
        sid = datos['solicitud_id']
        self.assertGreater(SolicitudAnulacionSalon.objects.get(pk=sid).vence, timezone.now()+timedelta(hours=23))
        self.assertEqual(estado_grilla()['50']['solicitud_id'], sid)
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.datos, {'50': self.cuenta})
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertEqual(self.solicitar().json()['solicitud_id'], sid)
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now())
        url = reverse('pedidos:estado_anulacion_salon', args=[sid])
        self.assertFalse(self.client.get(url).json()['esperando_conexion'])
        SolicitudAnulacionSalon.objects.filter(pk=sid).update(vence=timezone.now()-timedelta(seconds=1))
        self.assertNotIn('50', estado_grilla())
        self.assertEqual(self.equipo_post(sid, {'accion': 'tomar'}).json()['status'], 'vencida')
        self.assertNotEqual(self.solicitar().json()['solicitud_id'], sid)
        self.assertFalse(AnulacionSalon.objects.exists())

    def test_contingencia_cierra_sin_esperar_a_la_caja(self):
        from desktop6e.bidirectional_client_6f12e import ConflictoSync, _merge, _ocupadas
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now()-timedelta(minutes=3))
        sid = self.solicitar().json()['solicitud_id']
        respuesta = self.solicitar(contingencia_confirmada=True)
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['status'], 'ok')
        self.assertEqual(self.solicitar(contingencia_confirmada=True).json()['status'], 'ok')
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.datos, {})
        solicitud = SolicitudAnulacionSalon.objects.get(pk=sid)
        self.assertEqual(solicitud.estado, 'confirmada')
        self.assertIn('contingencia', solicitud.observacion)
        self.assertEqual(AnulacionSalon.objects.count(), 1)
        self.assertEqual(AnulacionSalon.objects.get().total, 7000)
        self.assertFalse(OperacionCobroSalon.objects.exists())
        self.assertFalse(FacturaFiscal.objects.exists())
        base = _ocupadas({'50': self.cuenta})
        cierres = [{'mesa': '50', 'cuenta_hash': solicitud.cuenta_hash, 'version': solicitud.version_resultado}]
        self.assertEqual(_merge(base, base, {}, str(self.equipo), cierres, 4, True), {})
        modificado = _ocupadas({'50': {**self.cuenta, 'items': [{**self.items[0], 'cantidad': 3}]}})
        with self.assertRaises(ConflictoSync):
            _merge(base, modificado, {}, str(self.equipo), cierres, 4, False)

    def test_contingencia_no_interrumpe_caja_conectada_o_procesando(self):
        self.assertEqual(self.solicitar(contingencia_confirmada=True).status_code, 409)
        sid = self.solicitar().json()['solicitud_id']
        self.assertEqual(self.equipo_post(sid, {'accion': 'tomar'}).json()['status'], 'procesando')
        Desktop6f12ManagedDevice.objects.filter(pk=self.equipo).update(last_seen_at=timezone.now()-timedelta(minutes=3))
        self.assertEqual(self.solicitar(contingencia_confirmada=True).status_code, 409)
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertEqual(SolicitudAnulacionSalon.objects.get(pk=sid).estado, 'procesando')

    def test_retirar_pendiente_antes_de_tomar(self):
        sid = self.solicitar().json()['solicitud_id']
        url = reverse('pedidos:estado_anulacion_salon', args=[sid])
        respuesta = self.client.post(url, {'accion': 'retirar'}, content_type='application/json')
        self.assertEqual(respuesta.json()['status'], 'retirada')
        self.assertNotIn('50', estado_grilla())
        self.assertEqual(self.equipo_post(sid, {'accion': 'tomar'}).json()['status'], 'retirada')
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.datos, {'50': self.cuenta})
        self.assertFalse(AnulacionSalon.objects.exists())
        validar_cuenta_para_cobro(self.cuenta_id)
        otro_sid = self.solicitar().json()['solicitud_id']
        self.assertNotEqual(sid, otro_sid)
        self.assertEqual(self.equipo_post(otro_sid, {'accion': 'tomar'}).json()['status'], 'procesando')
        otro_url = reverse('pedidos:estado_anulacion_salon', args=[otro_sid])
        self.assertEqual(self.client.post(otro_url, {'accion': 'retirar'}, content_type='application/json').status_code, 409)
        self.assertEqual(SolicitudAnulacionSalon.objects.get(pk=otro_sid).estado, 'procesando')

    def test_cuenta_cambio_antes_de_reconectar(self):
        sid = self.solicitar().json()['solicitud_id']
        self.registro.datos['50']['items'][0]['cantidad'] = 3
        self.registro.save(update_fields=['datos'])
        respuesta = self.equipo_post(sid, {'accion': 'tomar'})
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        self.assertEqual(respuesta.json()['status'], 'rechazada')
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertNotIn('50', estado_grilla())
        self.registro.refresh_from_db()
        self.assertEqual(self.registro.datos['50']['items'][0]['cantidad'], 3)

    @override_settings(STERAK_DESKTOP_MODE=True, SM_LOCAL_MODE=True,
                       STERAK_6F12F_R52_DESKTOP=False, DESKTOP_INSTALL_NAME='Prueba')
    def test_desktop_rechaza_solicitud_si_cobro_sin_conexion(self):
        respaldo = RespaldoMesasLocal.objects.create(
            pk=1, version=4, datos={'50': {**self.cuenta, 'pos_cobro_parcial': True}})
        solicitud = {'id': str(uuid4()), 'mesa': '50', 'cuenta_id': self.cuenta_id,
                     'cuenta_hash': huella_cuenta('50', self.cuenta), 'operador': 'POS'}
        mensajes = []

        def post(url, **kwargs):
            datos = kwargs['json']
            mensajes.append(datos)
            respuesta = Mock(status_code=200)
            respuesta.json.return_value = {'status': 'procesando' if datos['accion'] == 'tomar' else 'rechazada'}
            cm = Mock()
            cm.__enter__ = Mock(return_value=respuesta)
            cm.__exit__ = Mock(return_value=False)
            return cm

        with patch('pedidos.anulaciones_remotas.requests.post', side_effect=post):
            procesar_en_desktop('https://example.test', self.token, {}, [solicitud], {9: 9}, str(self.equipo))
        self.assertEqual([m['accion'] for m in mensajes], ['tomar', 'rechazar'])
        respaldo.refresh_from_db()
        self.assertTrue(respaldo.datos['50']['pos_cobro_parcial'])
        self.assertFalse(AnulacionSalon.objects.exists())
        self.assertFalse(Desktop6eOutbox.objects.filter(tipo='anulacion.salon').exists())

    @override_settings(STERAK_DESKTOP_MODE=True, SM_LOCAL_MODE=True,
                       STERAK_6F12F_R52_DESKTOP=False, DESKTOP_INSTALL_NAME='Prueba')
    def test_caja_titular_puede_anular_localmente(self):
        Desktop6eDevice.objects.create(pk=1, uid=self.equipo)
        respaldo = RespaldoMesasLocal.objects.create(pk=1, version=4, datos={'50': self.cuenta})
        respuesta = self.client.post(reverse('pedidos:anular_cuenta_salon'),
                                    {'mesa': '50', 'cuenta_id': self.cuenta_id, 'confirmar': True,
                                     'version': 4, 'items': self.items}, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        respaldo.refresh_from_db()
        self.assertEqual(respaldo.datos, {})
        self.assertEqual(Desktop6eOutbox.objects.filter(tipo='anulacion.salon').count(), 1)

    @override_settings(STERAK_DESKTOP_MODE=True, SM_LOCAL_MODE=True,
                       STERAK_6F12F_R52_DESKTOP=False, DESKTOP_INSTALL_NAME='Prueba')
    def test_procesar_en_sqlite_y_reintentar_confirmacion(self):
        respaldo = RespaldoMesasLocal.objects.create(pk=1, version=4, datos={'50': self.cuenta})
        solicitud = {'id': str(uuid4()), 'mesa': '50', 'cuenta_id': self.cuenta_id,
                     'cuenta_hash': huella_cuenta('50', self.cuenta), 'operador': 'POS'}
        mensajes = []

        def post(url, **kwargs):
            datos = kwargs['json']
            mensajes.append(datos)
            respuesta = Mock(status_code=200)
            respuesta.json.return_value = {'status': 'procesando' if datos['accion'] == 'tomar' else 'ok'}
            cm = Mock()
            cm.__enter__ = Mock(return_value=respuesta)
            cm.__exit__ = Mock(return_value=False)
            return cm

        with patch('pedidos.anulaciones_remotas.requests.post', side_effect=post):
            for _ in range(2):
                self.assertTrue(procesar_en_desktop('https://example.test', self.token, {}, [solicitud], {9: 9}, str(self.equipo)))
        respaldo.refresh_from_db()
        self.assertEqual(respaldo.datos, {})
        self.assertEqual(AnulacionSalon.objects.count(), 1)
        self.assertEqual(mensajes[1], mensajes[3])
        self.assertEqual(Desktop6eOutbox.objects.filter(tipo='anulacion.salon').count(), 1)
