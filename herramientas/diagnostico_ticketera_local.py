"""Diagnóstico de colas, exclusivamente lectura. No envía ni marca tickets."""
from pathlib import Path
import json, sys, datetime
ROOT = Path(__file__).resolve().parent.parent
LOCAL = ROOT / 'datos_locales'
print('SAN MARTIN - ESTADO DE TICKETERA (SOLO LECTURA)')
print('No imprime, no marca trabajos ni modifica pedidos.')
for archivo in (LOCAL / 'ticketera_dual_estado.json',
                LOCAL / 'sync_pos_status.json'):
    print('\nArchivo:', archivo.name)
    if not archivo.is_file():
        print('NO EXISTE. La ticketera dual o sincronizador pueden no estar ejecutandose.')
        continue
    try:
        datos = json.loads(archivo.read_text(encoding='utf-8'))
        print(json.dumps(datos, ensure_ascii=False, indent=2))
        print('Ultima modificacion:', datetime.datetime.fromtimestamp(archivo.stat().st_mtime).astimezone())
    except Exception as e:
        print('No se pudo leer:',type(e).__name__)
print('\nUltimas lineas del log de ticketera dual:')
log = LOCAL/'logs'/'ticketera_dual.log'
if log.is_file():
    lineas = log.read_text(encoding='utf-8', errors='replace').splitlines()
    for linea in lineas[-35:]:print(linea)
else:
    print('SIN LOG: no consta inicio dual reciente.')
print('\nConsultando cola LOCAL sin modificarla...')
try:
    import requests
    r=requests.get('http://127.0.0.1:8080/api/pedidos-pendientes/',timeout=4)
    print('HTTP:', r.status_code)
    if r.ok:
        v=r.json()
        if v.get('status')=='ok':
            pedidos=v.get('pedidos',[])
            print('Trabajos pendientes:',len(pedidos))
            for p in pedidos[:12]:
                print('  Ticket ID:',p.get('id'),'Mesa:',p.get('mesa'),'Caja:',bool(p.get('imprimir_ticket_cobro')),'Cocina:',len(p.get('items_cocina') or []),'Barra:',len(p.get('items_barra') or []))
        else: print('Respuesta no valida:',v.get('status'))
    else: print('No se pudo consultar la cola. No se reintentara.')
except Exception as e:
    print('Error:',type(e).__name__,str(e)[:200])
