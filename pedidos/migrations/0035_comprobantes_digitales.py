from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0034_pedido_numero_mostrador')]

    operations = [
        migrations.CreateModel(
            name='WhatsAppAjustes',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ('datos', models.JSONField(blank=True, default=dict)),
            ],
        ),
        migrations.CreateModel(
            name='ComprobanteDigitalAccion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('creado', models.DateTimeField(auto_now_add=True)),
                ('actor', models.CharField(max_length=150)),
                ('origen', models.CharField(max_length=20)),
                ('referencia', models.CharField(max_length=60)),
                ('formato', models.CharField(max_length=12)),
                ('estado', models.CharField(max_length=24)),
                ('destinatario_hash', models.CharField(blank=True, max_length=20)),
            ],
            options={'ordering': ['-creado', '-pk']},
        ),
    ]
