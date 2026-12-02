# R17.4 — Fotos del catálogo

- Se conservan los originales y las referencias de Producto. No requiere migraciones.
- WebP de hasta 320 y 800 px, sin ampliar fotos pequeñas. Se respeta orientación EXIF y transparencia. Imágenes animadas o no convertibles conservan el original.
- Objetivos orientativos: 45 KiB (320 px), 150 KiB (800 px); no son límites garantizados.
- Las nuevas fotos guardadas con ProductoForm se preparan después de confirmar la transacción. Las fotos sincronizadas se preparan bajo demanda o con el comando.
- Neon usa StoredMedia con prefijo productos_img/_sf174/; Desktop usa catalogo_cache_r174 fuera de MEDIA_ROOT.
- Las copias son adicionales: reducen transferencia pero no reducen el almacenamiento total mientras se conserven originales. No se purgan copias antiguas automáticamente.

## Validación local (PowerShell)

    python manage.py check --settings=SisPedidos.settings_desktop
    python manage.py test pedidos.tests_fotos pedidos.tests_editores_flotantes --settings=SisPedidos.settings_desktop --noinput
    python manage.py collectstatic --noinput --settings=SisPedidos.settings_desktop
    python manage.py optimizar_fotos_r174 --plan --settings=SisPedidos.settings_desktop
    python manage.py optimizar_fotos_r174 --apply --limit 5 --settings=SisPedidos.settings_desktop

Después del piloto, --apply sin --limit. Revisar errores/omisiones.

## Render

Las copias se generan bajo demanda. Para precalentar el catálogo completo, realizar un respaldo de Neon y ejecutar con el entorno de producción de Render:

    python manage.py optimizar_fotos_r174 --plan
    python manage.py optimizar_fotos_r174 --apply --limit 5

No ejecutar --apply como parte obligatoria de cada deploy. Nunca usar settings_desktop para preparar el catálogo de Neon.
