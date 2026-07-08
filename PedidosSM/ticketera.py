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
# 🔥 TICKET DE CUENTA IDENTICO A LA FOTO REFERENCIA 🔥
# ====================================================================
def imprimir_ticket_cobro(impresora, pedido):
    # Todo a la izquierda, tipografía estándar, sin altura doble
    impresora.set(align='left', font='a', bold=False, double_height=False, double_width=False)
    
    # 1. Fecha y Hora
    fecha_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    impresora.text(f"Fecha: {fecha_str}\n\n")
    
    # 2. Mesa y Mozo (Negrita)
    impresora.set(bold=True)
    impresora.text(f"MESA: {pedido.get('mesa', '?')} MOZO: CAJA\n")
    impresora.set(bold=False)
    
    # 3. ID de Pedido
    impresora.text(f"#{pedido.get('id', '000000')}\n\n")
    
    # 4. Encabezados de Tabla
    impresora.text("Cant./Precio Unit.  (%IVA)\n")
    
    cabecera_desc = "Descripción [%BI]"
    cabecera_imp = "IMPORTE"
    espacios_cab = ANCHO_TICKET - len(cabecera_desc) - len(cabecera_imp)
    impresora.text(cabecera_desc + (" " * max(1, espacios_cab)) + cabecera_imp + "\n")
    
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 5. Listado de Productos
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
            
        try:
            cant_float = float(cant_str)
        except:
            cant_float = 1.0
            
        # Parseamos el importe total del item
        importe_num = item['subtotal'].replace('$', '').replace(',', '').strip()
        try:
            importe_float = float(importe_num)
        except:
            importe_float = 0.0
            
        # Calculamos precio unitario
        precio_unitario = importe_float / cant_float if cant_float > 0 else 0.0
        
        # --- LÍNEA 1: "3.0000 x 3500.0000     (21.00)" ---
        linea1_izq = f"{cant_float:.4f} x {precio_unitario:.4f}"
        linea1_der = "(21.00)"
        espacios_1 = ANCHO_TICKET - len(linea1_izq) - len(linea1_der)
        impresora.text(linea1_izq + (" " * max(1, espacios_1)) + linea1_der + "\n")
        
        # --- LÍNEA 2: "GASEOSA               10500.00" ---
        importe_str = f"{importe_float:.2f}"
        len_importe = len(importe_str)
        espacio_detalle = ANCHO_TICKET - len_importe - 1
        
        if len(detalle_str) > espacio_detalle:
            # Si el detalle incluye opciones extras y no entra, lo baja un renglón
            lineas_detalle = textwrap.wrap(detalle_str, width=espacio_detalle)
            impresora.text(f"{lineas_detalle[0].ljust(espacio_detalle)} {importe_str}\n")
            for l in lineas_detalle[1:]:
                impresora.text(f"{l}\n") 
        else:
            impresora.text(f"{detalle_str.ljust(espacio_detalle)} {importe_str}\n")
            
    # 6. TOTAL (Negrita y alineado a la derecha sin propina)
    impresora.text("\n")
    total_str = str(pedido.get('total', '0')).replace('$', '').replace(',', '.')
    try: 
        total_float = float(total_str)
    except: 
        total_float = 0.0
        
    impresora.set(bold=True)
    lbl_total = "TOTAL"
    total_format = f"{total_float:.2f}"
    espacios_tot = ANCHO_TICKET - len(lbl_total) - len(total_format)
    impresora.text(lbl_total + (" " * max(1, espacios_tot)) + total_format + "\n")
    
    # Cortar papel limpio
    impresora.set(bold=False)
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
                                    # Cuando tengas la de red, usá: Network(IP_COCINA)
                                    imp_cocina = Win32Raw(IMPRESORA_CAJA)
                                    imprimir_ticket(imp_cocina, pedido, "COCINA", pedido['items_cocina'])
                                    imp_cocina.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Cocina: {e}")
                                    
                            # 🔥 IMPRIME EN BARRA 🔥
                            if len(pedido.get('items_barra', [])) > 0:
                                try:
                                    # Cuando tengas la de red, usá: Network(IP_BARRA)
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