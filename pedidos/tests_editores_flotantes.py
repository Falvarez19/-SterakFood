from django.test import TestCase
from django.urls import reverse
from .models import Categoria, Producto

class VentanaMenuR173Tests(TestCase):
    def setUp(self):
        self.web = Categoria.objects.create(nombre='Cafeteria')
        self.salon = Categoria.objects.create(nombre='Salon')
        Producto.objects.create(nombre='Cafe visible R173', categoria=self.web, precio='3500.00')
        Producto.objects.create(nombre='Interno R173', categoria=self.salon, precio='5000.00')
        self.url = reverse('pedidos:panel_menu_ventana')

    def autenticar(self):
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()

    def test_requiere_sesion(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_menu_liviano(self):
        self.autenticar()
        r = self.client.get(self.url, {'sf_modal':'1'})
        self.assertContains(r, 'Cafe visible R173')
        self.assertContains(r, 'Interno R173')
        self.assertNotContains(r, 'id="pantalla-carga"')
        self.assertEqual(r['X-Frame-Options'], 'SAMEORIGIN')

    def test_precios_por_catalogo(self):
        self.autenticar()
        r = self.client.get(self.url, {'modo':'precios','catalogo':'publico','sf_modal':'1'})
        self.assertContains(r, 'Cafe visible R173')
        self.assertNotContains(r, 'Interno R173')
        r = self.client.get(self.url, {'modo':'precios','catalogo':'salon','sf_modal':'1'})
        self.assertContains(r, 'Interno R173')
        self.assertNotContains(r, 'Cafe visible R173')

    def test_editor_columnas_compactas(self):
        self.autenticar()
        r = self.client.get(self.url, {'sf_modal':'1'})
        self.assertContains(r, 'sf175c4-columnas')
        self.assertContains(r, 'role="switch"')
        self.assertContains(r, 'Guardar precio de Cafe visible R173')
        self.assertContains(r, 'editores.css')


    def test_un_editor_con_dos_vistas(self):
        self.autenticar()
        for modo in ('', 'precios'):
            r = self.client.get(self.url, {'modo': modo, 'catalogo': 'salon', 'sf_modal': '1'})
            self.assertContains(r, 'Menú y precios')
            self.assertContains(r, 'Edición completa')
            self.assertContains(r, 'Solo precios')
            self.assertContains(r, 'modo=precios&catalogo=salon')
