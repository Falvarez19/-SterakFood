from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('entregas_r25', '0005_descuento_ticket_efectivo')]
    operations = [
        migrations.CreateModel(name='PreferenciasEntrega', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('retiro', models.BooleanField(default=True)),
            ('domicilio', models.BooleanField(default=False)),
        ]),
    ]
