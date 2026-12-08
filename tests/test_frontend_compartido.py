"""Contratos estáticos sin Django, datos ni conexión a Render."""
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class FrontendCompartido(unittest.TestCase):
    def test_recursos_y_versiones(self):
        assets = {}
        for p in ROOT.glob('*/static/**/*'):
            if p.is_file() and p.suffix in ('.css', '.js'):
                name = p.relative_to(ROOT).as_posix().split('/static/', 1)[1]
                self.assertNotIn(name, assets)
                assets[name] = hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()[:12]
        for template in ROOT.glob('*/templates/**/*.html'):
            source = template.read_text(encoding='utf-8')
            for name, version in re.findall(r"\{%\s*static\s+['\"]([^'\"]+\.(?:css|js))['\"]\s*%\}(?:\?v=([\w.-]+))?", source):
                with self.subTest(template=template.name, asset=name):
                    self.assertIn(name, assets)
                    self.assertEqual(version, assets[name])

    def test_dashboard_compartido(self):
        panel = (ROOT / 'pedidos/templates/pedidos/panel.html').read_text(encoding='utf-8')
        base = (ROOT / 'pedidos/templates/pedidos/base.html').read_text(encoding='utf-8')
        views = (ROOT / 'pedidos/views.py').read_text(encoding='utf-8')
        self.assertIn("'pedidos/panel.html'", views)
        self.assertIn('pedidos/base.html', panel)
        self.assertIn("{% static 'css/dashboard.css' %}", panel)
        for asset in ('css/buffet.css', 'css/paletas.css', 'css/editores.css', 'script/buffet.js'):
            self.assertEqual(base.count("{% static '" + asset + "' %}"), 1)

    def test_modal_impresoras_unico(self):
        for rel in ('pedidos/templates/pedidos/base.html', 'pedidos/templates/pedidos/cuentas_ventana.html', 'desktop6d/templates/desktop6d/panel.html'):
            src = (ROOT / rel).read_text(encoding='utf-8')
            self.assertEqual(src.count("src=\"{% static 'script/modal_impresoras.js' %}"), 1)
        js = ROOT / 'pedidos/static/script'
        marker = "const MODAL_ID = 'sterak-printer-modal-6f11'"
        self.assertNotIn(marker, (js / 'buffet.js').read_text(encoding='utf-8'))
        self.assertEqual((js / 'modal_impresoras.js').read_text(encoding='utf-8').count(marker), 1)

    def test_cierre_turno_usa_post_compartido(self):
        panel = (ROOT / 'pedidos/templates/pedidos/panel.html').read_text(encoding='utf-8')
        js = (ROOT / 'pedidos/static/script/buffet.js').read_text(encoding='utf-8')
        cierre = js.split('async function confirmarCierreYLimpiar(boton) {', 1)[1].split('// ==========', 1)[0]
        self.assertIn('onclick="confirmarCierreYLimpiar(this)"', panel)
        self.assertIn("data-reset-url=\"{% url 'pedidos:reiniciar_historial_ventas' %}\"", panel)
        self.assertIn('if (!confirmado) return;', cierre)
        self.assertIn('window.smSolicitarReinicioHistorial(boton.dataset.resetUrl)', cierre)
        self.assertNotIn('window.location.href', cierre)
        helper = js.split('window.smSolicitarReinicioHistorial=async function(url){', 1)[1].split('window.smReiniciarHistorialVentas=', 1)[0]
        self.assertIn("method:'POST'", helper)
        self.assertIn("'X-CSRFToken':token", helper)
        self.assertIn("confirmacion:'REINICIAR'", helper)

    def test_editores_y_plano_sin_superposiciones(self):
        css = (ROOT / 'pedidos/static/css/editores.css').read_text(encoding='utf-8')
        js = (ROOT / 'pedidos/static/script/buffet.js').read_text(encoding='utf-8')
        op = (ROOT / 'pedidos/templates/pedidos/configuracion_operativa.html').read_text(encoding='utf-8')
        self.assertIn('.menu-admin-toolbar{z-index:100!important;isolation:isolate', css)
        self.assertIn('.menu-admin-categorias{position:relative;z-index:0;isolation:isolate', css)
        self.assertIn('height:auto!important;min-height:34px!important;max-height:none!important', css)
        self.assertIn('id="sf-plano-reintentar"', op)
        self.assertIn('if (!editable || !numeroVisible.reportValidity()) return;', js)
        self.assertIn("escritorio = resultado.sincronizacion === 'offline';", js)
        self.assertIn('reintentar.hidden = false;', js)
        self.assertIn("reintentar.addEventListener('click', cargar);", js)

    def test_indicador_enlace_compacto(self):
        base = (ROOT / 'pedidos/templates/pedidos/base.html').read_text(encoding='utf-8')
        salon = (ROOT / 'pedidos/templates/pedidos/salon.html').read_text(encoding='utf-8')
        js = (ROOT / 'pedidos/static/script/buffet.js').read_text(encoding='utf-8')
        self.assertNotIn('sf-r16-tema-actual', base)
        self.assertIn('data-sf-theme=', base)
        self.assertIn('class="sf-salon-titulo"', salon)
        self.assertIn('data-estado="pendiente"', salon)
        self.assertIn("indicador.textContent=estado==='ok'?'✓':estado==='pendiente'?'…':'×';", js)
        self.assertIn("indicador.setAttribute('aria-label',detalle);", js)
        self.assertIn("mostrarEstado('offline','Sin conexión confirmada')", js)

    def test_indicador_respaldo_conserva_alertas(self):
        salon = (ROOT / 'pedidos/templates/pedidos/salon.html').read_text(encoding='utf-8')
        js = (ROOT / 'pedidos/static/script/buffet.js').read_text(encoding='utf-8')
        css = (ROOT / 'pedidos/static/css/buffet.css').read_text(encoding='utf-8')
        self.assertIn('class="sf-respaldo-detalle"', salon)
        self.assertIn("estadoGuardado.dataset.estado = fallo ? 'error' : pendiente ? 'pendiente' : 'ok';", js)
        self.assertIn("estadoGuardado.setAttribute('aria-label', mensaje);", js)
        self.assertIn("indicarRespaldo('Recuperando comandas de esta PC...', false, true);", js)
        self.assertIn('.sm-local-save.is-error .sf-respaldo-detalle{display:inline}', css)


    def test_configuracion_compacta_y_estados_mesa(self):
        base = (ROOT / 'pedidos/templates/pedidos/base.html').read_text(encoding='utf-8')
        css = (ROOT / 'pedidos/static/css/configuracion_compacta.css').read_text(encoding='utf-8')
        js = (ROOT / 'pedidos/static/script/buffet.js').read_text(encoding='utf-8')
        self.assertIn("{% static 'css/configuracion_compacta.css' %}", base)
        self.assertIn('.sf-brand--5f .sf-brand__preview-column{position:static}', css)
        self.assertIn('.sf-brand--5f .sf-brand__footer{position:static', css)
        self.assertIn('var seleccionada = ocupada && modalEstaAbierto()', js)
        self.assertIn(':not(:is(.mesa-ocupada,.is-ocupada)){background:var(--sf-mesa-libre-bg,var(--card-bg))', css)
        self.assertIn('#eab308', css)
        self.assertIn('#10b981', css)

    def test_admin_configurable_no_ruta_anterior(self):
        urls = (ROOT / 'SisPedidos/urls.py').read_text(encoding='utf-8')
        self.assertIn("path(settings.STERAK_ADMIN_PATH + '/', admin.site.urls)", urls)
        self.assertNotIn("path('admin/', admin.site.urls)", urls)
