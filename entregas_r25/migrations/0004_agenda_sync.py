from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('entregas_r25', '0003_integraciones_pago')]
    operations = [
        migrations.CreateModel(name='ContactSyncControl', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('installation', models.UUIDField()),
            ('enabled', models.BooleanField(default=False)),
            ('last_result', models.CharField(max_length=250, blank=True, default='')),
            ('last_run', models.DateTimeField(null=True, blank=True)),
        ]),
        migrations.CreateModel(name='ContactSyncBase', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('installation', models.UUIDField()),
            ('telefono', models.CharField(max_length=20)),
            ('digest', models.CharField(max_length=64, null=True, blank=True)),
            ('conflict', models.BooleanField(default=False)),
        ], options={'constraints':[models.UniqueConstraint(fields=('installation', 'telefono'), name='r25_agenda_unique')]}),
    ]
