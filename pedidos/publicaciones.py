"""Publicación de imágenes de carta por mostrador."""
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from marca.views import autorizado
from marca.visual_6a import _image_upload, _respuesta_imagen
from .models import ImagenMostrador, PuntoVenta


@require_GET
def imagen_mostrador(request, slug, tipo):
    if tipo not in ImagenMostrador.Tipo.values:
        raise Http404
    fila = get_object_or_404(ImagenMostrador, puesto__slug=slug, tipo=tipo)
    return _respuesta_imagen(fila.contenido, fila.mime)


@never_cache
@require_http_methods(['GET', 'POST'])
def configurar_imagenes(request, slug):
    if not autorizado(request):
        return redirect('marca:acceso')
    puesto = get_object_or_404(PuntoVenta, slug=slug)
    if request.method == 'POST':
        cambios = {}
        try:
            for tipo in ImagenMostrador.Tipo.values:
                archivo = request.FILES.get(tipo)
                if archivo:
                    cambios[tipo] = _image_upload(archivo, animated=tipo == ImagenMostrador.Tipo.PORTADA)
                elif request.POST.get(f'borrar_{tipo}') == '1':
                    cambios[tipo] = None
        except ValueError as exc:
            messages.error(request, str(exc))
        else:
            with transaction.atomic():
                PuntoVenta.objects.select_for_update().get(pk=puesto.pk)
                for tipo, valor in cambios.items():
                    if valor is None:
                        puesto.imagenes_carta.filter(tipo=tipo).delete()
                    else:
                        contenido, mime = valor
                        puesto.imagenes_carta.update_or_create(
                            tipo=tipo, defaults={'contenido': contenido, 'mime': mime},
                        )
            messages.success(request, 'Imágenes guardadas.')
            return redirect('pedidos:configurar_imagenes_mostrador', slug=puesto.slug)
    return render(request, 'pedidos/imagenes_mostrador.html', {
        'puesto': puesto, 'tipos': ImagenMostrador.Tipo.choices,
        'guardadas': set(puesto.imagenes_carta.values_list('tipo', flat=True)),
    })
