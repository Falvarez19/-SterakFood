import time
import requests
import winsound
from escpos.printer import Win32Raw

URL_PENDIENTES = "https://buffetclubsm.com.ar/api/pedidos-pendientes/"
URL_MARCAR = "https://buffetclubsm.com.ar/api/marcar-impreso/"
NOMBRE_IMPRESORA_WINDOWS = "FACTURA_PYTHON"

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

def imprimir_ticket(impresora, pedido, tipo_ticket, items):
    # 1. ENCABEZADO Y HORA
    impresora.set(align='center', font='a', bold=True, double_height=True, double_width=True)
    impresora.text(f"--- {tipo_ticket} ---\n")
    impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
    impresora.text(f"Hora: {pedido.get('hora', '')} hs\n")
    impresora.set(bold=False)
    impresora.text("--------------------------------\n")
    
    # 2. INFO DEL CLIENTE
    entrega = str(pedido.get('entrega', '')).lower()
    cliente = str(pedido.get('cliente', '')).upper()
    
    if entrega == 'mesa':
        impresora.set(align='center', font='a', bold=True)
        impresora.text("LLEVAR A:\n")
        impresora.set(align='center', bold=True, double_height=True, double_width=True)
        impresora.text(f"MESA {pedido.get('mesa', '?')}\n")
        impresora.text(f"{cliente}\n")
    else:
        impresora.set(align='center', font='a', bold=True)
        impresora.text("RETIRO POR MOSTRADOR\n")
        impresora.set(align='center', bold=True, double_height=True, double_width=True)
        impresora.text(f"{cliente}\n")
    
    impresora.set(align='left', font='a', bold=False)
    impresora.text("--------------------------------\n")
    
    # 3. IMPRESIÓN DE PRODUCTOS
    for item in items:
        nombre_crudo = item['nombre']
        if "(" in nombre_crudo and ")" in nombre_crudo:
            partes = nombre_crudo.split("(")
            plato_principal = partes[0].strip()
            opciones_texto = partes[1].replace(")", "").strip()
            
            impresora.set(align='left', font='a', bold=True)
            impresora.text(f"{item['cantidad']}x {plato_principal}\n")
            
            impresora.set(align='left', font='b', bold=False)
            lista_opciones = opciones_texto.split(" | ")
            for opcion in lista_opciones:
                impresora.text(f"   -> {opcion}\n")
        else:
            impresora.set(align='left', font='a', bold=True)
            impresora.text(f"{item['cantidad']}x {nombre_crudo}\n")
    
    impresora.set(align='left', font='a', bold=False)
    impresora.text("--------------------------------\n\n\n\n")
    impresora.cut()

def procesar_pedidos():
    print("🎧 Escuchando nuevos pedidos del Buffet...")
    try:
        while True:
            try:
                res = requests.get(URL_PENDIENTES, timeout=10)
                if res.status_code == 200:
                    datos = res.json()
                    if datos.get('status') == 'ok' and datos.get('pedidos'):
                        for pedido in datos['pedidos']:
                            hacer_ruido()
                            try:
                                impresora = Win32Raw(NOMBRE_IMPRESORA_WINDOWS)
                                
                                # 🔥 MAGIA: Imprime 2 tickets si es necesario
                                if len(pedido.get('items_cocina', [])) > 0:
                                    imprimir_ticket(impresora, pedido, "COCINA", pedido['items_cocina'])
                                    
                                if len(pedido.get('items_barra', [])) > 0:
                                    imprimir_ticket(impresora, pedido, "BARRA / CAFE", pedido['items_barra'])
                                    
                                impresora.close()

                                requests.post(f"{URL_MARCAR}{pedido['id']}/", timeout=10)
                                print(f"✅ Pedido #{pedido['id']} impreso y separado.")

                            except Exception as e_impresion:
                                print(f"❌ Error al imprimir: {e_impresion}")
            except Exception as e:
                print(f"❌ Error de conexión: {e}")
            time.sleep(5)
    except KeyboardInterrupt:
        print("\n🛑 Sistema apagado.")

if __name__ == "__main__":
    procesar_pedidos()