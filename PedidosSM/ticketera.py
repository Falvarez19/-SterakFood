import time
import requests
import winsound
import textwrap 
from datetime import datetime
from escpos.printer import Win32Raw, Network 

URL_PENDIENTES = "https://buffetclubsm.com.ar/api/pedidos-pendientes/"
URL_MARCAR = "https://buffetclubsm.com.ar/api/marcar-impreso/"

# ====================================================================
# 🔥 CONFIGURACIÓN MIXTA (USB + RED) 🔥
# ====================================================================
IMPRESORA_CAJA = "FACTURA_PYTHON"
IP_COCINA      = "192.168.0.100" 
IP_BARRA       = "192.168.0.101" 

# Ancho exacto del papel de tu impresora (58mm suele ser 32)
ANCHO_TICKET = 32 

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

# ====================================================================
# TICKET DE COCINA Y BARRA (Mantenemos el formato grande para empleados)
# ====================================================================
def imprimir_ticket(impresora, pedido, tipo_ticket, items):
    impresora.text('\x1b\x40') # 🔥 RESETEA LA MEMORIA DE LA IMPRESORA 🔥
    
    impresora.set(align='center', font='a', bold=True, double_height=True, double_width=False)
    impresora.text(f"--- {tipo_ticket} ---\n")
    impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
    impresora.text(f"Hora: {pedido.get('hora', '')} hs\n")
    impresora.set(bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    entrega = str(pedido.get('entrega', '')).lower()
    cliente = str(pedido.get('cliente', '')).upper()
    
    impresora.set(align='center', font='a', bold=True)
    if entrega == 'mesa':
        impresora.text("LLEVAR A:\n")
        impresora.set(align='center', bold=True, double_height=True, double_width=False)
        impresora.text(f"MESA {pedido.get('mesa', '?')}\n")
    else:
        impresora.text("RETIRO POR MOSTRADOR\n")
        
    impresora.set(align='center', bold=True, double_height=False, double_width=False)
    for linea in textwrap.wrap(cliente, width=ANCHO_TICKET):
        impresora.text(f"{linea}\n")
    
    impresora.set(align='left', font='a', bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    for item in items:
        nombre_crudo = item['nombre']
        if "(" in nombre_crudo and ")" in nombre_crudo:
            partes = nombre_crudo.split("(")
            plato_principal = partes[0].strip()
            opciones_texto = partes[1].replace(")", "").strip()
            
            impresora.set(align='left', font='a', bold=True)
            for linea in textwrap.wrap(f"{item['cantidad']}x {plato_principal}", width=ANCHO_TICKET):
                impresora.text(f"{linea}\n")
            
            impresora.set(align='left', font='b', bold=False)
            lista_opciones = opciones_texto.split(" | ")
            for opcion in lista_opciones:
                for op_linea in textwrap.wrap(f"   -> {opcion}", width=42): 
                    impresora.text(f"{op_linea}\n")
        else:
            impresora.set(align='left', font='a', bold=True)
            for linea in textwrap.wrap(f"{item['cantidad']}x {nombre_crudo}", width=ANCHO_TICKET):
                impresora.text(f"{linea}\n")
    
    if "FALTA PAGAR" in pedido.get('pago', '') or "NO PAGADO" in pedido.get('pago', ''):
        impresora.text("-" * ANCHO_TICKET + "\n")
        impresora.set(align='center', font='a', bold=True)
        impresora.text("EFECTIVO - FALTA PAGAR\n")

    impresora.set(align='left', font='a', bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n\n\n\n")
    impresora.cut()

# ====================================================================
# 🔥 TICKET DE CUENTA SÚPER COMPACTO Y SIN PROPINA 🔥
# ====================================================================
def imprimir_ticket_cobro(impresora, pedido):
    impresora.text('\x1b\x40') # 🔥 RESETEA LA MEMORIA DE LA IMPRESORA 🔥
    
    # Todo a la izquierda, tipografía estándar obligatoria
    impresora.set(align='center', font='a', bold=False, double_height=False, double_width=False)
    
    # 1. Encabezado limpio
    impresora.set(bold=True)
    impresora.text("BUFFET SAN MARTIN\n")
    impresora.set(bold=False)
    
    fecha_str = datetime.now().strftime("%d/%m/%y %H:%M")
    impresora.text(f"{fecha_str} | Pedido #{pedido.get('id', '')}\n")
    impresora.text(f"MESA: {pedido.get('mesa', '?')} | MOZO: CAJA\n")
    
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 2. Cabecera de la tabla
    impresora.set(align='left', bold=True)
    impresora.text("Cant Detalle             Importe\n")
    impresora.set(bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 3. Listado de Productos
    items = pedido.get('items_caja', [])
    for item in items:
        desc = item['descripcion'] 
        
        # Desglosamos cantidad y nombre
        if "x " in desc:
            partes = desc.split("x ", 1)
            cant_str = partes[0].strip()
            detalle_str = partes[1].strip().upper()
        else:
            cant_str = "1"
            detalle_str = desc.upper()
            
        # Formato de cantidad sin ceros inútiles (1.00 -> 1)
        try:
            cant_float = float(cant_str)
            cant_format = f"{cant_float:.0f}" if cant_float.is_integer() else f"{cant_float:.1f}"
        except:
            cant_format = cant_str[:3]
            
        # Parseamos el importe
        importe_num = item['subtotal'].replace('$', '').replace(',', '').strip()
        try:
            importe_str = f"{float(importe_num):.2f}"
        except:
            importe_str = importe_num
            
        len_importe = len(importe_str)
        # Cantidad ocupa 4 espacios, el importe lo suyo, calculamos el medio
        espacio_detalle = ANCHO_TICKET - 4 - 1 - len_importe - 1
        
        if len(detalle_str) > espacio_detalle:
            # Si es largo, lo divide en renglones
            lineas_detalle = textwrap.wrap(detalle_str, width=espacio_detalle)
            impresora.text(f"{cant_format:<4} {lineas_detalle[0].ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            for l in lineas_detalle[1:]:
                impresora.text(f"     {l}\n") 
        else:
            # Si entra, lo pone en una sola línea
            impresora.text(f"{cant_format:<4} {detalle_str.ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            
    # 4. TOTAL Y CIERRE RÁPIDO
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    total_str = str(pedido.get('total', '0')).replace('$', '').replace(',', '.')
    try: 
        total_float = float(total_str)
    except: 
        total_float = 0.0
        
    impresora.set(align='right', bold=True)
    impresora.text(f"TOTAL: $ {total_float:.2f}\n")
    
    impresora.set(align='center', bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    impresora.text("NO VALIDO COMO FACTURA\n")
    
    # Cortar papel limpio
    impresora.text("\n\n\n\n")
    impresora.cut()


# ====================================================================
# BUCLE PRINCIPAL
# ====================================================================
def procesar_pedidos():
    print("🎧 Escuchando nuevos pedidos y cuentas para las impresoras...")
    try:
        while True:
            try:
                res = requests.get(URL_PENDIENTES, timeout=10)
                if res.status_code == 200:
                    datos = res.json()
                    if datos.get('status') == 'ok' and datos.get('pedidos'):
                        for pedido in datos['pedidos']:
                            hacer_ruido()
                            
                            # 🔥 IMPRIME EN COCINA 🔥
                            if len(pedido.get('items_cocina', [])) > 0:
                                try:
                                    imp_cocina = Win32Raw(IMPRESORA_CAJA)
                                    imprimir_ticket(imp_cocina, pedido, "COCINA", pedido['items_cocina'])
                                    imp_cocina.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Cocina: {e}")
                                    
                            # 🔥 IMPRIME EN BARRA 🔥
                            if len(pedido.get('items_barra', [])) > 0:
                                try:
                                    imp_barra = Win32Raw(IMPRESORA_CAJA)
                                    imprimir_ticket(imp_barra, pedido, "BARRA / CAFE", pedido['items_barra'])
                                    imp_barra.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Barra: {e}")
                                    
                            # 🔥 IMPRIME LA CUENTA EN LA CAJA 🔥
                            if pedido.get('imprimir_ticket_cobro'):
                                try:
                                    imp_caja = Win32Raw(IMPRESORA_CAJA)
                                    imprimir_ticket_cobro(imp_caja, pedido)
                                    imp_caja.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Caja USB: {e}")

                            requests.post(f"{URL_MARCAR}{pedido['id']}/", timeout=10)
                            print(f"✅ Pedido/Cuenta #{pedido['id']} procesado y despachado.")

            except Exception as e:
                print(f"❌ Error de conexión: {e}")
            time.sleep(5)
    except KeyboardInterrupt:
        print("\n🛑 Sistema apagado.")

if __name__ == "__main__":
    procesar_pedidos()