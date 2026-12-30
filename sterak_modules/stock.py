"""Libro de inventario por eventos: la venta confirma movimientos, no saldos remotos."""
import base64
import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4, uuid5

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from sterak_entitlements_client import canonical_json
from .models import (Article, CancellationReview, Movement, ProductLink, Purchase, PurchaseLine, StockEvent,
                     StockState, Supplier, SupplierPayment, SupplierPrice)


class StockConflict(ValueError):
    pass


def local():
    return getattr(settings, 'STERAK_DESKTOP_MODE', False)


def number(value, *, places=4, signed=False, maximum='9999999999'):
    try:
        amount = Decimal(str(value))
        if (not amount.is_finite() or abs(amount) > Decimal(maximum)
                or (not signed and amount < 0) or amount != amount.quantize(Decimal(10) ** -places)):
            raise ValueError
        return amount
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError('Cantidad o importe inválido.') from None


def string(value, limit, required=False):
    if not isinstance(value, str):
        raise ValueError('Texto inválido.')
    value = value.strip()
    if len(value) > limit or (required and not value):
        raise ValueError('Completá los datos y respetá su longitud máxima.')
    return value


def flag(value):
    if type(value) is not bool:
        raise ValueError('Estado inválido.')
    return value


def row(model, key):
    found = model.objects.filter(pk=key).first()
    if not found:
        raise StockConflict('El registro todavía no existe en este inventario.')
    return found


def versioned(model, key, version):
    if type(version) is not int or version < 0:
        raise ValueError('Versión inválida.')
    found = model.objects.filter(pk=key).first()
    if (found.version if found else 0) != version:
        raise StockConflict('Otro equipo modificó el registro. Revisá los datos actuales.')
    return found


def lock_state():
    # Actualizar primero adquiere una escritura SQLite; en Postgres bloquea la fila.
    if not StockState.objects.filter(pk=1).update(cursor=F('cursor')):
        StockState.objects.get_or_create(pk=1)
    return StockState.objects.get(pk=1)


def move(event, article, kind, quantity, delta, reference='', reverses=None, index=0):
    balance = article.quantity + delta
    if abs(balance) > Decimal('99999999999999.9999'):
        raise StockConflict('El saldo de inventario excede el límite.')
    Movement.objects.create(id=uuid5(event.uid, str(index)), event=event.uid, article=article,
                            kind=kind, quantity=quantity, delta=delta, balance=balance,
                            cost=article.cost, reference=reference, actor=event.actor,
                            created_at=event.occurred_at, reverses=reverses)
    article.quantity = balance
    article.save(update_fields=['quantity'])


def _article(event, p):
    key = UUID(p['id'])
    item = versioned(Article, key, p['version'])
    code = string(p['code'], 60, True).upper()
    if Article.objects.filter(code=code).exclude(pk=key).exists():
        raise StockConflict('Ya existe un artículo con ese código.')
    unit = p['unit']
    if unit not in dict(Article._meta.get_field('unit').choices):
        raise ValueError('Unidad inválida.')
    if item and item.unit != unit and (item.quantity or item.movements.exists()):
        raise StockConflict('La unidad de un artículo con historial requiere un artículo nuevo.')
    data = dict(code=code, name=string(p['name'], 160, True), category=string(p.get('category', ''), 100),
                unit=unit, minimum=number(p['minimum']), cost=number(p['cost'], maximum='999999999'),
                active=flag(p['active']), version=p['version'] + 1)
    Article.objects.update_or_create(pk=key, defaults=data)


def _link(event, p):
    product_id = p['product_id']
    if type(product_id) is not int or not 1 <= product_id <= 2**63 - 1:
        raise ValueError('Producto inválido.')
    versioned(ProductLink, product_id, p['version'])
    article = row(Article, UUID(p['article']))
    factor = number(p['factor'], maximum='99999')
    if not factor:
        raise ValueError('La conversión debe ser positiva.')
    active = flag(p['active'])
    if active and not article.active:
        raise ValueError('El artículo está desactivado.')
    ProductLink.objects.update_or_create(pk=product_id, defaults={'article': article, 'factor': factor,
                                                                 'active': active, 'version': p['version'] + 1})


def _movement(event, p):
    article = row(Article, UUID(p['article']))
    if not article.active:
        raise StockConflict('Artículo desactivado.')
    kind = p['kind']
    amount = number(p['quantity'], signed=kind == 'ajuste')
    reference = string(p.get('reference', ''), 160)
    if kind == 'recuento':
        if article.quantity != number(p['expected'], signed=True):
            raise StockConflict('El saldo cambió desde el recuento. Realizá un nuevo recuento.')
        delta = amount - article.quantity
    elif kind == 'ajuste':
        delta = amount
    elif kind == 'entrada':
        delta = amount
    elif kind in ('salida', 'perdida', 'rotura', 'vencimiento'):
        delta = -amount
    else:
        raise ValueError('Movimiento inválido.')
    if kind != 'recuento' and not amount:
        raise ValueError('Indicá una cantidad distinta de cero.')
    if kind in ('ajuste', 'recuento', 'perdida', 'rotura', 'vencimiento') and not reference:
        raise ValueError('Indicá el motivo del movimiento.')
    move(event, article, kind, abs(amount), delta, reference)


def _supplier(event, p):
    key = UUID(p['id'])
    versioned(Supplier, key, p['version'])
    Supplier.objects.update_or_create(pk=key, defaults={
        'name': string(p['name'], 160, True), 'legal_name': string(p.get('legal_name', ''), 160),
        'cuit': string(p.get('cuit', ''), 20), 'phone': string(p.get('phone', ''), 35),
        'whatsapp': string(p.get('whatsapp', ''), 35), 'address': string(p.get('address', ''), 240),
        'active': flag(p['active']), 'version': p['version'] + 1})


def _price(event, p):
    SupplierPrice.objects.create(supplier=row(Supplier, UUID(p['supplier'])), article=row(Article, UUID(p['article'])),
                                 price=number(p['price'], maximum='999999999'), created_at=event.occurred_at, event=event.uid)


def attachment(p):
    if not p.get('attachment'):
        return '', None
    name = string(p.get('attachment_name', ''), 100, True)
    raw = base64.b64decode(p['attachment'], validate=True)
    if len(raw) > 512 * 1024 or not raw.startswith((b'%PDF-', b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n')):
        raise ValueError('Adjuntá un PDF, JPG o PNG de hasta 512 KB.')
    return name.replace('/', '_').replace('\\', '_'), raw


def _purchase(event, p):
    key = UUID(p['id'])
    if Purchase.objects.filter(pk=key).exists():
        raise StockConflict('La compra ya existe.')
    supplier = row(Supplier, UUID(p['supplier']))
    if not supplier.active or not isinstance(p['lines'], list) or len(p['lines']) > 200:
        raise ValueError('Proveedor o renglones inválidos.')
    lines = []
    seen = set()
    total = Decimal(0)
    if not p['lines']:
        total = number(p.get('total'), places=2)
        if total <= 0:
            raise ValueError('Ingresá el total de la compra.')
    for line in p['lines']:
        article = row(Article, UUID(line['article']))
        quantity = number(line['quantity'])
        price = number(line['price'], maximum='999999999')
        if not article.active or article.pk in seen or quantity <= 0:
            raise ValueError('Artículo duplicado, desactivado o cantidad inválida.')
        seen.add(article.pk)
        total += (quantity * price).quantize(Decimal('.01'))
        lines.append((article, quantity, price))
    name, content = attachment(p)
    purchase = Purchase.objects.create(id=key, supplier=supplier, reference=string(p['reference'], 100, True),
                                        created_at=event.occurred_at, total=number(total, places=2),
                                        attachment_name=name, attachment=content)
    for index, (article, quantity, price) in enumerate(lines):
        PurchaseLine.objects.create(purchase=purchase, article=article, quantity=quantity, unit_price=price)
        SupplierPrice.objects.create(supplier=supplier, article=article, price=price,
                                     created_at=event.occurred_at, event=uuid5(event.uid, str(index)))


def _receive(event, p):
    purchase = row(Purchase, UUID(p['purchase']))
    if not purchase.lines.exists():
        raise ValueError('Esta compra solo registra el importe del comprobante.')
    if purchase.received_at:
        raise StockConflict('La compra ya se recibió.')
    for index, line in enumerate(purchase.lines.select_related('article').order_by('article_id')):
        article = line.article
        move(event, article, 'compra', line.quantity, line.quantity, purchase.reference, index=index)
        article.cost = line.unit_price
        article.save(update_fields=['cost'])
    purchase.received_at = event.occurred_at
    purchase.version += 1
    purchase.save(update_fields=['received_at', 'version'])


def _payment(event, p):
    purchase = row(Purchase, UUID(p['purchase']))
    amount = number(p['amount'], places=2)
    if not 0 < amount <= purchase.balance:
        raise StockConflict('El monto excede el saldo pendiente o es cero.')
    SupplierPayment.objects.create(id=event.uid, purchase=purchase, amount=amount,
                                   reference=string(p.get('reference', ''), 100), created_at=event.occurred_at)
    purchase.paid += amount
    purchase.version += 1
    purchase.save(update_fields=['paid', 'version'])


def _sale(event, p):
    if not isinstance(p['lines'], list) or not 0 <= len(p['lines']) <= 200:
        raise ValueError('Venta de inventario inválida.')
    reference = string(p['reference'], 160, True)
    seen = set()
    for index, line in enumerate(p['lines']):
        article = row(Article, UUID(line['article']))
        amount = number(line['quantity'])
        if article.pk in seen or not amount:
            raise ValueError('Renglón de inventario inválido.')
        seen.add(article.pk)
        move(event, article, 'venta', amount, -amount, reference, index=index)


def _return(event, p):
    original = row(Movement, UUID(p['movement']))
    if original.kind != 'venta':
        raise ValueError('Elegí un movimiento de venta.')
    amount = number(p['quantity'])
    prior = Movement.objects.filter(reverses=original.pk).aggregate(total=Sum('quantity'))['total'] or Decimal(0)
    if not 0 < amount <= original.quantity - prior:
        raise StockConflict('La cantidad supera lo vendido pendiente de corrección.')
    returned = flag(p['returned'])
    move(event, original.article, 'devolucion' if returned else 'merma_venta', amount,
         amount if returned else Decimal(0), string(p['reference'], 160, True), reverses=original.pk)
    CancellationReview.objects.filter(sold_movement=original.pk).update(reviewed=F('reviewed') + amount)


def _cancel(event, p):
    if not isinstance(p['lines'], list) or len(p['lines']) > 200:
        raise ValueError('Anulación de inventario inválida.')
    for index, line in enumerate(p['lines']):
        article = row(Article, UUID(line['article']))
        amount = number(line['quantity'])
        source = UUID(line['movement']) if line.get('movement') else None
        if not amount:
            raise ValueError('Cantidad inválida.')
        if source:
            original = row(Movement, source)
            if original.article_id != article.pk or original.kind != 'venta' or amount != original.quantity:
                raise ValueError('La anulación no coincide con la venta.')
        reviewed = Movement.objects.filter(reverses=source).aggregate(total=Sum('quantity'))['total'] if source else None
        CancellationReview.objects.create(pk=uuid5(event.uid, str(index)), article=article,
            quantity=amount, reviewed=reviewed or 0, sold_movement=source, reference=string(p['reference'], 160, True), created_at=event.occurred_at)


def _review_cancel(event, p):
    review = row(CancellationReview, UUID(p['review']))
    amount = number(p['quantity'])
    if not 0 < amount <= review.remaining:
        raise StockConflict('Cantidad superior a la anulación pendiente.')
    returned = flag(p['returned'])
    reference = string(p['reference'], 160, True)
    if review.sold_movement:
        _return(event, {'movement': str(review.sold_movement), 'quantity': str(amount), 'returned': returned, 'reference': reference})
    else:
        move(event, review.article, 'anulado_devuelto' if returned else 'perdida', amount,
             Decimal(0) if returned else -amount, reference)
        review.reviewed += amount
        review.save(update_fields=['reviewed'])


HANDLERS = {'article': _article, 'link': _link, 'movement': _movement, 'supplier': _supplier,
            'price': _price, 'purchase': _purchase, 'receive': _receive, 'payment': _payment,
            'sale': _sale, 'return': _return, 'cancel': _cancel, 'review_cancel': _review_cancel}
SUPPLIER_OPERATIONS = {'supplier', 'price', 'purchase', 'receive', 'payment'}


def event_digest(kind, payload):
    return hashlib.sha256(canonical_json({'kind': kind, 'payload': payload})).hexdigest()


@transaction.atomic
def record(kind, payload, actor, *, uid=None, occurred_at=None):
    """Idempotencia y aplicación del evento dentro de la misma transacción."""
    if kind not in HANDLERS or not isinstance(payload, dict):
        raise ValueError('Operación de Stock inválida.')
    state = lock_state()
    uid = UUID(str(uid)) if uid else uuid4()
    digest = event_digest(kind, payload)
    previous = StockEvent.objects.filter(uid=uid).first()
    if previous:
        if previous.digest != digest:
            raise StockConflict('Identificador de otra operación.')
        return previous
    event = StockEvent.objects.create(uid=uid, kind=kind, payload=payload, digest=digest,
                                      actor=string(actor, 150, True), occurred_at=occurred_at or timezone.now(),
                                      sequence=None if local() else state.cursor + 1,
                                      status='pending' if local() else 'confirmed')
    HANDLERS[kind](event, payload)
    if not local():
        state.cursor += 1
        state.save(update_fields=['cursor'])
    return event


def product_key(product_id):
    if not local():
        return product_id
    from desktop6c.models import RemoteObjectMap
    return RemoteObjectMap.objects.filter(kind='producto', local_id=product_id).values_list('remote_id', flat=True).first()


def linked_quantities(items):
    quantities = {}
    for product_id, quantity in items:
        key = product_key(product_id) if product_id else None
        link = ProductLink.objects.filter(pk=key, active=True, article__active=True).first() if key else None
        if link:
            quantities[link.article_id] = quantities.get(link.article_id, Decimal(0)) + link.factor * quantity
    return [{'article': str(key), 'quantity': str(qty)} for key, qty in sorted(quantities.items())]


def sale_identity():
    from desktop6c.models import WebInstallation
    from desktop6e.models import Desktop6eDevice
    return ((Desktop6eDevice.objects.first() or Desktop6eDevice.objects.get_or_create(pk=1)[0]).uid
            if local() else WebInstallation.objects.get_or_create(pk=1)[0].instance_id)


@transaction.atomic
def register_sale(order):
    """Se invoca únicamente al confirmar cobros, después de guardar sus detalles."""
    from .authorization import allowed
    if not (allowed('stock.read') and allowed('stock.write')):
        return
    lock_state()
    uid = uuid5(sale_identity(), f'stock-sale:{order.pk}')
    if StockEvent.objects.filter(uid=uid).exists():
        return
    lines = linked_quantities(order.items.values_list('producto_id', 'cantidad'))
    record('sale', {'reference': f'Venta {order.pk} · {order.tipo_entrega}', 'lines': lines}, 'POS', uid=uid)


@transaction.atomic
def register_cancellation(reference, identity, items, *, order_id=None):
    from .authorization import allowed
    if not (allowed('stock.read') and allowed('stock.write')):
        return
    lock_state()
    uid = uuid5(identity, 'stock-cancel')
    if StockEvent.objects.filter(uid=uid).exists():
        return
    original = StockEvent.objects.filter(uid=uuid5(sale_identity(), f'stock-sale:{order_id}')).first() if order_id else None
    if original:
        lines = [{'article': str(m.article_id), 'quantity': str(m.quantity), 'movement': str(m.pk)}
                 for m in Movement.objects.filter(event=original.uid, kind='venta')]
    else:
        lines = linked_quantities(items)
    if lines:
        record('cancel', {'reference': reference, 'lines': lines}, 'POS', uid=uid)


def wire(event):
    return {'uid': str(event.uid), 'sequence': event.sequence, 'kind': event.kind, 'payload': event.payload,
            'digest': event.digest, 'actor': event.actor, 'occurred_at': event.occurred_at.isoformat()}


def validate_wire(data):
    if not isinstance(data, dict) or set(data) != {'uid', 'sequence', 'kind', 'payload', 'digest', 'actor', 'occurred_at'}:
        raise ValueError('Evento incompatible.')
    uid = UUID(data['uid'])
    date = parse_datetime(data['occurred_at'])
    if not date or timezone.is_naive(date) or date > timezone.now() + timezone.timedelta(minutes=5):
        raise ValueError('Fecha de evento inválida.')
    if data['kind'] not in HANDLERS or event_digest(data['kind'], data['payload']) != data['digest']:
        raise ValueError('Contenido de evento inválido.')
    return uid, date


@transaction.atomic
def merge(events, rejected=None):
    """Reconstruir proyecciones desde el historial aceptado y revalidar pendientes."""
    state = lock_state()
    rebuild = bool(rejected) or StockEvent.objects.filter(status='pending').exists()
    for data in events:
        uid, date = validate_wire(data)
        if type(data['sequence']) is not int or data['sequence'] != state.cursor + 1:
            raise StockConflict('Falta un evento del servidor.')
        previous = StockEvent.objects.filter(uid=uid).first()
        if previous and previous.digest != data['digest']:
            raise StockConflict('El UUID remoto tiene otro contenido.')
        event, _ = StockEvent.objects.update_or_create(uid=uid, defaults=dict(sequence=data['sequence'], kind=data['kind'],
            payload=data['payload'], digest=data['digest'], actor=data['actor'], occurred_at=date, status='confirmed', error=''))
        if not rebuild:
            HANDLERS[event.kind](event, event.payload)
        state.cursor = data['sequence']
    for uid, error in (rejected or {}).items():
        StockEvent.objects.filter(uid=uid, sequence__isnull=True).update(status='conflict', error=error[:250])
    if rebuild and (events or rejected):
        for model in (CancellationReview, Movement, SupplierPayment, PurchaseLine, Purchase, SupplierPrice, ProductLink, Article, Supplier):
            model.objects.all().delete()
        for event in StockEvent.objects.filter(status='confirmed').order_by('sequence').iterator():
            HANDLERS[event.kind](event, event.payload)
        for event in StockEvent.objects.filter(status='pending').order_by('pk'):
            try:
                with transaction.atomic():
                    HANDLERS[event.kind](event, event.payload)
            except (ValueError, KeyError, TypeError) as error:
                event.status = 'conflict'
                event.error = str(error)[:250]
                event.save(update_fields=['status', 'error'])
    state.last_sync_at = timezone.now()
    state.error = ''
    state.save(update_fields=['cursor', 'last_sync_at', 'error'])


def import_articles(raw, actor):
    """CSV UTF-8 delimitado por punto y coma, compatible con Excel."""
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter=';')
    if set(reader.fieldnames or []) != {'codigo', 'nombre', 'categoria', 'unidad', 'minimo', 'costo', 'cantidad'}:
        raise ValueError('Usá las columnas del CSV de exportación.')
    rows = list(reader)
    if not 1 <= len(rows) <= 1000:
        raise ValueError('Importá entre 1 y 1000 artículos.')
    with transaction.atomic():
        lock_state()
        for data in rows:
            key = str(uuid4())
            record('article', {'id': key, 'version': 0, 'code': data['codigo'], 'name': data['nombre'],
                   'category': data['categoria'], 'unit': data['unidad'], 'minimum': data['minimo'], 'cost': data['costo'], 'active': True}, actor)
            if number(data['cantidad']):
                record('movement', {'article': key, 'kind': 'entrada', 'quantity': data['cantidad'], 'reference': 'Importación CSV'}, actor)
    return len(rows)
