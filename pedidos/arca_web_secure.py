"""Credenciales fiscales para un servidor Django (NO emite facturas).

Datos sensibles cifrados antes de persistir en PostgreSQL. Esta clave del servidor
NO se guarda en la BD ni en Git. No sustituye WSAA / autorizaciones ARCA.
"""
import json
import os
import re
import secrets
from datetime import datetime, timezone

from cryptography import x509
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12

MAX_ARCHIVO = 2 * 1024 * 1024


class ErrorPerfilARCA(ValueError):
    pass


def clave_cifrado():
    dato = os.environ.get('ARCA_CONFIG_ENCRYPTION_KEY', '').strip()
    if not dato:
        raise ErrorPerfilARCA('Falta ARCA_CONFIG_ENCRYPTION_KEY en la configuración privada del servidor.')
    try:
        return Fernet(dato.encode('ascii'))
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ErrorPerfilARCA('La clave ARCA_CONFIG_ENCRYPTION_KEY no es válida. No cambies una clave ya utilizada.') from exc


def cuit_valido(valor):
    if not re.fullmatch(r'\d{11}', valor):
        return False
    digito = (11 - sum(int(valor[i])*p for i,p in enumerate((5,4,3,2,7,6,5,4,3,2))) % 11) % 11
    return digito != 10 and digito == int(valor[-1])


def validar_formulario(post):
    cuit = (post.get('cuit') or '').strip().replace('-', '').replace(' ', '')
    if not cuit_valido(cuit):
        raise ErrorPerfilARCA('CUIT inválido: verificá los 11 dígitos y su dígito verificador.')
    pv = (post.get('punto_venta') or '').strip()
    if not pv.isdigit() or not 1 <= int(pv) <= 99999:
        raise ErrorPerfilARCA('El punto de venta debe estar entre 1 y 99999.')
    entorno = (post.get('entorno') or 'homologacion').strip()
    if entorno not in ('homologacion', 'produccion'):
        raise ErrorPerfilARCA('El entorno seleccionado no es válido.')
    iva = (post.get('condicion_iva') or '').strip()
    if iva not in ('ri', 'monotributo', 'exento', 'otro'):
        raise ErrorPerfilARCA('La condición de IVA no es válida.')
    razon = (post.get('razon_social') or '').strip()
    domicilio = (post.get('domicilio') or '').strip()
    ingresos = (post.get('ingresos_brutos') or '').strip()
    inicio = (post.get('inicio_actividades') or '').strip()
    if not razon or len(razon) > 180 or not domicilio or len(domicilio) > 220 or len(ingresos) > 60:
        raise ErrorPerfilARCA('Completá razón social y domicilio. Verificá la longitud de los datos.')
    try:
        datetime.strptime(inicio, '%Y-%m-%d')
    except ValueError as exc:
        raise ErrorPerfilARCA('La fecha de inicio de actividades debe ser válida (AAAA-MM-DD).') from exc
    return dict(cuit=cuit, punto_venta=int(pv), entorno=entorno, condicion_iva=iva,
                razon_social=razon, domicilio=domicilio, ingresos_brutos=ingresos,
                inicio_actividades=inicio)


def _fecha_validar(cert):
    # Compatible con cryptography 41+.
    desde = getattr(cert, 'not_valid_before_utc', None) or cert.not_valid_before.replace(tzinfo=timezone.utc)
    hasta = getattr(cert, 'not_valid_after_utc', None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
    actual = datetime.now(timezone.utc)
    if desde > actual or hasta <= actual:
        raise ErrorPerfilARCA('Certificado vencido o todavía no vigente.')
    return hasta.date(), cert.subject.rfc4514_string()[:250]


def _leer_upload(archivo, extensiones):
    if archivo is None or not archivo.name.lower().endswith(extensiones):
        raise ErrorPerfilARCA('Formato de certificado no permitido.')
    if archivo.size > MAX_ARCHIVO:
        raise ErrorPerfilARCA('Cada archivo puede tener como máximo 2 MB.')
    contenido = archivo.read(MAX_ARCHIVO + 1)
    if len(contenido) > MAX_ARCHIVO:
        raise ErrorPerfilARCA('Archivo demasiado grande.')
    return contenido


def normalizar_certificado(files, post):
    """Devuelve JSON cifrable más metadatos; sin escribir los archivos al disco."""
    if files.get('p12'):
        contenido = _leer_upload(files['p12'], ('.p12', '.pfx'))
        pass_p12 = post.get('password_p12') or ''
        try:
            clave, cert, adicionales = pkcs12.load_key_and_certificates(
                contenido, pass_p12.encode('utf-8') if pass_p12 else None)
        except Exception as exc:
            raise ErrorPerfilARCA('No se pudo leer el P12/PFX: archivo o contraseña incorrectos.') from exc
    elif files.get('certificado_pem') or files.get('clave_pem'):
        cb = _leer_upload(files.get('certificado_pem'), ('.crt', '.cer', '.pem'))
        kb = _leer_upload(files.get('clave_pem'), ('.key', '.pem'))
        try:
            try:
                cert = x509.load_pem_x509_certificate(cb)
            except ValueError:
                cert = x509.load_der_x509_certificate(cb)
            clave = serialization.load_pem_private_key(
                kb, password=(post.get('password_key') or '').encode() or None)
        except Exception as exc:
            raise ErrorPerfilARCA('No se pudo leer el certificado y la clave privada.') from exc
        adicionales = None
    else:
        raise ErrorPerfilARCA('Seleccioná un P12/PFX o un certificado CRT junto con su clave KEY.')
    if not cert or not clave:
        raise ErrorPerfilARCA('Se necesita certificado y clave privada.')
    if (cert.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo) !=
        clave.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)):
        raise ErrorPerfilARCA('El certificado y la clave privada no corresponden.')
    vence, asunto = _fecha_validar(cert)
    # Uniformar el contenido con una clave interna aleatoria, distinta de la del usuario.
    nueva_clave = secrets.token_urlsafe(32)
    try:
        p12 = pkcs12.serialize_key_and_certificates(
            b'SanMartinPOS', clave, cert, adicionales,
            serialization.BestAvailableEncryption(nueva_clave.encode('ascii')))
    except Exception as exc:
        raise ErrorPerfilARCA('No se pudo convertir el certificado al formato seguro.') from exc
    # Encriptado íntegro, incluyendo la contraseña del P12. Nunca se envía al frontend.
    fernet = clave_cifrado()
    payload = json.dumps({'p12_hex': p12.hex(), 'password': nueva_clave}, separators=(',', ':')).encode()
    return fernet.encrypt(payload), vence, asunto


def verificar_cifrado(datos_cifrados):
    try:
        data = json.loads(clave_cifrado().decrypt(bytes(datos_cifrados)).decode('utf-8'))
        p12 = bytes.fromhex(data['p12_hex'])
        _, cert, _ = pkcs12.load_key_and_certificates(p12, data['password'].encode())
        if not cert:
            raise ValueError('certificado ausente')
        _fecha_validar(cert)
    except (InvalidToken, ValueError, TypeError, KeyError, UnicodeError) as exc:
        raise ErrorPerfilARCA('No se puede descifrar el certificado. Revisá la clave del servidor; no la reemplaces.') from exc
    return True
