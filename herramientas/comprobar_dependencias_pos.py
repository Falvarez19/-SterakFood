"""Verificador de dependencias: sin -c y sin comillas de shell."""
import importlib.util
import sys


def comprobar(nombre):
    try:
        return importlib.util.find_spec(nombre) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def main():
    print("Python activo:", sys.executable)
    if "--pip-only" in sys.argv:
        disponible = comprobar("pip")
        print("pip:", "OK" if disponible else "NO INSTALADO")
        return 0 if disponible else 1

    modulos = ("django", "waitress", "requests", "PIL", "crispy_forms",
               "django_paypal", "whitenoise", "barcode", "qrcode")
    # django-paypal se importa con nombre 'paypal'; algunos empaquetados lo exponen
    # de manera diferente. Se comprueba su dependencia principal en manage.py check.
    modulos = tuple("paypal" if m == "django_paypal" else m for m in modulos)
    faltan = []
    for modulo in modulos:
        ok = comprobar(modulo)
        print(("OK" if ok else "FALTA") + ": " + modulo)
        if not ok:
            faltan.append(modulo)
    return 1 if faltan else 0


if __name__ == "__main__":
    raise SystemExit(main())
