"""Validación de datos en las fronteras de las operaciones del POS."""
import json
import math


def entero(valor, minimo=1, maximo=2**63 - 1):
    """Admite enteros JSON y cadenas de dígitos de clientes anteriores."""
    if isinstance(valor, str) and valor.isascii() and valor.isdecimal() and len(valor) <= 20:
        valor = int(valor)
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise ValueError('Número entero fuera de rango.')
    return valor


def texto(valor, maximo=None):
    """Rechaza texto que no puede guardarse de forma segura en PostgreSQL."""
    if not isinstance(valor, str) or '\x00' in valor or (maximo is not None and len(valor) > maximo):
        raise ValueError('Texto inválido o demasiado largo.')
    try:
        valor.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValueError('Texto inválido.') from exc
    return valor


def _validar_json(valor):
    if isinstance(valor, dict):
        for clave, contenido in valor.items():
            texto(clave)
            _validar_json(contenido)
    elif isinstance(valor, list):
        for contenido in valor:
            _validar_json(contenido)
    elif isinstance(valor, str):
        texto(valor)
    elif isinstance(valor, float) and not math.isfinite(valor):
        raise ValueError('Número no finito.')


def objeto_json(cuerpo):
    try:
        valor = json.loads(cuerpo)
        if not isinstance(valor, dict):
            raise ValueError('Se esperaba un objeto JSON.')
        _validar_json(valor)
        return valor
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ValueError('Datos JSON inválidos.') from exc
