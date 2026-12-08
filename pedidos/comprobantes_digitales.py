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


def enlace_whatsapp(numero, mensaje=''):
    if not re.fullmatch(r'[1-9]\d{6,14}', numero):
        raise ErrorComprobante('El número internacional es inválido.')
    url = f'https://wa.me/{numero}'
    if mensaje:
        url += '?' + urlencode({'text': mensaje})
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
    datos: tuple[str, ...]
    total: str
    agradecimiento: str
    aviso: str = ''
    saludo: str = ''
    columnas: tuple[str, ...] = ()
    filas: tuple[tuple[str, ...], ...] = ()
    notas: tuple[str, ...] = ()

    @property
    def encabezado(self):
        return f'{self.titulo} · {self.referencia}'

    @property
    def detalles(self):
        if len(self.columnas) == 3:
            filas = (f'{producto} · {precio} c/u · {subtotal}' for producto, precio, subtotal in self.filas)
        else:
            filas = (' · '.join(fila) for fila in self.filas)
        return (*self.datos, *filas, *self.notas)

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
    datos = [f'Emitido {fecha_local(emitido)}']
    if cuenta.get('mozo_nombre'):
        datos.append('Mozo · ' + texto_corto(cuenta['mozo_nombre'], 100))
    filas = []
    total = CERO
    for line in cuenta['items']:
        unidades = int(Decimal(str(line['cantidad'])))
        precio = importe(line['precio'])
        parcial = unidades * precio
        total += parcial
        filas.append((f"{unidades} × {texto_corto(line.get('nombre'), 200)}", moneda(precio), moneda(parcial)))
    notas = []
    if beneficio:
        notas.append(f'Descuento vigente al pagar en efectivo · {beneficio}%')
    if descuento:
        notas.append(f'Descuento registrado · {moneda(descuento)}')
    for pago in cuenta.get('pagos_digitales', [])[:25]:
        if not isinstance(pago, dict):
            continue
        notas.append(f"Pago parcial ya descontado · {moneda(pago.get('monto'))} · {texto_corto(pago.get('medio'), 45)}")
    referencia = texto_corto(etiqueta, 60)
    if referencia == numero or not referencia:
        referencia = f'Mesa {numero}'
    return Comprobante(negocio, 'Cuenta de mesa', referencia, tuple(datos),
                       f'Total pendiente · {moneda(total - descuento)}', agradecimiento, aviso, saludo,
                       columnas=('Cant. / Producto', 'P. unit.', 'Importe'), filas=tuple(filas), notas=tuple(notas))


def saldo_texto(saldo, prefijo='Saldo'):
    return f'{prefijo} · {moneda(abs(saldo))} ' + ('pendiente' if saldo < 0 else 'a favor' if saldo > 0 else '')


def estado_cuenta(nombre, movimientos, negocio, agradecimiento, *, modo='detalle', desde='', hasta='',
                  aviso='', saldo=None, anterior=None, saludo='', pago=None, emitido=None):
    datos = [f'Emitido {fecha_local(emitido)}']
    if pago:
        datos.extend((f"Registrado {fecha_local(pago['fecha'])}", texto_corto(pago['descripcion'], 180)))
        total = 'Pago registrado · ' + moneda(abs(importe(pago['monto'])))
        return Comprobante(negocio, 'Comprobante de pago', nombre, tuple(datos), total, agradecimiento, aviso, saludo)
    if modo == 'periodo':
        datos.append(f'Movimientos del {desde} al {hasta}')
        datos.append(saldo_texto(anterior, 'Saldo anterior'))
    filas = []
    if modo != 'saldo':
        for mov in movimientos:
            titulo = TIPOS.get(mov['tipo'], 'Movimiento')
            detalle = ' · '.join(filter(None, (fecha_local(mov['fecha']), titulo, texto_corto(mov['descripcion'], 180))))
            filas.append((detalle, moneda(mov['monto'])))
        if not movimientos:
            datos.append('Sin movimientos en el período.')
    return Comprobante(negocio, 'Estado de cuenta', nombre, tuple(datos),
                      saldo_texto(saldo, 'Saldo al cierre del período' if modo == 'periodo' else 'Saldo registrado'),
                      agradecimiento, aviso, saludo, columnas=('Movimiento', 'Importe'), filas=tuple(filas))


def periodo(desde, hasta):
    try:
        inicio, final = date.fromisoformat(desde), date.fromisoformat(hasta)
    except (ValueError, TypeError) as exc:
        raise ErrorComprobante('Completá las dos fechas del período.') from exc
    if inicio > final or (final - inicio).days > 366:
        raise ErrorComprobante('Elegí un período válido de hasta un año.')
    return inicio, final


def crear_pdf(recibo, logo):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_RIGHT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table

    output = BytesIO()
    ancho, margen = 80 * mm, 4 * mm
    # SimpleDocTemplate agrega seis puntos de relleno en cada borde del marco.
    util = ancho - 2 * margen - 12
    normal = ParagraphStyle('linea', fontName='Helvetica', fontSize=8, leading=10, spaceAfter=3)
    central = ParagraphStyle('central', parent=normal, alignment=TA_CENTER)
    titulo = ParagraphStyle('titulo', parent=central, fontName='Helvetica-Bold', fontSize=12, leading=14)
    subtitulo = ParagraphStyle('subtitulo', parent=central, fontName='Helvetica-Bold', fontSize=9, leading=11)
    fila = ParagraphStyle('fila', parent=normal, spaceAfter=0)
    monto = ParagraphStyle('importe', parent=fila, alignment=TA_RIGHT)
    final = ParagraphStyle('total', parent=normal, fontName='Helvetica-Bold', fontSize=11, leading=14, spaceAfter=5)

    def texto(linea, estilo=normal):
        return Paragraph(escape(linea.replace('−', '-')), estilo)

    def separador():
        return HRFlowable(width='100%', thickness=0.55, color=colors.grey, dash=(2, 2), spaceBefore=4, spaceAfter=5)

    flow = []
    if logo:
        from PIL import Image as Raster
        with Raster.open(BytesIO(logo)) as im:
            w, h = im.size
        scale = min(37 / w, 37 / h)
        flow.append(Image(BytesIO(logo), w * scale, h * scale))
        flow.append(Spacer(1, 4))
    flow.extend((texto(recibo.negocio, titulo), texto(recibo.titulo.upper(), subtitulo),
                 texto(recibo.referencia, central), separador()))
    flow.extend(texto(linea) for linea in (recibo.saludo, recibo.aviso, *recibo.datos) if linea)
    if recibo.filas:
        proporciones = (0.46, 0.25, 0.29) if len(recibo.columnas) == 3 else (0.69, 0.31)
        estilos = (fila, *([monto] * (len(recibo.columnas) - 1)))
        cabecera = [Paragraph(f'<b>{escape(columna)}</b>', estilo) for columna, estilo in zip(recibo.columnas, estilos)]
        celdas = [[texto(valor, estilo) for valor, estilo in zip(linea, estilos)] for linea in recibo.filas]
        flow.append(Table([cabecera, *celdas], colWidths=[util * p for p in proporciones], repeatRows=1,
                          style=[('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                 ('LINEABOVE', (0, 0), (-1, 0), 0.55, colors.grey),
                                 ('LINEBELOW', (0, 0), (-1, 0), 0.55, colors.grey),
                                 ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                 ('RIGHTPADDING', (0, 0), (-1, -1), 3)]))
    flow.extend(texto(linea) for linea in recibo.notas)
    pie = [separador(), texto(recibo.total, final)]
    if recibo.agradecimiento:
        pie.append(texto(recibo.agradecimiento, central))
    pie.append(texto('TICKET NO FISCAL · NO VÁLIDO COMO FACTURA', central))

    altura = 2 * margen + 12
    for bloque in (*flow, *pie):
        altura += bloque.wrap(util, 240 * mm)[1] + bloque.getSpaceBefore() + bloque.getSpaceAfter()
    documento = SimpleDocTemplate(output, title=recibo.titulo, author=recibo.negocio,
                                   pagesize=(ancho, min(240 * mm, max(65 * mm, altura + 3))),
                                   leftMargin=margen, rightMargin=margen, topMargin=margen, bottomMargin=margen)
    flow.append(KeepTogether(pie))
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
