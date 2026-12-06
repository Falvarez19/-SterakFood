"""Genera los dos PDF de entrega con las fuentes Markdown y capturas de ensayo."""
import argparse
import re
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
VERDE = colors.HexColor('#17583B')
GRIS = colors.HexColor('#425462')
TINTA = colors.HexColor('#162633')
ESTILOS = getSampleStyleSheet()
ESTILOS.add(ParagraphStyle('Portada', parent=ESTILOS['Title'], textColor=TINTA,
                           fontSize=27, leading=34, alignment=TA_CENTER))
ESTILOS.add(ParagraphStyle('Bajada', parent=ESTILOS['Normal'], textColor=GRIS,
                           fontSize=11, leading=16, alignment=TA_CENTER, spaceAfter=10))
ESTILOS.add(ParagraphStyle('Seccion', parent=ESTILOS['Heading2'], textColor=VERDE,
                           fontSize=16, leading=20, spaceBefore=14))
ESTILOS.add(ParagraphStyle('Subseccion', parent=ESTILOS['Heading3'], textColor=TINTA))
ESTILOS.add(ParagraphStyle('Cuerpo', parent=ESTILOS['Normal'], textColor=TINTA,
                           fontSize=10.5, leading=15, spaceAfter=8))
ESTILOS.add(ParagraphStyle('Codigo', parent=ESTILOS['Code'], fontSize=8, leading=11,
                           backColor=colors.HexColor('#edf3f6'), borderPadding=7, spaceAfter=12))


class Manual(SimpleDocTemplate):
    def afterFlowable(self, elemento):
        if isinstance(elemento, Paragraph) and elemento.style.name == 'Seccion':
            self.notify('TOCEntry', (0, elemento.getPlainText(), self.page))


def formato(texto):
    seguro = escape(texto)
    seguro = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', seguro)
    seguro = re.sub(r'`(.+?)`', r'<font name="Courier">\1</font>', seguro)
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1', seguro)


def foto(ruta, ancho, alto):
    original_ancho, original_alto = ImageReader(str(ruta)).getSize()
    proporcion = min(ancho / original_ancho, alto / original_alto, 1)
    return Image(str(ruta), width=original_ancho * proporcion, height=original_alto * proporcion)


def contenido(ruta):
    lineas = ruta.read_text(encoding='utf-8').splitlines()
    bloque = []
    codigo = False
    for linea in lineas:
        if linea.startswith('```'):
            if codigo:
                yield Preformatted('\n'.join(bloque), ESTILOS['Codigo'], maxLineLength=93)
                bloque.clear()
            codigo = not codigo
        elif codigo:
            bloque.append(linea)
        elif linea.startswith('# '):
            continue
        elif linea.startswith('## '):
            yield Paragraph(formato(linea[3:]), ESTILOS['Seccion'])
        elif linea.startswith('### '):
            yield Paragraph(formato(linea[4:]), ESTILOS['Subseccion'])
        elif linea.startswith('!['):
            m = re.fullmatch(r'!\[([^]]+)\]\(([^)]+)\)', linea)
            if m:
                fuente = ruta.parent / m[2]
                if not fuente.is_file():
                    raise FileNotFoundError(f'Falta la captura {fuente}')
                yield KeepTogether([foto(fuente, 445, 395),
                                    Paragraph(formato(m[1]), ESTILOS['Bajada'])])
        elif linea.startswith('|') and not re.fullmatch(r'[|\- :]+', linea):
            yield Paragraph(formato(' · '.join(celda.strip() for celda in linea.strip('|').split('|'))), ESTILOS['Cuerpo'])
        elif linea and not linea.startswith('|'):
            yield Paragraph(formato(linea.removeprefix('- ')), ESTILOS['Cuerpo'],
                            bulletText='•' if linea.startswith('- ') else None)


def comparaciones(antes, despues):
    if not despues:
        return
    yield PageBreak()
    yield Paragraph('Comparación de interfaces', ESTILOS['Seccion'])
    for clave, etiqueta in (
        ('dashboard', 'Dashboard'), ('mi-negocio', 'Mi negocio'), ('salon', 'Salón POS'),
        ('para-llevar', 'Para llevar'), ('editores', 'Productos y precios'), ('caja-foodtruck', 'Caja Foodtruck'),
        ('historial', 'Historial de cobros'),
        ('cuentas', 'Cuentas corrientes'), ('impresoras', 'Impresoras'), ('herramientas', 'Herramientas'),
        ('login', 'Acceso'), ('menu', 'Carta Buffet'), ('foodtruck', 'Carta Foodtruck'),
        ('whatsapp', 'Configuración de WhatsApp'), ('contingencia', 'Contingencia'),
    ):
        reciente = despues / (clave + '-1440.png')
        inicial = antes / (clave + '-1440.png') if antes else None
        if not reciente.is_file():
            continue
        celdas = []
        for fuente, texto in ((inicial, 'Referencia anterior en ensayo'), (reciente, 'Candidato en ensayo')):
            if fuente and fuente.is_file():
                celdas.append([foto(fuente, 224, 185), Paragraph(texto, ESTILOS['Bajada'])])
            else:
                celdas.append([Paragraph('Captura anterior no disponible.', ESTILOS['Cuerpo'])])
        tabla = Table([celdas], colWidths=(234, 234))
        tabla.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'),
                                   ('ALIGN', (0, 0), (-1, -1), 'CENTER')]))
        yield KeepTogether([Paragraph(etiqueta, ESTILOS['Subseccion']), tabla, Spacer(1, 12)])


def galeria(temas):
    if not temas:
        return
    capturas = [
        fuente for fuente in sorted(temas.glob('*.png'))
        if fuente.stem.endswith('-grilla') or fuente.stem.startswith('premium-glow-')
    ]
    if not capturas:
        return
    yield PageBreak()
    yield Paragraph('Temas y distribuciones en ensayo', ESTILOS['Seccion'])
    for indice in range(0, len(capturas), 2):
        filas = [
            [foto(fuente, 210, 250), Paragraph(formato(fuente.stem.replace('-', ' ').capitalize()), ESTILOS['Bajada'])]
            for fuente in capturas[indice:indice + 2]
        ]
        yield KeepTogether([Table([filas], colWidths=[234] * len(filas)), Spacer(1, 12)])


def inventario(base):
    if not base:
        return
    lista = subprocess.check_output(
        ['git', 'diff', '--name-status', '--find-renames', base, 'HEAD', '--'],
        cwd=ROOT, encoding='utf-8',
    )
    yield PageBreak()
    yield Paragraph('Inventario de cambios en Git', ESTILOS['Seccion'])
    yield Paragraph('A indica un archivo agregado, M modificado, D eliminado y R renombrado.', ESTILOS['Cuerpo'])
    for linea in lista.splitlines():
        yield Paragraph(formato(linea.replace('\t', ' · ')), ESTILOS['Cuerpo'])


def diagrama():
    figura = Drawing(460, 108)
    for x, y, ancho, texto in (
        (6, 64, 135, 'Carta y SM Gestión'), (167, 64, 125, 'Render · Django'),
        (318, 64, 135, 'Neon · PostgreSQL'), (167, 7, 125, 'Desktop · SQLite'),
        (318, 7, 135, 'Impresoras locales'),
    ):
        figura.add(Rect(x, y, ancho, 30, rx=5, ry=5, strokeColor=VERDE,
                        fillColor=colors.HexColor('#eef6f0')))
        figura.add(String(x + ancho / 2, y + 11, texto, textAnchor='middle',
                          fontName='Helvetica', fontSize=10, fillColor=TINTA))
    for x1, y1, x2, y2 in ((141, 79, 167, 79), (292, 79, 318, 79),
                           (229, 64, 229, 37), (292, 22, 318, 22)):
        figura.add(Line(x1, y1, x2, y2, strokeColor=VERDE, strokeWidth=1.25))
    figura.add(String(236, 48, 'sincronización', fontName='Helvetica', fontSize=8, fillColor=GRIS))
    return figura


def escribir(destino, titulo, subtitulo, fuente, version, fecha, antes=None, despues=None, temas=None, base=None):
    def pie(canvas, documento):
        canvas.setTitle(titulo)
        canvas.setAuthor('Buffet Club San Martín')
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(GRIS)
        canvas.drawString(55, 34, f'Buffet Club San Martín · {version}')
        canvas.drawRightString(A4[0] - 55, 34, f'Página {documento.page}')

    flujo = [
        Spacer(1, 106), foto(ROOT / 'pedidos/static/img/logo.png', 120, 133),
        Spacer(1, 28), Paragraph(titulo, ESTILOS['Portada']),
        Spacer(1, 13), Paragraph(subtitulo, ESTILOS['Bajada']),
        Paragraph(f'{escape(version)} · {escape(fecha)}', ESTILOS['Bajada']), PageBreak(),
        Paragraph('Índice', ESTILOS['Portada']), Spacer(1, 18),
    ]
    indice = TableOfContents()
    indice.levelStyles = [ParagraphStyle('Indice', parent=ESTILOS['Cuerpo'], spaceBefore=6)]
    flujo.extend([indice, PageBreak(), diagrama(), Spacer(1, 12), *contenido(fuente)])
    flujo.extend(comparaciones(antes, despues))
    flujo.extend(galeria(temas))
    flujo.extend(inventario(base))
    Manual(str(destino), pagesize=A4, rightMargin=55, leftMargin=55,
           topMargin=55, bottomMargin=55).multiBuild(flujo, onFirstPage=pie, onLaterPages=pie)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default='SM Gestión 1.0.0 RC1')
    parser.add_argument('--fecha', help='Fecha de generación dd/mm/aaaa')
    parser.add_argument('--antes', type=Path)
    parser.add_argument('--despues', type=Path)
    parser.add_argument('--temas', type=Path)
    parser.add_argument('--base', help='Commit inicial para el inventario de cambios')
    args = parser.parse_args()
    try:
        zona = ZoneInfo('America/Argentina/Buenos_Aires')
    except ZoneInfoNotFoundError:
        zona = None
    fecha = args.fecha or datetime.now(zona).strftime('%d/%m/%Y')
    salida = DOCS / 'manuales'
    salida.mkdir(exist_ok=True)
    escribir(salida / 'Manual_Integral_Buffet_Club_San_Martin.pdf', 'Manual integral',
             'Instalación, operación y continuidad del servicio', DOCS / 'MANUAL_DE_USUARIO.md',
             args.version, fecha, temas=args.temas)
    escribir(salida / 'Informe_Tecnico_Auditoria_Sterak_UI.pdf', 'Informe técnico de auditoría',
             'Sterak UI · SM Gestión · SisteMaSM', DOCS / 'AUDITORIA_FINAL.md', args.version,
             fecha, args.antes, args.despues, args.temas, args.base)


if __name__ == '__main__':
    main()
