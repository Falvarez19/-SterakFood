"""Cola local->Render. Si no hay conexión, los datos permanecen en SQLite."""
import os
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
os.chdir(BASE)
os.environ['SM_LOCAL_MODE']='1'
os.environ['SM_LOCAL_IP']='127.0.0.1'
os.environ.pop('DATABASE_URL',None)
os.environ.setdefault('DJANGO_SETTINGS_MODULE','PedidosSM.settings')
import django
django.setup()
from django.core.management import call_command
if __name__=='__main__':
    call_command('sincronizar_pos_render',continuo=True,intervalo=20)
