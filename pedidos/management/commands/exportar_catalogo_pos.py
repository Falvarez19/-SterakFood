"""Exporta exclusivamente la configuracion necesaria para preparar una caja local.

Ejecutar desde el Render Shell, con permiso del titular. NO exporta ventas ni clientes.
Ejemplo: python manage.py exportar_catalogo_pos --destino catalogo_pos.json
"""
from pathlib import Path
from django.core.management import BaseCommand, call_command
from django.core.management.base import CommandError


class Command(BaseCommand):
    help = 'Exporta datos base del Salón POS (sin pedidos, ventas, usuarios ni clientes) a un JSON para el servidor local.'

    def add_arguments(self, parser):
        parser.add_argument('--destino', required=True)

    def handle(self, *args, **options):
        destino = Path(options['destino']).expanduser().resolve()
        if destino.exists():
            raise CommandError('El archivo de destino ya existe; no se sobrescribirá.')
        destino.parent.mkdir(parents=True, exist_ok=True)
        # Dumpdata incluye las relaciones M2M de los productos.
        modelos = (
            'pedidos.Categoria',
            'pedidos.PuntoVenta',
            'pedidos.Producto',
            'pedidos.Mozo',
            'pedidos.Configuracion',
        )
        try:
            with destino.open('w', encoding='utf-8') as salida:
                call_command('dumpdata', *modelos, stdout=salida, indent=2)
        except Exception as exc:
            destino.unlink(missing_ok=True)
            raise CommandError(f'No se pudo exportar el catálogo: {exc}') from exc
        self.stdout.write(self.style.SUCCESS(f'Catálogo exportado (SOLO LECTURA): {destino}'))
        self.stdout.write('No contiene ventas ni cuentas corrientes. No reemplaza un backup de Render.')
