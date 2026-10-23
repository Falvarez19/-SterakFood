"""Servidor POS de UNA PC, accesible solo en loopback; conserva SQLite aun sin internet."""
import os
import sys
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
os.chdir(BASE)
# Al ejecutar un archivo dentro de herramientas/, Python no incluye automaticamente
# el directorio del proyecto en sys.path (aunque cambie el cwd).
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
os.environ['SM_LOCAL_MODE']='1'
os.environ['SM_LOCAL_IP']='127.0.0.1'
os.environ.pop('DATABASE_URL',None)
from waitress import serve
from PedidosSM.wsgi import application
if __name__=='__main__':
    serve(application,host='127.0.0.1',port=8080,threads=4,connection_limit=100)
