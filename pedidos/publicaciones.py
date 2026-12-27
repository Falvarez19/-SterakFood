"""Publicación de imágenes de carta por mostrador."""
from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.urls import reverse
from django.templatetags.static import static
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from marca.visual_6a import _image_upload, _respuesta_imagen
from .models import ImagenMostrador, PuntoVenta


@require_GET
def imagen_mostrador(request, slug, tipo):
    if tipo not in ImagenMostrador.Tipo.values:
        raise Http404
    fila = get_object_or_404(ImagenMostrador, puesto__slug=slug, tipo=tipo)
    response = _respuesta_imagen(fila.contenido, fila.mime)
    response['Cache-Control'] = 'public, no-cache'
    return response


@never_cache
@require_http_methods(['GET', 'POST'])
def configurar_imagenes(request, slug):
    from marca.views import autorizado
    if not autorizado(request):
        return redirect('marca:acceso')
    puesto = get_object_or_404(PuntoVenta, slug=slug)
    tipos = [(key, label) for key, label in ImagenMostrador.Tipo.choices if key not in ('carga', 'cocina')]
    if request.method == 'POST':
        cambios = {}
        try:
            for tipo, _ in tipos:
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
        'puesto': puesto, 'tipos': tipos,
        'guardadas': set(puesto.imagenes_carta.values_list('tipo', flat=True)),
    })


# Multimedia por mostrador. Leemos solo los tipos para construir la carta y el seguimiento.
def multimedia_mostrador(puesto, tipos=None):
    if tipos is None:
        tipos = set(puesto.imagenes_carta.values_list('tipo', flat=True)) if puesto else set()
    animacion = static('img/wok-seguimiento.gif')
    urls = {'carga': animacion, 'cocina': animacion, 'cabecera': static('img/fondo-buffet-menu.webp')}
    for tipo in urls.keys() & tipos:
        urls[tipo] = reverse('pedidos:imagen_mostrador', args=[puesto.slug, tipo])
    return {'puesto': puesto, 'tipos': tipos, 'urls': urls}


def multimedia_configuracion():
    from django.db.models import Prefetch
    tipos = ImagenMostrador.objects.only('puesto', 'tipo')
    puestos = PuntoVenta.objects.order_by('pk').prefetch_related(Prefetch('imagenes_carta', queryset=tipos))
    return [multimedia_mostrador(p, {i.tipo for i in p.imagenes_carta.all()}) for p in puestos]


def guardar_multimedia(request):
    if request.POST.get('multimedia_mostradores') != '1':
        return
    for puesto in PuntoVenta.objects.select_for_update().order_by('pk'):
        prefijo = f'mostrador_{puesto.pk}_'
        titulo = request.POST.get(prefijo + 'titulo')
        if titulo is not None and titulo.strip() != puesto.titulo_cabecera:
            if len(titulo.strip()) > 80:
                raise ValueError('El título de la cabecera admite hasta 80 caracteres.')
            puesto.titulo_cabecera = titulo.strip()
            puesto.save(update_fields=['titulo_cabecera'])
        for tipo in ('cabecera', 'carga', 'cocina'):
            archivo = request.FILES.get(prefijo + tipo)
            if archivo:
                contenido, mime = _image_upload(archivo, animated=tipo != 'cabecera')
                if tipo != 'cabecera' and mime != 'image/gif':
                    raise ValueError('Para la carga y la preparación elegí un GIF.')
                puesto.imagenes_carta.update_or_create(
                    tipo=tipo, defaults={'contenido': contenido, 'mime': mime},
                )
            elif request.POST.get('borrar_' + prefijo + tipo) == '1':
                puesto.imagenes_carta.filter(tipo=tipo).delete()
