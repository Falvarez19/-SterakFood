# STERAK_R16_APARIENCIA
from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('marca', '0004_ensayo_factura_c_5h')]
    operations = [
        migrations.AddField(model_name='marcanegocio', name='tema_sistema', field=models.CharField(max_length=12, choices=[('clasico', 'Oscuro clásico'), ('azulado', 'Oscuro azulado'), ('crema', 'Crema'), ('blanco', 'Blanco')], default='clasico')),
        migrations.AddField(model_name='marcanegocio', name='tema_publico', field=models.CharField(max_length=12, choices=[('clasico', 'Oscuro clásico'), ('azulado', 'Oscuro azulado'), ('crema', 'Crema'), ('blanco', 'Blanco')], default='azulado')),
    ]
