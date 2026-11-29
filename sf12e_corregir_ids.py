"""6F.12E/R1: alinea 3 declaraciones de PK con sus migraciones historicas.
No accede a SQLite, Neon ni Render; no ejecuta migraciones.
"""
from pathlib import Path
from datetime import datetime
import ast
import shutil
import sys

BASE = Path(__file__).resolve().parent
ARCHIVO = BASE / 'desktop6e' / 'models.py'
OBJETIVOS = ('Desktop6eDevice', 'Desktop6eSettings', 'WebSharedSalon')
CAMPO = '    id = models.BigAutoField(primary_key=True, serialize=False)\n'


def ejecutar():
    if not (BASE / 'manage.py').is_file() or not ARCHIVO.is_file():
        raise RuntimeError('Extrae el ZIP en la carpeta -SterakFood, junto a manage.py.')
    original = ARCHIVO.read_text(encoding='utf-8-sig')
    ast_original = ast.parse(original, filename=str(ARCHIVO))
    clases = {n.name: n for n in ast_original.body if isinstance(n, ast.ClassDef)}
    for nombre in OBJETIVOS:
        if nombre not in clases:
            raise RuntimeError(f'No se encontro el modelo {nombre}. Archivo no compatible.')
    nuevo = original
    modificados = []
    for nombre in OBJETIVOS:
        clase = clases[nombre]
        actuales = [n for n in clase.body if isinstance(n, (ast.Assign, ast.AnnAssign))
                    and ((isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'id' for t in n.targets))
                         or (isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'id'))]
        if actuales:
            # Si ya esta declarada la PK, no alteramos una declaracion desconocida.
            contenido = ast.get_source_segment(original, actuales[0]) or ''
            if 'models.BigAutoField' in contenido and 'primary_key=True' in contenido and 'serialize=False' in contenido:
                continue
            raise RuntimeError('El modelo ' + nombre + ' ya tiene un id explicito diferente. Se detiene por seguridad.')
        if nombre == 'WebSharedSalon':
            ancla = ('class WebSharedSalon(models.Model):\n'
                     '    """Snapshot versionado del Salón WEB; siempre CAS antes de escribir."""\n')
        else:
            ancla = 'class ' + nombre + '(models.Model):\n'
        if nuevo.count(ancla) != 1:
            raise RuntimeError('No se encontro el texto exacto de ' + nombre + '. No se modifico nada.')
        nuevo = nuevo.replace(ancla, ancla + CAMPO, 1)
        modificados.append(nombre)
    ast.parse(nuevo, filename=str(ARCHIVO))
    if not modificados:
        print('6F12E_ID_OK: los tres campos ya estan alineados. No se hicieron cambios.')
        return
    respaldo = Path.home() / 'Documents' / 'SterakFood' / 'Respaldos_6F12E' / 'correccion_ids'
    respaldo.mkdir(parents=True, exist_ok=True)
    destino = respaldo / ('models_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.py.bak')
    shutil.copy2(ARCHIVO, destino)
    ARCHIVO.write_text(nuevo, encoding='utf-8')
    print('6F12E_ID_OK: declaraciones corregidas:', ', '.join(modificados))
    print('Respaldo:', destino)
    print('No se modificaron bases de datos ni migraciones existentes.')


if __name__ == '__main__':
    try:
        ejecutar()
    except Exception as exc:
        print('6F12E_ID_ERROR:', exc)
        sys.exit(1)
