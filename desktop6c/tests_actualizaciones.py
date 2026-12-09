from base64 import b64encode
from contextlib import closing
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import patch
from urllib.error import HTTPError
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from desktop6c.actualizaciones import Actualizador, leer_credencial, version_numerica


class ActualizacionesTests(TestCase):
    def test_version_numerica_distingue_componentes(self):
        self.assertGreater(version_numerica("1.10.0"), version_numerica("1.9.0"))
        self.assertEqual(version_numerica("1.4"), version_numerica("1.4.0"))
        with self.assertRaises(ValueError):
            version_numerica("1.4.0.exe")

    def test_importa_solo_la_credencial_de_equipo(self):
        with TemporaryDirectory() as directorio:
            archivo = Path(directorio) / "credencial.json"
            datos = {"device_id": str(uuid4()), "token": "x" * 43}
            archivo.write_text(json.dumps(datos), encoding="utf-8")
            self.assertEqual(leer_credencial(archivo), datos)
            archivo.write_text(json.dumps({**datos, "url": "https://otro.example"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                leer_credencial(archivo)


@skipUnless(find_spec("sterak_agent"), "Requiere el agente de SterakManage que usa el instalador")
class IntegracionSterakManageTests(TestCase):
    def setUp(self):
        temporal = TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        raiz = Path(temporal.name) / "programa"
        self.perfil = raiz.parent / "datos"
        raiz.mkdir()
        self.perfil.mkdir()
        self.clave = Ed25519PrivateKey.generate()
        (raiz / "DESKTOP_UPDATE_CONFIG.json").write_text(json.dumps({
            "origen": "https://actualizaciones.example.test", "producto": "buffet-sm",
            "revision_base": "buffet-sqlite-1",
        }), encoding="utf-8")
        (raiz / "DESKTOP_UPDATE_PUBLIC.pem").write_bytes(
            self.clave.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        )
        (raiz / "DESKTOP_VERSION").write_text("1.4.0", encoding="ascii")
        (raiz / "DESKTOP_APP_ID").write_text("SterakFoodDesktop.mostrador-3", encoding="ascii")
        (self.perfil / "sterak-equipo.json").write_text(json.dumps({
            "device_id": str(uuid4()), "token": "x" * 43,
        }), encoding="utf-8")
        self.actualizador = Actualizador(raiz, self.perfil)
        self.payload = b"instalador sintetico"
        self.datos = {
            "format_version": 1, "product": "buffet-sm", "scope": "mostrador-3",
            "source_version": "1.4.0", "target_version": "1.4.1", "commit": "1" * 40,
            "kind": "updater", "architecture": "x64", "size": len(self.payload),
            "sha256": sha256(self.payload).hexdigest(), "build_run": "100",
            "database_revision": "buffet-sqlite-1", "min_free_bytes": 100,
        }

    def oferta(self, **cambios):
        documento = json.dumps({**self.datos, **cambios})
        return {"id": 8, "state": "pending", "policy": "on_close", "manifest": documento,
                "signature": b64encode(self.clave.sign(documento.encode("utf-8"))).decode("ascii")}

    def test_verifica_firma_version_y_alcance_de_cualquier_caja(self):
        self.assertEqual(self.actualizador.verificar_oferta(self.oferta()), self.datos)
        for cambio in ({"scope": "otra-caja"}, {"source_version": "1.3.0"}, {"target_version": "1.3.0"}):
            with self.subTest(cambio=cambio), self.assertRaises(ValueError):
                self.actualizador.verificar_oferta(self.oferta(**cambio))
        oferta = self.oferta()
        oferta["manifest"] = oferta["manifest"].replace("1.4.1", "1.4.2")
        with self.assertRaises(ValueError):
            self.actualizador.verificar_oferta(oferta)

    def test_descarga_autenticada_verifica_el_archivo_y_se_rehace_si_esta_danado(self):
        from io import BytesIO
        cliente = self.actualizador.client
        ruta = self.actualizador.archivo(8)
        ruta.write_bytes(b"alterado")
        for contenido in (b"incompleto", self.payload):
            with patch.object(cliente, "poll", return_value=self.oferta()), patch.object(
                cliente, "request", return_value=BytesIO(contenido),
            ) as pedido:
                if contenido != self.payload:
                    with self.assertRaises(ValueError):
                        self.actualizador.descargar(Event())
                    self.assertIsNone(self.actualizador.preparado)
                    self.assertFalse(ruta.exists())
                else:
                    self.actualizador.descargar(Event())
                    self.assertEqual(ruta.read_bytes(), self.payload)
                pedido.assert_called_once_with("8/descarga/")

    def test_cierre_preserva_wal_y_requiere_confirmacion_del_servidor(self):
        actualizador = self.actualizador
        actualizador.preparado = self.oferta()
        actualizador.archivo(8).write_bytes(self.payload)
        cliente = actualizador.client
        base = self.perfil / "desktop.sqlite3"
        with closing(sqlite3.connect(base)) as conexion:
            conexion.execute("PRAGMA journal_mode=WAL")
            conexion.execute("CREATE TABLE cola (id integer)")
            conexion.execute("INSERT INTO cola VALUES (15)")
            conexion.commit()
            rechazo = HTTPError("https://actualizaciones.example.test", 409, "", None, None)
            with patch.object(cliente, "report", side_effect=rechazo), patch(
                "desktop6c.actualizaciones.agendar_instalacion",
            ) as iniciar:
                self.assertFalse(actualizador.aplicar_al_salir())
                iniciar.assert_not_called()
                self.assertFalse(actualizador.estado.exists())
            with patch.object(cliente, "report", return_value={"state": "installing"}) as reportar, patch(
                "desktop6c.actualizaciones.agendar_instalacion",
            ) as iniciar:
                self.assertTrue(actualizador.aplicar_al_salir())
                self.assertTrue(reportar.call_args.kwargs["application_closed"])
                iniciar.assert_called_once()
            with closing(sqlite3.connect(actualizador.cache / "antes-de-8.sqlite3")) as respaldo:
                self.assertEqual(respaldo.execute("SELECT id FROM cola").fetchone(), (15,))
            self.assertFalse(actualizador.aplicar_al_salir())

    def test_reporta_al_abrir_y_conserva_estado_si_esta_offline(self):
        actualizador = self.actualizador
        actualizador.estado.write_text(json.dumps({"id": 8, "target": "1.4.1"}))
        actualizador.instalada = "1.4.1"
        (self.perfil / "instalacion.version").write_text(actualizador.instalada, encoding="ascii")
        with patch.object(actualizador.client, "report", side_effect=OSError):
            with self.assertRaises(OSError):
                actualizador.informar_resultado()
        self.assertTrue(actualizador.estado.is_file())
        with patch.object(actualizador.client, "report", return_value={"state": "success"}) as informar:
            self.assertTrue(actualizador.informar_resultado())
            informar.assert_called_once_with(8, "success", version="1.4.1")
        self.assertFalse(actualizador.estado.is_file())
