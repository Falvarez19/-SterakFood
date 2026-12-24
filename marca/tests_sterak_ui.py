from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import MarcaNegocio
from .sterak_ui import DISTRIBUCIONES, TEMAS, validar_apariencia
from pedidos.models import PuntoVenta


class SterakUITests(TestCase):
    def setUp(self):
        self.brand = MarcaNegocio.objects.create(nombre='Buffet Club San Martín')
        PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')

    def test_temas_preservados_y_nuevos(self):
        self.assertEqual(len(TEMAS), 12)
        for tema in TEMAS:
            with self.subTest(tema=tema):
                self.brand.apariencia_ui = {'tema_buffet':tema}
                self.brand.save()
                self.assertContains(self.client.get('/menu/?puesto=menu'), f'data-sf-ui-tema="{tema}"')

    def test_cada_distribucion_renderiza_los_mismos_ids(self):
        for distribucion in DISTRIBUCIONES:
            with self.subTest(distribucion=distribucion):
                self.brand.apariencia_ui = {'lista_buffet':distribucion, 'tema_foodtruck':'editorial',
                                           'lista_foodtruck':'bento'}
                self.brand.save()
                buffet = self.client.get('/menu/?puesto=menu')
                self.assertContains(buffet, f'data-sf-ui-layout="{distribucion}"')
                self.assertContains(buffet, 'id="sf-r25-menu-root"')
                truck = self.client.get('/menu/?puesto=foodtruck')
                self.assertContains(truck, 'data-sf-ui-layout="bento"')
                self.assertContains(truck, 'data-sf-ui-tema="editorial"')

    def test_formulario_persiste_solo_datos_validados(self):
        owner = get_user_model().objects.create_superuser(username='sui', password='test')
        self.client.force_login(owner)
        url = reverse('marca:configurar')
        self.assertContains(self.client.get(url), 'Premium Glow')
        datos = {'nombre':'Buffet Club San Martín', 'nombre_corto':'Buffet', 'ui_ajustes':'1',
                 'ui_tema_buffet':'premium-glow', 'ui_lista_buffet':'bento',
                 'color_principal':'#125566','color_secundario':'#125566','color_acento':'#125566'}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.brand.refresh_from_db()
        self.assertEqual(self.brand.apariencia_ui, {'tema_buffet':'premium-glow', 'lista_buffet':'bento'})
        self.assertEqual(validar_apariencia({'color_texto':'#gghhii','tema_buffet':[]}), {})

    def test_tema_compartido_en_panel_y_cajas(self):
        owner = get_user_model().objects.create_superuser(username='panel', password='test')
        self.client.force_login(owner)
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.brand.apariencia_ui = {'tema_admin': 'dark-luxury', 'tema_salon': 'crema',
                                   'tema_operacion': 'vino', 'tema_buffet': 'editorial'}
        self.brand.save()
        for ruta in ('/dashboard/', '/dashboard/?tab=pedidos', reverse('pedidos:salon'),
                     reverse('pedidos:caja_foodtruck'), reverse('pedidos:configuracion_operativa'),
                     reverse('marca:configurar')):
            with self.subTest(ruta=ruta):
                self.assertContains(self.client.get(ruta), 'data-sf-ui-tema="dark-luxury"')
        self.assertContains(self.client.get('/menu/?puesto=menu'), 'data-sf-ui-tema="editorial"')
        self.assertEqual(validar_apariencia({'tema_salon': 'crema'}), {'tema_admin': 'crema'})

    def test_actualizacion_parcial_no_borra_otros_ambitos(self):
        from .sterak_ui import apariencia_desde_formulario
        anterior = {'tema_buffet': 'editorial', 'lista_foodtruck': 'bento',
                    'tema_admin': 'crema', 'densidad_admin': 'compacta',
                    'preferencia_futura': 'conservar'}
        self.assertEqual(
            apariencia_desde_formulario({'ui_tema_admin': 'clasico'}, anterior),
            {**anterior, 'tema_admin': 'clasico'},
        )
        self.assertNotIn('tema_admin', apariencia_desde_formulario({'ui_tema_admin': ''}, anterior))
        self.assertEqual(anterior['tema_admin'], 'crema')
        self.assertNotContains(self.client.get('/menu/?puesto=menu'), 'data-sf-modo-interno')
