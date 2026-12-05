from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('entregas_r25','0002_preferencias_pago')]
    operations = [
        migrations.CreateModel(name='IntegracionPago', fields=[
            ('proveedor',models.CharField(max_length=15, primary_key=True, serialize=False, choices=[('mercadopago','Mercado Pago'),('modo','MODO')])),
            ('secreto',models.BinaryField(editable=False)),
            ('cuenta',models.CharField(max_length=80,blank=True,default='')),
            ('origen',models.CharField(max_length=10,choices=[('manual','Manual'),('oauth','OAuth')])),
            ('verificado',models.BooleanField(default=False)),
            ('vence',models.DateTimeField(null=True,blank=True)),
            ('actualizado',models.DateTimeField(auto_now=True)),
        ]),
        migrations.CreateModel(name='IntentoOAuthPago', fields=[
            ('estado_hash',models.CharField(max_length=64,primary_key=True,serialize=False)),
            ('sesion_hash',models.CharField(max_length=64)),
            ('propietario_id',models.CharField(max_length=80)),
            ('secreto',models.BinaryField(editable=False)),
            ('vence',models.DateTimeField(db_index=True)),
        ]),
    ]
