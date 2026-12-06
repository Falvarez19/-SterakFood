import os
import time
import requests
import winsound
import textwrap
import re
import threading 
from datetime import datetime
from escpos.printer import Win32Raw, Network 
from PIL import Image, ImageDraw 
import pystray 

def _ticketera_url_segura(raw):
    from ipaddress import ip_address
    from urllib.parse import urlsplit

    value = str(raw or '').strip().rstrip('/')
    if not value or any(ord(c) < 33 or ord(c) == 127 for c in value) or any(c in value for c in ('\\', '?', '#')):
        raise ValueError('TICKETERA_BASE_URL invalida.')
    try:
        parts = urlsplit(value)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise ValueError('TICKETERA_BASE_URL invalida.') from None
    if not host or not parts.netloc or '@' in parts.netloc or port == 0:
        raise ValueError('TICKETERA_BASE_URL invalida.')
    if parts.scheme == 'https':
        return value
    if parts.scheme == 'http':
        try:
            local = ip_address(host).is_loopback
        except ValueError:
            local = host == 'localhost'
        if local:
            return value
    raise ValueError('Ticketera remota requiere HTTPS. HTTP solo en loopback.')


BASE_URL = _ticketera_url_segura(os.environ.get("TICKETERA_BASE_URL", "http://127.0.0.1:8000"))
URL_PENDIENTES = f"{BASE_URL}/api/pedidos-pendientes/"
URL_MARCAR = f"{BASE_URL}/api/marcar-impreso/"
URL_TICKETS_CUENTA = f"{BASE_URL}/api/tickets-cuenta-pendientes/"
URL_MARCAR_CUENTA = f"{BASE_URL}/api/marcar-ticket-cuenta-impreso/"
TICKETERA_PRINT_TOKEN = os.environ.get('TICKETERA_PRINT_TOKEN', '').strip()
URL_FACTURAS = f'{BASE_URL}/api/tickets-fiscales-pendientes/'
URL_FACTURAS_CONFIRMAR = f'{BASE_URL}/api/tickets-fiscales-confirmar/'

NOMBRE_RESTAURANTE = os.environ.get("RESTAURANT_NAME", "").strip() or "Buffet Club San Martín"
IMPRESORA_CAJA = os.environ.get("IMPRESORA_CAJA", "FACTURA_PYTHON")
IP_COCINA = os.environ.get("IP_COCINA", "192.168.1.100")
IP_BARRA = os.environ.get("IP_BARRA", "192.168.1.101")
ANCHO_TICKET = int(os.environ.get("ANCHO_TICKET", "32")) 

# Variable global para prender/apagar
sistema_activo = True

def hacer_ruido():
    for _ in range(3):
        winsound.Beep(2500, 300)
        time.sleep(0.1)

def _texto_cocina_sin_importe(texto):
    """Protección extra para el agente: no imprime suplementos económicos en comandas."""
    return re.sub(r'\s*\(\s*[+-]\s*\$?\s*\d+(?:[.,]\d{1,2})?\s*\)', '',
                  str(texto or '')).strip()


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
    # R25G3_ENTREGAS - preserve routing, add delivery label only.
    if entrega == 'domicilio':
        impresora.text("ENVIO A DOMICILIO\n")
    elif entrega == 'para_llevar':
        modalidad=pedido.get('modalidad','')
        impresora.text("*** PARA LLEVAR ***\n")
        if modalidad: impresora.text("ENVIO A DOMICILIO\n" if modalidad=='domicilio' else "RETIRA EN LOCAL\n")
        impresora.text(f"PEDIDO #{pedido.get('id', '')}\n")
    elif entrega == 'mesa':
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
    if pedido.get('alerta_celiaco') or any(i.get('aviso_celiaco') for i in items):
        impresora.set(align='center', font='a', bold=True, double_height=True)
        impresora.text('*** ALERTA CELIAQUIA ***\n')
        impresora.set(align='left', font='a', bold=True, double_height=False)
        for aviso in ('REVISAR INGREDIENTES APTOS', 'EVITAR CONTAMINACION CRUZADA',
                      'CONFIRMAR CON COCINA ANTES DE PREPARAR'):
            for linea in textwrap.wrap(aviso, width=ANCHO_TICKET):
                impresora.text(linea+'\n')
        impresora.text("-" * ANCHO_TICKET + "\n")
    
    if entrega == 'para_llevar' and pedido.get('notas'):
        impresora.set(align='left', font='a', bold=True)
        impresora.text("INDICACIONES:\n")
        for linea in textwrap.wrap(str(pedido['notas']), width=ANCHO_TICKET):
            impresora.text(f"{linea}\n")
        impresora.text("-" * ANCHO_TICKET + "\n")
    for item in items:
        nombre_crudo = str(item.get('nombre') or 'Producto')
        plato_principal = str(item.get('plato') or '').strip()
        opciones = item.get('opciones')
        if plato_principal and isinstance(opciones, list):
            # Estructura explícita: conserva las variantes con (+precio) y
            # nombres que contienen paréntesis, sin truncar las indicaciones.
            lista_opciones = [_texto_cocina_sin_importe(op) for op in opciones if str(op).strip()]
        elif ' (' in nombre_crudo and nombre_crudo.endswith(')'):
            # Compatibilidad con agentes/servidores antiguos.
            plato_principal, resto = nombre_crudo.split(' (', 1)
            lista_opciones = [_texto_cocina_sin_importe(op) for op in resto.rsplit(')', 1)[0].split(' | ')]
        else:
            plato_principal = nombre_crudo
            lista_opciones = []
        plato_principal = _texto_cocina_sin_importe(plato_principal)
        impresora.set(align='left', font='a', bold=True)
        if item.get('aviso_celiaco'):
            impresora.text('!!! CELIACO - REVISAR !!!\n')
        for linea in textwrap.wrap(f"{item['cantidad']}x {plato_principal}", width=ANCHO_TICKET):
            impresora.text(f"{linea}\n")
        if lista_opciones:
            impresora.set(align='left', font='b', bold=False)
            for opcion in lista_opciones:
                for op_linea in textwrap.wrap(f"   -> {opcion}", width=42):
                    impresora.text(f"{op_linea}\n")

    if "FALTA PAGAR" in pedido.get('pago', '') or "NO PAGADO" in pedido.get('pago', ''):
        impresora.text("-" * ANCHO_TICKET + "\n")
        impresora.set(align='center', font='a', bold=True)
        impresora.text("PEDIDO PENDIENTE DE COBRO\n" if entrega == 'para_llevar' else "EFECTIVO - FALTA PAGAR\n")

    impresora.set(align='left', font='a', bold=False)
    impresora.text("-" * ANCHO_TICKET + "\n\n\n\n")
    impresora.cut()

def imprimir_ticket_cobro(impresora, pedido):
    """Control de caja 80 mm: columnas de unitario e importe."""
    # SF_CONTROL_80_R8_3COLUMNAS: no afecta factura fiscal, deuda, cocina ni barra.
    from ticket_80mm_r8 import ticket_web_80mm
    return ticket_web_80mm(impresora, pedido)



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


def _ticketera_respuesta_ok(response):
    # Requests.raise_for_status no rechaza respuestas 3xx.
    if not 200 <= response.status_code < 300:
        raise requests.HTTPError('Respuesta HTTP no exitosa: ' + str(response.status_code))
    return response


def imprimir_pendientes_cuenta():
    cabeceras = {'X-Ticketera-Token': TICKETERA_PRINT_TOKEN} if TICKETERA_PRINT_TOKEN else {}
    respuesta = requests.get(URL_TICKETS_CUENTA, headers=cabeceras, timeout=10, allow_redirects=False)
    _ticketera_respuesta_ok(respuesta)
    datos = respuesta.json()
    for comprobante in datos.get('tickets', []):
        try:
            imp_caja = Win32Raw(IMPRESORA_CAJA)
            try:
                imprimir_ticket_deuda(imp_caja, comprobante)
            finally:
                imp_caja.close()
            confirmado = requests.post(
                f"{URL_MARCAR_CUENTA}{comprobante['id']}/",
                headers=cabeceras, timeout=10, allow_redirects=False,
            )
            _ticketera_respuesta_ok(confirmado)
        except Exception as error:
            # Si falla la impresora, NO marcar impreso: queda en cola.
            print(f'Error imprimiendo ticket de deuda: {error}')


# Facturas fiscales: mismo destino Win32Raw de caja, diferente cola. Solo
# imprime comprobantes con CAE confirmado por ARCA en el servidor.
def imprimir_factura_fiscal(impresora, factura):
    import qrcode
    entorno = factura.get('entorno')
    prueba = entorno != 'produccion'
    impresora.text('\x1b\x40')
    impresora.set(align='center',font='a',bold=True)
    impresora.text(str(factura.get('razon_social') or NOMBRE_RESTAURANTE).upper()+'\n')
    if prueba:
        impresora.text('HOMOLOGACION - SIN VALOR FISCAL\n')
    if factura.get('domicilio'):
        for l in textwrap.wrap(str(factura['domicilio']),width=ANCHO_TICKET): impresora.text(l+'\n')
    impresora.text('CUIT '+str(factura['cuit'])+'\n')
    for campo,etiqueta in [('condicion_iva_emisor','IVA: '),('ingresos_brutos','IIBB: '),('inicio_actividades','Inicio actividades: ')]:
        if factura.get(campo):
            for l in textwrap.wrap(etiqueta+str(factura[campo]),width=ANCHO_TICKET): impresora.text(l+'\n')
    tipo_letra = {1:'A',6:'B',11:'C'}.get(int(factura.get('tipo_comprobante',6)))
    if not tipo_letra:
        raise ValueError('Tipo fiscal desconocido: no imprimir comprobante.')
    impresora.text('FACTURA '+tipo_letra+'\n')
    impresora.text('Nro. '+str(factura['numero'])+'\n')
    fecha = str(factura.get('fecha',''))
    if len(fecha)==8: fecha=f'{fecha[6:8]}/{fecha[4:6]}/{fecha[:4]}'
    impresora.text('Fecha: '+fecha+'\n')
    impresora.set(align='left',bold=False)
    impresora.text('-'*ANCHO_TICKET+'\n')
    impresora.text(str(factura.get('nombre_receptor') or 'Consumidor Final')[:90]+'\n')
    if factura.get('doc_tipo_receptor') != 99 and factura.get('doc_receptor'):
        impresora.text('Documento: '+str(factura.get('doc_receptor'))+'\n')
    impresora.text('Mesa '+str(factura.get('mesa',''))+'  Mozo '+str(factura.get('mozo',''))+'\n')
    impresora.text('-'*ANCHO_TICKET+'\n')
    for item in factura.get('items',[]):
        nombre=str(item.get('nombre','Producto')).upper()
        cantidad=int(item.get('cantidad',1)); subtotal=str(item.get('subtotal','0'))
        for l in textwrap.wrap(f'{cantidad}x {nombre}',width=ANCHO_TICKET): impresora.text(l+'\n')
        impresora.set(align='right');impresora.text('$ '+subtotal+'\n')
        impresora.set(align='left')
    impresora.text('-'*ANCHO_TICKET+'\n')
    impresora.set(align='right',bold=True)
    if tipo_letra == 'A':
        impresora.text('NETO gravado $ '+str(factura.get('neto_21','0'))+'\n')
        impresora.text('IVA 21% $ '+str(factura.get('iva_21','0'))+'\n')
    impresora.text('TOTAL $ '+str(factura['total'])+'\n')
    impresora.set(align='center',bold=False)
    impresora.text('CAE: '+str(factura['cae'])+'\n')
    venc=str(factura.get('vencimiento_cae',''))
    if len(venc)==8: venc=f'{venc[6:8]}/{venc[4:6]}/{venc[:4]}'
    impresora.text('Vto. CAE: '+venc+'\n')
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=4,border=2)
    qr.add_data(factura['url_qr']);qr.make(fit=True)
    impresora.image(qr.make_image(fill_color='black',back_color='white').convert('RGB'))
    if prueba: impresora.text('COMPROBANTE DE PRUEBA\n')
    impresora.text('\n\n\n')
    impresora.cut()


def imprimir_pendientes_fiscales():
    if not TICKETERA_PRINT_TOKEN:
        return   # No consultar cola fiscal sin token configurado.
    headers={'X-Ticketera-Token':TICKETERA_PRINT_TOKEN}
    respuesta=requests.get(URL_FACTURAS,headers=headers,timeout=10,allow_redirects=False)
    _ticketera_respuesta_ok(respuesta)
    for factura in respuesta.json().get('tickets',[]):
        try:
            impresora=Win32Raw(IMPRESORA_CAJA)
            try: imprimir_factura_fiscal(impresora,factura)
            finally: impresora.close()
            # ACK después de imprimir; si se pierde ACK podría reimprimirse.
            ack=requests.post(f"{URL_FACTURAS_CONFIRMAR}{factura['id']}/",headers=headers,timeout=10,allow_redirects=False)
            _ticketera_respuesta_ok(ack)
        except Exception as exc:
            print(f'Error imprimiendo factura fiscal #{factura.get("id")}: {exc}')

# ====================================================================
# 🔥 BUCLE QUE CORRE EN SEGUNDO PLANO 🔥
# ====================================================================
def enviar_estado_comanda(pedido, destino, accion, cabeceras, reserva=''):
    respuesta = requests.post(f'{BASE_URL}/api/comanda-online/{pedido}/', headers=cabeceras,
                              data={'destino': destino, 'accion': accion, 'reserva': reserva},
                              allow_redirects=False, timeout=10)
    _ticketera_respuesta_ok(respuesta)
    return respuesta.json()


def imprimir_comanda_online(pedido, cabeceras, pendientes):
    for destino, ip, titulo in [('cocina', IP_COCINA, 'COCINA'), ('barra', IP_BARRA, 'BARRA / CAFE')]:
        items = pedido.get(f'items_{destino}', [])
        if not items or (pedido['id'], destino) in pendientes:
            continue
        datos = enviar_estado_comanda(pedido['id'], destino, 'reservar', cabeceras)
        if datos.get('status') != 'reservado':
            continue
        token = datos['token']
        impresora = None
        try:
            impresora = Network(ip, timeout=4)
            impresora.open()
        except Exception:
            resultado = 'reintentar'
        else:
            try:
                imprimir_ticket(impresora, pedido, titulo, items)
                resultado = 'confirmar'
            except Exception:
                resultado = 'revisar'
            finally:
                try:
                    impresora.close()
                except Exception:
                    pass
        pendientes[pedido['id'], destino] = (resultado, token)


def bucle_impresion():
    global sistema_activo
    pendientes_comanda = {}
    while sistema_activo:
        try:
            cabeceras = {'X-Ticketera-Protocolo': '2'}
            if TICKETERA_PRINT_TOKEN:
                cabeceras['X-Ticketera-Token'] = TICKETERA_PRINT_TOKEN
            for (pedido_id, destino), (accion, token) in list(pendientes_comanda.items()):
                try:
                    enviar_estado_comanda(pedido_id, destino, accion, cabeceras, token)
                    del pendientes_comanda[pedido_id, destino]
                except (requests.RequestException, ValueError):
                    # La reserva queda registrada. Repetir el acuse no imprime otra vez.
                    continue
            res = requests.get(URL_PENDIENTES, headers=cabeceras, timeout=10, allow_redirects=False)
            if res.status_code == 200:
                datos = res.json()
                if datos.get('status') == 'ok' and datos.get('pedidos'):
                    for pedido in datos['pedidos']:
                        if pedido.get('protocolo_comanda') == 2:
                            imprimir_comanda_online(pedido, cabeceras, pendientes_comanda)
                            continue
                        hacer_ruido()
                        impresa_cocina = True

                        # 🔥 IMPRIME EN COCINA (AHORA SÍ VA POR RED A LA IP) 🔥
                        if len(pedido.get('items_cocina', [])) > 0:
                            try:
                                imp_cocina = Network(IP_COCINA) # Acá estaba el error, ya está arreglado
                                imprimir_ticket(imp_cocina, pedido, "COCINA", pedido['items_cocina'])
                                imp_cocina.close()
                            except Exception as e:
                                impresa_cocina = False
                                print(f"Error en cocina: {e}")
                                
                        # 🔥 IMPRIME EN BARRA (Va por RED a la IP de la barra) 🔥
                        if len(pedido.get('items_barra', [])) > 0:
                            try:
                                imp_barra = Network(IP_BARRA)
                                imprimir_ticket(imp_barra, pedido, "BARRA / CAFE", pedido['items_barra'])
                                imp_barra.close()
                            except Exception as e: 
                                print(f"Error en barra: {e}")
                                
                        # IMPRIME LA CUENTA EN LA CAJA (Sigue en USB)
                        if pedido.get('imprimir_ticket_cobro'):
                            try:
                                imp_caja = Win32Raw(IMPRESORA_CAJA)
                                imprimir_ticket_cobro(imp_caja, pedido)
                                imp_caja.close()
                            except Exception as e: 
                                print(f"Error en caja: {e}")

                        if pedido.get('entrega', '').lower() == 'para_llevar' and not impresa_cocina:
                            # No perder una comanda para llevar si no se pudo imprimir.
                            # ATENCIÓN: corte de red entre impresión y confirmación puede causar duplicados.
                            continue
                        _ticketera_respuesta_ok(requests.post(f"{URL_MARCAR}{pedido['id']}/", headers=cabeceras, timeout=10, allow_redirects=False))
        except Exception: 
            pass
        try:
            imprimir_pendientes_cuenta()
        except Exception as error:
            print(f'No se pudo consultar cola de comprobantes: {error}')
        try:
            imprimir_pendientes_fiscales()
        except Exception as error:
            print(f'No se pudo consultar cola fiscal: {error}')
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
    
    icono = pystray.Icon("ticketera", crear_imagen_icono(), "Ticketera SterakFood", menu)
    
    hilo = threading.Thread(target=bucle_impresion, daemon=True)
    hilo.start()
    
    icono.run()

if __name__ == "__main__":
    iniciar_tray()
