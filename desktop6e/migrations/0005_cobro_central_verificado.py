from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('desktop6e', '0004_sync_pilot_6f12e')]

    operations = [
        migrations.AddField(
            model_name='desktop6f12manageddevice',
            name='cobro_central_verificado',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
