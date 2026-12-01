"""Windows: graphical local launcher. Starts the same five services as runner.py."""
import os,sys,subprocess,tkinter as tk,webbrowser,time
from tkinter import messagebox
from pathlib import Path
from runner import port_open
ROOT=Path(__file__).resolve().parent.parent
PORT=8765
URL=f'http://127.0.0.1:{PORT}/desktop/'
logdir=Path(os.getenv('LOCALAPPDATA',str(Path.home())))/'SterakFood'/'Logs';logdir.mkdir(parents=True,exist_ok=True)
logpath=logdir/('desktop-'+time.strftime('%Y%m%d-%H%M%S')+'.log')
app=tk.Tk();app.title('SterakFood Desktop');app.geometry('420x220');app.resizable(False,False);app.configure(bg='#15191e')
status=tk.StringVar(value='Preparando SterakFoodâ€¦')
tk.Label(app,text='SterakFood',font=('Segoe UI',25,'bold'),fg='#ff7900',bg='#15191e').pack(pady=(20,8))
tk.Label(app,textvariable=status,fg='white',bg='#15191e',font=('Segoe UI',10),wraplength=380).pack(pady=5)
children=[]; log=None; opened=False; start_time=time.monotonic()
def stop():
    for proc in reversed(children):
        if proc.poll() is None:proc.terminate()
    for proc in reversed(children):
        try:proc.wait(timeout=3)
        except subprocess.TimeoutExpired:proc.kill()
    if log:log.close()
    app.destroy()
def show():webbrowser.open(URL)
def openlog():
    if logpath.exists():os.startfile(str(logpath))
btn=tk.Button(app,text='Abrir SterakFood',command=show,state='disabled');btn.pack(pady=6)
tk.Button(app,text='Ver diagnÃ³stico',command=openlog).pack()
app.protocol('WM_DELETE_WINDOW',stop)
def tick():
    global opened
    if children and children[0].poll() is not None:
        status.set('El servidor se detuvo. RevisÃ¡ el diagnÃ³stico.');btn.config(state='disabled');return
    if not opened and port_open(PORT):
        opened=True;status.set('SterakFood estÃ¡ funcionando.');btn.config(state='normal');show()
    elif not opened and time.monotonic()-start_time>30:
        status.set('El servidor todavÃ­a no responde. RevisÃ¡ el diagnÃ³stico.');return
    elif opened and any(p.poll() is not None for p in children[1:]):status.set('Servidor activo; un servicio auxiliar se detuvo. RevisÃ¡ el diagnÃ³stico.')
    app.after(1000,tick)
def start():
    global log
    if port_open(PORT):status.set('Puerto ocupado. CerrÃ¡ la instancia anterior antes de iniciar.');return
    try:
        log=logpath.open('ab');env=os.environ.copy();env['DJANGO_SETTINGS_MODULE']='SisPedidos.settings_desktop'
        exe=Path(sys.executable).with_name('python.exe');exe=str(exe if exe.exists() else Path(sys.executable))
        for args in (['runserver',f'127.0.0.1:{PORT}','--noreload'],['desktop_sync_loop'],['desktop_print_loop'],['desktop_outbox_loop'],['desktop_mesas_sync_loop']):
            children.append(subprocess.Popen([exe,str(ROOT/'manage.py'),*args],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
        tick()
    except Exception as e:status.set('No se pudo iniciar: '+str(e));messagebox.showerror('SterakFood',str(e))
app.after(100,start);app.mainloop()
