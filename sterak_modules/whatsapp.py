"""Pedidos conversacionales sobre el inbox oficial de Manage, con confirmación explícita."""
import hashlib
import os
import re
import secrets
import unicodedata
from decimal import Decimal
from uuid import UUID
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from desktop6e.models import WebSharedSalon, Desktop6f12ManagedDevice
from pedidos.models import CheckoutPedido, Configuracion, Pedido, DetallePedido, Producto, PuntoVenta
from pedidos.mostrador import tomar_numero
from pedidos.horarios_mostrador import acepta_pedidos
from .authorization import allowed, desktop, manage_request
from .models import ModuleAuthorization, WhatsAppTable, WhatsAppDraft, WhatsAppEvent, WhatsAppReply


class PendingPOS(Exception):
    pass


def digest(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()


def normalized(value):
    value = unicodedata.normalize('NFKD', value.lower())
    return ' '.join(re.sub(r'[^a-z0-9 ]', ' ', ''.join(c for c in value if not unicodedata.combining(c))).split())


def active_account(number, account_id=None):
    """Serializar con cobros y cambios de cuenta del circuito compartido existente."""
    from desktop6e.web_shared_salon_6f12d import activo
    if not activo():
        raise PendingPOS('El salón central aún no está disponible.')
    state = WebSharedSalon.objects.select_for_update().filter(pk=1).first()
    account = state.datos.get(number) if state else None
    try:
        current = UUID(str(account['pos_id']))
    except (TypeError, KeyError, ValueError):
        raise ValueError('La sesión de mesa terminó.') from None
    if account_id and current != account_id:
        raise ValueError('La sesión de mesa terminó.')
    owner = account.get('_sf12e_device')
    if owner:
        device = Desktop6f12ManagedDevice.objects.filter(pk=owner, activated=True).first()
        if not device or not device.last_seen_at or timezone.now() - device.last_seen_at > timedelta(seconds=90):
            raise PendingPOS('La caja de esta mesa está desconectada.')
    return current


@transaction.atomic
def create_table(number):
    if not allowed('whatsapp.send') or desktop():
        raise PermissionError('WhatsApp automatizado no está disponible.')
    if not re.fullmatch(r'[1-9][0-9]{0,2}', number) or int(number) > 200:
        raise ValueError('Mesa inválida.')
    account = active_account(number)
    token = secrets.token_urlsafe(24)
    # Un QR nuevo revoca los antiguos de esa sesión. Nunca se reutiliza entre mesas.
    WhatsAppTable.objects.filter(account_id=account, closed_at__isnull=True).update(closed_at=timezone.now())
    return WhatsAppTable.objects.create(number=number, account_id=account, token_digest=digest(token),
                                        expires_at=timezone.now()+timedelta(hours=2)), token


NUMBERS = dict(un=1, uno=1, una=1, dos=2, tres=3, cuatro=4, cinco=5, seis=6, siete=7,
               ocho=8, nueve=9, diez=10, once=11, doce=12, trece=13, catorce=14, quince=15, veinte=20)
QTY = r'(?:\d{1,2}|' + '|'.join(NUMBERS) + ')'


def singular(value):
    # Solo para buscar candidatos; el catálogo y sus IDs siguen siendo la autoridad.
    words = value.split()
    return ' '.join(word[:-1] if len(word) > 3 and word.endswith('s') else word for word in words)


def catalog():
    point = PuntoVenta.objects.filter(slug='menu').first()
    conf = Configuracion.objects.filter(pk=1).first()
    if not point or not acepta_pedidos(point) or (conf and not (conf.buffet_habilitado and conf.salon_habilitado)):
        raise PendingPOS('El salón tiene los pedidos pausados.')
    return point, list(Producto.objects.filter(disponible=True, puntos_venta=point).order_by('pk'))


def parse_order(text, products):
    """Intérprete local restrictivo de cantidades, productos y pedidos sin ingredientes."""
    text = normalized(text)
    text = re.sub(r'^(?:(?:hola|buenas|buenos dias|quiero|quisiera|me das|pedido|por favor)\s+)+', '', text)
    # Las conjunciones dentro de nombres del catálogo se conservan.
    starts = list(re.finditer(r'(?:^|\s+y\s+|\s+)(?P<qty>' + QTY + r')\s+', text))
    if not starts or starts[0].start() != 0 or len(starts) > 8:
        raise ValueError('Indicá cantidades y platos, por ejemplo: 2 Coca-Colas y 3 hamburguesas.')
    result = []
    total_qty = 0
    names = [(p, singular(normalized(p.nombre))) for p in products]
    for index, match in enumerate(starts):
        quantity = NUMBERS.get(match['qty'], int(match['qty']) if match['qty'].isdigit() else 0)
        phrase = text[match.end():starts[index+1].start() if index+1 < len(starts) else len(text)].strip()
        phrase = re.sub(r'\s+por favor$', '', phrase)
        name, sep, note = phrase.partition(' sin ')
        if not name or not 1 <= quantity <= 50 or (sep and (not note or len(note) > 80 or ' con ' in note)):
            raise ValueError('Revisá el producto, la cantidad o las observaciones.')
        query = singular(name)
        candidates = [p for p, value in names if value == query]
        if not candidates:
            candidates = [p for p, value in names if value.startswith(query + ' ')]
        if len(candidates) != 1:
            choices = ', '.join(p.nombre for p in candidates[:4])
            raise ValueError(f'Aclará «{name}»' + (f'. Opciones: {choices}' if choices else '. Buscá el nombre que figura en la carta.'))
        product = candidates[0]
        if any(getattr(product, field) for field in ('variantes', 'guarniciones', 'puntos_coccion', 'rellenos', 'salsas', 'opcion_hielo')):
            raise ValueError(f'{product.nombre} requiere elegir opciones en la carta o con el mozo.')
        total_qty += quantity
        if total_qty > 50:
            raise ValueError('Dividí el pedido en cantidades de hasta 50 unidades.')
        result.append({'product': product.pk, 'name': product.nombre, 'quantity': quantity,
                       'price': str(product.precio), 'note': 'Sin ' + note if sep else ''})
    return result


def summary(items, code):
    lines = [f'{line["quantity"]} × {line["name"]}' + (f' ({line["note"]})' if line['note'] else '') +
             f' $ {Decimal(line["price"]) * line["quantity"]:.2f}' for line in items]
    total = sum(Decimal(line['price'])*line['quantity'] for line in items)
    text = ' · '.join(lines) + f' · Total $ {total:.2f}. Respondé CONFIRMAR {code}.'
    if len(text) > 970:
        raise ValueError('El pedido es demasiado largo. Dividilo en dos pedidos.')
    return text


def reply(event, kind, text):
    WhatsAppReply.objects.get_or_create(key=f'wa-{event.pk}-{kind}', defaults={
        'event': event, 'body': {'to': event.sender, 'template_kind': kind, 'parameters': [text[:1024]]}})


def _table(event):
    # Una única sesión activa por remitente. El enlace vincula el teléfono una sola vez.
    return WhatsAppTable.objects.select_for_update().filter(sender=event.sender, closed_at__isnull=True,
                                                            expires_at__gt=timezone.now()).order_by('-expires_at').first()


def _bind(event, token):
    table = WhatsAppTable.objects.select_for_update().filter(token_digest=digest(token), closed_at__isnull=True,
                                                            expires_at__gt=timezone.now()).first()
    if not table or (table.sender and table.sender != event.sender):
        raise ValueError('QR vencido o utilizado. Pedile al mozo un nuevo acceso.')
    active_account(table.number, table.account_id)
    WhatsAppTable.objects.filter(sender=event.sender, closed_at__isnull=True).exclude(pk=table.pk).update(closed_at=timezone.now())
    table.sender = event.sender
    table.save(update_fields=['sender'])
    return table


@transaction.atomic
def _confirm(event, table, code):
    draft = WhatsAppDraft.objects.select_for_update().filter(table=table, code=code).first()
    if not draft or draft.expires_at <= timezone.now() or draft.state not in ('draft', 'confirmed'):
        raise ValueError('El resumen venció. Volvé a escribir tu pedido.')
    if draft.order_id:
        reply(event, 'receipt', f'Pedido {draft.order.numero_mostrador} recibido para mesa {table.number}.')
        return
    active_account(table.number, table.account_id)
    from pedidos.cobros_remotos import validar_cierre
    from pedidos.anulaciones_remotas import validar_cierre_pendiente
    try:
        validar_cierre(table.account_id)
        validar_cierre_pendiente(table.account_id)
    except ValueError as error:
        raise PendingPOS('La mesa está cerrando una operación.') from error
    state = WebSharedSalon.objects.select_for_update().get(pk=1)
    account = state.datos[table.number]
    if len(account.get('items', [])) + len(draft.items) > 200:
        raise ValueError('La mesa alcanzó su límite de renglones. Consultá al mozo.')
    point, products = catalog()
    product_ids = {p.pk for p in products}
    locked = Producto.objects.select_for_update().in_bulk([item['product'] for item in draft.items])
    total = Decimal(0)
    for item in draft.items:
        prod = locked.get(item['product'])
        if not prod or prod.pk not in product_ids or not prod.disponible or prod.precio != Decimal(item['price']):
            draft.state = 'expired'
            draft.save(update_fields=['state'])
            raise ValueError('El catálogo cambió. Volvé a escribir tu pedido.')
        total += prod.precio * item['quantity']
    if not Decimal(0) < total <= Decimal('99999999.99'):
        raise ValueError('Importe inválido.')
    number, series = tomar_numero(point)
    order = Pedido.objects.create(estado='preparacion', total=total, nombre_cliente='WhatsApp mesa',
        tipo_entrega='mesa', numero_mesa=table.number, tipo_pago='efectivo', punto_venta=point,
        numero_mostrador=number, serie_mostrador=series)
    details = DetallePedido.objects.bulk_create([DetallePedido(pedido=order, producto=locked[item['product']],
        cantidad=item['quantity'], precio_unitario=locked[item['product']].precio,
        adicional_elegido=item['note']) for item in draft.items])
    # El circuito de comandas online requiere la metadata CheckoutPedido.
    CheckoutPedido.objects.create(pedido=order, clave=secrets.token_hex(32), sesion=secrets.token_hex(32))
    draft.order = order
    draft.state = 'confirmed'
    draft.save(update_fields=['order', 'state'])
    # El Salón compartido es la autoridad del consumo. La procedencia permite
    # conservar el pedido de cocina sin duplicar el cobro al operar desde Desktop.
    rows = list(account.get('items', []))
    for detail in details:
        product = detail.producto
        display_name = product.nombre + (' · ' + detail.adicional_elegido if detail.adicional_elegido else '')
        rows.append({'producto_id': product.pk, 'codigo': str(product.codigo_rapido or product.pk),
                     'nombre': display_name[:200], 'precio': float(detail.precio_unitario), 'cantidad': detail.cantidad,
                     'origen': 'whatsapp', 'pedido_id': order.pk, 'detalle_id': detail.pk,
                     'seleccionado': False, 'cant_pagar': 1})
    account['items'] = rows
    account['total'] = float(sum(Decimal(str(item['precio'])) * item['cantidad'] for item in rows))
    state.datos[table.number] = account
    state.version += 1
    state.save(update_fields=['datos', 'version', 'modificado'])
    from pedidos.gestion.push import registrar_aviso
    registrar_aviso('pedido', order.pk)
    reply(event, 'receipt', f'Pedido {number} recibido para mesa {table.number}.')


def whatsapp_rows(accounts):
    """La caja puede editar sus consumos habituales, los pedidos confirmados conservan su origen."""
    return sorted((str(number), str(account.get('pos_id')), int(item['detalle_id']), int(item['pedido_id']),
                   int(item['producto_id']), int(item['cantidad']), Decimal(str(item['precio'])),
                   str(item.get('codigo', '')), str(item.get('nombre', '')))
                  for number, account in accounts.items() for item in account.get('items', []) if item.get('origen') == 'whatsapp')


def central_order_details(account, items):
    """Valida cada renglón WhatsApp del cierre central contra su pedido original bloqueado."""
    from collections import defaultdict
    ids = [item['detalle_id'] for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError('Hay renglones de WhatsApp duplicados.')
    order_ids = sorted({item['pedido_id'] for item in items})
    orders = Pedido.objects.select_for_update().in_bulk(order_ids)
    details = DetallePedido.objects.select_for_update().filter(pk__in=ids).in_bulk()
    grouped = defaultdict(dict)
    for item in items:
        order = orders.get(item['pedido_id'])
        detail = details.get(item['detalle_id'])
        draft = WhatsAppDraft.objects.select_related('table').filter(order=order).first() if order else None
        if (not draft or str(draft.table.account_id) != str(account.get('pos_id')) or draft.paid_order_id
                or order.estado not in ('preparacion','listo') or order.tipo_pago != 'efectivo'
                or not detail or detail.pedido_id != order.pk or detail.producto_id != item['producto_id']
                or detail.cantidad != item['cantidad'] or detail.precio_unitario != Decimal(str(item['precio']))):
            raise ValueError('El pedido de WhatsApp cambió o ya se cobró. Actualizá la mesa.')
        grouped[order.pk][detail.pk] = detail.cantidad
    for order_id, quantities in grouped.items():
        if dict(DetallePedido.objects.filter(pedido_id=order_id).values_list('pk','cantidad')) != quantities:
            raise ValueError('El cobro central requiere el pedido de WhatsApp completo.')
    return orders, details


def consolidate_paid_orders(orders, paid_order):
    for order in orders.values():
        WhatsAppDraft.objects.filter(order=order).update(paid_order=paid_order)
        # El Pedido original se conserva con sus productos y comanda; el nuevo
        # Pedido de Salón representa el único cobro agregado de la cuenta.
        order.estado = 'entregado'
        order.tipo_pago = 'ticket_salon_temporal'
        order.save(update_fields=['estado', 'tipo_pago'])


@transaction.atomic
def process_event(event_id):
    event = WhatsAppEvent.objects.select_for_update().get(pk=event_id)
    if event.state != 'pending' or not allowed('whatsapp.receive') or not allowed('whatsapp.send'):
        return
    WebSharedSalon.objects.select_for_update().filter(pk=1).first()
    try:
        if timezone.now() - event.received_at > timedelta(hours=2):
            raise ValueError('El mensaje venció. Pedile un nuevo QR al mozo.')
        raw = event.text.strip()
        token = re.fullmatch(r'MESA ([A-Za-z0-9_-]{32})', raw, re.I)
        if token:
            table = _bind(event, token[1])
            reply(event, 'clarify', f'Mesa {table.number} vinculada. Escribí tu pedido con cantidades.')
        else:
            table = _table(event)
            if not table:
                raise ValueError('Escaneá el QR vigente de tu mesa para iniciar un pedido.')
            active_account(table.number, table.account_id)
            confirmation = re.fullmatch(r'CONFIRMAR ([A-F0-9]{8})', raw, re.I)
            if confirmation:
                _confirm(event, table, confirmation[1].upper())
            else:
                _, products = catalog()
                items = parse_order(raw, products)
                code = secrets.token_hex(4).upper()
                message = summary(items, code)
                WhatsAppDraft.objects.filter(table=table, state='draft').update(state='expired')
                WhatsAppDraft.objects.create(table=table, code=code, items=items, expires_at=timezone.now()+timedelta(minutes=15))
                reply(event, 'summary', message)
    except PendingPOS:
        reply(event, 'pending', 'La caja está temporalmente desconectada. El pedido queda pendiente de validación.')
        return
    except ValueError as error:
        reply(event, 'clarify', str(error))
    event.state = 'processed'
    event.save(update_fields=['state'])


def collect():
    status, data = manage_request('GET', 'whatsapp/events/')
    if status != 200:
        if status in (401, 403):
            ModuleAuthorization.objects.filter(pk=1).update(online=False)
        return False
    ack = []
    for item in data.get('events', []):
        uid = UUID(item['id'])
        if item['type'] == 'message':
            payload = item['data']['event']
            sender = payload.get('from', '')
            provider_id = payload.get('id', '')
            text = payload.get('text', {}).get('body', '') if payload.get('type') == 'text' else ''
            if re.fullmatch(r'[1-9][0-9]{6,14}', sender) and isinstance(provider_id, str) and 1 <= len(provider_id) <= 200 and isinstance(text, str):
                WhatsAppEvent.objects.get_or_create(provider_id=provider_id, defaults={'id': uid, 'sender': sender,
                    'text': text[:1500], 'received_at': parse_datetime(item['received_at'])})
        ack.append(str(uid))
    if ack:
        manage_request('POST', 'whatsapp/events/ack/', body={'ids': ack})
    return True


def send_replies():
    for reply_row in WhatsAppReply.objects.filter(state='pending').order_by('event__received_at', 'event_id')[:50]:
        body = dict(reply_row.body)
        kind = body.pop('template_kind')
        template = os.environ.get('STERAK_WHATSAPP_TEMPLATE_' + kind.upper(), '')
        if not template:
            WhatsAppReply.objects.filter(pk=reply_row.pk).update(last_error='Plantilla oficial pendiente de configurar.')
            continue
        body.update(template=template, language=os.environ.get('STERAK_WHATSAPP_LANGUAGE', 'es_AR'))
        status, result = manage_request('POST', 'whatsapp/messages/', key=reply_row.key, body=body)
        if status in (200, 202):
            WhatsAppReply.objects.filter(pk=reply_row.pk).update(state='queued', remote_id=UUID(result['id']), last_error='')
        else:
            WhatsAppReply.objects.filter(pk=reply_row.pk).update(last_error=f'Manage HTTP {status}.')


def poll_replies():
    states = ('queued', 'sending', 'retry')
    for reply_row in WhatsAppReply.objects.filter(state__in=states, remote_id__isnull=False).order_by('event__received_at')[:15]:
        status, data = manage_request('GET', f'whatsapp/messages/{reply_row.remote_id}/')
        if status == 200:
            state = data.get('state')
            delivery = data.get('delivery_status')
            if delivery in ('delivered', 'read', 'failed'):
                state = delivery
            if state in (*states, 'sent', 'failed', 'unknown', 'cancelled', 'delivered', 'read'):
                WhatsAppReply.objects.filter(pk=reply_row.pk).update(state=state, last_error=str(data.get('error') or '')[:150])


def run():
    if desktop() or not allowed('whatsapp.receive') or not allowed('whatsapp.send'):
        return
    if not collect():
        return
    for event in WhatsAppEvent.objects.filter(state='pending').order_by('received_at', 'pk')[:50]:
        process_event(event.pk)
    send_replies()
    poll_replies()
