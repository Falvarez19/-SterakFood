from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('pedidos', '0028_perfil_arca_web')]
    operations = [
        migrations.CreateModel(
            name='EstadoImpresionSector',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('sector', models.CharField(choices=[('cocina','Cocina'),('barra','Barra'),('caja','Caja')], max_length=12)),
                ('estado', models.CharField(choices=[('ok','Enviado'),('error','Error de impresión')], max_length=12)),
                ('detalle', models.CharField(blank=True, default='', max_length=240)),
                ('intentos', models.PositiveIntegerField(default=1)),
                ('actualizado', models.DateTimeField(auto_now=True)),
                ('pedido', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='impresion_sectores', to='pedidos.pedido')),
            ],
            options={'ordering': ['-actualizado'], 'unique_together': {('pedido', 'sector')}},
        ),
    ]
