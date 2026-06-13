import time
import requests
import winsound
from escpos.printer import Win32Raw

# Configuración
URL_PENDIENTES = "https://712a-186-136-20-169.ngrok-free.app/api/pedidos-pendientes/"
URL_MARCAR = "https://712a-186-136-20-169.ngrok-free.app/api/marcar-impreso/"
NOMBRE_IMPRESORA_WINDOWS = "FACTURA_PYTHON"

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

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
                                
                                # 1. ENCABEZADO (Letra normal y menos espacio)
                                impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
                                impresora.text("PRIORIDAD!\n")
                                impresora.set(bold=False)
                                impresora.text("--------------------------------\n")
                                
                                # 2. INFORMACIÓN DE ENTREGA
                                entrega = str(pedido.get('entrega', '')).lower()
                                cliente = str(pedido.get('cliente', '')).upper()
                                
                                if entrega == 'mesa':
                                    # Texto de aviso en letra normal
                                    impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
                                    impresora.text("LLEVAR A:\n")
                                    
                                    # MESA Y CLIENTE EN LETRA GIGANTE
                                    impresora.set(align='center', bold=True, double_height=True, double_width=True)
                                    impresora.text(f"MESA {pedido.get('mesa', '?')}\n")
                                    impresora.text(f"{cliente}\n")
                                else:
                                    # Texto de aviso en letra normal
                                    impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
                                    impresora.text("RETIRO POR MOSTRADOR PRIORIDAD\n")
                                    
                                    # CLIENTE EN LETRA GIGANTE
                                    impresora.set(align='center', bold=True, double_height=True, double_width=True)
                                    impresora.text(f"{cliente}\n")
                                
                                # Volvemos a letra normal
                                impresora.set(align='left', font='a', bold=False, double_height=False, double_width=False)
                                impresora.text("--------------------------------\n")
                                
                                # 3. ITEMS (Lógica de Letra Chica para Guarniciones)
                                for item in pedido['items']:
                                    nombre_crudo = item['nombre']
                                    
                                    if "(" in nombre_crudo and ")" in nombre_crudo:
                                        partes = nombre_crudo.split("(")
                                        plato_principal = partes[0].strip()
                                        
                                        tiene_guarnicion = False
                                        if "GUARNICION" in plato_principal or "GUARNICIO" in plato_principal:
                                            tiene_guarnicion = True
                                            plato_principal = plato_principal.replace(" GUARNICION", "").replace(" GUARNICIO", "").strip()
                                            
                                        opciones_texto = partes[1].replace(")", "").strip()
                                        
                                        # Imprimimos el Plato en LETRA NORMAL/NEGRITA
                                        impresora.set(align='left', font='a', bold=True, double_height=False, double_width=False)
                                        impresora.text(f"{item['cantidad']}x {plato_principal}\n")
                                        
                                        # Cambiamos a LETRA CHICA para los agregados
                                        impresora.set(align='left', font='b', bold=False)
                                        if tiene_guarnicion:
                                            impresora.text("   [Con Guarnicion]\n")
                                            
                                        lista_opciones = opciones_texto.split(" | ")
                                        for opcion in lista_opciones:
                                            impresora.text(f"   -> {opcion}\n")
                                            
                                    else:
                                        # Si es un producto simple, sale normal
                                        impresora.set(align='left', font='a', bold=True, double_height=False, double_width=False)
                                        impresora.text(f"{item['cantidad']}x {nombre_crudo}\n")
                                
                                # Final del ticket, sin espacios exagerados
                                impresora.set(align='left', font='a', bold=False)
                                impresora.text("--------------------------------\n\n\n")
                                impresora.cut()
                                impresora.close()

                                requests.post(f"{URL_MARCAR}{pedido['id']}/", timeout=10)
                                print(f"✅ Pedido #{pedido['id']} impreso y enviado a cocina.")

                            except Exception as e_impresion:
                                print(f"❌ Error al imprimir: {e_impresion}")
            except Exception as e:
                print(f"❌ Error de conexión con el servidor: {e}")
            
            time.sleep(5)
            
    except KeyboardInterrupt:
        print("\n🛑 Sistema de impresión apagado. ¡Hasta luego!")

if __name__ == "__main__":
    procesar_pedidos()