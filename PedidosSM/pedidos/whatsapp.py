import requests

# ==========================================
# CONFIGURACIÓN DE GREEN API
# ==========================================
API_URL = "https://7107.api.greenapi.com"
ID_INSTANCE = "7107648073"
# REEMPLAZA LOS ASTERISCOS CON EL TOKEN REAL DE TU PANEL
API_TOKEN = "8f6a296ff1554db0b8c5daaa8fcd14170e50cd11c0d24980bc" 

def _enviar_mensaje_green_api(telefono_cliente, mensaje_texto):
    """
    Función maestra para enviar mensajes por Green API.
    """
    # 1. Limpiamos el número de símbolos, espacios y signos +
    num_limpio = str(telefono_cliente).replace("+", "").replace(" ", "").replace("-", "").strip()
    
    # 2. Si el cliente puso un 0 adelante (ej: 011), se lo sacamos
    if num_limpio.startswith("0"):
        num_limpio = num_limpio[1:]
        
    # 3. Green API necesita que el chat ID termine en @c.us
    chat_id = f"{num_limpio}@c.us"

    # 4. Armamos la URL exacta
    url = f"{API_URL}/waInstance{ID_INSTANCE}/sendMessage/{API_TOKEN}"

    # 5. Preparamos los datos
    payload = {
        "chatId": chat_id,
        "message": mensaje_texto
    }
    
    headers = {
        'Content-Type': 'application/json'
    }

    # 6. Disparamos el mensaje
    try:
        response = requests.post(url, json=payload, headers=headers)
        if response.status_code == 200:
            print(f"✅ Green API: Mensaje enviado con éxito a {chat_id}")
            return True
        else:
            print(f"❌ Error en Green API ({response.status_code}): {response.text}")
            return False
    except Exception as e:
        print(f"❌ Falló la conexión con Green API: {e}")
        return False

# ==========================================
# DISPARADORES PARA TUS VIEWS.PY
# ==========================================

def notificar_nuevo_pedido(telefono_cliente, nombre_cliente, total):
    texto = (
        f"¡Hola {nombre_cliente}! 👋\n\n"
        f"Recibimos tu pedido en el Buffet San Martín.\n"
        f"El total es de ${total}.\n\n"
        f"👨‍🍳 Ya lo estamos preparando. Te avisamos por acá cuando esté listo."
    )
    return _enviar_mensaje_green_api(telefono_cliente, texto)


def notificar_pago_procesado(telefono_cliente, nombre_cliente, pedido_id):
    texto = (
        f"¡Pago confirmado, {nombre_cliente}! ✅\n\n"
        f"Tu pedido #{pedido_id} ya ingresó a la cocina. "
        f"Te avisamos apenas puedas venir a buscarlo."
    )
    return _enviar_mensaje_green_api(telefono_cliente, texto)


def notificar_pedido_listo(telefono_cliente, nombre_cliente, pedido_id, tipo_entrega):
    texto = (
        f"¡Tu pedido #{pedido_id} está LISTO! 🚀\n\n"
        f"{nombre_cliente}, {tipo_entrega}\n\n"
        f"¡Que lo disfrutes! 🍔🥤"
    )
    return _enviar_mensaje_green_api(telefono_cliente, texto)


def notificar_pedido_cancelado(telefono_cliente, nombre_cliente, pedido_id):
    texto = (
        f"Hola {nombre_cliente}.\n\n"
        f"Te informamos que tu pedido #{pedido_id} ha sido cancelado ❌.\n"
        f"Si hubo algún problema, por favor acercate al mostrador del buffet."
    )
    return _enviar_mensaje_green_api(telefono_cliente, texto)