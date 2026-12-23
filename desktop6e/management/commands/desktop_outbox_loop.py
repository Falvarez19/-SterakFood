"""Envío lento: controlado por el propietario local. SQLite sobrevive reinicios."""
import time
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from desktop6c.reconexion import ReintentoConexion
from desktop6e.sender import enviar_pendientes, ReceptorNoListo
from desktop6e.reconcile import reconcile


class Command(BaseCommand):
    help = '6E: enviar cola offline solamente si fue autorizada.'

    def handle(self,*args,**options):
        if not getattr(settings,'STERAK_DESKTOP_MODE',False):
            raise RuntimeError('No ejecutar en Render.')
        self.stdout.write('6E: cola persistente iniciada.')
        reconciliar_en = 0
        reintento = ReintentoConexion()
        while True:
            intervalo = 20
            close_old_connections()
            try:
                if time.monotonic() >= reconciliar_en:
                    reconcile()
                    reconciliar_en = time.monotonic() + 120
                info=enviar_pendientes(limite=20,habilitacion_requerida=True)
                # Si queda trabajo, drenarlo en el siguiente ciclo rápido.
                intervalo = reintento.intervalo(True, 5 if info['enviados'] and info['pendientes'] else 20)
                if info['enviados']:
                    self.stdout.write(f"6E: {info['enviados']} eventos confirmados; {info['pendientes']} pendientes.")
            except ReceptorNoListo as exc:
                intervalo = reintento.intervalo(False, intervalo)
                # Sin Internet no se pierden datos; evita mostrar credenciales.
                self.stderr.write('6E: '+str(exc)[:190])
            except Exception as exc:
                intervalo = reintento.intervalo(False, intervalo)
                self.stderr.write('6E: error local de cola ('+exc.__class__.__name__+').')
            finally:
                close_old_connections()
            time.sleep(intervalo)
