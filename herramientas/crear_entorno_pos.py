"""Crea un venv nuevo desde el Python base (no toca el entorno viejo)."""
from pathlib import Path
import subprocess
import sys


def main():
    if len(sys.argv) != 2:
        print("Uso: crear_entorno_pos.py RUTA_ENTORNO")
        return 2
    destino = Path(sys.argv[1]).resolve()
    base_python = Path(getattr(sys, '_base_executable', sys.executable))
    if not base_python.is_file():
        print("No encuentro el Python original:", base_python)
        return 1
    print("Python base:", base_python)
    print("Entorno nuevo:", destino)
    result = subprocess.run([str(base_python), '-m', 'venv', str(destino)], check=False)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
