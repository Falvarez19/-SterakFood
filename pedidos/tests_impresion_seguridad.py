"""Pruebas del control de impresión y roles (ejecutar con manage.py test pedidos.tests_impresion_seguridad)."""
import json
from unittest.mock import patch
from django.test import TestCase, override_settings, Client
from django.urls import reverse
from .seguridad_pos import rol_de_pin


class SeguridadImpresionTests(TestCase):
    def test_pin_roles_separados(self):
        env={'SM_OWNER_PIN':'12345678','SM_ADMIN_PIN':'99998888','SM_CAJERO_PIN':'77776666'}
        with patch.dict('os.environ',env,clear=False):
            self.assertEqual(rol_de_pin('77776666'),'cajero')
            self.assertEqual(rol_de_pin('12345678'),'propietario')
            self.assertIsNone(rol_de_pin('5968'))

    def test_agente_no_vinculado_no_puede_consultar(self):
        respuesta=self.client.get(reverse('pedidos:agente_web_pendientes'))
        self.assertEqual(respuesta.status_code,403)

    def test_legacy_cerrada_rechaza_sin_token(self):
        with patch.dict('os.environ',{'SM_LEGACY_PRINT_API':'0'}):
            respuesta=self.client.get(reverse('pedidos:api_pedidos_pendientes'))
        self.assertEqual(respuesta.status_code,403)

    def test_reporte_estado_rechaza_sin_token(self):
        respuesta=self.client.post(reverse('pedidos:agente_web_estado_sector'),
            data=json.dumps({'pedido_id':1,'sector':'cocina','estado':'ok'}),content_type='application/json')
        self.assertEqual(respuesta.status_code,403)

    def test_panel_estado_solo_con_sesion(self):
        respuesta=self.client.get(reverse('pedidos:impresoras_estado_sectores'))
        self.assertEqual(respuesta.status_code,403)
