from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0032_distribucion_salon')]
    operations = [
        migrations.AddField(model_name='cortehistorialventas', name='operacion_id', field=models.UUIDField(null=True, blank=True, unique=True)),
        migrations.AddField(model_name='cortehistorialventas', name='confirmado', field=models.BooleanField(default=True)),
        migrations.AddField(model_name='cortehistorialventas', name='candidatos_locales', field=models.JSONField(null=True, blank=True, editable=False)),
        migrations.AddField(model_name='cortehistorialventas', name='corte_remoto_id', field=models.PositiveBigIntegerField(null=True, blank=True)),
        migrations.AddField(model_name='cortehistorialventas', name='cantidad_remota', field=models.PositiveIntegerField(default=0)),
    ]
