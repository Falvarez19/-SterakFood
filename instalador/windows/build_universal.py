"""Build the universal installer payload from reviewed Git trees."""
import argparse
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "instalador" / "windows"
CORE_ROOTS = ("catalogo_r25", "desktop6c", "desktop6d", "desktop6e", "entregas_r25", "marca",
              "pedidos", "sf_neon_media", "SisPedidos", "PedidosSM", "static")
CORE_FILES = ("manage.py", "control_exclusividad.py", "ticketera.py", "ticket_80mm_r8.py")
LAUNCH_FILES = ("desktop_instalado.pyw", "activacion_windows.py")
AGENT_FILES = ("sterak_agent.py", "sterak_artifact.py", "sterak_update_package.py")


def archive(repo, destination, files):
    tracked = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "--name-only", "HEAD", "--", *files], text=True,
    ).splitlines()
    with ZipFile(BytesIO(subprocess.check_output(
        ["git", "-C", str(repo), "archive", "--format=zip", "HEAD", "--", *tracked]
    ))) as zipped:
        for entry in zipped.infolist():
            path = Path(entry.filename)
            if entry.is_dir() or path.suffix.lower() in (".sqlite3", ".db", ".pem", ".key", ".pfx"):
                continue
            if any(part in ("media", "__pycache__", "fixtures") or part.startswith(".") for part in path.parts):
                continue
            zipped.extract(entry, destination)


def main():
    parser = argparse.ArgumentParser()
    for name in ("buffet", "manage", "runtime", "pythonw", "public-key", "payload", "compiler", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    subprocess.run([str(args.runtime / "python.exe"), "-c",
                    "import django, requests, webview, win32api, win32event, win32gui, win32job, win32print, win32com.client, PIL, cryptography"],
                   check=True)
    args.payload.mkdir(parents=True, exist_ok=False)
    shutil.copytree(args.runtime, args.payload / "runtime", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(args.pythonw, args.payload / "runtime" / "pythonw.exe")
    launch = args.payload / "app"
    launch.mkdir()
    for name in ("universal_start.pyw", "activation_prompt.py", "crear_icono.py"):
        shutil.copy2(WINDOWS / name, launch / name)
    archive(args.manage, launch, AGENT_FILES)
    from crear_icono import crear_icono
    crear_icono(WINDOWS / "logo-negocio.png", launch / "DESKTOP_ICON.ico")
    for family, repo in (("sterakfood", ROOT), ("buffetclubsm", args.buffet)):
        destination = args.payload / "cores" / family
        destination.mkdir(parents=True)
        archive(repo, destination, CORE_ROOTS + CORE_FILES)
        for name in LAUNCH_FILES:
            shutil.copy2(repo / "instalador" / "windows" / name, destination / name)
        archive(args.manage, destination, AGENT_FILES)
        shutil.copy2(args.public_key, destination / "DESKTOP_UPDATE_PUBLIC.pem")
        shutil.copy2(repo / "instalador" / "windows" / "logo-negocio.png", destination / "DESKTOP_LOGO.png")
        crear_icono(destination / "DESKTOP_LOGO.png", destination / "DESKTOP_ICON.ico")
    args.output.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(args.compiler), "/Q", f"/DPayloadDir={args.payload}",
                    f"/DOutputFolder={args.output}", str(WINDOWS / "universal.iss")], check=True)


if __name__ == "__main__":
    main()
