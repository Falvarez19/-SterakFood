from django.core.management.base import BaseCommand, CommandError
from pedidos.models import Producto
from pedidos.fotos_r174 import get_variant, source_name, _source_info, SIZES

class Command(BaseCommand):
    help = 'R17.4: diagnostica o genera WebP derivados. Nunca reemplaza ni borra originales.'

    def add_arguments(self, parser):
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument('--plan', action='store_true')
        mode.add_argument('--apply', action='store_true')
        parser.add_argument('--limit', type=int)

    def handle(self, *args, **options):
        limit = options['limit']
        if limit is not None and limit < 1:
            raise CommandError('--limit debe ser positivo.')
        names = list(Producto.objects.exclude(imagen__isnull=True).exclude(imagen='').order_by('imagen').values_list('imagen', flat=True).distinct())
        if limit:
            names = names[:limit]
        originals = 0
        generated = 0
        cached = 0
        errors = 0
        bytes_variants = {size: 0 for size in SIZES}
        for name in names:
            try:
                name = source_name(name)
                _, length = _source_info(name)
                originals += length
            except Exception as exc:
                errors += 1
                self.stderr.write(f'[OMITIDA] {name}: {type(exc).__name__}')
                continue
            if options['plan']:
                self.stdout.write(f'[PLAN] {name}: {length / 1024:.1f} KiB')
                continue
            for size in SIZES:
                try:
                    data, _, created = get_variant(name, size)
                    bytes_variants[size] += len(data)
                    generated += int(created)
                    cached += int(not created)
                    self.stdout.write(f'[OK] {name} | {size}px | {len(data)/1024:.1f} KiB | {"nueva" if created else "existente"}')
                except Exception as exc:
                    errors += 1
                    self.stderr.write(f'[ORIGINAL CONSERVADO] {name} | {size}px: {type(exc).__name__}')
        self.stdout.write(f'Fotos seleccionadas: {len(names)} | Originales: {originals/1024/1024:.2f} MiB')
        if options['apply']:
            for size in SIZES:
                self.stdout.write(f'WebP {size}px: {bytes_variants[size]/1024/1024:.2f} MiB')
            self.stdout.write(f'Variantes nuevas: {generated} | Existentes: {cached}')
        self.stdout.write(f'Omisiones/errores: {errors} | Originales intactos.')
        if errors:
            self.stdout.write(self.style.WARNING('Revisar omisiones. El menú mantiene la ruta original como respaldo.'))
