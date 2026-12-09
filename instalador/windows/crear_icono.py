from pathlib import Path
import sys

from PIL import Image, ImageOps


def crear_icono(origen, destino):
    with Image.open(origen) as imagen:
        escudo = ImageOps.exif_transpose(imagen).convert('RGBA')
    limites = escudo.getbbox()
    if not limites:
        raise ValueError('El logo no tiene píxeles visibles.')
    escudo = ImageOps.contain(escudo.crop(limites), (244, 244), Image.Resampling.LANCZOS)
    icono = Image.new('RGBA', (256, 256))
    icono.paste(escudo, ((256 - escudo.width) // 2, (256 - escudo.height) // 2))
    tamanos = [(px, px) for px in (16, 24, 32, 48, 64, 128, 256)]
    icono.save(destino, format='ICO', sizes=tamanos, bitmap_format='bmp')


if __name__ == '__main__':
    crear_icono(Path(sys.argv[1]), Path(sys.argv[2]))
