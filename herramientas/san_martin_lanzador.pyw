# -*- coding: utf-8 -*-
"""Lanzador visual del POS LOCAL San Martin. No modifica Django ni Render.

Colocar dentro de herramientas/, junto al SAN_MARTIN_POS.bat de la raiz.
"""
from __future__ import annotations

import os
import json
import secrets
import queue
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

BASE = Path(__file__).resolve().parent.parent
LAN_IP = "192.168.200.139"
PORT = 8080
PANEL_URL = f"http://{LAN_IP}:{PORT}/dashboard/login/"
SALON_URL = f"http://{LAN_IP}:{PORT}/salon/"
# The UI runs using the Python environment created on THIS machine.
# Never use a copied virtual environment from a different Windows PC.
VENV = Path(sys.executable).parent
PYTHON = VENV / "python.exe"
DATOS = BASE / "datos_locales"
LOGS = DATOS / "logs"
QR_CONFIG = DATOS / "sync_config.json"
QR_STATUS = DATOS / "qr_sync_status.json"

BG = "#0D1515"
PANEL = "#182323"
CARD = "#21312C"
LINE = "#2D3F3B"
TEXT = "#F5F7F3"
MUTED = "#9DABA6"
GREEN = "#4DDEAA"
GOLD = "#F4C66D"
RED = "#F68A86"

# Windows: los procesos se quedan en segundo plano sin consolas negras.
DETACHED = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)


def port_in_use() -> bool:
    try:
        with socket.create_connection((LAN_IP, PORT), timeout=1.2):
            return True
    except OSError:
        return False


def san_martin_ready() -> bool:
    """No tratar cualquier servicio del puerto 8080 como nuestro POS."""
    try:
        with urlopen(PANEL_URL, timeout=2) as response:
            body = response.read(30_000)
            return response.status == 200 and (b"Ingreso al Panel" in body or b"Acceso Restringido - Buffet" in body)
    except (HTTPError, URLError, OSError, ValueError):
        return False


def ip_is_local() -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test:
            test.bind((LAN_IP, 0))
        return True
    except OSError:
        return False


def ticketera_in_process_list():
    """True: ya ejecuta; False: libre; None: no verificable (no duplicar)."""
    powershell = (
        "try {"
        "$p = Get-CimInstance Win32_Process -ErrorAction Stop | "
        "Where-Object { $_.Name -in @('python.exe','pythonw.exe') -and "
        "$_.CommandLine -match 'ticketera[.]py' } | Select-Object -First 1; "
        "if ($p) { exit 10 } else { exit 0 }"
        "} catch { exit 11 }"
    )
    try:
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", powershell],
            capture_output=True, timeout=12, creationflags=DETACHED,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode == 10:
        return True
    if done.returncode == 0:
        return False
    return None


class Lanzador:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("San Martín POS — Centro de operaciones")
        self.root.configure(bg=BG)
        self.root.geometry("1100x735")
        self.root.minsize(950, 675)
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
        self.events = queue.Queue()
        self.owned = {}
        self.working = False
        self.server_launched = False
        self.ticket_launched = False
        self._buttons = {}
        self._labels = {}
        self.status_values = {"red": "waiting", "pos": "waiting", "printer": "waiting"}
        self._build()
        self.root.after(130, self.consume)
        self.root.after(350, self.launch_all)
        self.root.after(2500, self.monitor)

    def _text(self, parent, value, size=12, fg=TEXT, bold=False, **kwargs):
        return tk.Label(
            parent, text=value, fg=fg, bg=kwargs.pop("bg", parent.cget("bg")),
            font=("Segoe UI", size, "bold" if bold else "normal"), **kwargs
        )

    def _button(self, parent, title, command, bg=GOLD, fg=BG, width=None, padding_y=13, font_size=10):
        button = tk.Button(
            parent, text=title, command=command, bg=bg, fg=fg,
            activebackground="#FFE0A1" if bg == GOLD else "#2A4038",
            activeforeground=BG if bg == GOLD else TEXT,
            relief="flat", bd=0, cursor="hand2", padx=18, pady=padding_y,
            font=("Segoe UI", font_size, "bold"),
            highlightthickness=0,
        )
        if width is not None:
            button.config(width=width)
        return button

    def _build(self):
        # Menú de uso diario simple; operaciones técnicas permanecen fuera de la vista principal.
        wrapper = tk.Frame(self.root, bg=BG)
        wrapper.pack(fill="both", expand=True)

        side = tk.Frame(wrapper, bg="#131F1D", width=244, padx=20)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg="#131F1D")
        brand.pack(fill="x", pady=(32, 24))
        logo_path = BASE / "pedidos" / "static" / "img" / "logo.png"
        try:
            from PIL import Image, ImageTk
            img = Image.open(logo_path).convert("RGBA")
            img.thumbnail((49, 49))
            self.logo_image = ImageTk.PhotoImage(img)
            tk.Label(brand, image=self.logo_image, bg="#131F1D").pack(side="left", padx=(0, 11))
        except Exception:
            mark = tk.Label(brand, text="SM", bg=GOLD, fg=BG, font=("Segoe UI", 15, "bold"), padx=9, pady=9)
            mark.pack(side="left", padx=(0, 11))
        brand_text = tk.Frame(brand, bg="#131F1D")
        brand_text.pack(side="left")
        self._text(brand_text, "SAN MARTÍN", size=14, bold=True).pack(anchor="w")
        self._text(brand_text, "BUFFET · POS", size=9, fg=MUTED).pack(anchor="w", pady=(3, 0))
        tk.Frame(side, bg=LINE, height=1).pack(fill="x", pady=(5, 23))
        self._text(side, "NAVEGACIÓN", size=9, bold=True, fg=MUTED).pack(anchor="w", pady=(0, 13))
        self.side_panel = self._button(side, "   Inicio / Panel", lambda: self.open_url(PANEL_URL), bg="#2A3A33", fg=TEXT, padding_y=15)
        self.side_panel.pack(fill="x", pady=(0, 9))
        self.side_salon = self._button(side, "   Salón y mesas", lambda: self.open_url(SALON_URL), bg="#172622", fg=TEXT, padding_y=15)
        self.side_salon.pack(fill="x", pady=(0, 9))
        self.side_status = self._button(side, "   Estado y ayuda", self.toggle_details, bg="#172622", fg=TEXT, padding_y=15)
        self.side_status.pack(fill="x", pady=(0, 9))
        self._text(side, "OPERACIÓN LOCAL", size=9, bold=True, fg=MUTED).pack(anchor="w", pady=(29, 12))
        self._text(side, "Los QR de las mesas siguen\nen la web de Render.", size=10, fg=MUTED, justify="left").pack(anchor="w")
        bottom = tk.Frame(side, bg="#131F1D")
        bottom.pack(side="bottom", fill="x", pady=(10, 27))
        tk.Frame(bottom, bg=LINE, height=1).pack(fill="x", pady=(0, 15))
        self._text(bottom, "ESTA COMPUTADORA", size=8, bold=True, fg=MUTED).pack(anchor="w")
        self._text(bottom, LAN_IP, size=11, fg=GREEN, bold=True).pack(anchor="w", pady=(6, 0))
        self._text(bottom, "Red privada · puerto 8080", size=9, fg=MUTED).pack(anchor="w", pady=(2, 0))

        # Contenido principal
        self.main = tk.Frame(wrapper, bg=BG, padx=33, pady=25)
        self.main.pack(side="left", expand=True, fill="both")
        header = tk.Frame(self.main, bg=BG)
        header.pack(fill="x", pady=(0, 23))
        head_left = tk.Frame(header, bg=BG)
        head_left.pack(side="left")
        self._text(head_left, "Centro de operaciones", size=20, bold=True).pack(anchor="w")
        self._text(head_left, "Control del buffet desde un solo lugar", size=10, fg=MUTED).pack(anchor="w", pady=(4, 0))
        tk.Label(header, text="  ●  SERVIDOR LOCAL  ", bg="#1C382D", fg=GREEN, padx=9, pady=9,
                 font=("Segoe UI", 9, "bold")).pack(side="right")

        # Hero con borde dorado y acciones grandes
        hero_border = tk.Frame(self.main, bg="#8C7041", padx=1, pady=1)
        hero_border.pack(fill="x")
        hero = tk.Frame(hero_border, bg="#202823", padx=25, pady=19)
        hero.pack(fill="both", expand=True)
        hero_top = tk.Frame(hero, bg="#202823")
        hero_top.pack(fill="x")
        self._text(hero_top, "TU BUFFET, EN UN SOLO LUGAR", size=9, fg=GOLD, bold=True, bg="#202823").pack(anchor="w")
        self._text(hero_top, "Abrí el sistema y empezá a trabajar.", size=18, bold=True, bg="#202823").pack(anchor="w", pady=(8, 0))
        self.headline = self._text(hero, "Preparando el sistema de la PC...", size=10, fg=MUTED, bg="#202823")
        self.headline.pack(anchor="w", pady=(8, 14))
        actions = tk.Frame(hero, bg="#202823")
        actions.pack(fill="x")
        self._buttons["panel"] = self._button(actions, "ABRIR SAN MARTÍN   →", lambda: self.open_url(PANEL_URL), font_size=11)
        self._buttons["panel"].pack(side="left", padx=(0, 10))
        self._buttons["salon"] = self._button(actions, "IR AL SALÓN", lambda: self.open_url(SALON_URL), bg="#30463D", fg=TEXT, font_size=10)
        self._buttons["salon"].pack(side="left")
        self._buttons["panel"].config(state="disabled")
        self._buttons["salon"].config(state="disabled")

        status_head = tk.Frame(self.main, bg=BG)
        status_head.pack(fill="x", pady=(22, 11))
        self._text(status_head, "Estado del sistema", size=12, bold=True).pack(side="left")
        self._text(status_head, "Se actualiza automáticamente", size=9, fg=MUTED).pack(side="right")
        row = tk.Frame(self.main, bg=BG)
        row.pack(fill="x")
        items = [
            ("red", "RED ETHERNET", "PC conectada"),
            ("pos", "PANEL LOCAL", "Django y mesas"),
            ("printer", "TICKETERA", "Estado del proceso"),
        ]
        for i, (key, title, subtitle) in enumerate(items):
            card = tk.Frame(row, bg=PANEL, padx=15, pady=13, highlightbackground=LINE, highlightthickness=1)
            card.grid(row=0, column=i, padx=(0 if i == 0 else 6, 6 if i < 2 else 0), sticky="nsew")
            row.grid_columnconfigure(i, weight=1, uniform="statuses")
            top = tk.Frame(card, bg=PANEL)
            top.pack(fill="x")
            dot = self._text(top, "●", size=13, fg=MUTED, bg=PANEL)
            dot.pack(side="left")
            self._text(top, title, size=9, fg=MUTED, bold=True, bg=PANEL).pack(side="left", padx=(6, 0))
            status = self._text(card, "Comprobando...", size=11, fg=MUTED, bold=True, bg=PANEL, anchor="w")
            status.pack(anchor="w", pady=(9, 3), fill="x")
            self._text(card, subtitle, size=9, fg=MUTED, bg=PANEL).pack(anchor="w")
            self._labels[key] = (dot, status)

        qr_band = tk.Frame(self.main, bg=CARD, padx=15, pady=13)
        qr_band.pack(fill="x", pady=(15, 10))
        qr_info = tk.Frame(qr_band, bg=CARD)
        qr_info.pack(side="left", fill="x", expand=True)
        self._text(qr_info, "PEDIDOS DESDE QR", size=9, fg=GOLD, bold=True, bg=CARD).pack(anchor="w")
        self.qr_message = self._text(qr_info, "Pendiente de conectar con Render", size=10, fg=MUTED, bg=CARD)
        self.qr_message.pack(anchor="w", pady=(3,0))

        warning = tk.Frame(self.main, bg="#242B25", padx=13, pady=11)
        warning.pack(fill="x", pady=(0, 10))
        self._text(warning, "ETAPA DE PREPARACIÓN  ·  Las ventas y los precios aún NO se sincronizan con Render. No usar para cobros reales.",
                   size=9, fg=GOLD, bg="#242B25", wraplength=705, justify="left").pack(anchor="w")

        # Menú técnico oculto para el socio, pero accesible desde Estado y ayuda.
        self.details = tk.Toplevel(self.root)
        self.details.withdraw()
        self.details.title("San Martín POS · Estado y mantenimiento")
        self.details.configure(bg=BG, padx=20, pady=18)
        self.details.geometry("760x430")
        self.details.minsize(690, 370)
        self.details.protocol("WM_DELETE_WINDOW", self.details.withdraw)
        self._text(self.details, "Estado, configuración y ayuda", size=18, bold=True).pack(anchor="w", pady=(0, 15))
        controls = tk.Frame(self.details, bg=BG)
        controls.pack(fill="x", pady=(2, 10))
        self._buttons["retry"] = self._button(controls, "REVISAR SERVICIOS", self.launch_all, bg=CARD, fg=TEXT, padding_y=9)
        self._buttons["retry"].pack(side="left", padx=(0, 8))
        self._buttons["qr"] = self._button(controls, "CONFIGURAR QR", self.configure_qr, bg=CARD, fg=TEXT, padding_y=9)
        self._buttons["qr"].pack(side="left", padx=(0, 8))
        self._button(controls, "DETENER SERVICIOS", self.stop_owned, bg="#3B2728", fg=RED, padding_y=9).pack(side="right")
        self._text(self.details, "REGISTRO DE ACTIVIDAD", size=9, fg=MUTED, bold=True).pack(anchor="w", pady=(8, 5))
        log_frame = tk.Frame(self.details, bg=PANEL, padx=10, pady=9)
        log_frame.pack(fill="both", expand=True)
        self.logbox = tk.Text(log_frame, bg=PANEL, fg=MUTED, insertbackground=TEXT,
                              borderwidth=0, highlightthickness=0, relief="flat",
                              font=("Consolas", 9), height=6, state="disabled", wrap="word")
        self.logbox.pack(fill="both", expand=True)
        self.details_open = False

        footer = tk.Frame(self.main, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(7, 0))
        self._text(footer, "Abrir San Martín no requiere CMD. Cerrá esta ventana sin apagar los servicios.",
                   size=9, fg=MUTED).pack(side="left")
        self._button(footer, "Ayuda / detalles", self.toggle_details, bg=PANEL, fg=TEXT, padding_y=7).pack(side="right")

    def toggle_details(self):
        if self.details.state() == "withdrawn":
            self.details.deiconify()
            self.details.lift()
            self.details.focus_force()
        else:
            self.details.withdraw()

    def emit(self, kind, *args):
        self.events.put((kind, *args))

    def log(self, msg):
        self.emit("log", msg)

    def state(self, key, status, description):
        self.emit("status", key, status, description)

    def consume(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind, *args = event
                if kind == "status":
                    key, status, msg = args
                    self.status_values[key] = status
                    dot, label = self._labels[key]
                    color = GREEN if status == "ok" else RED if status == "bad" else GOLD if status == "warn" else MUTED
                    dot.config(fg=color)
                    label.config(text=msg, fg=color)
                    if key == "pos":
                        can_open = status == "ok"
                        for b in ("panel", "salon"):
                            self._buttons[b].config(state="normal" if can_open else "disabled")
                        self.headline.config(text="Tu panel local está disponible." if can_open else "Preparando San Martín POS...")
                elif kind == "log":
                    self.logbox.config(state="normal")
                    self.logbox.insert("end", f"{datetime.now():%H:%M:%S}  {args[0]}\n")
                    self.logbox.see("end")
                    self.logbox.config(state="disabled")
                elif kind == "browser":
                    self.open_url(PANEL_URL)
                elif kind == "done":
                    self.working = False
                    self._buttons["retry"].config(state="normal")
        except queue.Empty:
            pass
        self.root.after(130, self.consume)

    def open_url(self, url):
        webbrowser.open(url, new=2)

    def launch_all(self):
        if self.working:
            return
        self.working = True
        self._buttons["retry"].config(state="disabled")
        threading.Thread(target=self.worker, daemon=True).start()

    def _start_process(self, key, command, env, log_name):
        LOGS.mkdir(parents=True, exist_ok=True)
        f = open(LOGS / log_name, "a", encoding="utf-8")
        f.write(f"\n--- Inicio: {datetime.now():%Y-%m-%d %H:%M:%S} ---\n")
        f.flush()
        try:
            process = subprocess.Popen(
                command, cwd=str(BASE), env=env,
                stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                creationflags=DETACHED,
            )
            self.owned[key] = process
            return process
        finally:
            f.close()

    def worker(self):
        try:
            self._worker_inner()
        except Exception as exc:
            self.log(f"No se pudo completar el inicio: {type(exc).__name__}: {exc}")
            self.state("pos", "bad", "Error de inicio")
        finally:
            self.emit("done")

    def _worker_inner(self):
        self.log("Comprobando red y archivos locales...")
        self.log(f"Python de esta PC: {PYTHON}")
        if not (BASE / "manage.py").is_file():
            self.state("pos", "bad", "Falta manage.py")
            self.log("Instalá los archivos junto a manage.py, sin reemplazar tu proyecto.")
            return
        if not ip_is_local():
            self.state("red", "bad", "IP no encontrada")
            self.state("pos", "bad", "Sin servidor")
            self.log(f"La PC ya no tiene {LAN_IP}. Revisá ipconfig o reserva DHCP; no abro otro puerto.")
            return
        self.state("red", "ok", f"{LAN_IP} disponible")
        if not PYTHON.is_file():
            self.state("pos", "bad", "Falta Python local")
            self.log("El lanzador debe instalarse en esta PC con SAN_MARTIN_POS.bat.")
            return
        for required in ("sanmartin_local.sqlite3", "catalogo_importado.txt", "django_secret.txt"):
            if not (DATOS / required).is_file():
                self.state("pos", "bad", "Base o catálogo incompleto")
                self.log(f"Falta datos_locales/{required}. No importes de nuevo sin verificar los datos.")
                return
        already_ready = san_martin_ready()
        if not already_ready:
            if port_in_use():
                self.state("pos", "bad", "Puerto 8080 ocupado")
                self.log("El puerto 8080 responde, pero no identifico el POS. Cerrá el otro programa primero.")
                return
            self.log("Iniciando servidor local en segundo plano...")
            env = os.environ.copy()
            env.update({"SM_LOCAL_MODE": "1", "SM_LOCAL_IP": LAN_IP, "PYTHONUNBUFFERED": "1"})
            process = self._start_process(
                "server", [str(PYTHON), "-c",
                           "from waitress import serve; from PedidosSM.wsgi import application; "
                           f"serve(application, host='{LAN_IP}', port={PORT})"],
                env, "servidor_pos.log"
            )
            deadline = time.monotonic() + 28
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    self.state("pos", "bad", "Servidor detenido")
                    self.log("Waitress terminó al iniciar. Abrí datos_locales/logs/servidor_pos.log.")
                    return
                if san_martin_ready():
                    break
                time.sleep(0.8)
            else:
                self.state("pos", "bad", "El servidor no respondió")
                self.log("Revisá datos_locales/logs/servidor_pos.log y el puerto 8080.")
                return
        else:
            self.log("Servidor POS ya iniciado. No abro una segunda copia.")
        self.state("pos", "ok", "Servidor disponible")
        self.log("Abriendo el panel en el navegador...")
        self.emit("browser")
        self.start_printer()
        self.start_sync_qr()

    def start_printer(self):
        if not (BASE / "ticketera.py").is_file():
            self.state("printer", "warn", "Archivo no encontrado")
            self.log("Falta ticketera.py en el proyecto. El panel sigue disponible.")
            return
        if not PYTHON.is_file():
            self.state("printer", "bad", "Falta Python local")
            return
        result = ticketera_in_process_list()
        if result is True:
            self.state("printer", "ok", "Ya está iniciada")
            self.log("La ticketera ya estaba funcionando. No duplico procesos ni impresiones.")
            return
        if result is None:
            self.state("printer", "warn", "No se pudo verificar")
            self.log("No fue posible comprobar ticketera existente: no inicio otra por seguridad.")
            return
        try:
            dep = subprocess.run(
                [str(PYTHON), "-c", "import pystray, escpos, PIL, requests"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=12,
                cwd=str(BASE), creationflags=DETACHED,
            )
        except (OSError, subprocess.TimeoutExpired):
            dep = None
        if dep is None or dep.returncode != 0:
            self.state("printer", "warn", "Faltan dependencias")
            self.log("La ticketera no puede iniciarse; revisá pystray/escpos/Pillow/requests.")
            return
        env = os.environ.copy()
        env.update({"SM_LOCAL_MODE": "1", "SM_LOCAL_IP": LAN_IP,
                    "TICKETERA_BASE_URL": f"http://{LAN_IP}:{PORT}", "PYTHONUNBUFFERED": "1"})
        process = self._start_process("printer", [str(PYTHON), "ticketera.py"], env, "ticketera.log")
        time.sleep(1.8)
        if process.poll() is not None:
            self.state("printer", "warn", "Se detuvo al abrir")
            self.log("Revisá datos_locales/logs/ticketera.log antes de usar impresoras.")
        else:
            self.state("printer", "ok", "Proceso iniciado")
            self.log("Ticketera iniciada: consulta el POS LOCAL, no los pedidos de Render.")

    def configure_qr(self):
        """Genera una sola clave local; se pega en Render como SM_SYNC_TOKEN."""
        try:
            DATOS.mkdir(parents=True, exist_ok=True)
            if QR_CONFIG.is_file():
                raw = json.loads(QR_CONFIG.read_text(encoding="utf-8"))
                token = raw.get("token", "")
            else:
                token = secrets.token_urlsafe(48)
                QR_CONFIG.write_text(json.dumps({"token": token}), encoding="utf-8")
            if len(token) < 32:
                raise ValueError("Clave demasiado corta")
            self.root.clipboard_clear()
            self.root.clipboard_append(token)
            self.root.update()
            messagebox.showinfo(
                "Sincronización de pedidos QR",
                "Copié al portapapeles la clave para conectar el POS con Render.\n\n"
                "En Render → tu servicio → Environment, agregá:\n"
                "SM_SYNC_TOKEN = [pegá la clave]\n\n"
                "Guardá los cambios y desplegá el parche v143 en Render.\n"
                "No compartas la clave ni subas datos_locales a GitHub."
            )
            threading.Thread(target=self.start_sync_qr, daemon=True).start()
        except Exception as exc:
            messagebox.showerror("Configurar QR", f"No se pudo guardar la clave: {exc}")

    def start_sync_qr(self):
        if not QR_CONFIG.is_file():
            self.log("Sincronización QR pendiente: apretá CONFIGURAR QR y guardá la clave en Render.")
            return
        if not PYTHON.is_file():
            return
        existing = self.owned.get("qr")
        if existing is not None and existing.poll() is None:
            return
        env = os.environ.copy()
        env.update({"SM_LOCAL_MODE": "1", "SM_LOCAL_IP": LAN_IP, "PYTHONUNBUFFERED": "1"})
        try:
            self._start_process("qr", [str(PYTHON), "manage.py", "sincronizar_pedidos_qr",
                                        "--continuo", "--intervalo", "20"], env, "sync_qr.log")
            self.log("Sincronizador QR iniciado. Si Render aún no tiene la clave, quedará esperando.")
        except Exception as exc:
            self.log(f"No se pudo iniciar sincronizador QR: {exc}")

    def refresh_qr_status(self):
        if not QR_CONFIG.is_file():
            self.qr_message.config(text="Pedidos QR: sin configurar · clic en CONFIGURAR QR", fg=GOLD)
            return
        try:
            estado = json.loads(QR_STATUS.read_text(encoding="utf-8"))
            if estado.get("ok"):
                self.qr_message.config(text=f"Pedidos QR: última conexión {estado.get('ultima_conexion','')[:19]} · {estado.get('cantidad',0)} consultados", fg=GREEN)
            else:
                self.qr_message.config(text="Pedidos QR: sin conexión con Render · ver actividad / logs", fg=GOLD)
        except (OSError, ValueError):
            self.qr_message.config(text="Pedidos QR: esperando primera conexión con Render", fg=GOLD)

    def monitor(self):
        self.refresh_qr_status()
        server = self.owned.get("server")
        if server is not None and server.poll() is not None and self.status_values.get("pos") == "ok":
            self.state("pos", "bad", "Servidor detenido")
            self.log("El servidor se cerró. Revisá datos_locales/logs/servidor_pos.log.")
        printer = self.owned.get("printer")
        if printer is not None and printer.poll() is not None and self.status_values.get("printer") == "ok":
            self.state("printer", "warn", "Ticketera detenida")
            self.log("La ticketera dejó de responder como proceso. Revisá ticketera.log.")
        self.root.after(3000, self.monitor)

    def stop_owned(self):
        if not messagebox.askyesno("Detener servicios", "¿Detener el servidor, sincronizador QR y la ticketera iniciados desde ESTA ventana?\n\nNo cancela pedidos guardados, pero los dispositivos perderán el acceso local hasta reiniciar."):
            return
        for key in ("qr", "printer", "server"):
            process = self.owned.get(key)
            if process is not None and process.poll() is None:
                try:
                    process.terminate()
                    process.wait(timeout=4)
                except (OSError, subprocess.TimeoutExpired):
                    self.log(f"No pude detener {key}; comprobá el Administrador de tareas.")
        if self.owned.get("server") is not None:
            self.state("pos", "waiting", "Detenido desde panel")
        if self.owned.get("printer") is not None:
            self.state("printer", "waiting", "Detenida desde panel")
        self.log("Solo se detuvieron los procesos de esta ventana; no se tocaron servicios previos.")

    def close_window(self):
        if messagebox.askokcancel(
            "Cerrar panel de control",
            "¿Cerrar esta ventana? El servidor y la ticketera seguirán funcionando en segundo plano."
        ):
            self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Lanzador().run()
