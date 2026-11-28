"""Pruebas sin Django para la lógica pura de conciliación; no toca ninguna DB."""
from __future__ import annotations
import ast
import decimal
from pathlib import Path
from types import SimpleNamespace

src = (Path(__file__).resolve().parents[1] / 'src/desktop6e/web_shared_salon_6f12d.py').read_text()
module = ast.parse(src)
nombres = {'_validar_cuentas', '_item_key', '_unidades', 'confirmar_cobro', 'ConflictoWeb'}
nodos = [n for n in module.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in nombres]
code = compile(ast.Module(body=nodos, type_ignores=[]), filename='protocol', mode='exec')
ns = {'Decimal': decimal.Decimal, 'InvalidOperation': decimal.InvalidOperation, 'MAX_MESAS': 100, 'MAX_ITEMS': 250}
exec(code, ns)

def item(i,n=1,p=100):
    return {'producto_id':i,'codigo':str(i),'precio':p,'cantidad':n,'nombre':f'Prod {i}', 'seleccionado':False}

class Registro:
    def __init__(self, cuenta):
        self.datos={'2':cuenta}
        self.version=5
        self.guardados=0
    def save(self,update_fields):
        self.guardados+=1

a=item(2,3, 100)
b=item(7,1, 150)
cuenta={'items':[a,b], 'total':450, 'mozo_nombre':'Marcelo', 'mozo_id':1}
ns['_validar_cuentas']({'2':cuenta})
assert ns['_item_key']({'precio':'100.00','codigo':'2','producto_id':2}) == ns['_item_key']({'precio':100,'codigo':'2','producto_id':2})
reg=Registro(cuenta)
reparto={ns['_item_key'](a):2}
version=ns['confirmar_cobro'](reg,'2',reparto)
assert version==6 and reg.guardados==1
assert len(reg.datos['2']['items'])==2 and reg.datos['2']['items'][0]['cantidad']==1
assert reg.datos['2']['total']==250
reg2=Registro({'items':[item(2,1,100)], 'total':100, 'mozo_nombre':'Marcelo', 'mozo_id':1})
assert ns['confirmar_cobro'](reg2,'2',{ns['_item_key'](item(2)):1})==6
assert reg2.datos['2']['total']==0 and reg2.datos['2']['mozo_id'] is None
assert reg2.datos['2']['items']==[]
try:
    ns['_validar_cuentas']({'101':cuenta})
    raise AssertionError('Aceptó una mesa inválida')
except ValueError:
    pass
try:
    ns['_validar_cuentas']({'2':{'items':[item(2,0)]}})
    raise AssertionError('Aceptó cantidad 0')
except ValueError:
    pass
print('OK: validacion, importes normalizados, cobro parcial, cobro completo, version')
