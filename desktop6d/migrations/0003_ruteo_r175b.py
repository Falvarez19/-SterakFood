from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('desktop6d','0002_impresoraadicional')]
    operations = [
        migrations.AddField(model_name='ajustesdesktop6d',name='ruteo_activo',field=models.BooleanField(default=False)),
        migrations.AddField(model_name='ajustesdesktop6d',name='rutas_categorias',field=models.JSONField(default=dict,blank=True)),
        migrations.AlterField(model_name='impresionlocal6d',name='destino',field=models.CharField(max_length=32,choices=[('cocina','Cocina'),('barra','Barra'),('caja','Caja')])),
        migrations.AddField(model_name='impresionlocal6d',name='comanda_b64',field=models.TextField(default='',blank=True)),
        migrations.AddField(model_name='impresionlocal6d',name='nombre_destino',field=models.CharField(max_length=80,default='',blank=True)),
    ]
