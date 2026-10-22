# -*- coding: utf-8 -*-
"""San Martin - acceso diario al unico panel de PRODUCCION en Render.

No inicia una segunda caja ni modifica Django/PostgreSQL. El POS local antiguo se
conserva exclusivamente para desarrollos futuros de contingencia.
"""
from __future__ import annotations

import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = Path(__file__).resolve().parent.parent
URL_BASE = "https://buffetclubsm.com.ar"
URL_PANEL = URL_BASE + "/dashboard/"
URL_SALON = URL_BASE + "/salon/"
URL_MENU = URL_BASE + "/"
URL_PROBE = URL_BASE + "/dashboard/login/"
DATOS = BASE / "datos_locales"
LOGS = DATOS / "logs"
PYTHON = Path(sys.executable).with_name("python.exe")
if not PYTHON.exists():
    PYTHON = Path(sys.executable)

BG = "#0E1716"
SIDE = "#14221D"
CARD = "#1D3028"
PANEL = "#1A2724"
LINE = "#385048"
FG = "#F3F5F0"
DIM = "#A5B6AE"
GREEN = "#63DCA6"
GOLD = "#EBC27A"
RED = "#FB9E9E"
DETACHED = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def online_probe() -> tuple[bool, str]:
    """Check HTTPS/login; return no tokens or sensitive data."""
    try:
        req = Request(URL_PROBE, headers={"User-Agent": "SanMartinPOS/1.0"})
        with urlopen(req, timeout=6) as res:
            if res.status == 200:
                return True, "Conectado a Render"
            return False, f"Render respondió HTTP {res.status}"
    except HTTPError as exc:
        return False, f"Render respondió HTTP {exc.code}"
    except (URLError, TimeoutError, OSError) as exc:
        return False, "Sin comunicación con Render"


def ticketera_running() -> bool | None:
    """Don't start a second printer poller. None means do not risk duplicates."""
    ps = (
        "try { $p=Get-CimInstance Win32_Process -ErrorAction Stop | "
        "Where-Object { $_.Name -in @('python.exe','pythonw.exe') -and "
        "$_.CommandLine -match 'ticketera[.]py' } | Select-Object -First 1; "
        "if ($p) {exit 10} else {exit 0} } catch {exit 11}"
    )
    try:
        out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps],
                             timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=DETACHED)
        return True if out.returncode == 10 else False if out.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def browser_app(url: str):
    """Reuse browser profile/session; fallback to default browser."""
    candidates = [shutil.which("msedge"),
                  os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
                  os.path.join(os.environ.get("PROGRAMFILES", ""), "Microsoft", "Edge", "Application", "msedge.exe")]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            try:
                subprocess.Popen([exe, "--app=" + url], creationflags=DETACHED,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                pass
    webbrowser.open(url, new=2)


class SanMartin:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("San Martín · Centro de operaciones")
        self.root.configure(bg=BG)
        self.root.geometry("930x610")
        self.root.minsize(800, 555)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.events: queue.Queue = queue.Queue()
        self.printer = None
        self.printer_owned = False
        self.net_state = "checking"
        self.printer_state = "checking"
        self.log_lines = []
        self._build()
        self.root.after(150, self.consume)
        self.root.after(300, self.open_panel)  # One double click => the central system
        threading.Thread(target=self.startup_worker, daemon=True).start()
        self.root.after(18000, self.repeat_probe)

    def label(self, parent, text, size=11, color=FG, bold=False, bg=None, **kw):
        return tk.Label(parent, text=text, bg=bg or parent.cget("bg"), fg=color,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

    def button(self, parent, text, command, bg=GOLD, fg=BG, **kw):
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg,
                         activebackground="#FFE0A1" if bg == GOLD else CARD,
                         activeforeground=BG if bg == GOLD else FG,
                         font=("Segoe UI", 11, "bold"), bd=0, relief="flat",
                         cursor="hand2", padx=20, pady=14, **kw)

    def _build(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True)
        side = tk.Frame(outer, bg=SIDE, width=230, padx=22)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=SIDE)
        brand.pack(fill="x", pady=(31, 25))
        icon_file = BASE / "pedidos" / "static" / "img" / "logo.png"
        try:
            from PIL import Image, ImageTk
            img = Image.open(icon_file).convert("RGBA")
            img.thumbnail((48, 48))
            self.brand_img = ImageTk.PhotoImage(img)
            tk.Label(brand, image=self.brand_img, bg=SIDE).pack(side="left", padx=(0, 10))
        except (Exception,):
            self.label(brand, "SM", 20, GOLD, True).pack(side="left", padx=(0, 10))
        names = tk.Frame(brand, bg=SIDE)
        names.pack(side="left")
        self.label(names, "SAN MARTÍN", 13, FG, True).pack(anchor="w")
        self.label(names, "CENTRO OPERATIVO", 8, DIM).pack(anchor="w")
        tk.Frame(side, height=1, bg=LINE).pack(fill="x", pady=(0, 23))
        self.label(side, "ACCESOS", 9, DIM, True).pack(anchor="w", pady=(0, 12))
        for title, dest in (("Panel principal", URL_PANEL), ("Salón POS", URL_SALON), ("Menú y autopedidos", URL_MENU)):
            self.button(side, title, lambda u=dest: self.open_url(u), bg=CARD, fg=FG).pack(fill="x", pady=5)
        self.label(side, "MISMA BASE DE DATOS", 9, GREEN, True).pack(anchor="w", pady=(29, 7))
        self.label(side, "PC del buffet y celular\nconsultando Render.", 10, DIM, bg=SIDE,
                   justify="left").pack(anchor="w")
        self.label(side, "El QR de las mesas\nno se modifica.", 10, DIM, bg=SIDE,
                   justify="left").pack(side="bottom", anchor="w", pady=27)

        main = tk.Frame(outer, bg=BG, padx=32, pady=27)
        main.pack(side="left", fill="both", expand=True)
        self.label(main, "Tu buffet, en un solo sistema", 20, FG, True).pack(anchor="w")
        self.label(main, "El mismo panel para trabajar aquí y consultar desde tu teléfono.", 10, DIM).pack(anchor="w", pady=(6, 20))
        hero_edge = tk.Frame(main, bg="#987D52", padx=1, pady=1)
        hero_edge.pack(fill="x")
        hero = tk.Frame(hero_edge, bg=PANEL, padx=21, pady=23)
        hero.pack(fill="both", expand=True)
        self.label(hero, "SISTEMA CENTRAL EN LA NUBE", 10, GOLD, True, bg=PANEL).pack(anchor="w")
        self.label(hero, "San Martín listo para trabajar", 16, FG, True, bg=PANEL).pack(anchor="w", pady=(10, 5))
        self.label(hero, "Las ventas y los precios se guardan directamente en Render cuando estás conectado.",
                   10, DIM, bg=PANEL, wraplength=570, justify="left").pack(anchor="w", pady=(0, 15))
        self.button(hero, "ABRIR SAN MARTÍN  →", self.open_panel).pack(anchor="w")

        self.label(main, "Estado de los servicios", 12, FG, True).pack(anchor="w", pady=(24, 11))
        rows = tk.Frame(main, bg=BG)
        rows.pack(fill="x")
        self.status = {}
        for k, title, subtitle in (("cloud", "Conexión central", "Datos en Render"),
                                  ("printer", "Ticketera del buffet", "Impresión pendiente de verificar")):
            c = tk.Frame(rows, bg=CARD, padx=15, pady=13)
            c.pack(side="left", fill="both", expand=True, padx=(0, 9) if k == "cloud" else (9, 0))
            self.label(c, title.upper(), 9, DIM, True, bg=CARD).pack(anchor="w")
            value = self.label(c, "Comprobando...", 11, GOLD, True, bg=CARD)
            value.pack(anchor="w", pady=(9, 5))
            self.label(c, subtitle, 9, DIM, bg=CARD).pack(anchor="w")
            self.status[k] = value
        warn = tk.Frame(main, bg="#2A2A21", padx=14, pady=12)
        warn.pack(fill="x", pady=(22, 10))
        self.label(warn, "SIN INTERNET: la caja local todavía NO está integrada como respaldo automático.\n"
                  "No registrar cobros offline hasta completar la sincronización.",
                  10, GOLD, bg="#2A2A21", justify="left", wraplength=580).pack(anchor="w")
        bottom = tk.Frame(main, bg=BG)
        bottom.pack(fill="x", side="bottom")
        self.label(bottom, "Sin CMD para el uso diario · sin segunda base para las ventas online.", 9, DIM).pack(side="left")
        self.button(bottom, "Estado y ayuda", self.show_help, bg=CARD, fg=FG).pack(side="right")

    def event(self, *values):
        self.events.put(values)

    def consume(self):
        try:
            while True:
                kind, *args = self.events.get_nowait()
                if kind == "status":
                    key, value, tone = args
                    self.status[key].config(text=value, fg=GREEN if tone == "ok" else RED if tone == "err" else GOLD)
                elif kind == "log":
                    self.log_lines.append(f"{datetime.now():%H:%M:%S}  {args[0]}")
                    self.log_lines = self.log_lines[-80:]
        except queue.Empty:
            pass
        self.root.after(150, self.consume)

    def open_url(self, url):
        browser_app(url)

    def open_panel(self):
        self.open_url(URL_PANEL)

    def startup_worker(self):
        ok, msg = online_probe()
        self.event("status", "cloud", msg, "ok" if ok else "err")
        self.event("log", "Render: " + msg)
        self.start_printer()

    def start_printer(self):
        if not (BASE / "ticketera.py").is_file():
            self.event("status", "printer", "No se encontró ticketera.py", "warn")
            return
        running = ticketera_running()
        if running is True:
            self.event("status", "printer", "Ya estaba iniciada", "warn")
            self.event("log", "Ya hay una ticketera en ejecución. Comprobá que apunte a Render; no se duplica.")
            return
        if running is None:
            self.event("status", "printer", "Estado no verificable", "warn")
            self.event("log", "No se inicia otra ticketera para evitar duplicados.")
            return
        if not PYTHON.is_file():
            self.event("status", "printer", "Falta Python de esta PC", "warn")
            return
        LOGS.mkdir(parents=True, exist_ok=True)
        try:
            with (LOGS / "ticketera_nube.log").open("a", encoding="utf-8") as f:
                f.write("\n--- " + datetime.now().isoformat(timespec="seconds") + " inicio ---\n")
            env = os.environ.copy()
            env["TICKETERA_BASE_URL"] = URL_BASE
            env["PYTHONUNBUFFERED"] = "1"
            # Never put tokens into source. Optional TICKETERA_PRINT_TOKEN comes from the PC environment.
            output = open(LOGS / "ticketera_nube.log", "a", encoding="utf-8")
            try:
                self.printer = subprocess.Popen([str(PYTHON), str(BASE / "ticketera.py")],
                          cwd=str(BASE), env=env, stdin=subprocess.DEVNULL,
                          stdout=output, stderr=subprocess.STDOUT, creationflags=DETACHED)
            finally:
                output.close()
            self.printer_owned = True
        except OSError as exc:
            self.event("status", "printer", "No se pudo iniciar", "err")
            self.event("log", f"Fallo al iniciar la ticketera: {type(exc).__name__}")
            return
        self.root.after(3000, self.check_printer)

    def check_printer(self):
        if self.printer is None:
            return
        if self.printer.poll() is not None:
            self.event("status", "printer", "Se cerró: revisar registro", "err")
            self.event("log", "Abrir datos_locales/logs/ticketera_nube.log")
        else:
            self.event("status", "printer", "Proceso iniciado (no verificado)", "warn")

    def repeat_probe(self):
        threading.Thread(target=self.probe_only, daemon=True).start()
        self.root.after(20000, self.repeat_probe)

    def probe_only(self):
        ok, msg = online_probe()
        self.event("status", "cloud", msg, "ok" if ok else "err")

    def show_help(self):
        msg = ("PANEL: abre buffetclubsm.com.ar/dashboard/ (datos centrales en Render).\n"
               "SALÓN: abre el POS de Render.\n"
               "TICKETERA: consulta los tickets pendientes de Render; 'proceso iniciado' NO confirma impresión.\n"
               "SIN INTERNET: todavía NO hay caja offline segura y sincronizada.\n"
               "SI FALLA: conservá el navegador y revisá el registro de la ticketera.\n"
               "Mantené los QR y el menú público tal como están.")
        messagebox.showinfo("San Martín · Estado y ayuda", msg, parent=self.root)

    def close(self):
        # Close launcher without killing an active print process.
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    try:
        SanMartin().run()
    except Exception:
        import traceback
        details = traceback.format_exc()
        try:
            LOGS.mkdir(parents=True, exist_ok=True)
            (LOGS / "error_lanzador_central.txt").write_text(details, encoding="utf-8")
        except OSError:
            pass
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None,
                "No se pudo abrir San Martin POS.\n\n"
                "Revisa datos_locales\\logs\\error_lanzador_central.txt\n"
                "y contacta al administrador.\n\n"
                "El panel web sigue disponible en buffetclubsm.com.ar/dashboard/.",
                "San Martin POS - error de inicio", 0x10
            )
        except Exception:
            pass

