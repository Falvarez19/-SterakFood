from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [('pedidos','0001_initial')]
    operations = [
        migrations.CreateModel(name='Contacto',fields=[('telefono',models.CharField(max_length=20,primary_key=True,serialize=False)),('nombre',models.CharField(max_length=100)),('direccion',models.CharField(blank=True,max_length=240)),('piso_depto',models.CharField(blank=True,max_length=40)),('actualizado',models.DateTimeField(auto_now=True))]),
        migrations.CreateModel(name='Entrega',fields=[('id',models.BigAutoField(primary_key=True,serialize=False)),('modalidad',models.CharField(choices=[('retiro','Retiro'),('domicilio','Domicilio')],max_length=12)),('direccion',models.CharField(blank=True,max_length=240)),('piso_depto',models.CharField(blank=True,max_length=40)),('envio',models.DecimalField(decimal_places=2,default=0,max_digits=10)),('pedido',models.OneToOneField(on_delete=django.db.models.deletion.CASCADE,related_name='entrega_r25',to='pedidos.pedido'))]),
    ]
