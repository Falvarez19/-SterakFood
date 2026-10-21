"""Prueba local de credenciales de DTMaxNet. ÚNICAMENTE CONSULTAS DE PRODUCCIÓN.

Los únicos métodos de red implementados son WSAA/loginCms,
WSFEv1/FEParamGetPtosVenta y WSFEv1/FECompUltimoAutorizado.
NO se implementa FECAESolicitar.
Las credenciales se leen en memoria de un .p12 local, nunca se suben a Django.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs12, pkcs7


WSAA_PROD = 'https://wsaa.afip.gov.ar/ws/services/LoginCms'
WSFE_PROD = 'https://servicios1.afip.gov.ar/wsfev1/service.asmx'
SOAP_NS = 'http://schemas.xmlsoap.org/soap/envelope/'
WSAA_NS = 'http://wsaa.view.sua.dvadac.desein.afip.gov'
FE_NS = 'http://ar.gov.afip.dif.FEV1/'
PERMITTED_REQUESTS = {
    (WSAA_PROD, 'loginCms'),
    (WSFE_PROD, 'FEParamGetPtosVenta'),
    (WSFE_PROD, 'FECompUltimoAutorizado'),
}


class ArcaSoloLecturaError(Exception):
    """Mensaje seguro para la consola. Nunca contiene token, firma o P12."""


def _texto_seguro(text: str) -> str:
    # No imprimir respuestas SOAP crudas, contraseñas o datos de autenticación.
    return re.sub(r'[^\w\sÁÉÍÓÚáéíóúñÑ.,:/()\-]', '', text or '')[:180]


def leer_p12(archivo: str, password: str):
    """Carga certificado y clave privada solo en memoria (no escribe archivos)."""
    ruta = Path(archivo).expanduser()
    if not ruta.is_file():
        raise ArcaSoloLecturaError('No se encontró el archivo .p12 en esa ruta de la laptop.')
    if ruta.suffix.lower() not in ('.p12', '.pfx'):
        raise ArcaSoloLecturaError('Se espera un archivo PKCS#12 (.p12 o .pfx).')
    if ruta.stat().st_size > 1_000_000:
        raise ArcaSoloLecturaError('Archivo PKCS#12 demasiado grande para esta prueba.')
    try:
        clave, certificado, _ = pkcs12.load_key_and_certificates(
            ruta.read_bytes(), password.encode('utf-8') if password else None
        )
    except Exception as exc:
        # No mostrar el mensaje de la librería (puede incluir ruta o detalles).
        raise ArcaSoloLecturaError('No se pudo abrir el P12. Revisá su contraseña y formato.') from exc
    if clave is None or certificado is None:
        raise ArcaSoloLecturaError('El P12 no contiene simultáneamente certificado y clave privada.')
    return clave, certificado


def datos_certificado(certificado: x509.Certificate) -> dict:
    inicio = certificado.not_valid_before_utc
    fin = certificado.not_valid_after_utc
    ahora = datetime.now(timezone.utc)
    return {
        'desde': inicio.strftime('%d/%m/%Y'),
        'hasta': fin.strftime('%d/%m/%Y'),
        'vigente': inicio <= ahora <= fin,
        'clave': certificado.public_key().__class__.__name__,
    }


def _tra_wsfe() -> bytes:
    ahora = datetime.now(timezone.utc)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<loginTicketRequest version="1.0"><header>'
        f'<uniqueId>{int(ahora.timestamp())}</uniqueId>'
        f'<generationTime>{(ahora - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S+00:00")}</generationTime>'
        f'<expirationTime>{(ahora + timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S+00:00")}</expirationTime>'
        '</header><service>wsfe</service></loginTicketRequest>'
    ).encode('utf-8')


def crear_cms_wsfe(clave, certificado) -> str:
    """CMS/PKCS#7 adjunto, sin volcar clave privada ni TRA al disco."""
    try:
        firma = (
            pkcs7.PKCS7SignatureBuilder()
            .set_data(_tra_wsfe())
            .add_signer(certificado, clave, hashes.SHA256())
            .sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.Binary])
        )
    except Exception as exc:
        raise ArcaSoloLecturaError('No fue posible firmar el ticket con ese certificado.') from exc
    return base64.b64encode(firma).decode('ascii')


def _peticion_soap(destino: str, metodo: str, xml: bytes) -> ET.Element:
    if (destino, metodo) not in PERMITTED_REQUESTS:
        raise ArcaSoloLecturaError('Operación bloqueada: solo se permiten consultas fiscales.')
    action = FE_NS + metodo if destino == WSFE_PROD else ''
    try:
        resp = requests.post(
            destino,
            data=xml,
            headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': action},
            timeout=(6, 15),
            allow_redirects=False,
        )
        if resp.status_code != 200:
            raise ArcaSoloLecturaError(f'ARCA respondió HTTP {resp.status_code}.')
        if len(resp.content) > 700_000:
            raise ArcaSoloLecturaError('Respuesta demasiado grande de ARCA.')
        root = ET.fromstring(resp.content)
    except requests.RequestException as exc:
        raise ArcaSoloLecturaError(
            f'Fallo de conexión HTTPS con ARCA ({type(exc).__name__}).'
        ) from exc
    except ET.ParseError as exc:
        raise ArcaSoloLecturaError('ARCA devolvió XML no válido.') from exc
    fault = root.find(f'.//{{{SOAP_NS}}}Fault')
    if fault is not None:
        codigo = fault.findtext('faultcode', '')
        detalle = fault.findtext('faultstring', '')
        raise ArcaSoloLecturaError(
            f'ARCA rechazó la consulta ({_texto_seguro(codigo)}): {_texto_seguro(detalle)}'
        )
    return root


def autenticar_wsfe_produccion(clave, certificado) -> tuple[str, str]:
    root = ET.Element(f'{{{SOAP_NS}}}Envelope')
    cuerpo = ET.SubElement(root, f'{{{SOAP_NS}}}Body')
    login = ET.SubElement(cuerpo, f'{{{WSAA_NS}}}loginCms')
    ET.SubElement(login, f'{{{WSAA_NS}}}in0').text = crear_cms_wsfe(clave, certificado)
    respuesta = _peticion_soap(WSAA_PROD, 'loginCms', ET.tostring(root, encoding='utf-8'))
    ticket_xml = next(
        (node.text for node in respuesta.iter() if node.tag.rsplit('}', 1)[-1] == 'loginCmsReturn'),
        None,
    )
    if not ticket_xml:
        raise ArcaSoloLecturaError('WSAA no devolvió un ticket de acceso.')
    try:
        ticket = ET.fromstring(ticket_xml)
    except ET.ParseError as exc:
        raise ArcaSoloLecturaError('WSAA devolvió un ticket de acceso no válido.') from exc
    token = next((n.text for n in ticket.iter() if n.tag.rsplit('}', 1)[-1] == 'token'), None)
    sign = next((n.text for n in ticket.iter() if n.tag.rsplit('}', 1)[-1] == 'sign'), None)
    if not token or not sign:
        raise ArcaSoloLecturaError('El ticket no contiene autorización WSAA completa.')
    return token, sign


def consultar_puntos_venta_produccion(cuit: str, token: str, sign: str) -> list[dict]:
    if not re.fullmatch(r'\d{11}', cuit):
        raise ArcaSoloLecturaError('CUIT inválido: se requieren exactamente 11 dígitos.')
    root = ET.Element(f'{{{SOAP_NS}}}Envelope')
    body = ET.SubElement(root, f'{{{SOAP_NS}}}Body')
    metodo = ET.SubElement(body, f'{{{FE_NS}}}FEParamGetPtosVenta')
    auth = ET.SubElement(metodo, f'{{{FE_NS}}}Auth')
    for nombre, valor in (('Token', token), ('Sign', sign), ('Cuit', cuit)):
        ET.SubElement(auth, f'{{{FE_NS}}}{nombre}').text = valor
    respuesta = _peticion_soap(
        WSFE_PROD, 'FEParamGetPtosVenta', ET.tostring(root, encoding='utf-8')
    )
    resultado = respuesta.find(f'.//{{{FE_NS}}}FEParamGetPtosVentaResult')
    if resultado is None:
        raise ArcaSoloLecturaError('WSFEv1 no devolvió la respuesta de puntos de venta.')
    errores = resultado.findall(f'.//{{{FE_NS}}}Errors/{{{FE_NS}}}Err')
    if errores:
        mensajes = []
        for e in errores[:3]:
            codigo = e.findtext(f'{{{FE_NS}}}Code', '?')
            mensaje = e.findtext(f'{{{FE_NS}}}Msg', 'Consulta rechazada')
            mensajes.append(f'{_texto_seguro(codigo)}: {_texto_seguro(mensaje)}')
        raise ArcaSoloLecturaError('ARCA: ' + ' / '.join(mensajes))
    datos = []
    for pv in resultado.findall(f'.//{{{FE_NS}}}PtoVenta'):
        datos.append({
            'numero': (pv.findtext(f'{{{FE_NS}}}Nro') or '').strip(),
            'emision': _texto_seguro(pv.findtext(f'{{{FE_NS}}}EmisionTipo') or ''),
            'bloqueado': _texto_seguro(pv.findtext(f'{{{FE_NS}}}Bloqueado') or ''),
        })
    return datos


# SAN MARTÍN v134: número de último comprobante de tipo seleccionado.
# Consulta exclusivamente de lectura; nunca reserva, altera o emite numeración.
def consultar_ultimo_comprobante_produccion(
    cuit: str, token: str, sign: str, punto_venta: int, tipo_comprobante: int = 6
) -> int:
    """FECompUltimoAutorizado; tipo 6 corresponde a Factura B.

    Devuelve último número autorizado en ese punto de venta y tipo, según ARCA.
    No determina por sí solo si una nueva emisión está autorizada.
    """
    if not re.fullmatch(r'\d{11}', cuit):
        raise ArcaSoloLecturaError('CUIT inválido: se requieren 11 dígitos.')
    if (not isinstance(punto_venta, int) or isinstance(punto_venta, bool)
            or not 1 <= punto_venta <= 99999):
        raise ArcaSoloLecturaError('Punto de venta inválido.')
    if tipo_comprobante != 6:
        raise ArcaSoloLecturaError('Esta verificación solo admite Factura B (tipo 6).')
    root = ET.Element(f'{{{SOAP_NS}}}Envelope')
    body = ET.SubElement(root, f'{{{SOAP_NS}}}Body')
    metodo = ET.SubElement(body, f'{{{FE_NS}}}FECompUltimoAutorizado')
    auth = ET.SubElement(metodo, f'{{{FE_NS}}}Auth')
    for nombre, valor in (('Token', token), ('Sign', sign), ('Cuit', cuit)):
        ET.SubElement(auth, f'{{{FE_NS}}}{nombre}').text = valor
    ET.SubElement(metodo, f'{{{FE_NS}}}PtoVta').text = str(punto_venta)
    ET.SubElement(metodo, f'{{{FE_NS}}}CbteTipo').text = str(tipo_comprobante)
    respuesta = _peticion_soap(
        WSFE_PROD, 'FECompUltimoAutorizado', ET.tostring(root, encoding='utf-8')
    )
    resultado = respuesta.find(f'.//{{{FE_NS}}}FECompUltimoAutorizadoResult')
    if resultado is None:
        raise ArcaSoloLecturaError('ARCA no devolvió el último comprobante esperado.')
    errores = resultado.findall(f'.//{{{FE_NS}}}Errors/{{{FE_NS}}}Err')
    if errores:
        err = errores[0]
        codigo = _texto_seguro(err.findtext(f'{{{FE_NS}}}Code', '') or '')
        mensaje = _texto_seguro(err.findtext(f'{{{FE_NS}}}Msg', '') or '')
        raise ArcaSoloLecturaError(f'ARCA rechazó la consulta ({codigo}): {mensaje}')
    numero = (resultado.findtext(f'{{{FE_NS}}}CbteNro') or '').strip()
    if not numero.isdecimal() or not (0 <= int(numero) <= 99999999):
        raise ArcaSoloLecturaError('ARCA devolvió un número de comprobante no válido.')
    return int(numero)
