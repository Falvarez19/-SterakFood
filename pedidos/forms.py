# STERAKFOOD: formularios de administración de productos
from django import forms
from django.db import transaction
from .models import Producto
class ProductoForm(forms.ModelForm):
    def clean_imagen(self):
        imagen = self.cleaned_data.get('imagen')
        if self.files.get('imagen'):
            from PIL import Image
            if imagen.size > 8 * 1024 * 1024:
                raise forms.ValidationError('La imagen supera 8 MB.')
            try:
                with Image.open(imagen) as im:
                    if im.format not in ('JPEG','PNG','WEBP','GIF') or im.width * im.height > 16_000_000:
                        raise forms.ValidationError('Formato o dimensiones de imagen no permitidos.')
                    im.verify()
            except (OSError, ValueError, Image.DecompressionBombError) as exc:
                raise forms.ValidationError('Imagen inválida.') from exc
            finally:
                imagen.seek(0)
        return imagen

    def clean_precio(self):
        precio = self.cleaned_data['precio']
        if not precio.is_finite() or precio < 0:
            raise forms.ValidationError('Precio inválido.')
        return precio

    def save(self, commit=True):
        producto = super().save(commit=commit)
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
