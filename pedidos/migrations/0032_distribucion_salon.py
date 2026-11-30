"""Distribución visual de mesas: aditiva, sin alterar cuentas, caja o cobros."""
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0031_seleccion_impresoras_6f3')]
    operations = [
        migrations.CreateModel(
            name='DistribucionSalon',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('modo', models.CharField(max_length=10, default='cuadros', choices=[('cuadros', 'Cuadros'), ('plano', 'Plano')])),
                ('mesas', models.JSONField(default=dict)),
                ('version', models.PositiveBigIntegerField(default=0)),
                ('actualizado', models.DateTimeField(auto_now=True)),
            ],
            options={'verbose_name': 'Distribución visual del salón', 'verbose_name_plural': 'Distribución visual del salón'},
        ),
    ]
