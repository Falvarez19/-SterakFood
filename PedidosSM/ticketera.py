import time
import requests
import winsound
import textwrap 
from datetime import datetime
from escpos.printer import Win32Raw

URL_PENDIENTES = "https://buffetclubsm.com.ar/api/pedidos-pendientes/"
URL_MARCAR = "https://buffetclubsm.com.ar/api/marcar-impreso/"

# ====================================================================
# 🔥 CONFIGURACIÓN DE IMPRESORAS INDEPENDIENTES 🔥
# ====================================================================
IMPRESORA_CAJA   = "FACTURA_PYTHON"
IMPRESORA_COCINA = "FACTURA_PYTHON" 
IMPRESORA_BARRA  = "FACTURA_PYTHON"

# Ancho exacto del papel de tu impresora para calcular los márgenes
ANCHO_TICKET = 32 

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

# ====================================================================
# TICKET DE COCINA Y BARRA (Interno)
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
# 🔥 NUEVO TICKET DE CUENTA ESTILO RESTAURANTE (FOTO) 🔥
# ====================================================================
def imprimir_ticket_cobro(impresora, pedido):
    # 1. Encabezado limpio
    impresora.set(align='center', font='a', bold=False, double_height=False, double_width=False)
    impresora.text("BUFFET SAN MARTIN\n")
    impresora.text("Club San Martin, C.A.B.A.\n")
    
    fecha_str = datetime.now().strftime("%d-%m-%y")
    impresora.text(f"{fecha_str} Comp.Interno N: {pedido.get('id', '')}\n")
    
    # 2. Datos de cliente (limpiamos notas para que no ocupe espacio)
    cliente_corto = str(pedido.get('cliente', '')).upper()
    if "(NOTA:" in cliente_corto:
        cliente_corto = cliente_corto.split("(NOTA:")[0].strip()
        
    impresora.set(bold=True)
    impresora.text(f"Mozo: Caja   Mesa: {pedido.get('mesa', '?')}\n")
    impresora.set(bold=False)
    
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 3. Cabecera de la tabla
    impresora.set(align='left')
    impresora.text("Cant. Detalle            Importe\n")
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 4. Cálculo matemático para tabular cada producto
    items = pedido.get('items_caja', [])
    for item in items:
        desc = item['descripcion'] 
        # Separamos el "1x " del nombre del plato
        if "x " in desc:
            partes = desc.split("x ", 1)
            cant_str = partes[0].strip()
            detalle_str = partes[1].strip().upper()
        else:
            cant_str = "1"
            detalle_str = desc.upper()
            
        # Formateamos la cantidad para que diga "1.00"
        try:
            cant_format = f"{float(cant_str):.2f}" 
        except:
            cant_format = cant_str[:4].ljust(4)
            
        # Formateamos el importe para alinear a la derecha
        importe_num = item['subtotal'].replace('$', '').replace(',', '').strip()
        try:
            importe_str = f"{float(importe_num):.2f}"
        except:
            importe_str = importe_num
            
        len_importe = max(7, len(importe_str))
        
        # Calculamos cuánto espacio nos sobra para el nombre del plato
        espacio_detalle = ANCHO_TICKET - 5 - len_importe - 2 
        
        # Si el nombre es muy largo, lo dividimos en líneas
        if len(detalle_str) > espacio_detalle:
            lineas_detalle = textwrap.wrap(detalle_str, width=espacio_detalle)
            impresora.text(f"{cant_format[:5]:<5} {lineas_detalle[0].ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            for l in lineas_detalle[1:]:
                impresora.text(f"      {l}\n") # Margen de 6 espacios para alinear abajo del nombre
        else:
            impresora.text(f"{cant_format[:5]:<5} {detalle_str.ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    # 5. Totales y Propina
    total_str = str(pedido.get('total', '0')).replace('$', '').replace(',', '.')
    try: total_float = float(total_str)
    except: total_float = 0.0
        
    propina = total_float * 0.10
    total_propina = total_float + propina
    
    impresora.set(align='right', font='a', bold=True)
    impresora.text(f"$ {total_float:.2f}\n")
    
    # 6. Pie de ticket y disclaimer
    impresora.set(align='center', font='a', bold=False)
    impresora.text("*" * ANCHO_TICKET + "\n")
    impresora.text("COMPROBANTE NO FISCAL,\n")
    impresora.text("NO VALIDO COMO FACTURA!\n")
    impresora.text("*" * ANCHO_TICKET + "\n")
    
    impresora.set(align='left')
    impresora.text(f"Propina sug. 10%:      $ {propina:.2f}\n")
    impresora.set(bold=True)
    impresora.text(f"Total c/ propina:      $ {total_propina:.2f}\n")
    
    impresora.text("\n.\n.\n\n\n")
    impresora.cut()


# ====================================================================
# BUCLE PRINCIPAL
# ====================================================================
def procesar_pedidos():
    print("🎧 Escuchando nuevos pedidos y cuentas para las 3 impresoras...")
    try:
        while True:
            try:
                res = requests.get(URL_PENDIENTES, timeout=10)
                if res.status_code == 200:
                    datos = res.json()
                    if datos.get('status') == 'ok' and datos.get('pedidos'):
                        for pedido in datos['pedidos']:
                            hacer_ruido()
                            
                            # COCINA
                            if len(pedido.get('items_cocina', [])) > 0:
                                try:
                                    imp_cocina = Win32Raw(IMPRESORA_COCINA)
                                    imprimir_ticket(imp_cocina, pedido, "COCINA", pedido['items_cocina'])
                                    imp_cocina.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Cocina: {e}")
                                    
                            # BARRA
                            if len(pedido.get('items_barra', [])) > 0:
                                try:
                                    imp_barra = Win32Raw(IMPRESORA_BARRA)
                                    imprimir_ticket(imp_barra, pedido, "BARRA / CAFE", pedido['items_barra'])
                                    imp_barra.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Barra: {e}")
                                    
                            # 🔥 CUENTA (TICKET FORMATEADO) 🔥
                            if pedido.get('imprimir_ticket_cobro'):
                                try:
                                    imp_caja = Win32Raw(IMPRESORA_CAJA)
                                    imprimir_ticket_cobro(imp_caja, pedido)
                                    imp_caja.close()
                                except Exception as e:
                                    print(f"❌ Error Impresora Caja: {e}")

                            # Limpiar cola del servidor
                            requests.post(f"{URL_MARCAR}{pedido['id']}/", timeout=10)
                            print(f"✅ Pedido/Cuenta #{pedido['id']} procesado correctamente en sus sectores.")

            except Exception as e:
                print(f"❌ Error de conexión: {e}")
            time.sleep(5)
    except KeyboardInterrupt:
        print("\n🛑 Sistema apagado.")

if __name__ == "__main__":
    procesar_pedidos()