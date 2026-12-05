from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('marca', '0008_wifi_invitados')]
    operations = [migrations.AddField(model_name='marcanegocio', name='menu_mostrar_fotos', field=models.BooleanField(default=True))]
