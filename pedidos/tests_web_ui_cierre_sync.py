"""Regresiones de cierre de turno y sincronización, probar en base TEST."""
import json
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.urls import reverse

class CierreTurnoSeguroTests(TestCase):
    def setUp(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()

    def test_enlace_viejo_get_redirige_sin_efecto(self):
        r = self.client.get(reverse('pedidos:eliminar_todo_historial'))
        self.assertEqual(r.status_code, 302)
        self.assertIn('/dashboard/', r['Location'])

    def test_endpoint_no_permite_get(self):
        r = self.client.get(reverse('pedidos:reiniciar_historial_ventas'))
        self.assertEqual(r.status_code, 405)

    def test_necesita_confirmacion_explicita(self):
        r = self.client.post(reverse('pedidos:reiniciar_historial_ventas'),
                             data=json.dumps({'confirmacion':'INCORRECTO'}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_cierre_confirmado_crea_corte_sin_borrar_ventas(self):
        from pedidos.models import CorteHistorialVentas
        r = self.client.post(reverse('pedidos:reiniciar_historial_ventas'),
                             data=json.dumps({'confirmacion':'CERRAR'}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['status'], 'ok')
        self.assertEqual(CorteHistorialVentas.objects.count(), 1)

    def test_ventas_archivadas_no_aparecen_en_cierre_actual(self):
        from pedidos.models import Pedido
        p = Pedido.objects.create(estado='listo', total='1700',
                                  tipo_entrega='mesa', tipo_pago='efectivo')
        primera = self.client.get(reverse('pedidos:api_resumen_ventas'))
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(primera.json()['gran_total'], 1700.0)
        r = self.client.post(reverse('pedidos:reiniciar_historial_ventas'),
                             data=json.dumps({'confirmacion':'CERRAR'}),
                             content_type='application/json')
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertTrue(p.archivado_ventas)
        self.assertEqual(Pedido.objects.count(), 1)  # original conservado
        posterior = self.client.get(reverse('pedidos:api_resumen_ventas'))
        self.assertEqual(posterior.status_code, 200)
        self.assertEqual(posterior.json()['gran_total'], 0.0)

class CatalogoRenderSeguroTests(TestCase):
    def test_token_sin_configurar_no_expone_catalogo(self):
        with patch.dict('os.environ', {'SM_CATALOGO_SYNC_TOKEN':''}):
            r = self.client.get(reverse('pedidos:catalogo_buffet_escritorio'))
        self.assertEqual(r.status_code, 503)

    def test_token_incorrecto_no_expone_catalogo(self):
        with patch.dict('os.environ', {'SM_CATALOGO_SYNC_TOKEN':'x'*48}):
            r = self.client.get(reverse('pedidos:catalogo_buffet_escritorio'),
                                HTTP_AUTHORIZATION='Bearer incorrecta')
        self.assertEqual(r.status_code, 401)
