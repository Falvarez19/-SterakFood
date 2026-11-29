from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('desktop6e', '0003_web_shared_salon_6f12d')]
    operations = [
        migrations.CreateModel(
            name='Desktop6f12SyncCheckpoint',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('inicializado', models.BooleanField(default=False)),
                ('remote_version', models.PositiveBigIntegerField(default=0)),
                ('base_snapshot', models.JSONField(default=dict)),
                ('local_version', models.PositiveBigIntegerField(default=0)),
                ('conflict', models.BooleanField(default=False)),
                ('last_error', models.CharField(max_length=250, blank=True, default='')),
                ('last_success', models.DateTimeField(null=True, blank=True)),
            ],
            options={'verbose_name': 'Punto de sincronización 6F.12E'},
        ),
        migrations.CreateModel(
            name='Desktop6f12ManagedDevice',
            fields=[
                ('device_id', models.UUIDField(primary_key=True, serialize=False)),
                ('installation_id', models.UUIDField()),
                ('token_label', models.CharField(max_length=80)),
                ('activated', models.BooleanField(default=False)),
                ('last_seen_at', models.DateTimeField(null=True, blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'verbose_name': 'Terminal bajo piloto 6F.12E'},
        ),
    ]
