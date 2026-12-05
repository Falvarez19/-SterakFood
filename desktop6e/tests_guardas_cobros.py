"""R5.3A: pruebas de acceso a una sola PC/mesa; sin POST a Neon."""
import json
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, RequestFactory, override_settings
from desktop6e.cobros_6f12f import _piloto_r53, _disponible_r53, api


# R5.3A FIX HTTP 404: El receptor central es exclusivo de Render.
# Los tests ejecutan settings_desktop, pero esta clase comprueba el servidor
# WEB. Simular solo esa configuración, manteniendo aislados los mocks/DB.
@override_settings(STERAK_DESKTOP_MODE=False)
class GuardasR53(SimpleTestCase):
    def setUp(self):
        self.dev = uuid4()
        self.inst = uuid4()
        self.rf = RequestFactory()

    @override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO='',
                       STERAK_6F12F_R53_PILOTO_MESA='')
    def test_denegado_sin_configuracion(self):
        self.assertIsNone(_piloto_r53())
        with patch('desktop6e.cobros_6f12f._disponible', return_value=True):
            self.assertFalse(_disponible_r53(self.dev, '3'))

    def test_uuid_invalido_y_mesa_fuera_de_rango(self):
        for equipo, mesa in [('no-es-uuid','3'), (str(self.dev),'0'),
                             (str(self.dev),'201'), (str(self.dev),'03'),
                             (str(self.dev),'tres'), (str(self.dev),'')]:
            with self.subTest(equipo=equipo,mesa=mesa), override_settings(
                STERAK_6F12F_R53_PILOTO_EQUIPO=equipo,
                STERAK_6F12F_R53_PILOTO_MESA=mesa):
                self.assertIsNone(_piloto_r53())

    def test_equipo_y_mesa_permitidos_solo_si_servidor_activo(self):
        with override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO=str(self.dev),
                               STERAK_6F12F_R53_PILOTO_MESA='3'):
            with patch('desktop6e.cobros_6f12f._disponible',return_value=False):
                self.assertFalse(_disponible_r53(self.dev,'3'))
            with patch('desktop6e.cobros_6f12f._disponible',return_value=True):
                self.assertTrue(_disponible_r53(self.dev,'3'))
                self.assertFalse(_disponible_r53(uuid4(),'3'))
                self.assertFalse(_disponible_r53(self.dev,'7'))

    def _request(self,method, mesa=None):
        path='/desktop/api/v1/cobros-6f12f/'
        if method=='GET':return self.rf.get(path)
        return self.rf.post(path,data=json.dumps({'mesa':mesa}),content_type='application/json')

    def test_get_indica_guardas_sin_escritura(self):
        req=self._request('GET')
        with patch('desktop6e.cobros_6f12f._authenticate',return_value=object()), \
             patch('desktop6e.cobros_6f12f._identidad',return_value=(self.inst,self.dev)), \
             patch('desktop6e.cobros_6f12f.connection') as conn, \
             patch('desktop6e.cobros_6f12f._disponible_r53',return_value=False), \
             patch('desktop6e.cobros_6f12f._cobrar') as cobrar:
            conn.vendor='postgresql'
            result=api(req)
            self.assertEqual(result.status_code,200)
            data=json.loads(result.content)
            self.assertEqual(data['r53_guardas'],'equipo_y_mesa')
            self.assertFalse(data['cobros_habilitados'])
            cobrar.assert_not_called()

    def test_post_no_autorizado_no_ejecuta_cobro(self):
        req=self._request('POST','7')
        with patch('desktop6e.cobros_6f12f._authenticate',return_value=object()), \
             patch('desktop6e.cobros_6f12f._identidad',return_value=(self.inst,self.dev)), \
             patch('desktop6e.cobros_6f12f._disponible_r53',return_value=False), \
             patch('desktop6e.cobros_6f12f._cobrar') as cobrar:
            result=api(req)
            self.assertEqual(result.status_code,409)
            cobrar.assert_not_called()

    def test_post_mesa_equivocada_no_ejecuta_cobro(self):
        with override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO=str(self.dev),
                               STERAK_6F12F_R53_PILOTO_MESA='3'):
            with patch('desktop6e.cobros_6f12f._authenticate',return_value=object()), \
                 patch('desktop6e.cobros_6f12f._identidad',return_value=(self.inst,self.dev)), \
                 patch('desktop6e.cobros_6f12f._disponible',return_value=True), \
                 patch('desktop6e.cobros_6f12f._cobrar') as cobrar:
                resp=api(self._request('POST','7'))
                self.assertEqual(resp.status_code,409)
                cobrar.assert_not_called()

    def test_post_mesa_autorizada_solo_invoca_cobrar_mock(self):
        with override_settings(STERAK_6F12F_R53_PILOTO_EQUIPO=str(self.dev),
                               STERAK_6F12F_R53_PILOTO_MESA='3'):
            with patch('desktop6e.cobros_6f12f._authenticate',return_value=object()), \
                 patch('desktop6e.cobros_6f12f._identidad',return_value=(self.inst,self.dev)), \
                 patch('desktop6e.cobros_6f12f._disponible',return_value=True), \
                 patch('desktop6e.cobros_6f12f._cobrar',return_value={'status':'mock','simulado':True}) as cobrar:
                resp=api(self._request('POST','3'))
                self.assertEqual(resp.status_code,200)
                self.assertEqual(json.loads(resp.content)['status'],'mock')
                cobrar.assert_called_once()
