from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('desktop6d','0001_initial')]
    operations = [
        migrations.CreateModel(
            name='ImpresoraAdicional',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('nombre', models.CharField(max_length=80, unique=True)),
                ('modo', models.CharField(max_length=10, choices=[('windows','Windows'),('tcp','Red / Wi-Fi')])),
                ('cola_windows', models.CharField(max_length=120, blank=True, default='')),
                ('ip', models.GenericIPAddressField(protocol='IPv4', null=True, blank=True)),
                ('ancho', models.PositiveSmallIntegerField(default=80, choices=[(58,'58 mm'),(80,'80 mm')])),
                ('actualizado', models.DateTimeField(auto_now=True)),
            ],
            options={'ordering':['nombre']},
        ),
    ]
