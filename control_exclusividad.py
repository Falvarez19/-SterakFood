"""Guardia de recuperacion: exige Desktop y sus bucles detenidos, sin matar procesos.

No bloquea otros equipos remotos (Neon CAS maneja cambios concurrentes).
La inspeccion local se limita a puerto loopback y lista de procesos Windows.
Ante error al inspeccionar, fallamos cerrados.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path


class DesktopAunActivo(RuntimeError):
    pass


def _puerto_abierto(port: int = 8765) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.7)
        return s.connect_ex(('127.0.0.1', port)) == 0


def _r247_system_powershell():
    # Obtener la carpeta de sistema de Windows, sin buscar en PATH ni cwd.
    import ctypes
    buf = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buf, len(buf))
    if not 0 < length < len(buf):
        raise OSError('No se pudo identificar el directorio de sistema de Windows.')
    root = Path(buf.value)
    if not root.is_absolute():
        raise OSError('Directorio de sistema no valido.')
    return root / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'


def _r247_powershell_candidates():
    yield str(_r247_system_powershell())
    # Fallback para instalaciones estandar de PowerShell 7. Nunca usar PATH.
    for key in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)'):
        raw = os.environ.get(key)
        if raw:
            root = Path(raw)
            if root.is_absolute():
                exe = root / 'PowerShell' / '7' / 'pwsh.exe'
                if exe.is_file():
                    yield str(exe)


def _listado_procesos_windows() -> list[dict]:
    # Get-CimInstance permite ver las lineas de comando; tasklist NO las incluye.
    ps = r"""
$ErrorActionPreference = 'Stop'
$items = @(Get-CimInstance Win32_Process | Where-Object {
    (($_.Name -match '^(python|pythonw)(\.exe)?$') -and
     ($_.CommandLine -match '(?i)(manage\.py|desktop6c\.runner|SterakFood)')) -or
    ($_.Name -match '(?i)^SterakFood.*\.exe$')
} | Select-Object ProcessId, Name, CommandLine)
ConvertTo-Json -InputObject $items -Compress -Depth 3
"""
    result = None
    for executable in _r247_powershell_candidates():
        try:
            result = subprocess.run(
                [executable, '-NoProfile', '-NonInteractive', '-Command', ps],
                capture_output=True, timeout=25, check=False,
            )
            break
        except FileNotFoundError:
            continue
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DesktopAunActivo('No se pudo inspeccionar la lista de procesos Windows; no recuperar.') from exc
    if result is None or result.returncode != 0:
        raise DesktopAunActivo('Windows no permitio revisar procesos activos. Recuperacion cancelada.')
    try:
        decoded = result.stdout.decode('utf-8-sig', errors='replace').strip()
        process_list = json.loads(decoded)
        if isinstance(process_list, dict):
            process_list = [process_list]
        if not isinstance(process_list, list):
            raise ValueError('Formato incorrecto')
        return process_list
    except (ValueError, TypeError) as exc:
        raise DesktopAunActivo('No se pudo verificar de forma fiable que Desktop este cerrado.') from exc


def detectar_otros(procesos: list[dict], *, propio: int) -> list[tuple[int,str]]:
    encontrados = []
    for p in procesos:
        if not isinstance(p, dict):
            continue
        try:
            pid = int(p.get('ProcessId'))
        except (ValueError, TypeError):
            continue
        if pid == propio:
            continue
        nombre = str(p.get('Name') or '').lower()
        cmd = str(p.get('CommandLine') or '').lower()
        if (nombre.startswith('sterakfood') or
                (nombre in ('python.exe','pythonw.exe','python','pythonw') and
                 ('manage.py' in cmd or 'desktop6c.runner' in cmd or 'sterakfood' in cmd))):
            # No revelar ruta completa ni argumentos: pueden contener datos privados.
            encontrados.append((pid, nombre))
    return encontrados


def exigir_desktop_cerrado() -> None:
    if os.name != 'nt':
        raise DesktopAunActivo('La recuperacion real se permite solo en Windows Desktop.')
    if _puerto_abierto():
        raise DesktopAunActivo('El servidor local de SterakFood sigue activo en el puerto 8765. Cerra Desktop completo, no solo la pestaña.')
    activos = detectar_otros(_listado_procesos_windows(), propio=os.getpid())
    if activos:
        datos = ', '.join('%s (PID %s)' % (name, pid) for pid, name in activos[:8])
        raise DesktopAunActivo('Hay procesos SterakFood/Python activos: ' + datos + '. Cerra las ventanas de Desktop y sus bucles; no mates procesos a ciegas.')
    # Otra comprobacion justo antes de volver, evita una reapertura durante la inspeccion.
    if _puerto_abierto():
        raise DesktopAunActivo('El servidor Desktop se inicio mientras se verificaban los procesos. No recuperar.')
    print('[OK] Desktop local completamente detenido (puerto 8765 y procesos verificados).', flush=True)
