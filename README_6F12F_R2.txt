STERAKFOOD 6F.12F R2 - RECEPTOR ATOMICO EN NEON (PREPARACION)
==============================================================

EL RESULTADO DE R1 FUE: SQLITE 593920 bytes, Neon OK, comandas OK, cola 6E 0.

QUE HACE R2
- Añade una API autenticada para futura recepción de cobros Desktop ONLINE.
- Valida identidad registrada y habilitada del equipo (token y UUID).
- Valida que Neon sea PostgreSQL, versiones de mesas e importe EXACTO.
- Cuando se active en una fase posterior, una transacción SQL confirma
  un Pedido, sus DetallePedido, la liberación de la mesa y el acuse único.
- Si llega el mismo UUID con la misma firma, devuelve el mismo acuse.
  Un UUID diferente con versión de mesa antigua se rechaza.
- No se envían IDs SQLite para los productos: solo usa catálogo central.

QUE NO HACE
- No habilita el botón COBRAR, ni realiza cobros actuales.
- No modifica pagos fiscales, ni llama a ARCA.
- No cobra offline ni modifica cola 6E; ese flujo requiere R3.
- No admite parcial ni cuenta corriente hasta tener la conciliación.
- No hace migraciones ni crea tablas: reutiliza OperacionCobroSalon.
- No elimina backups ni datos existentes.

INSTALAR EN PC DE DESARROLLO
1) Extraer carpeta Sterak_6F12F_R2 junto a manage.py, por ejemplo:
   F:\Python cositas\-SterakFood\Sterak_6F12F_R2\
2) Cerrar Desktop (no es obligatorio, pero recomendado).
3) Ejecutar 21_INSTALAR_R2_RECEPTOR.cmd dentro de esa carpeta.
4) Debe aparecer 6F12F_R2_RECEPTOR_INSTALADO.
5) Ejecutar 22_PROBAR_R2_SIN_COBROS.cmd. Las pruebas usan una BD
   temporal de Django y NO hacen cobros en la BD de negocio.

PUBLICAR EN GITHUB / RENDER (SOLO SI PASAN LAS PRUEBAS)
Desde la carpeta del proyecto:
   git status
   git add desktop6e/cobros_6f12f.py desktop6e/tests_6f12f_r2.py desktop6c/urls.py SisPedidos/settings.py
   git commit -m "6F12F R2: receptor cobros central bloqueado por defecto"
   git push origin main
Esperar despliegue Render y comprobar logs de inicio sin errores.

MUY IMPORTANTE: NO poner STERAK_6F12F_COBROS_SERVIDOR=1 en Render.
R2 se publica con esta variable ausente o en 0.
Los cobros compartidos deben seguir BLOQUEADOS hasta R3.

PRUEBA DE RECEPTOR SIN OPERACIONES
Después de publicar, usar desde la PC vinculada:
   python .\Sterak_6F12F_R2\probar_receptor_r2.py
Confirma que el endpoint existe, reconoce el dispositivo y dice
cobros_habilitados=false. No envía ventas ni comandas.

PENDIENTES PARA R3
- Cliente Desktop: cobrar ONLINE con mismo UUID y mostrar acuse real.
- Cola offline durable, bloqueo local mesa cobrada pendiente, conciliación.
- Fencing/conflictos multi-caja, reinicios de turno, parcial y cta corriente.
- Test POST sobre entorno aislado PostgreSQL, antes de habilitar en Render.

SEGURIDAD
No compartir con terceros config.json, secret.key, tokens, SQLite o
informes con datos del restaurante. No habilitar receptor en operación real.
