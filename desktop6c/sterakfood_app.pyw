"""Entrada gráfica Windows (pythonw.exe); sin CMD ni navegador al inicio."""
import ctypes
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

if __name__ == '__main__':
    try:
        from desktop6c.native_shell_r21 import main
        raise SystemExit(main())
    except Exception:
        if sys.platform == 'win32':
            ctypes.windll.user32.MessageBoxW(None,
                'No se pudo cargar SterakFood. Verificá la instalación de requirements-desktop-windows.txt y WebView2.',
                'SterakFood Desktop', 0x10)
        raise
