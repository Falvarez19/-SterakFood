from django.db import migrations, models
from django.db.models import F


def adoptar_tema_publico(apps, schema_editor):
    Marca = apps.get_model('marca', 'MarcaNegocio')
    Marca.objects.using(schema_editor.connection.alias).filter(
        tema_publico__in=('clasico','azulado','crema','blanco')
    ).update(tema_sistema=F('tema_publico'))


class Migration(migrations.Migration):
    dependencies = [('marca','0005_temas_r16')]
    operations = [
        migrations.AddField(model_name='marcanegocio',name='tema_unificado',field=models.BooleanField(default=True)),
        # Preserve existing customers' QR palette. Previous independent internal
        # choice can be recovered from the backup; no automatic reverse overwrite.
        migrations.RunPython(adoptar_tema_publico,migrations.RunPython.noop),
    ]
