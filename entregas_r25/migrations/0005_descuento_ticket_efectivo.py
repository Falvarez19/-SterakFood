from django.db import migrations, models


def seed(apps, schema_editor):
    apps.get_model('entregas_r25', 'AjustesTicketEfectivo').objects.using(
        schema_editor.connection.alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [('entregas_r25', '0004_agenda_sync')]
    operations = [
        migrations.CreateModel(name='AjustesTicketEfectivo', fields=[
            ('id', models.BigAutoField(primary_key=True, serialize=False)),
            ('activo', models.BooleanField(default=False)),
        ]),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
