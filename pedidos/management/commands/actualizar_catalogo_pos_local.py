"""Copia nombres, códigos, precios y mozos de Render a caja local.

NO ejecuta con mesas abiertas ni actualizaciones locales pendientes: en esa
situación no puede garantizar que los precios de las comandas permanezcan fijos.
"""
import json
import os
from pathlib import Path
from decimal import Decimal
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from pedidos.models import Categoria, Producto, Mozo, CuentaCorriente, RespaldoMesasLocal, EventoSyncPOS

URL = 'https://buffetclubsm.com.ar/api/sync/pos/catalogo/'

class Command(BaseCommand):
    help='Actualiza el catálogo de la caja con Render sin tocar mesas activas.'

    def handle(self, *args, **opts):
        if not getattr(settings,'SM_LOCAL_MODE',False):
            raise CommandError('Este comando se ejecuta solamente en el local')
        config=Path(settings.BASE_DIR)/'datos_locales'/'sync_pos_config.json'
        if not config.is_file():
            self.stdout.write('Catálogo sin actualizar: todavía no hay vinculación con Render.')
            return
        token=json.loads(config.read_text(encoding='utf-8')).get('token','')
        if not isinstance(token,str) or len(token)<32:
            self.stdout.write('Catálogo sin actualizar: token de sincronización incorrecto.')
            return
        respaldo=RespaldoMesasLocal.objects.filter(pk=1).first()
        if respaldo and any(isinstance(c,dict) and c.get('items') for c in respaldo.datos.values()):
            self.stdout.write('Catálogo pospuesto: hay mesas abiertas en esta PC.')
            return
        if EventoSyncPOS.objects.filter(tipo='producto',enviado=False).exists():
            self.stdout.write('Catálogo pospuesto: primero resolver cambios de precio pendientes.')
            return
        try:
            response=requests.get(URL,headers={'X-SM-POS-TOKEN':token},timeout=(5,20),allow_redirects=False)
            response.raise_for_status()
            data=response.json()
            if data.get('status')!='ok': raise ValueError('Respuesta inválida')
            categorias=data['categorias']; productos=data['productos']; mozos=data['mozos']
            cuentas=data.get('cuentas_corrientes')
            if (not isinstance(categorias,list) or not isinstance(productos,list)
                or not isinstance(mozos,list) or not isinstance(cuentas,list)):
                raise ValueError('La nube todavía no tiene actualizado el catálogo de cuentas. No se cambió nada.')
            if len(cuentas)>10000 or any(not isinstance(c,dict) or
                       type(c.get('id')) is not int or c['id']<=0 or
                       not isinstance(c.get('nombre'),str) or not c['nombre'].strip()
                       for c in cuentas):
                raise ValueError('Listado de cuentas no válido')
            # Un catálogo vacío podría indicar un fallo de Render o de permisos.
            if not categorias or not productos: raise ValueError('Catálogo remoto vacío; no se reemplazó nada')
        except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
            raise CommandError('Error consultando catálogo: '+str(exc)[:160])
        with transaction.atomic():
            respaldo=RespaldoMesasLocal.objects.select_for_update().filter(pk=1).first()
            if (respaldo and any(isinstance(c,dict) and c.get('items') for c in respaldo.datos.values())) or \
               EventoSyncPOS.objects.filter(tipo='producto',enviado=False).exists():
                self.stdout.write('Catálogo pospuesto por cambios concurrentes.')
                return
            for cat in categorias:
                Categoria.objects.update_or_create(pk=int(cat['id']),defaults={'nombre':str(cat['nombre'])[:100]})
            for prod in productos:
                campos={'categoria_id':int(prod['categoria_id']),
                        'nombre':str(prod['nombre'])[:200],
                        'codigo_rapido':prod.get('codigo_rapido'),
                        'precio':Decimal(str(prod['precio'])),
                        'disponible':bool(prod['disponible'])}
                # update() evita signals locales: copiar catálogo no genera outbox circular.
                actual=Producto.objects.filter(pk=int(prod['id']))
                if actual.exists(): actual.update(**campos)
                else: Producto.objects.create(pk=int(prod['id']),**campos)
            for mozo in mozos:
                mid=int(mozo['id']); nombre=str(mozo['nombre'])[:100]
                existente=Mozo.objects.filter(pk=mid)
                # No pisar mozos locales no sincronizados ni provocar unique error.
                if Mozo.objects.filter(nombre=nombre).exclude(pk=mid).exists(): continue
                if existente.exists(): existente.update(nombre=nombre)
                else: Mozo.objects.create(pk=mid,nombre=nombre)
            # Si una cuenta local tiene un ID remoto con otro nombre, no
            # asumir que es la misma persona. Bloquear ese ID para fiados.
            seguros=[]
            for fila in cuentas:
                cid=fila['id']; nombre=fila['nombre'].strip()[:120]
                cuenta_local=CuentaCorriente.objects.filter(pk=cid).first()
                if cuenta_local and cuenta_local.nombre != nombre:
                    continue
                if cuenta_local:
                    CuentaCorriente.objects.filter(pk=cid).update(activa=True)
                else:
                    CuentaCorriente.objects.create(pk=cid,nombre=nombre,activa=True)
                seguros.append(cid)
            # Lista de cuentas homologadas con Render, sin claves ni saldos.
            # Se escribe dentro de la transacción; si fallase, se revierte
            # también la actualización de catálogo.
            destino=Path(settings.BASE_DIR)/'datos_locales'/'cuentas_render_ids.json'
            destino.parent.mkdir(parents=True,exist_ok=True)
            temporal=destino.with_suffix('.tmp')
            temporal.write_text(json.dumps(seguros),encoding='utf-8')
            os.replace(temporal,destino)
        self.stdout.write(self.style.SUCCESS('Catálogo sincronizado: '+str(len(productos))+' productos; '+str(len(seguros))+' cuentas vinculadas.'))
