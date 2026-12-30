"""Panel operativo de Stock y QR de WhatsApp. Autorizaciones en cada endpoint."""
import base64
import csv
import io
import requests
import os
import re
from uuid import UUID
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError
from django.db.models import Exists, F, OuterRef, Sum
from django.db.models.functions import Coalesce
from django.http import Http404, HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from pedidos.models import Producto
from pedidos.checkout_online import actor_panel
from .authorization import allowed, desktop, manage_request, permissions, refresh_web
from .models import Article, CancellationReview, Movement, ProductLink, Purchase, StockEvent, StockState, Supplier, SupplierPrice, WhatsAppTable, WhatsAppEvent, WhatsAppReply
from .stock import import_articles, record, product_key, SUPPLIER_OPERATIONS
from .whatsapp import create_table, PendingPOS

TABS = (('inventory', 'Inventario'), ('movements', 'Movimientos'), ('suppliers', 'Proveedores'),
        ('purchases', 'Compras'), ('payments', 'Pagos pendientes'), ('alerts', 'Alertas'))


# PLAN_EN_VIVO
@never_cache
@require_GET
def plan_revision(request):
    if desktop() or not request.session.get('dashboard_auth'):
        return HttpResponseForbidden()
    return JsonResponse({'revision': permissions(request).get('sterak_plan_revision', '')})


# MI_PLAN
@never_cache
@require_http_methods(["GET", "POST"])
def my_plan(request):
    from marca.views import autorizado

    if desktop():
        raise Http404
    if not autorizado(request):
        if request.method == 'POST':
            return HttpResponseForbidden('La compra requiere acceso de propietario.')
        return redirect('gestion:acceso')
    context = {}
    try:
        if request.method == 'POST':
            if request.POST.get('cancel'):
                choice = {'cancel': request.POST['cancel']}
            else:
                choice = {'kind': request.POST.get('kind'), 'id': int(request.POST.get('id', ''))}
                if request.POST.get('subscribe'):
                    choice.update(monthly=request.POST.get('monthly'), until=request.POST.get('until', ''),
                                  email=request.POST.get('email'))
                else:
                    choice['amount'] = request.POST.get('amount')
            status, result = manage_request('POST', 'billing/', body=choice)
            if status == 200:
                if result.get('cancelled'):
                    messages.success(request, 'Suscripción cancelada. Conservás el período ya pagado.')
                    return redirect('sterak_modules:my_plan')
                from urllib.parse import urlsplit
                url = urlsplit(result['checkout'])
                if url.scheme == 'https' and url.netloc in ('www.mercadopago.com.ar', 'www.mercadopago.com'):
                    return redirect(result['checkout'])
                raise ValueError
            context['error'] = result.get('error', 'No se pudo iniciar el pago.')
        status, result = manage_request('GET', 'billing/')
        if status != 200 or not isinstance(result, dict):
            raise ValueError
        from django.utils.dateparse import parse_datetime
        if result.get('ends'):
            result['ends'] = parse_datetime(result['ends'])
        for subscription in result.get('subscriptions', []):
            if subscription.get('next'):
                subscription['next'] = parse_datetime(subscription['next'])
        for offer in result['offers'] + result.get('renewals', []):
            if offer.get('until'):
                offer['until_raw'] = offer['until']
                offer['until'] = parse_datetime(offer['until'])
        context['catalog'] = result
        last = result.get('last') or {}
        if ((last.get('state') == 'paid' and last.get('id') == request.GET.get('compra'))
                or any(row['state'] == 'authorized' for row in result.get('subscriptions', []))):
            refresh_web(force=True)
    except (requests.RequestException, ValueError, TypeError, KeyError):
        context['error'] = 'No pudimos consultar tu plan. Volvé a intentar en unos minutos.'
    return render(request, 'sterak_modules/my_plan.html', context)


# CHAT_DE_SOPORTE
@never_cache
@require_http_methods(["GET", "POST"])
def support_chat(request):
    from marca.views import autorizado

    if desktop() or not (request.session.get('dashboard_auth') or autorizado(request)):
        return JsonResponse({'error': 'Volvé a iniciar sesión para abrir el chat.'}, status=403)
    body = None
    key = None
    if request.method == 'POST':
        text = request.POST.get('text', '').strip()
        try:
            key = str(UUID(request.headers.get('Idempotency-Key', '')))
        except ValueError:
            return JsonResponse({'error': 'Volvé a intentar el envío.'}, status=400)
        if not text or len(text) > 2000 or '\x00' in text:
            return JsonResponse({'error': 'Escribí un mensaje de hasta 2000 caracteres.'}, status=400)
        body = {'text': text}
    try:
        status, data = manage_request(request.method, 'support/', body=body, key=key)
    except (requests.RequestException, ValueError):
        status, data = 503, {}
    if status == 200 and isinstance(data, dict) and isinstance(data.get('messages'), list):
        return JsonResponse({'messages': data['messages']})
    if status == 429:
        return JsonResponse({'error': 'Esperá un minuto antes de volver a enviar.'}, status=429)
    return JsonResponse({'error': 'Soporte no está disponible en este momento. Volvé a intentar.'}, status=503)


def access(request, permission):
    return bool(request.session.get('dashboard_auth') and allowed(permission))


def denied():
    return HttpResponseForbidden('El módulo o permiso requerido no está habilitado.')


def page_url(tab):
    return reverse('sterak_modules:stock') + '?' + urlencode({'tab': tab})


def safe_id(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise Http404('Identificador inválido.') from None


@never_cache
@require_GET
def stock(request):
    access_map = permissions(request)
    inventory = access_map.get('sterak_stock_enabled')
    suppliers = access_map.get('sterak_suppliers_enabled')
    if not inventory and not suppliers:
        return denied()
    tab = request.GET.get('tab', 'inventory' if inventory else 'suppliers')
    if tab not in dict(TABS):
        tab = 'inventory'
    supplier_tabs = ('suppliers', 'purchases', 'payments')
    if not (suppliers if tab in supplier_tabs else inventory):
        return denied()
    articles = list(Article.objects.annotate(automatic=Exists(
        ProductLink.objects.filter(article_id=OuterRef('pk'), active=True))).order_by('name')) if inventory else []
    active = [article for article in articles if article.active]
    context = {'tab': tab, 'tabs': [(k, label) for k, label in TABS if (suppliers if k in supplier_tabs else inventory)],
        'articles': articles, 'active_articles': active, 'low': [article for article in active if article.low],
        'value': sum(article.value for article in active), 'writable': allowed('stock.write') or (tab in supplier_tabs and allowed('suppliers.use')),
        'inventory': inventory, 'desktop': desktop(),
        'state': StockState.objects.filter(pk=1).first(), 'pending': StockEvent.objects.filter(status='pending').count(),
        'conflicts': StockEvent.objects.filter(status='conflict').order_by('-pk')[:100], 'units': Article._meta.get_field('unit').choices}
    if inventory:
        context['reviews'] = CancellationReview.objects.filter(quantity__gt=F('reviewed')).select_related('article').order_by('-created_at')[:100]
    if tab == 'inventory':
        query = request.GET.get('q', '').strip()[:100]
        category = request.GET.get('category', '').strip()[:100]
        context.update(categories=sorted({article.category for article in articles if article.category}), query=query, category=category,
                       visible_articles=[article for article in articles if (not category or article.category == category) and
                          (not query or query.casefold() in f'{article.code} {article.name}'.casefold())])
        links = {link.product_id: link for link in ProductLink.objects.select_related('article')}
        context['products'] = [(product, links.get(product_key(product.pk))) for product in Producto.objects.order_by('nombre')]
        if request.GET.get('edit'):
            context['edit'] = get_object_or_404(Article, pk=safe_id(request.GET['edit']))
    if tab == 'movements':
        rows = Movement.objects.select_related('article').all()
        if request.GET.get('article'):
            try:
                rows = rows.filter(article_id=UUID(request.GET['article']))
            except ValueError:
                return denied()
        from django.core.paginator import Paginator
        context['movement_page'] = Paginator(rows, 60).get_page(request.GET.get('page'))
        context['movement_article'] = request.GET.get('article', '')
    if suppliers and tab in ('suppliers', 'purchases', 'payments'):
        from django.core.paginator import Paginator
        from django.db.models import DecimalField, Value
        decimal = DecimalField(max_digits=18, decimal_places=2)
        context['suppliers'] = Supplier.objects.annotate(total_pending=Coalesce(Sum('purchase__total') - Sum('purchase__paid'), Value(0), output_field=decimal)).order_by('name')
        purchases = Purchase.objects.select_related('supplier').prefetch_related('lines__article', 'payments').defer('attachment').order_by('-created_at')
        if tab == 'payments':
            purchases = purchases.filter(total__gt=F('paid'))
        context['purchase_page'] = Paginator(purchases, 40).get_page(request.GET.get('page'))
        context['purchases'] = context['purchase_page']
        if inventory:
            context['price_page'] = Paginator(SupplierPrice.objects.select_related('supplier', 'article'), 60).get_page(request.GET.get('page'))
            context['prices'] = context['price_page']
        if tab == 'suppliers' and request.GET.get('edit'):
            context['edit_supplier'] = get_object_or_404(Supplier, pk=safe_id(request.GET['edit']))
    return render(request, 'sterak_modules/stock.html', context)


def payload_for(request, action):
    p = request.POST
    if action == 'article':
        return {'id': p.get('id') or str(UUID(p['request_id'])), 'version': int(p.get('version', '0')),
                'code': p['code'], 'name': p['name'], 'category': p.get('category', ''), 'unit': p['unit'],
                'minimum': p['minimum'], 'cost': p['cost'], 'active': p.get('active') == 'on'}
    if action == 'link':
        local_id = int(p['product'])
        if not Producto.objects.filter(pk=local_id).exists():
            raise ValueError('Producto no encontrado.')
        key = product_key(local_id)
        if not key:
            raise ValueError('Sincronizá el catálogo antes de vincular este producto.')
        return {'product_id': key, 'article': p['article'], 'factor': p['factor'], 'active': p.get('active') == 'on',
                'version': int(p.get('version', '0'))}
    if action == 'movement':
        return {'article': p['article'], 'kind': p['kind'], 'quantity': p['quantity'], 'reference': p.get('reference',''),
                'expected': p.get('expected','')}
    if action == 'supplier':
        return {'id': p.get('id') or str(UUID(p['request_id'])), 'version': int(p.get('version','0')),
                **{key: p.get(key, '') for key in ('name','legal_name','cuit','phone','whatsapp','address')}, 'active': p.get('active') == 'on'}
    if action == 'price':
        return {key: p[key] for key in ('supplier', 'article', 'price')}
    if action == 'purchase':
        lines = [{'article': article, 'quantity': quantity, 'price': price} for article, quantity, price in
                 zip(p.getlist('article'), p.getlist('quantity'), p.getlist('price'), strict=True) if article]
        payload = {'id': str(UUID(p['request_id'])), 'supplier': p['supplier'], 'reference': p['reference'], 'lines': lines}
        if not lines:
            payload['total'] = p['total']
        file = request.FILES.get('attachment')
        if file:
            if file.size > 512*1024:
                raise ValueError('El comprobante supera 512 KB.')
            payload.update(attachment_name=file.name, attachment=base64.b64encode(file.read()).decode('ascii'))
        return payload
    if action == 'receive':
        return {'purchase': p['purchase']}
    if action == 'payment':
        return {'purchase': p['purchase'], 'amount': p['amount'], 'reference': p.get('reference','')}
    if action == 'return':
        return {'movement': p['movement'], 'quantity': p['quantity'], 'returned': p.get('returned') == 'yes', 'reference': p['reference']}
    if action == 'review_cancel':
        return {'review': p['review'], 'quantity': p['quantity'], 'returned': p.get('returned') == 'yes', 'reference': p['reference']}
    raise ValueError('Acción inválida.')


@never_cache
@require_POST
def stock_action(request):
    action = request.POST.get('action')
    if not request.session.get('dashboard_auth'):
        return denied()
    if action in SUPPLIER_OPERATIONS:
        if not (allowed('suppliers.use') or (allowed('stock.write') and allowed('stock.suppliers'))):
            return denied()
        if (action in ('receive', 'price') or (action == 'purchase' and request.POST.getlist('article'))) and not allowed('stock.write'):
            return denied()
    elif not (allowed('stock.read') and allowed('stock.write')):
        return denied()
    tab = request.POST.get('tab', 'inventory')
    if tab not in dict(TABS):
        tab = 'inventory'
    try:
        uid = UUID(request.POST['request_id'])
        if action == 'import':
            file = request.FILES['csv']
            if file.size > 512*1024:
                raise ValueError('Archivo demasiado grande.')
            count = import_articles(file.read(), actor_panel(request))
            messages.success(request, f'{count} artículos importados.')
        elif action == 'resolve':
            StockEvent.objects.filter(uid=UUID(request.POST['event']), status='conflict').update(status='reviewed')
            messages.success(request, 'Conflicto marcado como revisado. El historial se conserva.')
        else:
            record(action, payload_for(request, action), actor_panel(request), uid=uid)
            messages.success(request, 'Operación registrada.')
    except IntegrityError:
        messages.error(request, 'La operación entra en conflicto con los datos actuales. Volvé a revisar.')
    except (ValueError, KeyError, TypeError, ArithmeticError) as error:
        messages.error(request, str(error)[:250])
    return redirect(page_url(tab))


@never_cache
@require_GET
def export_csv(request):
    if not access(request, 'stock.read'):
        return denied()
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="inventario.csv"'
    response.write('\ufeff')
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['codigo','nombre','categoria','unidad','minimo','costo','cantidad'])
    def cell(value):
        return "'" + value if value.startswith(('=', '+', '-', '@', '\t', '\r')) else value
    for article in Article.objects.order_by('code'):
        writer.writerow([cell(article.code), cell(article.name), cell(article.category), article.unit,
                         article.minimum, article.cost, article.quantity])
    return response


@never_cache
@require_GET
def purchase_attachment(request, purchase_id):
    if not (access(request, 'suppliers.use') or (access(request, 'stock.read') and allowed('stock.suppliers'))):
        return denied()
    purchase = get_object_or_404(Purchase, pk=purchase_id, attachment__isnull=False)
    from django.utils.http import content_disposition_header
    response = HttpResponse(bytes(purchase.attachment), content_type='application/octet-stream')
    response['Content-Disposition'] = content_disposition_header(True, purchase.attachment_name)
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@never_cache
@require_http_methods(['GET','POST'])
def whatsapp_panel(request):
    if not access(request, 'whatsapp.send') or desktop():
        return denied()
    data = {'tables': WhatsAppTable.objects.order_by('-expires_at')[:30],
            'pending': WhatsAppEvent.objects.filter(state='pending').count(), 'replies': WhatsAppReply.objects.order_by('-pk')[:40]}
    if request.method == 'POST':
        try:
            number = os.environ.get('STERAK_WHATSAPP_NUMBER', '').strip()
            if not re.fullmatch(r'[1-9][0-9]{6,14}', number):
                raise ValueError('Configurá el número oficial de WhatsApp del negocio.')
            table, token = create_table(request.POST['mesa'].strip())
            url = f'https://wa.me/{number}?' + urlencode({'text': 'MESA ' + token})
            import qrcode
            buffer = io.BytesIO()
            qrcode.make(url).save(buffer, format='PNG')
            data.update(link=url, qr=base64.b64encode(buffer.getvalue()).decode('ascii'), table=table)
        except (ValueError, KeyError, PendingPOS) as error:
            messages.error(request, str(error))
    return render(request, 'sterak_modules/whatsapp.html', data)
