"""Contrato de lanzamiento; no abre GUI ni inicia servicios reales."""
import hashlib
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from desktop6c.native_shell_r21 import commands, profile_dir, ready, stop_children


class NativeShellTests(TestCase):
    def test_servicios_y_solo_loopback(self):
        cmds = dict(commands('python.exe'))
        self.assertEqual(set(cmds), {'servidor','catalogo','impresoras','outbox','mesas','pedidos de mostradores'})
        self.assertIn('desktop_foodtruck_web_loop', cmds['pedidos de mostradores'])
        self.assertIn('--listen=127.0.0.1:8765', cmds['servidor'])
        self.assertNotIn('runserver', cmds['servidor'])
        self.assertEqual(cmds['mesas'][-1], 'desktop_mesas_sync_loop')

    def test_perfil_compatible_con_sqlite_existente(self):
        with TemporaryDirectory() as d, patch.dict(os.environ, {'LOCALAPPDATA':d}):
            root = Path(d) / 'app'
            ident = hashlib.sha256(str(root.resolve()).casefold().encode('utf-8')).hexdigest()[:16]
            self.assertEqual(profile_dir(root), Path(d) / 'SterakFood' / 'Desktop' / ident)

    def test_cierre_termina_todos_y_espera(self):
        procs = [Mock() for _ in range(5)]
        for p in procs:
            p.poll.return_value = None
        stop_children(list(zip(range(5), procs)))
        for p in procs:
            p.terminate.assert_called_once()
            p.wait.assert_called_once_with(timeout=4)

    def test_cierre_fuerza_proceso_que_no_termina(self):
        p = Mock()
        p.poll.return_value = None
        p.wait.side_effect = [subprocess.TimeoutExpired('mock',4), 0]
        stop_children([('servidor',p)])
        p.kill.assert_called_once()

    @patch('desktop6c.native_shell_r21.build_opener')
    def test_ready_no_acepta_error_http(self, build):
        respuesta = build.return_value.open.return_value.__enter__.return_value
        respuesta.status = 500
        self.assertFalse(ready())
        respuesta.status = 200
        self.assertTrue(ready())
