# 🍔 Buffet Club San Martín - Sistema de Pedidos y Gestión (PWA)

Sistema integral de gestión gastronómica desarrollado para optimizar la toma de pedidos, el procesamiento de pagos y la comunicación directa con la cocina en el Buffet del Club San Martín. 

El proyecto dejó de ser un simple menú digital para convertirse en un software de nivel comercial que combina un backend robusto en Django, una interfaz de usuario fluida (instalable en dispositivos móviles) y un microservicio en Python para la impresión automática de comandas en hardware físico.

## 🚀 Características Principales

* **Progressive Web App (PWA):** Interfaz móvil instalable, responsive y con soporte para Dark/Light Mode.
* **Carrito de Compras Dinámico:** Sistema de selección de productos con motor matemático bidireccional (Regex) para sumar extras y aplicar descuentos (ej. opciones con/sin guarnición) en tiempo real sin recargar el DOM.
* **Integración Fintech:** Procesamiento de pagos automatizado a través de la API y Webhooks de **MercadoPago**.
* **Gestión de Hardware (Ticketeras):** Endpoint dedicado que alimenta un script local (`python-escpos`) para separar automáticamente los ítems de una orden e imprimir comandas individuales para "Cocina" y "Barra".
* **Notificaciones por WhatsApp:** Ruteo de confirmaciones y estados de pedido directamente al WhatsApp del buffet y del cliente, incluyendo manejo de excepciones para evitar bloqueos del sistema.
* **Dashboard Administrativo:** Panel de control para cambiar disponibilidad de productos, precios y aperturas/cierres de puestos en vivo mediante AJAX.

## 🛠️ Tecnologías y Herramientas

* **Backend:** Python 3, Django
* **Frontend:** JavaScript Vanilla, HTML5, CSS3 (CSS Grid/Flexbox)
* **Base de Datos:** SQLite / PostgreSQL (según entorno)
* **Librerías / APIs:** `mercadopago`, `requests`, SweetAlert2, `python-escpos`
* **Arquitectura:** Patrón MVT (Model-View-Template), peticiones asíncronas (Fetch API).

## 🗄️ Estructura de la Base de Datos (Modelos)

El sistema está diseñado con una base de datos relacional pensada para la escalabilidad de un local con múltiples puntos de venta:

* **`Categoria` & `Producto`:** Organización del menú. Los productos tienen precios base y campos de texto para configurar opciones dinámicas (variantes, guarniciones, puntos de cocción).
* **`PuntoVenta`:** Permite manejar distintos sectores físicos (ej. Kiosco, Parrilla, Barra) de forma independiente, pudiendo abrir o cerrar cada uno y filtrando los productos que ofrecen.
* **`Pedido`:** Almacena la cabecera de la orden (datos del cliente, tipo de entrega, mesa, estado del pago, total) y registra el identificador de MercadoPago.
* **`DetallePedido`:** Tabla transaccional que guarda una "fotografía" exacta de lo que pidió el cliente (precio en ese momento, extras elegidos y cantidad), conectada al Pedido mediante una clave foránea (ForeignKey).

## ⚙️ Instalación y Despliegue Local

1. Clonar el repositorio:
bash
   `git clone https://github.com/Falvarez19/PedidosSM.git`
2. Crear y activar un entorno virtual:
    `python -m venv venv
   source venv/Scripts/activate  # En Windows`
3. Instalar dependencias
    `pip install -r requirements.txt`
4. Aplicar las migraciones de la base de datos:
   `python manage.py makemigrations
   python manage.py migrate`
5.Iniciar el servidor local:
  `python manage.py runserver`
6. 🖨️ Módulo de Impresión Térmica
  El sistema cuenta con un servicio local para manejar la impresora térmica sin depender de configuraciones complejas en la nube:
  Asegurarse de tener conectada la impresora en la red local o por USB.
  Ejecutar el script listener (se quedará escuchando nuevos pedidos aprobados):
   ` python ticketera.py`


Backend Developer (Python/Django)

Mi LinkedIn

Mi Portafolio

Este proyecto fue diseñado para resolver problemas logísticos reales en un entorno de alta demanda, minimizando tiempos de espera, errores de comanda y digitalizando por completo el flujo de ventas.
