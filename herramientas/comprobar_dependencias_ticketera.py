import importlib
import sys

faltan = []
for nombre, modulo in [('requests', 'requests'), ('Pillow', 'PIL'), ('pystray', 'pystray'),
                       ('python-escpos', 'escpos'), ('pywin32', 'win32print')]:
    try:
        importlib.import_module(modulo)
        if modulo == 'escpos':
            from escpos.printer import Win32Raw, Network
        print('[OK]', nombre)
    except Exception as exc:
        faltan.append(nombre)
        print('[FALTA]', nombre, type(exc).__name__, str(exc))
print('Python:', sys.executable)
sys.exit(1 if faltan else 0)
