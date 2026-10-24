# Verifica si tu web coincide con la base para la que se preparo esta actualizacion.
# SOLO LECTURA: NO reemplaza ni modifica archivos.
import os,hashlib,json,sys
from pathlib import Path
root=Path(__file__).resolve().parent
project=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd().resolve()
manifest=json.loads((root/'COMPATIBILIDAD_WEB.json').read_text(encoding='utf-8'))
errors=[]
print('Comparando con proyecto:',project)
for rel,info in manifest.items():
    expected=info['sha256_web_base']
    f=project/rel
    if expected is None:
        if f.exists(): errors.append(f'{rel}: archivo nuevo ya existe; requiere revision manual')
    elif not f.is_file():errors.append(f'{rel}: no se encontro')
    else:
        actual=hashlib.sha256(f.read_bytes()).hexdigest()
        if actual!=expected:errors.append(f'{rel}: version diferente de la web base')
if errors:
    print('NO APLICAR AUTOMATICAMENTE:')
    for e in errors:print(' -',e)
    print('Es necesario integrar el codigo con la version exacta que esta funcionando.')
    sys.exit(2)
print('BASE COMPATIBLE con la copia web revisada. Guardar backup, luego comprobar Django y desplegar fuera de servicio.')
