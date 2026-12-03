"""R24.9: regresión de permisos, con DB temporal y sin llamadas HTTP externas."""
from unittest.mock import patch
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from desktop6c.models import DesktopAccessToken


@override_settings(STERAK_6F12E_PILOTO=False, STERAK_6F12F_R52_DESKTOP=False)
class SeguridadR249Tests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        guard = patch('requests.sessions.Session.request', side_effect=AssertionError('Red externa prohibida en R24.9'))
        guard.start()
        self.addCleanup(guard.stop)

    def pin(self, csrf=False):
        c = Client(enforce_csrf_checks=csrf)
        s = c.session
        s['dashboard_auth'] = True
        s.save()
        return c

    def test_anonimo_no_administra_impresoras(self):
        self.assertEqual(self.client.get(reverse('pedidos:impresoras_obtener')).status_code, 403)
        for route in ('impresoras_guardar', 'impresoras_vincular'):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse('pedidos:'+route)).status_code, 403)

    def test_anonimo_no_modifica_plano_ni_grilla(self):
        self.assertEqual(self.client.get(reverse('pedidos:salon_layout_api')).status_code, 403)
        for route in ('salon_layout_api', 'guardar_mesas_visibles', 'cobros_directos_pc'):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse('pedidos:'+route)).status_code, 403)

    def test_anonimo_no_emite_ni_consulta_facturas(self):
        self.assertEqual(self.client.get(reverse('pedidos:fiscal_historial_5j')).status_code, 403)
        for route, args in (('fiscal_emitir_manual', []), ('fiscal_facturar_para_llevar_5j', [1]), ('fiscal_consultar_incierta', [1])):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(reverse('pedidos:'+route, args=args)).status_code, 403)

    @override_settings(STERAK_DESKTOP_MODE=False, SM_LOCAL_MODE=False)
    def test_pin_no_administra_equipos_remotos(self):
        c = self.pin()
        before = DesktopAccessToken.objects.count()
        for route in ('web_keys', 'equipos'):
            with self.subTest(route=route):
                r = c.post(reverse('desktop6c:'+route), {'action':'create', 'label':'Equipo ficticio'})
                self.assertEqual(r.status_code, 302)
                self.assertEqual(r['Location'], reverse('marca:acceso'))
        self.assertEqual(DesktopAccessToken.objects.count(), before)

    @override_settings(STERAK_DESKTOP_MODE=False, SM_LOCAL_MODE=False)
    def test_pin_no_administra_wifi_ni_datos_fiscales(self):
        c = self.pin()
        for name in ('marca:wifi_configurar', 'pedidos:fiscal_preparacion'):
            with self.subTest(route=name):
                r = c.post(reverse(name), {})
                self.assertEqual(r.status_code, 302)
                self.assertEqual(r['Location'], reverse('marca:acceso'))
        self.assertEqual(c.post(reverse('pedidos:fiscal_probar_conexion_arca')).status_code, 403)

    @override_settings(STERAK_DESKTOP_MODE=True)
    def test_pin_no_inicia_sync_manual_propietario(self):
        self.assertEqual(self.pin().post(reverse('desktop6c:sync_now')).status_code, 403)

    def test_impresoras_y_plano_exigen_csrf_con_pin(self):
        c = self.pin(csrf=True)
        for route in ('impresoras_guardar', 'impresoras_vincular', 'salon_layout_api', 'guardar_mesas_visibles', 'cobros_directos_pc', 'fiscal_emitir_manual'):
            with self.subTest(route=route):
                self.assertEqual(c.post(reverse('pedidos:'+route)).status_code, 403)

    def test_token_impresora_ausente_no_entrega_config(self):
        r = self.client.get(reverse('pedidos:ticketera_configuracion_api'))
        self.assertEqual(r.status_code, 403)
