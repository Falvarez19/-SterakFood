from django.db import migrations, models


def seed(apps,schema_editor):
    apps.get_model('entregas_r25','PreferenciasPago').objects.using(schema_editor.connection.alias).get_or_create(pk=1)

class Migration(migrations.Migration):
    dependencies=[('entregas_r25','0001_initial')]
    operations=[migrations.CreateModel(name='PreferenciasPago',fields=[('id',models.BigAutoField(primary_key=True,serialize=False)),('mercadopago',models.BooleanField(default=True)),('efectivo',models.BooleanField(default=True)),('mostrar_modo',models.BooleanField(default=False))]),migrations.RunPython(seed,migrations.RunPython.noop)]
