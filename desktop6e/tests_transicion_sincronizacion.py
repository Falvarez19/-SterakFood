"""R17.4.2: pruebas de incorporación conservadora; sin red real ni ventas."""
import json
from uuid import uuid4
from unittest.mock import patch
from django.test import RequestFactory, TestCase, override_settings
from desktop6c.models import WebInstallation, DesktopAccessToken, DesktopRegisteredDevice
from desktop6e.models import Desktop6f12MesaMirror, Desktop6f12ManagedDevice, Desktop6f12SyncCheckpoint, WebSharedSalon
from desktop6e import bidirectional_6f12e, mesas_6f12
from desktop6e.mesas_sender_6f12 import enviar_estado

@override_settings(STERAK_DESKTOP_MODE=False, STERAK_6F12E_PILOTO=True)
class IncorporacionR1742(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.web = WebInstallation.objects.create(pk=1)
        self.uid = uuid4()
        self.token = DesktopAccessToken.objects.create(label='PC prueba', token_hash='a'*64)
        DesktopRegisteredDevice.objects.create(device_uid=self.uid, installation_id=self.web.instance_id,
                                              token=self.token, label='PC prueba')
        self.central = WebSharedSalon.objects.create(pk=1, version=111, datos={})
        self.legacy = Desktop6f12MesaMirror.objects.create(
            device_id=self.uid, installation_id=self.web.instance_id, version=17,
            snapshot={'2': {'mozo':'Marcelo','items':[{'nombre':'Cafe','cantidad':1,'precio':'8000'}],'total':'8000'}},
            digest='b'*64, token_label=self.token.label)

    def post(self, cuentas=None, version=111):
        req = self.factory.post('/desktop/api/v1/mesas-sync-6f12e/',
            data=json.dumps({'schema':1,'expected_version':version,'cuentas':cuentas or {}}),
            content_type='application/json', HTTP_X_STERAK_DEVICE=str(self.uid),
            HTTP_X_STERAK_INSTALLATION=str(self.web.instance_id))
        with patch.object(bidirectional_6f12e, 'disponible', return_value=True), \
             patch.object(bidirectional_6f12e, '_authenticate', return_value=self.token):
            return bidirectional_6f12e.api(req)

    def legacy_post(self):
        req = self.factory.post('/desktop/api/v1/mesas-6f12/',
            data=json.dumps({'schema':1,'installation_id':str(self.web.instance_id),
                'device_id':str(self.uid),'version':18,'mesas':{}}), content_type='application/json')
        with patch.object(mesas_6f12.connection, 'vendor', 'postgresql'), \
             patch.object(mesas_6f12, '_authenticate', return_value=self.token):
            return mesas_6f12.recibir_mesas(req)

    def listado(self):
        req = self.factory.get('/salon/api/mesas-desktop-6f12/')
        req.session = {'dashboard_auth': True}
        with patch.object(mesas_6f12.connection, 'vendor', 'postgresql'):
            return json.loads(mesas_6f12.estado_mesas_web(req).content)['dispositivos']

    def test_no_descarta_cuenta_legada(self):
        self.assertEqual(self.post().status_code, 409)
        self.assertFalse(Desktop6f12ManagedDevice.objects.get(pk=self.uid).activated)
        self.legacy.refresh_from_db()
        self.assertIn('2', self.legacy.snapshot)
        self.assertEqual(len(self.listado()), 1)

    def test_conciliar_vacia_y_no_volver_al_protocolo_anterior(self):
        self.assertEqual(self.legacy_post().status_code, 200)
        self.assertEqual(self.post().status_code, 200)
        self.assertTrue(Desktop6f12ManagedDevice.objects.get(pk=self.uid).activated)
        self.assertEqual(self.legacy_post().status_code, 409)
        self.assertEqual(self.listado(), [])
        self.central.refresh_from_db()
        self.assertEqual(self.central.version, 111)
        self.assertEqual(self.central.datos, {})

    def test_primera_conciliacion_no_modifica_neon(self):
        self.assertEqual(self.legacy_post().status_code, 200)
        cuenta = {'2': {'items':[{'producto_id':1,'codigo':'1','nombre':'Cafe','cantidad':1,'precio':8000}]}}
        self.assertEqual(self.post(cuenta).status_code, 409)
        self.assertEqual(self.post(version=110).status_code, 409)
        self.central.refresh_from_db()
        self.assertEqual(self.central.datos, {})

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_cliente_no_retrocede_al_espejo(self):
        Desktop6f12SyncCheckpoint.objects.create(pk=1, inicializado=True)
        with self.assertRaises(RuntimeError):
            enviar_estado()
