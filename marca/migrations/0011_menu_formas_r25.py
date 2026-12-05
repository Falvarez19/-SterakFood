from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('marca', '0010_menu_diseno_r25')]
    operations = [
        migrations.AddField(model_name='marcanegocio', name='menu_formas_auto', field=models.BooleanField(default=True)),
        migrations.AddField(model_name='marcanegocio', name='menu_forma_foto', field=models.CharField(max_length=12, choices=[('auto', 'Según diseño'), ('square', 'Cuadrada'), ('rounded', 'Redondeada'), ('circle', 'Circular')], default='auto')),
    ]
