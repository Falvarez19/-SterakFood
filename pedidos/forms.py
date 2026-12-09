# STERAKFOOD: formularios de administración de productos
from collections import defaultdict

from django import forms
from django.conf import settings
from django.db import transaction
from .categorias_carta import sincronizar_categorias
from .models import Categoria, Producto, PuntoVenta


class ProductoForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.campos_mostrador = []
        if getattr(settings, 'STERAK_DESKTOP_MODE', False):
            return
        asignadas = defaultdict(list)
        if self.instance.pk:
            for puesto_id, categoria_id in self.instance.categorias_mostrador.values_list('puesto_id', 'categoria_id'):
                asignadas[puesto_id].append(categoria_id)
        categorias = Categoria.objects.exclude(nombre='Salon').order_by('nombre', 'pk')
        for puesto in PuntoVenta.objects.order_by('nombre', 'pk'):
            nombre = f'categoria_mostrador_{puesto.pk}'
            self.campos_mostrador.append(nombre)
            self.fields[nombre] = forms.ModelMultipleChoiceField(
                queryset=categorias, label=puesto.nombre, required=False,
                initial=asignadas[puesto.pk], widget=forms.CheckboxSelectMultiple,
            )

    @property
    def categorias_mostrador(self):
        return [self[nombre] for nombre in self.campos_mostrador]

    def clean_imagen(self):
        imagen = self.cleaned_data.get('imagen')
        if self.files.get('imagen'):
            from .media_segura_r24 import validar_imagen
            try:
                validar_imagen(imagen, imagen.name)
            except ValueError as exc:
                raise forms.ValidationError(str(exc)) from exc
        return imagen

    def clean_precio(self):
        precio = self.cleaned_data['precio']
        if not precio.is_finite() or precio < 0:
            raise forms.ValidationError('Precio inválido.')
        return precio

    @transaction.atomic
    def save(self, commit=True):
        producto = super().save(commit=commit)
        if commit and self.campos_mostrador and self.data.get('editar_categorias_mostrador') == '1':
            publicados = {puesto.pk for puesto in self.cleaned_data['puntos_venta']}
            asignadas = {
                (puesto_id, categoria.pk)
                for puesto_id in publicados
                for categoria in self.cleaned_data[f'categoria_mostrador_{puesto_id}']
            }
            sincronizar_categorias(producto.pk, asignadas)
        if commit and self.files.get('imagen') and producto.imagen:
            from .fotos_r174 import warm_photo
            imagen = producto.imagen
            transaction.on_commit(lambda: warm_photo(imagen))
        return producto

    class Meta:
        model = Producto
        fields = [
            'nombre',
            'codigo_rapido',
            'categoria',
            'puntos_venta',
            'precio',
            'orden',
            'imagen',
            'descripcion',
            'disponible',
            'en_promocion',
            'variantes',
            'guarniciones',
            'puntos_coccion',
            'rellenos',
            'salsas',
            'adicionales',
            'opcion_hielo',
        ]
        widgets = {
            'puntos_venta': forms.CheckboxSelectMultiple(),
            'categoria': forms.Select(attrs={'aria-labelledby': 'producto-categoria-label', 'data-categoria-select': ''}),
            'nombre': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'codigo_rapido': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;',
                    'placeholder': 'Ej: 114, 216...'
                }
            ),
            'precio': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;',
                    'step': '0.01'
                }
            ),
            'orden': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'descripcion': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'disponible': forms.CheckboxInput(
                attrs={
                    'style': 'width: 20px; height: 20px;'
                }
            ),
            'en_promocion': forms.CheckboxInput(
                attrs={
                    'style': 'width: 22px; height: 22px; cursor: pointer;'
                }
            ),
            'variantes': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'guarniciones': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'puntos_coccion': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'rellenos': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'salsas': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'adicionales': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
            'opcion_hielo': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'style': 'width: 100%; padding: 8px;'
                }
            ),
        }
