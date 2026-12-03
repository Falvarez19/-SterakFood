from django.contrib.auth import get_user_model
from django.test import TestCase, RequestFactory, override_settings
from django.urls import reverse
from marca.models import MarcaNegocio
from marca.visual_6a import cambios_visuales
from pedidos.models import Categoria, Producto, PuntoVenta


@override_settings(STERAK_DESKTOP_MODE=False)
class MenuFotosTests(TestCase):
    def setUp(self):
        self.marca = MarcaNegocio.objects.create(pk=1)
        puesto = PuntoVenta.objects.create(nombre='Buffet', slug='buffet-fotos', telefono='')
        categoria = Categoria.objects.create(nombre='Bebidas')
        self.producto = Producto.objects.create(nombre='Limonada prueba', categoria=categoria,
            precio='1500.00', disponible=True, en_promocion=True, imagen='productos_img/limonada.jpg')
        self.producto.puntos_venta.add(puesto)

    def test_menu_oculta_fotos_sin_borrar_y_puede_reactivarlas(self):
        url = reverse('pedidos:inicio')
        foto = reverse('pedidos:foto_optimizada_r174', kwargs={'size':320, 'path':self.producto.imagen.name})
        self.assertContains(self.client.get(url), foto)
        self.marca.menu_mostrar_fotos = False
        self.marca.save()
        respuesta = self.client.get(url)
        self.assertNotContains(respuesta, foto)
        self.assertContains(respuesta, 'Limonada prueba')
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.imagen.name, 'productos_img/limonada.jpg')
        self.marca.menu_mostrar_fotos = True
        self.marca.save()
        self.assertContains(self.client.get(url), foto)

    def test_preferencia_explicita_y_formularios_antiguos(self):
        rf = RequestFactory()
        self.assertTrue(cambios_visuales(rf.post('/', {'menu_fotos_ajustes':'1','menu_mostrar_fotos':'on'}), self.marca)['menu_mostrar_fotos'])
        self.assertFalse(cambios_visuales(rf.post('/', {'menu_fotos_ajustes':'1'}), self.marca)['menu_mostrar_fotos'])
        self.assertNotIn('menu_mostrar_fotos', cambios_visuales(rf.post('/', {}), self.marca))

    def test_propietario_guarda_preferencia(self):
        usuario = get_user_model().objects.create_superuser(username='owner-fotos', password='clave-test-segura')
        self.client.force_login(usuario)
        url = reverse('marca:configurar')
        datos = {'nombre':'Buffet','nombre_corto':'Buffet','subtitulo':'',
                 'color_principal':'#FF6600','color_secundario':'#FF6600','color_acento':'#FF8533',
                 'menu_fotos_ajustes':'1'}
        self.assertRedirects(self.client.post(url, datos), url, fetch_redirect_response=False)
        self.marca.refresh_from_db()
        self.assertFalse(self.marca.menu_mostrar_fotos)
        self.assertRedirects(self.client.post(url, {**datos,'menu_mostrar_fotos':'on'}), url, fetch_redirect_response=False)
        self.marca.refresh_from_db()
        self.assertTrue(self.marca.menu_mostrar_fotos)
