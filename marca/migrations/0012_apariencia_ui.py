from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marca', '0011_menu_formas_r25')]

    operations = [
        migrations.AddField(
            model_name='marcanegocio',
            name='apariencia_ui',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
