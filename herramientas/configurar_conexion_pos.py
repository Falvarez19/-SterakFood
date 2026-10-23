"""Vincula la PC sin mostrar la clave en CMD ni subirla a Git."""
from pathlib import Path
import json
import os
import tkinter as tk
from tkinter import messagebox
BASE=Path(__file__).resolve().parent.parent
TARGET=BASE/'datos_locales'/'sync_pos_config.json'
def guardar():
    valor=clave.get().strip()
    if len(valor)<32 or '\n' in valor or '\r' in valor:
        messagebox.showerror('Clave incorrecta','Usá la misma clave SM_POS_PUSH_TOKEN de Render (mínimo 32 caracteres).')
        return
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    tmp=TARGET.with_suffix('.tmp')
    try:
        tmp.write_text(json.dumps({'token':valor}),encoding='utf-8')
        os.replace(tmp,TARGET)
        messagebox.showinfo('Vinculación preparada','Clave guardada en datos_locales. Cerrá y volvé a abrir San Martín POS para iniciar la sincronización. No subas esta carpeta a Git.')
        ventana.destroy()
    except OSError as ex:messagebox.showerror('Error','No se pudo guardar: '+str(ex))
ventana=tk.Tk();ventana.title('San Martín — Vincular Render');ventana.geometry('475x210');ventana.resizable(False,False)
tk.Label(ventana,text='Vincular San Martín a Render',font=('Segoe UI',14,'bold')).pack(pady=(18,7))
tk.Label(ventana,text='Pegá SM_POS_PUSH_TOKEN (el mismo que configuraste en Render).').pack(pady=4)
clave=tk.Entry(ventana,width=56,show='•');clave.pack(pady=8);clave.focus_set()
tk.Button(ventana,text='Guardar clave de vinculación',command=guardar).pack(pady=13)
ventana.mainloop()
