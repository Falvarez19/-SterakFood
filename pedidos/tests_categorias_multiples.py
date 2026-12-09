from catalogo_r25.models import Binding
from desktop6c.operativa import _copiar_categorias
from django.test import TestCase, override_settings
from django.urls import reverse
from pedidos.models import Categoria, CategoriaMostrador, Producto, PuntoVenta


@override_settings(ALLOWED_HOSTS=['testserver'], STERAK_DESKTOP_MODE=False)
class CategoriasMultiplesTests(TestCase):
    def setUp(self):
        self.menu = PuntoVenta.objects.create(slug='menu', nombre='Buffet')
        self.truck = PuntoVenta.objects.create(slug='foodtruck', nombre='Foodtruck')
        self.cafe = Categoria.objects.create(nombre='01. Cafetería')
        self.sandwiches = Categoria.objects.create(nombre='Sandwichería')
        self.bebidas = Categoria.objects.create(nombre='Bebidas')
        self.producto = Producto.objects.create(nombre='Chocolatada', categoria=self.cafe, precio='99.75')
        self.producto.puntos_venta.add(self.menu, self.truck)
        sesion = self.client.session
        sesion['dashboard_auth'] = True
        sesion.save()

    def test_edita_una_ficha_y_la_ofrece_en_dos_categorias_de_la_misma_carta(self):
        editor = reverse('pedidos:editar_producto', args=[self.producto.pk])
        menu = f'categoria_mostrador_{self.menu.pk}'
        datos = {
            'nombre': 'Chocolatada', 'precio': '99.75', 'orden': 0,
            'disponible': 'on', 'categoria': self.cafe.pk,
            'puntos_venta': [self.menu.pk, self.truck.pk],
            'editar_categorias_mostrador': '1',
            menu: [self.cafe.pk, self.sandwiches.pk],
            f'categoria_mostrador_{self.truck.pk}': [self.bebidas.pk],
        }
        self.assertContains(self.client.get(editor), 'Categorías por mostrador')
        self.assertEqual(self.client.post(editor, datos).status_code, 302)
        self.assertEqual(set(self.client.get(editor).context['form'][menu].value()),
                         {self.cafe.pk, self.sandwiches.pk})
        carta = reverse('pedidos:inicio')
        for slug, categorias in [('menu', ['Cafetería', 'Sandwichería']), ('foodtruck', ['Bebidas'])]:
            respuesta = self.client.get(carta, {'puesto': slug})
            grupos = respuesta.context['categorias_lista']
            self.assertEqual([grupo['nombre'] for grupo in grupos], categorias)
            for grupo in grupos:
                self.assertEqual([producto.pk for producto in grupo['list']], [self.producto.pk])
                self.assertContains(respuesta, grupo['nombre'])

        agregar = reverse('pedidos:agregar_al_carrito', args=[self.producto.pk]) + '?puesto=menu'
        for _ in range(2):
            self.assertEqual(self.client.post(agregar).json()['status'], 'ok')
        self.assertEqual([fila['cantidad'] for fila in self.client.session['carrito'].values()], [2])

        datos.pop(menu)
        self.assertEqual(self.client.post(editor, datos).status_code, 302)
        self.assertFalse(CategoriaMostrador.objects.filter(puesto=self.menu).exists())
        self.assertEqual([g['nombre'] for g in self.client.get(carta, {'puesto': 'menu'}).context['categorias_lista']],
                         ['Cafetería'])
        self.assertEqual(Producto.objects.count(), 1)

    def test_sincroniza_varias_categorias_manteniendo_el_producto_y_las_filas_existentes(self):
        Binding.objects.bulk_create([
            Binding(kind='producto', local_id=self.producto.pk, remote_id=601),
            Binding(kind='puesto', local_id=self.menu.pk, remote_id=602),
            Binding(kind='categoria', local_id=self.cafe.pk, remote_id=603),
            Binding(kind='categoria', local_id=self.sandwiches.pk, remote_id=604),
        ])
        filas = [{'producto_id': 601, 'puesto_id': 602, 'categoria_id': codigo} for codigo in (603, 604)]
        _copiar_categorias(filas)
        inicial = dict(CategoriaMostrador.objects.values_list('categoria_id', 'pk'))
        self.assertEqual(set(inicial), {self.cafe.pk, self.sandwiches.pk})
        _copiar_categorias(filas)
        self.assertEqual(dict(CategoriaMostrador.objects.values_list('categoria_id', 'pk')), inicial)
        _copiar_categorias(filas[1:])
        self.assertEqual(dict(CategoriaMostrador.objects.values_list('categoria_id', 'pk')),
                         {self.sandwiches.pk: inicial[self.sandwiches.pk]})
