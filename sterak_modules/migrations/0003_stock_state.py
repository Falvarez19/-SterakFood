from django.db import migrations


def initialize(apps, schema_editor):
    apps.get_model('sterak_modules', 'StockState').objects.using(schema_editor.connection.alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [('sterak_modules', '0002_cancellationreview')]
    operations = [migrations.RunPython(initialize, migrations.RunPython.noop)]
