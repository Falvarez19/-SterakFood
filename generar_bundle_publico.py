"""Generate the public JS from the canonical shared source, without the POS IIFE."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / 'pedidos' / 'static' / 'script'
START = '// MÓDULO 9: POS DE SALÓN - TECLADO, COMANDA Y PAGO PARCIAL'
END = '// # MODAL DE BIENVENIDA DEL MENÚ PÚBLICO'
HEADER = '// Generado por generar_bundle_publico.py; no editar directamente.\n'


def bundle(source):
    if source.count(START) != 1 or source.count(END) != 1:
        raise ValueError('Revisar los límites del módulo POS.')
    a = source.index(START)
    b = source.index(END, a)
    if 'var root = document.getElementById("salon-pos")' not in source[a:b]:
        raise ValueError('No se encontró el módulo aislado de Salón.')
    return HEADER + source[:a] + source[b:]


if __name__ == '__main__':
    source = (FOLDER / 'sterakfood.js').read_text(encoding='utf-8')
    (FOLDER / 'sterakfood_publico.js').write_text(bundle(source), encoding='utf-8', newline='\n')
