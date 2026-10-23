import os
import json
import hashlib
import sys
import ctypes
import time
# Diagnóstico solo en modo dual. No crear múltiples instancias ni mostrar secretos.
if os.environ.get('SM_TICKETERA_DUAL_PRUEBA') == '1':
    try:
        _log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'datos_locales', 'logs')
        os.makedirs(_log_dir, exist_ok=True)
        _salida = open(os.path.join(_log_dir, 'ticketera_dual.log'), 'a', encoding='utf-8', buffering=1)
        sys.stdout = _salida
        sys.stderr = _salida
        print('--- Arranque de ticketera dual: '+time.strftime('%Y-%m-%d %H:%M:%S')+' ---', flush=True)
    except OSError:
        pass
import requests
import winsound
import textwrap 
import threading 
from datetime import datetime
from escpos.printer import Win32Raw, Network 
from PIL import Image, ImageDraw 
import pystray 

BASE_URL = os.environ.get("TICKETERA_BASE_URL", "https://buffetclubsm.com.ar").rstrip("/")
URL_PENDIENTES = f"{BASE_URL}/api/pedidos-pendientes/"
URL_MARCAR = f"{BASE_URL}/api/marcar-impreso/"
URL_TICKETS_CUENTA = f"{BASE_URL}/api/tickets-cuenta-pendientes/"
URL_MARCAR_CUENTA = f"{BASE_URL}/api/marcar-ticket-cuenta-impreso/"
TICKETERA_PRINT_TOKEN = os.environ.get('TICKETERA_PRINT_TOKEN', '').strip()
# Prueba v164: opcionalmente leer ambos orígenes desde UNA SOLA ticketera.
# Desactivado por defecto para conservar el comportamiento actualmente funcional.
SM_TICKETERA_DUAL_PRUEBA = os.environ.get('SM_TICKETERA_DUAL_PRUEBA') == '1'
SM_TICKETERA_LOCAL_URL = os.environ.get('SM_TICKETERA_LOCAL_URL', 'http://127.0.0.1:8080').rstrip('/')


NOMBRE_RESTAURANTE = os.environ.get("RESTAURANT_NAME", "BUFFET SAN MARTÍN").strip() or "BUFFET SAN MARTÍN"
IMPRESORA_CAJA = os.environ.get("IMPRESORA_CAJA", "FACTURA_PYTHON")
IP_COCINA = os.environ.get("IP_COCINA", "192.168.200.250")
IP_BARRA = os.environ.get("IP_BARRA", "192.168.200.198")
ANCHO_TICKET = int(os.environ.get("ANCHO_TICKET", "32")) 

# Sin editar este archivo: configuración desde el panel con clave privada por PC.
ARCHIVO_CONFIG_IMPRESORAS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           'datos_locales', 'impresoras_config.json')
_PROXIMA_CONSULTA_CONFIG = 0
_ARCHIVO_IMPRESORAS_CACHE = os.path.join(os.path.dirname(ARCHIVO_CONFIG_IMPRESORAS), 'impresoras_ultima_config.json')

def _validar_destinos_remotos(c):
    import ipaddress
    caja = str(c['caja_windows']).strip()
    ips = [str(c['ip_cocina']).strip(), str(c['ip_barra']).strip()]
    ancho = int(c['ancho_ticket'])
    if not caja or len(caja) > 120 or any(ord(ch) < 32 for ch in caja):
        raise ValueError('Nombre de caja inválido')
    for ip in ips:
        d = ipaddress.ip_address(ip)
        if d.version != 4 or not (d.is_private or d.is_link_local):
            raise ValueError('IP de impresora no permitida')
    if ancho not in (32, 42, 48):
        raise ValueError('Ancho no permitido')
    return caja, ips[0], ips[1], ancho

def _cargar_ultima_config_impresoras():
    global IMPRESORA_CAJA, IP_COCINA, IP_BARRA, ANCHO_TICKET
    try:
        with open(_ARCHIVO_IMPRESORAS_CACHE, 'r', encoding='utf-8') as f:
            c = json.load(f)
        IMPRESORA_CAJA, IP_COCINA, IP_BARRA, ANCHO_TICKET = _validar_destinos_remotos(c)
    except (FileNotFoundError, ValueError, KeyError, TypeError, OSError):
        pass

_cargar_ultima_config_impresoras()

def _actualizar_impresoras_desde_panel():
    global _PROXIMA_CONSULTA_CONFIG, IMPRESORA_CAJA, IP_COCINA, IP_BARRA, ANCHO_TICKET
    if time.monotonic() < _PROXIMA_CONSULTA_CONFIG:
        return
    _PROXIMA_CONSULTA_CONFIG = time.monotonic() + 30
    if not os.path.exists(ARCHIVO_CONFIG_IMPRESORAS):
        return  # Sin vinculación: usar la configuración original funcional.
    try:
        with open(ARCHIVO_CONFIG_IMPRESORAS,'r',encoding='utf-8-sig') as f:
            credenciales=json.load(f)
        token=credenciales.get('token','')
        servidor=str(credenciales.get('servidor',BASE_URL)).rstrip('/')
        if len(token)<32 or not servidor.startswith('https://'):
            raise ValueError('Clave o servidor inválido; usá el archivo descargado desde Render')
        respuesta=requests.get(servidor+'/api/ticketera/configuracion/',
                   headers={'X-Config-Impresora-Token': token},timeout=7)
        respuesta.raise_for_status()
        datos=respuesta.json()
        if datos.get('status')!='ok':
            raise ValueError('El servidor no confirmó la configuración')
        c=datos['configuracion']
        cambios=_validar_destinos_remotos(c)
        anteriores=(IMPRESORA_CAJA,IP_COCINA,IP_BARRA,ANCHO_TICKET)
        IMPRESORA_CAJA, IP_COCINA, IP_BARRA, ANCHO_TICKET=cambios
        # Reutilizar ajustes cuando se reinicie sin internet. No almacenar tokens en caché.
        try:
            os.makedirs(os.path.dirname(_ARCHIVO_IMPRESORAS_CACHE), exist_ok=True)
            cache_tmp = _ARCHIVO_IMPRESORAS_CACHE + '.tmp'
            with open(cache_tmp, 'w', encoding='utf-8') as f:
                json.dump({'caja_windows':cambios[0],'ip_cocina':cambios[1],
                           'ip_barra':cambios[2],'ancho_ticket':cambios[3]},f)
            os.replace(cache_tmp,_ARCHIVO_IMPRESORAS_CACHE)
        except OSError as e:
            print('Aviso: no se pudo guardar último ajuste de impresoras: '+str(e), flush=True)
        if cambios!=anteriores:
            print('Impresoras actualizadas desde el Panel San Martín: caja='+IMPRESORA_CAJA+
                  ', cocina='+IP_COCINA+', barra='+IP_BARRA,flush=True)
    except Exception as e:
        # Nunca bloquear impresión por no poder leer Render: conservar ajustes previos.
        print('Aviso configuración impresoras: '+str(e)+'; se mantiene última configuración.',flush=True)

# Variable global para prender/apagar
sistema_activo = True

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

def imprimir_ticket(impresora, pedido, tipo_ticket, items):
    impresora.text('\x1b\x40') 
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

def imprimir_ticket_cobro(impresora, pedido):
    impresora.text('\x1b\x40') 
    impresora.set(align='center', font='a', bold=False, double_height=False, double_width=False)
    
    impresora.set(bold=True)
    impresora.text(NOMBRE_RESTAURANTE.upper() + "\n")
    impresora.set(bold=False)
    
    fecha_str = datetime.now().strftime("%d/%m/%y %H:%M")
    impresora.text(f"{fecha_str} | Pedido #{pedido.get('id', '')}\n")
    mozo = pedido.get('mozo') or 'CAJA'
    impresora.text(f"MESA: {pedido.get('mesa', '?')} | MOZO: {mozo}\n")
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    impresora.set(align='left', bold=True)
    impresora.text("Cant Detalle             Importe\n")
    impresora.set(bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    items = pedido.get('items_caja', [])
    for item in items:
        desc = item['descripcion'] 
        if "x " in desc:
            partes = desc.split("x ", 1)
            cant_str = partes[0].strip()
            detalle_str = partes[1].strip().upper()
        else:
            cant_str = "1"
            detalle_str = desc.upper()
            
        try:
            cant_float = float(cant_str)
            cant_format = f"{cant_float:.0f}" if cant_float.is_integer() else f"{cant_float:.1f}"
        except:
            cant_format = cant_str[:3]
            
        importe_num = item['subtotal'].replace('$', '').replace(',', '').strip()
        try: importe_str = f"{float(importe_num):.2f}"
        except: importe_str = importe_num
            
        len_importe = len(importe_str)
        espacio_detalle = ANCHO_TICKET - 4 - 1 - len_importe - 1
        
        if len(detalle_str) > espacio_detalle:
            lineas_detalle = textwrap.wrap(detalle_str, width=espacio_detalle)
            impresora.text(f"{cant_format:<4} {lineas_detalle[0].ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            for l in lineas_detalle[1:]:
                impresora.text(f"     {l}\n") 
        else:
            impresora.text(f"{cant_format:<4} {detalle_str.ljust(espacio_detalle)} {importe_str:>{len_importe}}\n")
            
    impresora.text("-" * ANCHO_TICKET + "\n")
    
    total_str = str(pedido.get('total', '0')).replace('$', '').replace(',', '.')
    try: total_float = float(total_str)
    except: total_float = 0.0
        
    # 🔥 LÓGICA DE DESCUENTO 10% EFECTIVO (Sábado/Domingo 12-15hs) 🔥
    es_efectivo = "EFECTIVO" in str(pedido.get('pago', '')).upper()
    ahora = datetime.now()
    es_finde = ahora.weekday() in [5, 6]
    es_horario = 12 <= ahora.hour < 15
    
    if es_efectivo and es_finde and es_horario:
        descuento = total_float * 0.10
        total_final = total_float - descuento
        
        impresora.set(align='right', bold=False)
        impresora.text(f"SUBTOTAL: $ {total_float:.2f}\n")
        impresora.text(f"DESC. 10% EFECTIVO: -$ {descuento:.2f}\n")
        impresora.set(bold=True)
        impresora.text(f"TOTAL A PAGAR: $ {total_final:.2f}\n")
    else:
        impresora.set(align='right', bold=True)
        impresora.text(f"TOTAL: $ {total_float:.2f}\n")
    
    impresora.set(align='center', bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n")
    impresora.text("NO VALIDO COMO FACTURA\n")
    impresora.text("\n\n\n\n")
    impresora.cut()



# Comprobante no fiscal. Este camino no toca ventas, caja ni saldo contable.
def imprimir_ticket_deuda(impresora, comprobante):
    def moneda(numero):
        try: return '$ ' + f'{float(numero):.2f}'
        except (TypeError, ValueError): return '$ 0.00'

    def linea_etiqueta(etiqueta, numero):
        valor = moneda(numero)
        espacio = max(1, ANCHO_TICKET - len(etiqueta) - len(valor))
        impresora.text(etiqueta + ' ' * espacio + valor + '\n')

    impresora.text('\x1b\x40')
    impresora.set(align='center', font='a', bold=True, double_height=False, double_width=False)
    impresora.text(NOMBRE_RESTAURANTE.upper() + '\n')
    estado = comprobante.get('tipo') == 'estado'
    impresora.text(('ESTADO DE CUENTA' if estado else 'COMPROBANTE CUENTA CORRIENTE') + '\n')
    impresora.set(bold=False)
    impresora.text(str(comprobante.get('fecha', '')) + '\n')
    impresora.text('COMPROBANTE NO FISCAL\n')
    impresora.text('-' * ANCHO_TICKET + '\n')
    for linea in textwrap.wrap('CLIENTE: ' + str(comprobante.get('cliente', '')), width=ANCHO_TICKET):
        impresora.text(linea + '\n')
    if comprobante.get('mesa'):
        impresora.text('MESA: ' + str(comprobante['mesa'])[:12] + '\n')
    if comprobante.get('mozo'):
        for linea in textwrap.wrap('MOZO: ' + str(comprobante['mozo']), width=ANCHO_TICKET):
            impresora.text(linea + '\n')
    impresora.text('-' * ANCHO_TICKET + '\n')
    if estado: impresora.text('ULTIMOS MOVIMIENTOS\n')
    else: impresora.text('DETALLE DEL CONSUMO\n')
    for item in comprobante.get('items', []):
        cant = str(item.get('cantidad', 1))
        nombre = str(item.get('nombre', ''))
        importe = moneda(item.get('subtotal', 0))
        for linea in textwrap.wrap(cant + 'x ' + nombre, width=ANCHO_TICKET) or ['']:
            impresora.text(linea + '\n')
        impresora.set(align='right',bold=False)
        impresora.text(importe + '\n')
        impresora.set(align='left', bold=False)
    impresora.text('-' * ANCHO_TICKET + '\n')
    if not estado:
        impresora.set(bold=True)
        linea_etiqueta('CONSUMO A CUENTA:', comprobante.get('total', 0))
        impresora.set(bold=False)
        anterior = float(comprobante.get('saldo_anterior') or 0)
        if anterior >= 0:
            linea_etiqueta('A FAVOR ANTES:', anterior)
        else:
            linea_etiqueta('DEUDA ANTERIOR:', -anterior)
    saldo = float(comprobante.get('saldo_posterior') or 0)
    impresora.set(bold=True)
    if saldo > 0: linea_etiqueta('SALDO A FAVOR:', saldo)
    elif saldo < 0: linea_etiqueta('DEUDA TOTAL:', -saldo)
    else: impresora.text('SALDO AL DIA: $ 0.00\n')
    impresora.set(align='center', bold=False)
    impresora.text('-' * ANCHO_TICKET + '\n')
    impresora.text('NO VALIDO COMO FACTURA\n')
    impresora.text('Documento informativo\n\n\n')
    impresora.cut()


# Seguridad de impresion: conservar confirmaciones por destino en un archivo local.
# Asi, si la impresora de barra esta apagada, no se reimprime cocina cada 5 segundos.
# Estado "enviando": hubo un intento cuyo resultado puede ser ambiguo; requiere
# revision manual antes de reintentarlo. No se confirma el pedido en Render.
ESTADO_IMPRESION = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "datos_locales", "ticketera_estado_impresion.json")


def _estado_leer():
    if not os.path.isfile(ESTADO_IMPRESION):
        return {}
    with open(ESTADO_IMPRESION, "r", encoding="utf-8") as archivo:
        datos = json.load(archivo)
    if not isinstance(datos, dict):
        raise ValueError("Estado de impresion corrupto: se detuvo para evitar duplicados")
    return datos


def _estado_guardar(datos):
    carpeta = os.path.dirname(ESTADO_IMPRESION)
    os.makedirs(carpeta, exist_ok=True)
    temporal = ESTADO_IMPRESION + ".tmp"
    with open(temporal, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, ensure_ascii=False, indent=1)
        archivo.flush()
        os.fsync(archivo.fileno())
    os.replace(temporal, ESTADO_IMPRESION)


def _clave(trabajo, tipo):
    # Incluir informacion del pedido para no confundir ids reutilizados.
    texto = json.dumps([tipo, trabajo], sort_keys=True, ensure_ascii=False, default=str)
    return tipo + ":" + hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _imprimir_solo_una_vez(estado, clave, destino, abrir, imprimir):
    paso = estado.get(clave, {}).get(destino)
    if paso == "ok":
        return True
    if paso == "enviando":
        print("REVISION NECESARIA: el trabajo " + clave[:22] +
              " tiene una impresion de " + destino + " con resultado incierto. "
              "Revisar el papel antes de reintentar. No se marca impreso.", flush=True)
        return False
    impresora = None
    try:
        impresora = abrir()  # Si no conecta, aun se puede reintentar con seguridad.
    except Exception as e:
        print("No se pudo conectar a " + destino + ": " + str(e), flush=True)
        return False
    # Desde que empezamos a enviar bytes, el resultado podria ser ambiguo.
    # Si se corta energia en medio, no duplicar automaticamente.
    try:
        estado.setdefault(clave, {})[destino] = "enviando"
        _estado_guardar(estado)
    except Exception as e:
        try:
            impresora.close()
        except Exception:
            pass
        print("No se guardo el estado de impresion: " + str(e), flush=True)
        return False
    try:
        imprimir(impresora)
        impresora.close()
        estado[clave][destino] = "ok"
        _estado_guardar(estado)
        print("Enviado a " + destino + " (" + clave[:22] + ")", flush=True)
        return True
    except Exception as e:
        try:
            impresora.close()
        except Exception:
            pass
        print("ERROR al imprimir en " + destino + ": " + str(e) +
              " (resultado incierto; revisar papel)", flush=True)
        return False


def _confirmar(url, cabeceras=None):
    res = requests.post(url, headers=cabeceras or {}, timeout=10)
    res.raise_for_status()
    try:
        datos = res.json()
        if datos.get("status") != "ok":
            raise RuntimeError("El servidor no confirmo el ticket")
    except ValueError:
        raise RuntimeError("El servidor no devolvio confirmacion JSON")


def imprimir_pendientes_cuenta(estado):
    cabeceras = {'X-Ticketera-Token': TICKETERA_PRINT_TOKEN} if TICKETERA_PRINT_TOKEN else {}
    respuesta = requests.get(URL_TICKETS_CUENTA, headers=cabeceras, timeout=10)
    respuesta.raise_for_status()
    datos = respuesta.json()
    for comprobante in datos.get('tickets', []):
        clave = _clave(comprobante, 'cuenta')
        try:
            bien = _imprimir_solo_una_vez(
                estado, clave, "caja", lambda: Win32Raw(IMPRESORA_CAJA),
                lambda imp: imprimir_ticket_deuda(imp, comprobante))
            if bien:
                _confirmar(f"{URL_MARCAR_CUENTA}{comprobante['id']}/", cabeceras)
        except Exception as error:
            print("Error en comprobante cuenta: " + str(error), flush=True)


# Estado de salud consultable localmente; no autoriza reimpresiones automáticas.
_DUAL_ESTADO = {}
_DUAL_ESTADO_ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  'datos_locales', 'ticketera_dual_estado.json')

def _estado_dual_fuente(fuente, correcto, detalle='', en_cola=None):
    if not SM_TICKETERA_DUAL_PRUEBA:
        return
    try:
        ahora = datetime.now().astimezone().isoformat(timespec='seconds')
        fila = {'ok': bool(correcto), 'revision': ahora}
        if en_cola is not None:
            fila['en_cola'] = int(en_cola)
        if detalle:
            fila['error'] = str(detalle)[:240]
        _DUAL_ESTADO[fuente] = fila
        contenido = {'ticketera_dual_activa': True, 'actualizado': ahora,
                     'fuentes': _DUAL_ESTADO}
        temporal = _DUAL_ESTADO_ARCHIVO + '.tmp'
        with open(temporal, 'w', encoding='utf-8') as salida:
            json.dump(contenido, salida, ensure_ascii=False)
        os.replace(temporal, _DUAL_ESTADO_ARCHIVO)
    except (OSError, TypeError, ValueError) as error:
        print('No se pudo guardar el estado de ticketera dual: '+str(error), flush=True)

def bucle_impresion():
    global sistema_activo
    try:
        estado = _estado_leer()
    except Exception as e:
        print("ERROR CRITICO: " + str(e) + ". Ticketera detenida para proteger comandas.", flush=True)
        sistema_activo = False
        return
    notificados = set()
    cabeceras = {'X-Ticketera-Token': TICKETERA_PRINT_TOKEN} if TICKETERA_PRINT_TOKEN else {}
    while sistema_activo:
        _actualizar_impresoras_desde_panel()
        # Una única instancia administra ambas colas, usando IDs identificados
        # por ORIGEN. En modo estándar solamente consulta Render, como siempre.
        fuentes = [('render', BASE_URL)]
        if SM_TICKETERA_DUAL_PRUEBA:
            fuentes.insert(0, ('local', SM_TICKETERA_LOCAL_URL))
        for nombre_fuente, servidor in fuentes:
            try:
                url_pendientes = servidor + '/api/pedidos-pendientes/'
                url_marcar = servidor + '/api/marcar-impreso/'
                res = requests.get(url_pendientes, headers=cabeceras,
                                   timeout=(2, 5) if nombre_fuente == 'local' else (4,10))
                res.raise_for_status()
                datos = res.json()
                if datos.get('status') != 'ok':
                    raise RuntimeError('Respuesta inesperada del servidor de impresión')
                _estado_dual_fuente(nombre_fuente, True, en_cola=len(datos.get('pedidos', [])))
                for pedido in datos.get('pedidos', []):
                    clave = _clave(pedido, 'pedido' if nombre_fuente == 'render' else 'pedido_local')
                    if clave not in notificados:
                        hacer_ruido()
                        notificados.add(clave)
                    salidas = []
                    if pedido.get('items_cocina'):
                        salidas.append(('cocina', lambda: Network(IP_COCINA),
                                        lambda imp, p=pedido: imprimir_ticket(imp,p,'COCINA',p['items_cocina'])))
                    if pedido.get('items_barra'):
                        salidas.append(('barra', lambda: Network(IP_BARRA),
                                        lambda imp, p=pedido: imprimir_ticket(imp,p,'BARRA / CAFE',p['items_barra'])))
                    if pedido.get('imprimir_ticket_cobro'):
                        salidas.append(('caja', lambda: Win32Raw(IMPRESORA_CAJA),
                                        lambda imp, p=pedido: imprimir_ticket_cobro(imp,p)))
                    if not salidas:
                        print('Pedido sin destino de impresión: '+str(pedido.get('id')),flush=True)
                        continue
                    resultados = [_imprimir_solo_una_vez(estado,clave,destino,abrir,imprimir)
                                  for destino,abrir,imprimir in salidas]
                    if all(resultados):
                        try:
                            _confirmar(url_marcar + str(pedido['id']) + '/', cabeceras)
                        except Exception as error:
                            print('Impreso en '+nombre_fuente+' pero no se pudo confirmar: '+str(error),flush=True)
            except Exception as error:
                _estado_dual_fuente(nombre_fuente, False, error)
                print('No se pudo consultar cola '+nombre_fuente+': '+str(error),flush=True)
        try:
            imprimir_pendientes_cuenta(estado)
        except Exception as error:
            print("No se pudo consultar cola de comprobantes: " + str(error), flush=True)
        time.sleep(5)


# ====================================================================
# 🔥 DIBUJO Y MENÚ DEL RELOJ 🔥
# ====================================================================
def crear_imagen_icono():
    image = Image.new('RGB', (64, 64), color='#103b70')
    dc = ImageDraw.Draw(image)
    dc.ellipse([(16, 16), (48, 48)], fill='#d4a373')
    return image

def apagar_sistema(icon, item):
    global sistema_activo
    sistema_activo = False
    icon.stop()

def iniciar_tray():
    menu = pystray.Menu(
        pystray.MenuItem('✅ Ticketera Activa', lambda: None, enabled=False),
        pystray.MenuItem('❌ Apagar Ticketera', apagar_sistema)
    )
    
    icono = pystray.Icon("ticketera", crear_imagen_icono(), "Ticketera Buffet SM", menu)
    
    hilo = threading.Thread(target=bucle_impresion, daemon=True)
    hilo.start()
    
    icono.run()

if __name__ == "__main__":
    # Solo una instancia de la version nueva por equipo.
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\SanMartinTicketeraUnica")
    if ctypes.windll.kernel32.GetLastError() == 183:
        print("La ticketera ya se esta ejecutando. No se abre otra.", flush=True)
        sys.exit(0)
    iniciar_tray()