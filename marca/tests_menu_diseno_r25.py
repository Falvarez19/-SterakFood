from django.contrib.auth import get_user_model
from django.test import TestCase, RequestFactory, Client, override_settings
from django.urls import reverse
from marca.models import MarcaNegocio
from marca.visual_6a import cambios_visuales
from pedidos.models import Categoria, Producto, PuntoVenta


@override_settings(STERAK_DESKTOP_MODE=False)
class MenuDisenoR25Tests(TestCase):
    def setUp(self):
        self.marca = MarcaNegocio.objects.create(pk=1)
        puesto = PuntoVenta.objects.create(nombre='Buffet', slug='r25-menu', telefono='')
        cat = Categoria.objects.create(nombre='01. Parrilla')
        self.producto = Producto.objects.create(nombre='Plato R25', categoria=cat, precio='1500.00', disponible=True, imagen='productos_img/r25.jpg')
        self.producto.puntos_venta.add(puesto)
        self.url = reverse('pedidos:inicio')
        self.config = reverse('marca:configurar')
        self.datos = {'nombre':'Buffet','nombre_corto':'Buffet','subtitulo':'','color_principal':'#FF6600','color_secundario':'#FF6600','color_acento':'#FF8533','menu_diseno':'sterak_25','menu_diseno_ajustes':'1'}

    def test_original_no_carga_diseno_nuevo(self):
        r = self.client.get(self.url)
        self.assertNotContains(r, 'data-sf-menu-design=')
        self.assertNotContains(r, 'menu_diseno_r25.css')
        self.assertContains(r, 'Plato R25')

    def test_cuatro_variantes_con_el_mismo_producto(self):
        for diseno in ('sterak_20','sterak_25','sterak_30','sterak_40'):
            with self.subTest(diseno=diseno):
                self.marca.menu_diseno = diseno
                self.marca.save()
                r = self.client.get(self.url)
                self.assertContains(r, 'data-sf-menu-design="'+diseno+'"')
                self.assertContains(r, 'menu_diseno_r25.css')
                self.assertContains(r, 'Plato R25')
                self.assertContains(r, 'data-id="'+str(self.producto.pk)+'"')

    def test_preferencia_fotos_se_respeta(self):
        self.marca.menu_diseno = 'sterak_25'
        self.marca.menu_mostrar_fotos = False
        self.marca.save()
        r = self.client.get(self.url)
        self.assertNotContains(r, 'r25.jpg')
        self.assertNotContains(r, 'sf-r25-hero-photo')
        self.assertContains(r, 'Plato R25')

    def test_sin_animaciones_y_paleta_existente(self):
        self.marca.menu_diseno = 'sterak_30'
        self.marca.menu_animaciones = False
        self.marca.menu_paleta_diseno = False
        self.marca.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'data-sf-menu-motion="0"')
        self.assertContains(r, 'data-sf-menu-palette="existing"')

    def test_valor_invalido_rechazado(self):
        with self.assertRaises(ValueError):
            cambios_visuales(RequestFactory().post('/',{'menu_diseno':'<script>'}),self.marca)

    def test_formulario_antiguo_no_sobrescribe_diseno(self):
        cambios = cambios_visuales(RequestFactory().post('/',{}),self.marca)
        for k in ('menu_diseno','menu_animaciones','menu_paleta_diseno'):
            self.assertNotIn(k,cambios)

    def test_propietario_puede_guardar_diseno(self):
        owner = get_user_model().objects.create_superuser(username='r25-owner', password=None)
        self.client.force_login(owner)
        self.assertRedirects(self.client.post(self.config,self.datos),self.config,fetch_redirect_response=False)
        self.marca.refresh_from_db()
        self.assertEqual(self.marca.menu_diseno,'sterak_25')
        self.assertFalse(self.marca.menu_animaciones)
        self.assertFalse(self.marca.menu_paleta_diseno)
        self.assertNotContains(self.client.get(self.config),'data-sf-menu-design=')

    def test_diseno_reemplaza_distribucion_solo_en_la_carta_elegida(self):
        self.marca.apariencia_ui = {'lista_buffet': 'grilla', 'lista_foodtruck': 'bento'}
        self.marca.save()
        self.client.force_login(get_user_model().objects.create_superuser(username='owner', password=None))
        datos = {**self.datos, 'ui_ajustes': '1', 'ui_lista_buffet': '', 'ui_lista_foodtruck': 'bento'}
        self.assertEqual(self.client.post(self.config, datos).status_code, 302)
        self.marca.refresh_from_db()
        self.assertNotIn('lista_buffet', self.marca.apariencia_ui)
        self.assertEqual(self.marca.apariencia_ui['lista_foodtruck'], 'bento')
        self.assertContains(self.client.get(self.url), 'data-sf-menu-design="sterak_25"')

    def test_pin_no_autoriza_guardar_diseno(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()
        self.assertEqual(self.client.post(self.config,self.datos).status_code,302)
        self.marca.refresh_from_db()
        self.assertEqual(self.marca.menu_diseno,'original')

    def test_csrf_protege_al_propietario(self):
        owner = get_user_model().objects.create_superuser(username='r25-csrf',password=None)
        c = Client(enforce_csrf_checks=True)
        c.force_login(owner)
        self.assertEqual(c.post(self.config,self.datos).status_code,403)
        self.marca.refresh_from_db()
        self.assertEqual(self.marca.menu_diseno,'original')

    def test_no_diseno_en_bienvenida(self):
        from marca.context_processors import marca_context
        from types import SimpleNamespace
        self.marca.menu_diseno='sterak_30'
        self.marca.save()
        r=RequestFactory().get('/')
        r.resolver_match=SimpleNamespace(namespace='pedidos',url_name='bienvenida')
        self.assertNotIn('sf_menu_diseno',marca_context(r))
