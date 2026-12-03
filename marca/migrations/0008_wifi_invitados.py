from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marca', '0007_paletas_r175c2')]
    operations = [
        migrations.CreateModel(
            name='WifiInvitados',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('habilitado', models.BooleanField(default=False)),
                ('ssid', models.CharField(blank=True, default='', max_length=32)),
                ('seguridad', models.CharField(choices=[('WPA', 'WPA/WPA2'), ('nopass', 'Sin contraseña')], default='WPA', max_length=6)),
                ('clave', models.CharField(blank=True, default='', max_length=64)),
            ],
        ),
    ]
