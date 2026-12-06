"""Generación local de cuentas no fiscales y enlace de WhatsApp."""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import phonenumbers
from django.utils import timezone

CERO = Decimal('0.00')
LIMITE_RENGLONES = 250
TIPOS = dict(consumo='Consumo', pago='Pago', favor='Dinero a favor', ajuste='Ajuste')


class ErrorComprobante(ValueError):
    pass


def numero_whatsapp(numero, region='AR'):
    texto = str(numero or '').strip()
    if not re.fullmatch(r'[+0-9() .-]{6,32}', texto):
        raise ErrorComprobante('Ingresá un número válido, con código de área o con prefijo internacional.')
    if texto.startswith('00'):
        texto = '+' + texto[2:]
    plano = re.sub(r'\D', '', texto)
    if region == 'AR' and not texto.startswith('+') and re.fullmatch(r'(?:549\d{10}|54\d{10})', plano):
        texto = '+' + plano
    try:
        parsed = phonenumbers.parse(texto, region)
    except phonenumbers.NumberParseException as exc:
        raise ErrorComprobante('No pudimos reconocer el número de WhatsApp.') from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ErrorComprobante('El número de WhatsApp está incompleto o es inválido.')
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)[1:]


def enlace_whatsapp(numero, mensaje):
    if not re.fullmatch(r'[1-9]\d{6,14}', numero):
        raise ErrorComprobante('El número internacional es inválido.')
    url = f'https://wa.me/{numero}?' + urlencode({'text': mensaje})
    if len(url) > 7400:
        raise ErrorComprobante('El detalle es muy largo para WhatsApp. Usá PDF o copiá el resumen.')
    return url


def importe(valor):
    try:
        number = Decimal(str(valor))
        if not number.is_finite() or abs(number) > Decimal('999999999999.99'):
            raise ValueError
        return number.quantize(Decimal('.01'))
    except (ValueError, InvalidOperation, TypeError) as exc:
        raise ErrorComprobante('El comprobante contiene un importe inválido.') from exc


def moneda(valor):
    value = importe(valor)
    formateado = f'{abs(value):,.2f}'.translate(str.maketrans('.,', ',.'))
    if formateado.endswith(',00'):
        formateado = formateado[:-3]
    return ('−' if value < 0 else '') + '$ ' + formateado


def fecha_local(value=None):
    value = value or timezone.now()
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError as exc:
            raise ErrorComprobante('La fecha del comprobante es inválida.') from exc
    return timezone.localtime(value).strftime('%d/%m/%Y %H:%M') if timezone.is_aware(value) else value.strftime('%d/%m/%Y %H:%M')


def texto_corto(texto, maximo):
    return ' '.join(str(texto or '').split())[:maximo]


@dataclass(frozen=True)
class Comprobante:
    negocio: str
    titulo: str
    referencia: str
    detalles: tuple[str, ...]
    total: str
    agradecimiento: str
    aviso: str = ''
    saludo: str = ''

    @property
    def encabezado(self):
        return f'{self.titulo} · {self.referencia}'

    def texto(self):
        return '\n'.join(filter(None, (
            self.negocio, self.encabezado, 'Comprobante comercial no fiscal', self.saludo,
            self.aviso, '', *self.detalles, self.total, self.agradecimiento,
        )))


def cuenta_mesa(numero, etiqueta, cuenta, negocio, agradecimiento, *, descuento=CERO, aviso='', saludo='', emitido=None, beneficio=None):
    from desktop6e.web_shared_salon_6f12d import _validar_cuentas

    try:
        _validar_cuentas({numero: cuenta})
    except ValueError as exc:
        raise ErrorComprobante(str(exc)) from exc
    if not cuenta.get('items'):
        raise ErrorComprobante('La mesa está libre o todavía no tiene consumos disponibles.')
    detalles = [f'Emitido {fecha_local(emitido)}']
    if cuenta.get('mozo_nombre'):
        detalles.append('Mozo · ' + texto_corto(cuenta['mozo_nombre'], 100))
    total = CERO
    for line in cuenta['items']:
        unidades = int(Decimal(str(line['cantidad'])))
        precio = importe(line['precio'])
        parcial = unidades * precio
        total += parcial
        detalles.append(f"{unidades} × {texto_corto(line.get('nombre'), 200)} · {moneda(precio)} c/u · {moneda(parcial)}")
    if beneficio:
        detalles.append(f'Descuento vigente al pagar en efectivo · {beneficio}%')
    if descuento:
        detalles.append(f'Descuento registrado · {moneda(descuento)}')
    for pago in cuenta.get('pagos_digitales', [])[:25]:
        if not isinstance(pago, dict):
            continue
        detalles.append(f"Pago parcial ya descontado · {moneda(pago.get('monto'))} · {texto_corto(pago.get('medio'), 45)}")
    return Comprobante(negocio, 'Cuenta de mesa', texto_corto(etiqueta, 60) or f'Mesa {numero}', tuple(detalles),
                       f'Total pendiente · {moneda(total - descuento)}', agradecimiento, aviso, saludo)


def saldo_texto(saldo, prefijo='Saldo'):
    return f'{prefijo} · {moneda(abs(saldo))} ' + ('pendiente' if saldo < 0 else 'a favor' if saldo > 0 else '')


def estado_cuenta(nombre, movimientos, negocio, agradecimiento, *, modo='detalle', desde='', hasta='',
                  aviso='', saldo=None, anterior=None, saludo='', pago=None, emitido=None):
    filas = [f'Emitido {fecha_local(emitido)}']
    if pago:
        filas.extend((f"Registrado {fecha_local(pago['fecha'])}", texto_corto(pago['descripcion'], 180)))
        total = 'Pago registrado · ' + moneda(abs(importe(pago['monto'])))
        return Comprobante(negocio, 'Comprobante de pago', nombre, tuple(filas), total, agradecimiento, aviso, saludo)
    if modo == 'periodo':
        filas.append(f'Movimientos del {desde} al {hasta}')
        filas.append(saldo_texto(anterior, 'Saldo anterior'))
    if modo != 'saldo':
        for mov in movimientos:
            titulo = TIPOS.get(mov['tipo'], 'Movimiento')
            filas.append(f"{fecha_local(mov['fecha'])} · {titulo} · {texto_corto(mov['descripcion'], 180)} · {moneda(mov['monto'])}")
        if not movimientos:
            filas.append('Sin movimientos en el período.')
    return Comprobante(negocio, 'Estado de cuenta', nombre, tuple(filas),
                      saldo_texto(saldo, 'Saldo al cierre del período' if modo == 'periodo' else 'Saldo registrado'),
                      agradecimiento, aviso, saludo)


def periodo(desde, hasta):
    try:
        inicio, final = date.fromisoformat(desde), date.fromisoformat(hasta)
    except (ValueError, TypeError) as exc:
        raise ErrorComprobante('Completá las dos fechas del período.') from exc
    if inicio > final or (final - inicio).days > 366:
        raise ErrorComprobante('Elegí un período válido de hasta un año.')
    return inicio, final


def crear_pdf(recibo, logo):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer

    output = BytesIO()
    documento = SimpleDocTemplate(output, title=recibo.titulo, author=recibo.negocio, leftMargin=39, rightMargin=39)
    titulo = ParagraphStyle('titulo', fontName='Helvetica-Bold', fontSize=19, leading=24,
                            textColor=HexColor('#193d30'), alignment=TA_CENTER, spaceAfter=8, splitLongWords=True)
    central = ParagraphStyle('central', fontSize=10, leading=14, alignment=TA_CENTER, spaceAfter=12)
    normal = ParagraphStyle('linea', fontSize=10, leading=14, spaceAfter=5, splitLongWords=True)
    final = ParagraphStyle('total', fontName='Helvetica-Bold', fontSize=12, leading=17, spaceBefore=9, spaceAfter=7)
    flow = []
    if logo:
        from PIL import Image as Raster
        with Raster.open(BytesIO(logo)) as im:
            w, h = im.size
        scale = min(58 / w, 58 / h)
        flow.append(Image(BytesIO(logo), w * scale, h * scale))
        flow.append(Spacer(1, 8))
    flow.extend((Paragraph(escape(recibo.negocio), titulo), Paragraph(escape(recibo.encabezado), central),
                 Paragraph('Comprobante comercial no fiscal', central)))
    for line in (recibo.saludo, recibo.aviso, *recibo.detalles):
        if line:
            flow.append(Paragraph(escape(line.replace('−', '-')), normal))
    flow.extend((Paragraph(escape(recibo.total), final), Paragraph(escape(recibo.agradecimiento), normal)))
    documento.build(flow)
    return output.getvalue()


def crear_png(recibo, logo):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=24)
    large = ImageFont.load_default(size=32)

    def lineas(texto, fuente):
        buffer = ''
        for word in texto.split():
            words = [word[i:i + 38] for i in range(0, len(word), 38)]
            for parte in words:
                nueva = (buffer + ' ' + parte).strip()
                if fuente.getlength(nueva) > 620 and buffer:
                    yield buffer
                    buffer = parte
                else:
                    buffer = nueva
        if buffer:
            yield buffer

    content = list(lineas(recibo.negocio, large))
    subtitle = [recibo.encabezado, 'Comprobante comercial no fiscal', recibo.saludo, recibo.aviso]
    normal = [line for text in (*subtitle, *recibo.detalles, recibo.total, recibo.agradecimiento)
              for line in lineas(text.replace('−', '-'), font)]
    height = 124 + len(content) * 40 + len(normal) * 34 + (94 if logo else 0)
    if height > 31000:
        raise ErrorComprobante('La cuenta es demasiado larga para PNG. Elegí PDF o un período más corto.')
    image = Image.new('RGB', (696, height), '#fffdf8')
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 696, 11), fill='#28684f')
    y = 39
    if logo:
        with Image.open(BytesIO(logo)) as src:
            mark = src.convert('RGBA')
            mark.thumbnail((82, 82))
            image.paste(mark, ((696 - mark.width) // 2, y), mark)
        y += 94
    for line in content:
        draw.text((38, y), line, font=large, fill='#163f2e')
        y += 40
    draw.line((38, y + 8, 658, y + 8), fill='#d3d9cb', width=2)
    y += 24
    for line in normal:
        draw.text((38, y), line, font=font, fill='#212a24')
        y += 34
    out = BytesIO()
    image.save(out, 'PNG', optimize=True)
    return out.getvalue()
