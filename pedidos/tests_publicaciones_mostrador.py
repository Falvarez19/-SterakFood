from io import BytesIO

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from catalogo_r25.models import Binding
from desktop6c.operativa import _copiar_categorias
from pedidos.models import Categoria, CategoriaMostrador, ImagenMostrador, Producto, PuntoVenta


@override_settings(ALLOWED_HOSTS=['testserver'], STERAK_DESKTOP_MODE=False)
class PublicacionesMostradorTests(TestCase):
    def setUp(self):
        self.menu = PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        self.truck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        self.cafe = Categoria.objects.create(nombre='01. Cafetería')
        self.bebidas = Categoria.objects.create(nombre='02. Bebidas')
        self.producto = Producto.objects.create(nombre='Chocolatada', categoria=self.cafe, precio='99.75')
        self.producto.puntos_venta.add(self.menu, self.truck)
        session = self.client.session
        session['dashboard_auth'] = True
        session.save()

    def test_publica_una_ficha_en_dos_categorias_y_puede_volver_a_heredar(self):
        url = reverse('pedidos:editar_producto', args=[self.producto.pk])
        payload = {
            'nombre': self.producto.nombre, 'precio': '99.75', 'orden': 0,
            'disponible': 'on', 'categoria': self.cafe.pk,
            'puntos_venta': [self.menu.pk, self.truck.pk],
            'editar_categorias_mostrador': '1', f'categoria_mostrador_{self.truck.pk}': self.bebidas.pk,
        }
        self.assertContains(self.client.get(url), 'Categorías por mostrador')
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        carta = reverse('pedidos:inicio')
        for puesto, esperada in ((self.menu, 'Cafetería'), (self.truck, 'Bebidas')):
            respuesta = self.client.get(carta, {'puesto': puesto.slug})
            self.assertContains(respuesta, esperada)
            self.assertContains(respuesta, 'Chocolatada')
            self.assertEqual(respuesta.context['productos'][0].pk, self.producto.pk)
        self.assertEqual(Producto.objects.count(), 1)
        payload.pop(f'categoria_mostrador_{self.truck.pk}')
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertFalse(CategoriaMostrador.objects.exists())
        self.assertEqual(self.producto.puntos_venta.count(), 2)

    def test_imagenes_independientes_por_mostrador_con_permiso_de_propietario(self):
        url = reverse('pedidos:configurar_imagenes_mostrador', args=[self.truck.slug])
        self.assertRedirects(self.client.get(url), reverse('marca:acceso'))
        self.client.force_login(get_user_model().objects.create_superuser(username='propietario-ensayo'))
        contenido = BytesIO()
        Image.new('RGB', (32, 24), 'green').save(contenido, 'PNG')
        archivos = {tipo: SimpleUploadedFile('ejemplo.png', contenido.getvalue(), content_type='image/png')
                    for tipo in ('tarjeta', 'cabecera', 'portada')}
        self.assertEqual(self.client.post(url, archivos).status_code, 302)
        self.assertEqual(ImagenMostrador.objects.filter(puesto=self.truck).count(), 3)
        imagen = reverse('pedidos:imagen_mostrador', args=[self.truck.slug, 'cabecera'])
        obtener = self.client.get(imagen)
        self.assertEqual(obtener['Content-Type'], 'image/webp')
        self.assertContains(self.client.get(reverse('pedidos:inicio'), {'puesto': self.truck.slug}), imagen)
        self.assertNotContains(self.client.get(reverse('pedidos:inicio'), {'puesto': self.menu.slug}), imagen)

    def test_bienvenida_recupera_el_fondo_del_menu_y_prioriza_tarjeta_propia(self):
        url = reverse('pedidos:bienvenida')
        fondo = static('img/fondo-buffet-menu.webp')
        self.assertTrue(finders.find('img/fondo-buffet-menu.webp'))
        self.assertContains(self.client.get(url), fondo)
        ImagenMostrador.objects.create(puesto=self.menu, tipo='tarjeta', contenido=b'imagen', mime='image/webp')
        tarjeta = reverse('pedidos:imagen_mostrador', args=[self.menu.slug, 'tarjeta'])
        respuesta = self.client.get(url)
        self.assertContains(respuesta, tarjeta)
        self.assertNotContains(respuesta, "background-image: url('" + fondo + "')")

    def test_un_mostrador_abre_carta_en_una_respuesta(self):
        self.truck.abierto = False
        self.truck.save(update_fields=['abierto'])
        respuesta = self.client.get(reverse('pedidos:bienvenida'))
        self.assertContains(respuesta, 'id="sf-r25-menu-root"')
        self.assertContains(respuesta, 'data-puesto="menu"')
        self.assertContains(respuesta, 'script/sterakfood_publico.js')
        self.assertNotContains(respuesta, 'class="puestos-grid"')
        self.assertEqual(self.client.session['puesto_carrito'], 'menu')

    def test_sync_traduce_los_ids_y_preserva_identidad_local_al_repetir(self):
        Binding.objects.bulk_create([
            Binding(kind='producto', local_id=self.producto.pk, remote_id=601),
            Binding(kind='puesto', local_id=self.truck.pk, remote_id=602),
            Binding(kind='categoria', local_id=self.bebidas.pk, remote_id=603),
        ])
        datos = [{'producto_id': 601, 'puesto_id': 602, 'categoria_id': 603}]
        _copiar_categorias(datos)
        asignada = CategoriaMostrador.objects.get(producto=self.producto)
        self.assertEqual((asignada.categoria_id, asignada.puesto_id), (self.bebidas.pk, self.truck.pk))
        _copiar_categorias(datos)
        self.assertEqual(CategoriaMostrador.objects.get().pk, asignada.pk)
        _copiar_categorias([{**datos[0], 'categoria_id': 901}])
        self.assertEqual(CategoriaMostrador.objects.get().pk, asignada.pk)
        _copiar_categorias([])
        self.assertFalse(CategoriaMostrador.objects.exists())
