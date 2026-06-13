import requests
import json

# ==========================================
# CONFIGURACIÓN DE CREDENCIALES DE META API
# ==========================================
ID_NUMERO_TELEFONO = "1206556605869056" 
TOKEN_META = "EAATYfBvmUkEBRq5niEZB72E9oEeKLCAfe3Jo0J5WheMAOZC0iyR12uqvIIsbRVC2ckxcEKl7XSjxJNzFQqeuoIgwma3yMLP7QOi8zeOD3Uu0ycyKfqLZCd9b6MuBjBcQuR87aZBa4HO6dlkVpgksO6OZBUSDhrfJJlr8rggnzG2X667CxyWps33Dhya1r0ZBiZC0EX1AOd2x7RhMWsueq7saBhqcDMwu0JxcGbFcRm4uqYj7XhDMZASlHqZAA5JuJJvjQhBoMHSaEZBfuQHjvRqWVA7RA0SwZDZD" 
URL_BASE = f"https://graph.facebook.com/v19.0/{ID_NUMERO_TELEFONO}/messages"

def _enviar_plantilla(telefono_cliente, nombre_plantilla, parametros):
    """
    Función maestra: Golpea la API usando Plantillas (Templates) y le inyecta las variables.
    """
    # 1. Limpieza básica
    num_limpio = telefono_cliente.replace("+", "").replace(" ", "").replace("-", "").strip()
    if num_limpio.startswith("0"):
        num_limpio = num_limpio[1:]

    # (Dejamos la limpieza del 9 comentada. Asumimos que mandás el número listo ej: 54911...)
    # if num_limpio.startswith("549"):
    #     num_limpio = num_limpio.replace("549", "54", 1)

    # 2. Armamos la lista de variables para Meta (convirtiendo todo a texto por las dudas)
    parameters_list = [{"type": "text", "text": str(param)} for param in parametros]

    # 3. JSON con la nueva estructura de "template"
    payload = {
        "messaging_product": "whatsapp",
        "to": num_limpio,
        "type": "template",
        "template": {
            "name": nombre_plantilla,
            "language": {
                "code": "es_AR" # Coincide con el "Spanish (ARG)" de tu captura
            },
            "components": [
                {
                    "type": "body",
                    "parameters": parameters_list
                }
            ]
        }
    }

    headers = {
        "Authorization": f"Bearer {TOKEN_META}",
        "Content-Type": "application/json"
    }

    try:
        respuesta = requests.post(URL_BASE, headers=headers, json=payload)
        if respuesta.status_code in [200, 201]:
            print(f"✅ Meta API: Plantilla '{nombre_plantilla}' enviada con éxito a {num_limpio}")
            return True
        else:
            print(f"❌ Error de Meta API al enviar a {num_limpio} (Status {respuesta.status_code}): {respuesta.text}")
            return False
    except Exception as e:
        print(f"❌ Falló la conexión con los servidores de Meta: {e}")
        return False

# ==========================================
# DISPARADORES PARA USAR EN TUS VIEWS.PY
# ==========================================

def notificar_nuevo_pedido(telefono_cliente, nombre_cliente, total):
    # Variables de Meta: {{1}} = Nombre, {{2}} = Total
    return _enviar_plantilla(telefono_cliente, "pedido_recibido", [nombre_cliente, total])

def notificar_pago_procesado(telefono_cliente, nombre_cliente, pedido_id):
    # Variables de Meta: {{1}} = Nombre, {{2}} = Pedido ID
    return _enviar_plantilla(telefono_cliente, "pago_procesado", [nombre_cliente, pedido_id])

def notificar_pedido_listo(telefono_cliente, nombre_cliente, pedido_id, tipo_entrega):
    # Variables de Meta: {{1}} = Nombre, {{2}} = Pedido ID, {{3}} = Texto de entrega
    # Ejemplo de tipo_entrega: "Podés pasar a retirarlo por el mostrador." o "Te lo llevamos a la Mesa 4."
    return _enviar_plantilla(telefono_cliente, "pedido_listo", [nombre_cliente, pedido_id, tipo_entrega])

def notificar_pedido_cancelado(telefono_cliente, nombre_cliente, pedido_id):
    # Variables de Meta: {{1}} = Nombre, {{2}} = Pedido ID
    return _enviar_plantilla(telefono_cliente, "pedido_cancelado", [nombre_cliente, pedido_id])