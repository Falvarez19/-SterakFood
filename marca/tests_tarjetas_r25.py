from django.test import TestCase, RequestFactory, Client
from django.contrib.auth import get_user_model
from django.urls import reverse
from marca.models import MarcaNegocio
from marca.visual_6a import cambios_visuales, menu_tema_css

class TarjetasR25Tests(TestCase):
    def setUp(self):
        self.marca = MarcaNegocio.objects.create(pk=1, menu_diseno='sterak_25')
        self.rf = RequestFactory()

    def test_formas_validas(self):
        for shape in ('auto', 'square', 'rounded', 'circle'):
            changes = cambios_visuales(self.rf.post('/', {'menu_forma_foto': shape}), self.marca)
            self.assertEqual(changes['menu_forma_foto'], shape)

    def test_forma_invalida(self):
        with self.assertRaises(ValueError):
            cambios_visuales(self.rf.post('/', {'menu_forma_foto': 'x; color:red'}), self.marca)

    def test_formulario_anterior_no_sobrescribe_preferencias(self):
        changes = cambios_visuales(self.rf.post('/', {}), self.marca)
        self.assertNotIn('menu_forma_foto', changes)
        self.assertNotIn('menu_formas_auto', changes)

    def test_formas_manuales_y_circular(self):
        self.marca.menu_formas_auto = False
        self.marca.menu_forma_foto = 'circle'
        self.marca.menu_boton_estilo = 'circular'
        self.marca.menu_borde_px = 2
        self.marca.menu_sombra_tarjetas = False
        self.marca.save()
        css = menu_tema_css(self.rf.get('/')).content.decode()
        self.assertIn('border-radius:50% !important', css)
        self.assertIn('border-radius:2px !important; box-shadow:none', css)
        self.assertIn('width:44px !important', css)

    def test_automatica_preserva_identidad(self):
        self.marca.menu_borde_px = 2
        self.marca.menu_formas_auto = True
        self.marca.save()
        css = menu_tema_css(self.rf.get('/')).content.decode()
        self.assertNotIn('border-radius:2px !important; box-shadow:', css)

    def test_elegance_no_recupera_cajas(self):
        self.marca.menu_diseno = 'sterak_40'
        self.marca.menu_formas_auto = False
        self.marca.save()
        css = menu_tema_css(self.rf.get('/')).content.decode()
        self.assertIn('border-radius:0 !important; box-shadow:none', css)

    def test_propietario_y_csrf(self):
        url = reverse('marca:configurar')
        data = {'nombre':'Restaurante','nombre_corto':'Restaurante','subtitulo':'',
                'color_principal':'#FF6600','color_secundario':'#FF6600','color_acento':'#FF8533',
                'menu_formas_ajustes':'1','menu_forma_foto':'rounded','menu_boton_estilo':'circular'}
        self.client.post(url,data)
        self.marca.refresh_from_db()
        self.assertEqual(self.marca.menu_forma_foto,'auto')
        owner = get_user_model().objects.create_superuser(username='owner-r254', password=None)
        c = Client(enforce_csrf_checks=True)
        c.force_login(owner)
        self.assertEqual(c.post(url,data).status_code,403)
        self.client.force_login(owner)
        self.assertEqual(self.client.post(url,data).status_code,302)
        self.marca.refresh_from_db()
        self.assertEqual(self.marca.menu_forma_foto,'rounded')
        self.assertFalse(self.marca.menu_formas_auto)
        self.assertEqual(self.marca.menu_boton_estilo,'circular')

    def test_menu_publico_carga_assets_sin_nuevas_api(self):
        response = self.client.get(reverse('pedidos:inicio'))
        self.assertContains(response,'menu_final_r25.css')
        self.assertContains(response,'menu_final_r25.js')
        self.assertContains(response,'data-r254-motion="1"')
