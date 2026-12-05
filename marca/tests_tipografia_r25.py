from django.test import TestCase, RequestFactory
from marca.models import MarcaNegocio
from marca.visual_6a import cambios_visuales, menu_tema_css, FONT_STACKS

class TipografiaR25Tests(TestCase):
    def setUp(self):
        self.marca = MarcaNegocio.objects.create(pk=1, menu_diseno='sterak_40')
        self.rf = RequestFactory()

    def css(self):
        return menu_tema_css(self.rf.get('/')).content.decode()

    def test_fuentes_explicitas_generan_reglas_prioritarias(self):
        for design in ('original','sterak_20','sterak_25','sterak_30','sterak_40'):
            self.marca.menu_diseno = design
            self.marca.menu_fuente = 'editorial'
            self.marca.save()
            css = self.css()
            self.assertIn('#sf-r25-menu-root', css)
            self.assertIn('font-family:' + FONT_STACKS['editorial'] + ' !important', css)

    def test_original_preserva_fuente_del_diseno(self):
        self.marca.menu_fuente = 'original'
        self.marca.save()
        self.assertNotIn('font-family:', self.css())

    def test_marca_con_tamanos_predeterminados_preserva_tipografia_del_diseno(self):
        self.marca.menu_diseno = 'original'
        self.marca.save()
        self.assertNotIn('font-size:', self.css())

    def test_tamanos_personalizados(self):
        for field, value in [('menu_titulo_px',41),('menu_producto_px',23),('menu_descripcion_px',19),('menu_precio_px',29)]:
            setattr(self.marca, field, value)
        self.marca.save()
        css = self.css()
        for value in (41,23,19,29):
            self.assertIn('font-size:' + str(value) + 'px !important', css)

    def test_fuente_no_permitida(self):
        with self.assertRaises(ValueError):
            cambios_visuales(self.rf.post('/', {'menu_fuente':'x; background:red'}), self.marca)
