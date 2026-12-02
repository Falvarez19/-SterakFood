from importlib import import_module
from types import SimpleNamespace
from django.apps import apps
from django.db import connection
from django.test import TestCase, RequestFactory
from .models import MarcaNegocio
from .context_processors import marca_context, tema_efectivo, datos_marca
from .visual_6a import cambios_visuales


class TemasR175C1(TestCase):
    def context(self, url_name):
        req = RequestFactory().get('/')
        req.resolver_match = SimpleNamespace(namespace='pedidos',url_name=url_name)
        return marca_context(req)

    def test_nuevo_negocio_unificado(self):
        self.assertEqual(self.context('inicio')['sf_tema'],self.context('panel_control')['sf_tema'])
        self.assertTrue(datos_marca()['tema_unificado'])

    def test_todos_los_temas_compartidos(self):
        m = MarcaNegocio.objects.create(pk=1,tema_publico='azulado')
        for tema in ('clasico','azulado','crema','blanco','bosque','vino','salvia'):
            m.tema_sistema=tema
            m.save()
            for pantalla in ('inicio','panel_control','salon','impresoras_unificadas','seguimiento_pedido'):
                ctx=self.context(pantalla)
                self.assertEqual(ctx['sf_tema'],tema)
                self.assertEqual(ctx['sf_tema_base'],'light' if tema in ('crema','blanco','salvia') else 'dark')

    def test_override_opcional(self):
        MarcaNegocio.objects.create(pk=1,tema_sistema='crema',tema_publico='azulado',tema_unificado=False)
        self.assertEqual(self.context('inicio')['sf_tema'],'azulado')
        self.assertEqual(self.context('panel_control')['sf_tema'],'crema')

    def test_modo_valida_y_preserva_preferencia(self):
        m=MarcaNegocio(tema_publico='blanco')
        req=RequestFactory().post('/',{'tema_sistema':'crema','tema_publico_modo':'general'})
        result=cambios_visuales(req,m)
        self.assertTrue(result['tema_unificado'])
        self.assertNotIn('tema_publico',result)
        req=RequestFactory().post('/',{'tema_publico_modo':'personalizado','tema_publico':'azulado'})
        self.assertFalse(cambios_visuales(req,m)['tema_unificado'])
        req=RequestFactory().post('/',{'tema_publico_modo':'invalido'})
        with self.assertRaises(ValueError):
            cambios_visuales(req,m)

    def test_migracion_conserva_menu_actual(self):
        m=MarcaNegocio.objects.create(pk=1,tema_sistema='clasico',tema_publico='crema')
        migration=import_module('marca.migrations.0006_tema_unificado_r175c1')
        migration.adoptar_tema_publico(apps,SimpleNamespace(connection=connection))
        m.refresh_from_db()
        self.assertEqual(m.tema_sistema,'crema')
        self.assertEqual(m.tema_publico,'crema')
        self.assertTrue(m.tema_unificado)

    def test_valores_invalidos_no_rompen_tema(self):
        self.assertEqual(tema_efectivo({'tema_sistema':'no','tema_publico':'no','tema_unificado':False},True),'clasico')

    def test_nuevos_temas_y_fuentes_validos(self):
        from .visual_6a import menu_tema_css, FONT_STACKS
        m=MarcaNegocio.objects.create(pk=1)
        for tema, fuente in [('bosque','editorial'),('vino','bistro'),('salvia','compacta'),('crema','caligrafica')]:
            req=RequestFactory().post('/',{'tema_sistema':tema,'tema_publico':tema,'menu_fuente':fuente})
            cambios=cambios_visuales(req,m)
            self.assertEqual(cambios['tema_sistema'],tema)
            self.assertEqual(cambios['menu_fuente'],fuente)
            m.tema_sistema=tema
            m.menu_fuente=fuente
            m.full_clean()
            m.save()
            response=menu_tema_css(RequestFactory().get('/'))
            self.assertIn(FONT_STACKS[fuente].encode(),response.content)
