"""Diagnósticos exclusivamente de HOMOLOGACIÓN de ARCA, sin emisión de CAE.

No importar credenciales de DTMaxNet ni escribir token/sign o CMS en logs.
Endpoints oficiales:
  https://wsaahomo.afip.gov.ar/ws/services/LoginCms
  https://wswhomo.afip.gov.ar/wsfev1/service.asmx
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import re
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

import requests

WSFE_HOMO_URL = 'https://wswhomo.afip.gov.ar/wsfev1/service.asmx'
WSAA_HOMO_URL = 'https://wsaahomo.afip.gov.ar/ws/services/LoginCms'
SOAP_NS = 'http://schemas.xmlsoap.org/soap/envelope/'
FE_NS = 'http://ar.gov.afip.dif.FEV1/'
WSAA_NS = 'http://wsaa.view.sua.dvadac.desein.afip.gov'
MAX_SOAP_BYTES = 700_000


class ArcaDiagnosticoError(Exception):
    """Error seguro para mostrar sin filtrar datos de autorización."""


def _soap_request(url: str, action: str, xml_bytes: bytes, timeout: int = 12) -> ET.Element:
    if url not in (WSFE_HOMO_URL, WSAA_HOMO_URL):
        raise ArcaDiagnosticoError('Destino no permitido: la prueba solo puede usar homologación.')
    try:
        response = requests.post(
            url, data=xml_bytes,
            headers={'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': action},
            timeout=(5, timeout),
            allow_redirects=False,
        )
        # No imprimir respuesta cruda, CMS, token ni sign.
        if response.status_code != 200:
            raise ArcaDiagnosticoError(f'ARCA respondió con HTTP {response.status_code}.')
        if len(response.content) > MAX_SOAP_BYTES:
            raise ArcaDiagnosticoError('Respuesta SOAP demasiado grande.')
        return ET.fromstring(response.content)
    except requests.RequestException as exc:
        raise ArcaDiagnosticoError(
            f'No se pudo conectar con ARCA ({type(exc).__name__}). Revisá la red o intentá más tarde.'
        ) from exc
    except ET.ParseError as exc:
        raise ArcaDiagnosticoError('ARCA devolvió una respuesta XML no válida.') from exc


def _soap_fault(root: ET.Element) -> str | None:
    fault = root.find(f'.//{{{SOAP_NS}}}Fault')
    if fault is None:
        return None
    fault_string = fault.findtext('faultstring', default='Error SOAP no especificado.')
    # Evitar propagar respuesta del servicio que pueda incluir un token o datos sensibles.
    return re.sub(r'[^\w\sÁÉÍÓÚáéíóúñÑ.,:/()\-]', '', fault_string or '')[:220]


def fedummy_homologacion(timeout: int = 12) -> dict:
    """Consultar estado de servicios públicos de WSFEv1: no autentica ni factura."""
    envelope = (f'<soap:Envelope xmlns:soap="{SOAP_NS}"><soap:Body>'
                f'<FEDummy xmlns="{FE_NS}" />'
                f'</soap:Body></soap:Envelope>').encode('utf-8')
    root = _soap_request(WSFE_HOMO_URL, FE_NS + 'FEDummy', envelope, timeout)
    fault = _soap_fault(root)
    if fault:
        raise ArcaDiagnosticoError(f'Fallo de WSFEv1: {fault}')
    result = root.find(f'.//{{{FE_NS}}}FEDummyResult')
    if result is None:
        raise ArcaDiagnosticoError('ARCA no devolvió el resultado FEDummy esperado.')
    estados = {k: (result.findtext(f'{{{FE_NS}}}{k}') or '').strip() for k in
               ('AppServer', 'DbServer', 'AuthServer')}
    if not all(estados.values()):
        raise ArcaDiagnosticoError('La respuesta FEDummy está incompleta.')
    return {
        'entorno': 'HOMOLOGACION', 'servicio': 'WSFEv1/FEDummy',
        'estados': estados,
        'disponible': all(valor.upper() == 'OK' for valor in estados.values()),
        'autenticado': False,
        'comprobante_emitido': False,
    }


def _tra_xml() -> bytes:
    # UTC evita depender del huso horario de la PC.
    ahora = datetime.now(timezone.utc)
    generacion = (ahora - timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    vencimiento = (ahora + timedelta(minutes=10)).strftime('%Y-%m-%dT%H:%M:%S+00:00')
    unico = int(ahora.timestamp())
    return (f'<?xml version="1.0" encoding="UTF-8"?>'
            f'<loginTicketRequest version="1.0"><header><uniqueId>{unico}</uniqueId>'
            f'<generationTime>{generacion}</generationTime>'
            f'<expirationTime>{vencimiento}</expirationTime>'
            f'</header><service>wsfe</service></loginTicketRequest>').encode('utf-8')


def _cms_firmado_base64(cert_path: str, key_path: str) -> str:
    """Firma TRA con certificado TEST de WSASS. No lee ni conserva claves en la BD."""
    cert = Path(cert_path).expanduser().resolve()
    key = Path(key_path).expanduser().resolve()
    if not cert.is_file() or not key.is_file():
        raise ArcaDiagnosticoError('No se encuentran los archivos de certificado y clave de homologación.')
    with tempfile.TemporaryDirectory(prefix='sm_arca_') as tmp:
        tra = Path(tmp) / 'solicitud.xml'
        tra.write_bytes(_tra_xml())
        try:
            proceso = subprocess.run(
                ['openssl', 'cms', '-sign', '-binary', '-nodetach', '-in', str(tra),
                 '-signer', str(cert), '-inkey', str(key), '-outform', 'DER'],
                check=False, capture_output=True, timeout=15,
                stdin=subprocess.DEVNULL,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise ArcaDiagnosticoError('No se pudo ejecutar OpenSSL en la laptop.') from exc
        if proceso.returncode or not proceso.stdout:
            # No mostrar stderr de OpenSSL: puede exponer rutas o información del certificado.
            raise ArcaDiagnosticoError('No se pudo firmar el ticket. Revisá certificado y clave de homologación.')
        return base64.b64encode(proceso.stdout).decode('ascii')


def wsaa_ticket_homologacion(cert_path: str, key_path: str, timeout: int = 12) -> tuple[str, str]:
    cms = _cms_firmado_base64(cert_path, key_path)
    root_xml = ET.Element(f'{{{SOAP_NS}}}Envelope')
    body = ET.SubElement(root_xml, f'{{{SOAP_NS}}}Body')
    request = ET.SubElement(body, f'{{{WSAA_NS}}}loginCms')
    ET.SubElement(request, f'{{{WSAA_NS}}}in0').text = cms
    root = _soap_request(WSAA_HOMO_URL, '', ET.tostring(root_xml, encoding='utf-8'), timeout)
    fault = _soap_fault(root)
    if fault:
        raise ArcaDiagnosticoError(f'WSAA rechazó el acceso ({fault}).')
    ticket_str = next((n.text for n in root.iter() if n.tag.split('}')[-1] == 'loginCmsReturn'), None)
    if not ticket_str:
        raise ArcaDiagnosticoError('WSAA no devolvió el ticket de acceso esperado.')
    try:
        ticket = ET.fromstring(ticket_str)
    except ET.ParseError as exc:
        raise ArcaDiagnosticoError('El ticket de acceso de WSAA no es XML válido.') from exc
    token = ticket.findtext('.//token')
    sign = ticket.findtext('.//sign')
    if not token or not sign:
        raise ArcaDiagnosticoError('El ticket de acceso no contiene token y sign.')
    return token, sign


def consultar_tipos_comprobante_homologacion(cuit: str, token: str, sign: str, timeout: int = 12) -> dict:
    if not re.fullmatch(r'\d{11}', cuit):
        raise ArcaDiagnosticoError('CUIT inválido: se esperan 11 dígitos.')
    root_xml = ET.Element(f'{{{SOAP_NS}}}Envelope')
    body = ET.SubElement(root_xml, f'{{{SOAP_NS}}}Body')
    consulta = ET.SubElement(body, f'{{{FE_NS}}}FEParamGetTiposCbte')
    auth = ET.SubElement(consulta, f'{{{FE_NS}}}Auth')
    for campo, valor in (('Token', token), ('Sign', sign), ('Cuit', cuit)):
        ET.SubElement(auth, f'{{{FE_NS}}}{campo}').text = valor
    root = _soap_request(WSFE_HOMO_URL, FE_NS + 'FEParamGetTiposCbte',
                         ET.tostring(root_xml, encoding='utf-8'), timeout)
    fault = _soap_fault(root)
    if fault:
        raise ArcaDiagnosticoError(f'WSFEv1 rechazó la consulta ({fault}).')
    resultado = root.find(f'.//{{{FE_NS}}}FEParamGetTiposCbteResult')
    if resultado is None:
        raise ArcaDiagnosticoError('WSFEv1 no devolvió la respuesta esperada.')
    errores = []
    for err in resultado.findall(f'.//{{{FE_NS}}}Errors/{{{FE_NS}}}Err'):
        codigo = err.findtext(f'{{{FE_NS}}}Code', default='')
        mensaje = err.findtext(f'{{{FE_NS}}}Msg', default='')
        errores.append({'codigo': codigo[:15], 'mensaje': mensaje[:180]})
    if errores:
        return {'autenticado': False, 'errores': errores, 'tipos': [], 'comprobante_emitido': False}
    tipos = []
    for tipo in resultado.findall(f'.//{{{FE_NS}}}CbteTipo'):
        tipos.append({'codigo': tipo.findtext(f'{{{FE_NS}}}Id', default=''),
                      'nombre': tipo.findtext(f'{{{FE_NS}}}Desc', default='')[:80]})
    if not tipos:
        raise ArcaDiagnosticoError('WSFEv1 no devolvió ningún tipo de comprobante.')
    return {'autenticado': True, 'errores': [], 'tipos': tipos, 'comprobante_emitido': False}
