"""Servidor POS de UNA PC, accesible solo en loopback; conserva SQLite aun sin internet."""
import os
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
os.chdir(BASE)
os.environ['SM_LOCAL_MODE']='1'
os.environ['SM_LOCAL_IP']='127.0.0.1'
os.environ.pop('DATABASE_URL',None)
from waitress import serve
from PedidosSM.wsgi import application
if __name__=='__main__':
    serve(application,host='127.0.0.1',port=8080,threads=4,connection_limit=100)
