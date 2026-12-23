"""Simular pérdidas de red y recuperación en los sincronizadores reales."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from desktop6c.management.commands import desktop_sync_loop, desktop_foodtruck_web_loop
from desktop6e.management.commands import desktop_mesas_sync_loop, desktop_outbox_loop
from desktop6e.sender import ReceptorNoListo
from pedidos import foodtruck_web


class FinCiclos(Exception):
    pass


@override_settings(STERAK_DESKTOP_MODE=True, STERAK_6F12E_PILOTO=True,
                   DESKTOP_FOODTRUCK_OFFLINE=False)
class ReconexionTests(SimpleTestCase):
    def ejecutar(self, modulo, intervalos, parches):
        esperas = []

        def dormir(segundos):
            esperas.append(segundos)
            if len(esperas) == len(intervalos):
                raise FinCiclos

        with ExitStack() as stack:
            stack.enter_context(patch.object(modulo, 'close_old_connections'))
            stack.enter_context(patch.object(modulo.time, 'sleep', side_effect=dormir))
            for parche in parches:
                stack.enter_context(parche)
            with self.assertRaises(FinCiclos):
                modulo.Command().handle()
        self.assertEqual(esperas, intervalos)

    def test_catalogo_reintenta_resultado_fallido_y_recupera_intervalo(self):
        self.ejecutar(desktop_sync_loop, [5, 10, 15, 15, 120], [
            patch.object(desktop_sync_loop, 'actualizar_operativa', return_value=None),
            patch('desktop6e.cuentas_sync.actualizar_cuentas'),
            patch.object(desktop_sync_loop, 'escritorio_con_plano_central', return_value=False),
            patch.object(desktop_sync_loop, 'run_sync', side_effect=[False, False, False, False, True]),
            patch.object(desktop_sync_loop.DesktopLink.objects, 'exists', return_value=True),
            patch('entregas_r25.contact_client.run_agenda'),
        ])

    def test_mesas_reintentan_sin_intervencion(self):
        self.ejecutar(desktop_mesas_sync_loop, [5, 10, .7], [
            patch.object(desktop_mesas_sync_loop, 'sincronizar_una_vez', side_effect=[
                requests.ConnectionError(), requests.Timeout(), 'Mesas conciliadas']),
        ])

    def test_outbox_reintenta_y_drena_pendientes(self):
        self.ejecutar(desktop_outbox_loop, [5, 10, 5, 20], [
            patch.object(desktop_outbox_loop, 'reconcile'),
            patch.object(desktop_outbox_loop, 'enviar_pendientes', side_effect=[
                ReceptorNoListo('Sin red'), requests.ConnectionError(),
                {'enviados': 20, 'pendientes': 1}, {'enviados': 1, 'pendientes': 0}]),
        ])

    def test_un_mostrador_fallido_no_detiene_los_demas(self):
        consulta = patch.object(desktop_foodtruck_web_loop, 'actualizar_pedidos_web',
                                 side_effect=[requests.ConnectionError(), True, True, True, True, True])
        with consulta as actualizar:
            self.ejecutar(desktop_foodtruck_web_loop, [5, 10], [
                patch.object(desktop_foodtruck_web_loop.PuntoVenta.objects, 'exclude',
                             **{'return_value.order_by.return_value.values_list.return_value': ['foodtruck', 'otro']}),
            ])
            self.assertEqual([c.args[0] for c in actualizar.call_args_list],
                             ['menu', 'foodtruck', 'otro'] * 2)

    def test_copia_pedidos_se_conserva_y_se_actualiza_al_reconectar(self):
        with TemporaryDirectory() as directorio, override_settings(DATA_DIR=Path(directorio)):
            anterior = {'conectado': True, 'ultima_consulta': timezone.now().isoformat(),
                        'pedidos': [{'id': 1}], 'total': 1}
            foodtruck_web._directorio('menu').mkdir(parents=True)
            foodtruck_web._guardar(anterior, 'menu')
            def recuperar(*args):
                foodtruck_web._guardar({**anterior, 'pedidos': [{'id': 2}]}, 'menu')
            with patch.object(foodtruck_web, '_vinculo', return_value=('servidor', {})), \
                    patch.object(foodtruck_web, '_consultar', side_effect=requests.ConnectionError()):
                self.assertFalse(foodtruck_web.actualizar_pedidos_web('menu'))
                copia = foodtruck_web.leer_pedidos_web('menu')
                self.assertFalse(copia['conectado'])
                self.assertEqual(copia['pedidos'], [{'id': 1}])
            with patch.object(foodtruck_web, '_vinculo', return_value=('servidor', {})), \
                    patch.object(foodtruck_web, '_consultar', side_effect=recuperar):
                self.assertTrue(foodtruck_web.actualizar_pedidos_web('menu'))
                copia = foodtruck_web.leer_pedidos_web('menu')
                self.assertTrue(copia['conectado'])
                self.assertEqual(copia['pedidos'], [{'id': 2}])
