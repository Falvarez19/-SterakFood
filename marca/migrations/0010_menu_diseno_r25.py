from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marca', '0009_menu_mostrar_fotos')]
    operations = [
        migrations.AddField(model_name='marcanegocio', name='menu_diseno', field=models.CharField(max_length=12, choices=[('original', 'Original'), ('sterak_20', 'Sterak 2.0 — Modern'), ('sterak_25', 'Sterak 2.5 — Creative'), ('sterak_30', 'Sterak 3.0 — Immersive'), ('sterak_40', 'Sterak 4.0 — Elegance')], default='original')),
        migrations.AddField(model_name='marcanegocio', name='menu_animaciones', field=models.BooleanField(default=True)),
        migrations.AddField(model_name='marcanegocio', name='menu_paleta_diseno', field=models.BooleanField(default=True)),
    ]
