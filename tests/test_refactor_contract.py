"""Regresión estructural sin Django ni conexión: refactor visual y caja segura."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RefactorContrato(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = (ROOT/'pedidos/static/script/sterakfood.js').read_text(encoding='utf-8')
        cls.style = (ROOT/'pedidos/static/css/sterakfood.css').read_text(encoding='utf-8')
        cls.base = (ROOT/'pedidos/templates/pedidos/base.html').read_text(encoding='utf-8')
        cls.salon = (ROOT/'pedidos/templates/pedidos/salon.html').read_text(encoding='utf-8')

    def test_un_recurso_general_por_pantalla(self):
        self.assertIn("{% static 'css/sterakfood.css' %}", self.base)
        self.assertIn("{% static 'script/sterakfood.js' %}", self.base)
        self.assertNotIn("css/salon_profesional.css", self.salon)
        self.assertNotIn("script/para_llevar_pos.js", self.salon)

    def test_css_secciones_conservadas(self):
        for name in ('salon_profesional.css', 'salon_caja_profesional.css',
                     'para_llevar_compacto_3b.css', 'marca_visual_6a.css',
                     'arca_propietario.css', 'impresoras_unificadas.css'):
            self.assertIn('STERAKFOOD · ' + name, self.style)

    def test_operativa_conservada(self):
        for marker in ('salon-abrir-cuentas', 'pl-dialog', 'salon-pos',
                       'sf-marca-form', 'dashboard_navegacion.js'):
            self.assertTrue(marker in self.script or marker in self.salon)
        self.assertIn('..</b> imprimir ticket', self.salon)
        self.assertIn('//</b> anular cuenta', self.salon)
        self.assertIn('* / **', self.salon)
        self.assertIn('F2', self.salon)

    def test_cobro_confirmado_no_escribe_mesa_vacia(self):
        self.assertIn('function liberarMesaCobradaSinReescribir()', self.script)
        cobrar = self.script.split('function cobrarMesa(modoFiscal)', 1)[1].split('function cobrarMesaFiscal()', 1)[0]
        self.assertRegex(cobrar, r"(?s)if \(cobroCentralDesktop\) \{.*?liberarMesaCobradaSinReescribir\(\);\s+return;")
        func = self.script.split('function liberarMesaCobradaSinReescribir()', 1)[1].split('function liberarMesaActual()', 1)[0]
        self.assertNotIn('enviarRespaldo()', func)
        self.assertNotIn('programarRespaldo()', func)
        self.assertIn("respaldoPreparado = false", func)

    def test_desktop_espera_sqlite(self):
        self.assertIn('if (sf12eDesktop && !respaldoPreparado) return;', self.script)
        self.assertIn('if (sf12eDesktop && respaldoUrl)', self.script)
        self.assertIn('Siempre prevalece SQLite', self.script)

    def test_pantalla_derecha_y_responsive(self):
        self.assertIn('salon-pos--inspiracion', self.salon)
        self.assertIn('@media (min-width: 1180px)', self.style)
        self.assertIn('right:0!important', self.style)
        self.assertIn('@media (max-width: 1179px)', self.style)


if __name__ == '__main__':
    unittest.main()
