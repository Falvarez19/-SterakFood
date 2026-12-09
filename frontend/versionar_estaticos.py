"""Mantiene las URLs de Django alineadas con los recursos servidos."""
import re
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCIA = re.compile(r"""(\{%\s*static\s+['"]([^'"]+\.(?:css|js))['"]\s*%\})(?:\?v=[\w.-]+)?""")


def main():
    versiones = {
        archivo.relative_to(ROOT).as_posix().split('/static/', 1)[1]:
        sha256(archivo.read_bytes().replace(b'\r\n', b'\n')).hexdigest()[:12]
        for archivo in ROOT.glob('*/static/**/*')
        if archivo.is_file() and archivo.suffix in {'.css', '.js'}
    }
    for plantilla in ROOT.glob('*/templates/**/*.html'):
        html = plantilla.read_text(encoding='utf-8')
        versionado = REFERENCIA.sub(lambda m: m[1] + '?v=' + versiones[m[2]], html)
        if versionado != html:
            plantilla.write_text(versionado, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
