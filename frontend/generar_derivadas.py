"""Genera recursos de carga más liviana a partir de los originales del repositorio."""
from pathlib import Path

from PIL import Image, ImageSequence


ASSETS = Path(__file__).resolve().parents[1] / 'pedidos' / 'static' / 'img'

for origen, destino, ancho in (
    ('fondo-buffet.png', 'fondo-buffet-menu.webp', 1320),
    ('fondo-buffet.png', 'fondo-buffet-celular.webp', 710),
    ('mostrador-foodtruck.webp', 'mostrador-foodtruck-menu.webp', 1240),
    ('mostrador-foodtruck.webp', 'mostrador-foodtruck-tarjeta.webp', 740),
):
    if not (ASSETS / origen).is_file():
        continue  # Las plantillas pueden no incluir imágenes de otros mostradores.
    with Image.open(ASSETS / origen) as foto:
        foto.thumbnail((ancho, ancho), Image.Resampling.LANCZOS)
        foto.convert('RGB').save(ASSETS / destino, 'WEBP', quality=83, method=6)

for origen, variante in (('logo.png', 'principal'), ('logo_2.png', 'claro')):
    with Image.open(ASSETS / origen) as foto:
        logo = foto.convert('RGBA')
        logo = logo.crop(logo.getbbox() or (0, 0, logo.width, logo.height))
        logo.thumbnail((320, 320), Image.Resampling.LANCZOS)
        logo.save(ASSETS / f'logo-web-{variante}.webp', 'WEBP', quality=90, method=6)

with Image.open(ASSETS / 'wok.gif') as gif:
    cuadros = []
    demoras = []
    for cuadro in ImageSequence.Iterator(gif):
        imagen = cuadro.convert('RGBA')
        imagen.thumbnail((240, 240), Image.Resampling.LANCZOS)
        cuadros.append(imagen)
        demoras.append(cuadro.info.get('duration', 100))
    cuadros[0].save(
        ASSETS / 'wok-seguimiento.gif', save_all=True, append_images=cuadros[1:],
        duration=demoras, loop=gif.info.get('loop', 0), optimize=True, disposal=2,
    )
