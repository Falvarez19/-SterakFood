from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('desktop6e', '0002_mesas_mirror_6f12')]
    operations = [
        migrations.CreateModel(name='WebSharedSalon', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('version', models.PositiveBigIntegerField(default=0)),
            ('datos', models.JSONField(default=dict)),
            ('modificado', models.DateTimeField(auto_now=True)),
        ], options={'verbose_name': 'Mesas compartidas del Salón web'}),
    ]
