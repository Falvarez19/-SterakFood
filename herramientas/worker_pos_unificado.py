"""Cola local->Render. Si no hay conexión, los datos permanecen en SQLite."""
import os
import sys
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
os.chdir(BASE)
# Necesario para importar PedidosSM.settings desde herramientas/.
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
os.environ['SM_LOCAL_MODE']='1'
os.environ['SM_LOCAL_IP']='127.0.0.1'
os.environ.pop('DATABASE_URL',None)
os.environ.setdefault('DJANGO_SETTINGS_MODULE','PedidosSM.settings')
import django
django.setup()
from django.core.management import call_command
if __name__=='__main__':
    call_command('sincronizar_pos_render',continuo=True,intervalo=20)
