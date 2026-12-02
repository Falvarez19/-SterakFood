from django.db import migrations, models
class Migration(migrations.Migration):
    dependencies = [('marca','0006_tema_unificado_r175c1')]
    operations = [
        migrations.AlterField(model_name='marcanegocio',name='tema_sistema',field=models.CharField(max_length=12,choices=[('clasico', 'Oscuro clásico'), ('azulado', 'Oscuro azulado'), ('crema', 'Crema'), ('blanco', 'Blanco'), ('bosque', 'Verde bosque'), ('vino', 'Borgoña'), ('salvia', 'Salvia claro')],default='clasico')),
        migrations.AlterField(model_name='marcanegocio',name='tema_publico',field=models.CharField(max_length=12,choices=[('clasico', 'Oscuro clásico'), ('azulado', 'Oscuro azulado'), ('crema', 'Crema'), ('blanco', 'Blanco'), ('bosque', 'Verde bosque'), ('vino', 'Borgoña'), ('salvia', 'Salvia claro')],default='azulado')),
    ]
