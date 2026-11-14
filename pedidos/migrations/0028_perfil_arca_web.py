from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0027_detallepedido_aviso_celiaco')]

    operations = [
        migrations.CreateModel(
            name='PerfilARCAWeb',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('razon_social', models.CharField(max_length=180, blank=True, default='')),
                ('cuit', models.CharField(max_length=11, blank=True, default='')),
                ('condicion_iva', models.CharField(max_length=20, default='ri')),
                ('punto_venta', models.PositiveIntegerField(default=0)),
                ('entorno', models.CharField(max_length=20, default='homologacion')),
                ('domicilio', models.CharField(max_length=220, blank=True, default='')),
                ('ingresos_brutos', models.CharField(max_length=60, blank=True, default='')),
                ('inicio_actividades', models.CharField(max_length=10, blank=True, default='')),
                ('certificado_cifrado', models.BinaryField(blank=True, null=True, editable=False)),
                ('cert_vencimiento', models.DateField(blank=True, null=True)),
                ('cert_asunto', models.CharField(max_length=250, blank=True, default='')),
                ('actualizado', models.DateTimeField(auto_now=True)),
            ],
            options={'verbose_name': 'Perfil ARCA web (preparación, no emite)'},
        ),
    ]
